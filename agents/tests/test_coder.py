import copy
import subprocess
from types import SimpleNamespace

import pytest

from agents.coder import CODER_SYSTEM, MAX_ROUNDS, MAX_TOKENS, StepResult, run_step
from agents.coder_tools import CODER_TOOLS
from agents.llm_client import LlmClient


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.saved_requests = []

    def create(self, **kwargs):
        self.saved_requests.append(copy.deepcopy(kwargs))
        return self.responses.pop(0)


def fake_usage():
    return SimpleNamespace(input_tokens=10, output_tokens=20)


def tool_response(*blocks):
    return SimpleNamespace(
        content=list(blocks),
        stop_reason="tool_use",
        usage=fake_usage(),
    )


def tool_use(tool_id, name, tool_input):
    return SimpleNamespace(type="tool_use", id=tool_id, name=name, input=tool_input)


def text_response(text):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason="end_turn",
        usage=fake_usage(),
    )


def make_client(responses):
    messages = FakeMessages(responses)
    sdk = SimpleNamespace(messages=messages)
    return LlmClient(model="claude-sonnet-5-5", sdk_client=sdk, stage="coder"), messages


def make_work_copy(tmp_path):
    work = tmp_path / "work"
    (work / "quotes").mkdir(parents=True)
    (work / "quotes" / "calculator.py").write_text("x = 1")
    (work / "tests").mkdir()
    (work / "tests" / "test_app.py").write_text(
        "from quotes.calculator import x\n\ndef test_x(): assert x == 1\n"
    )
    return work


STEP = {
    "description": "Change x to 2.",
    "acceptance_criteria": ["x has the new value"],
    "files": ["quotes/calculator.py", "tests/test_app.py"],
    "tests": ["test_x checks the new value"],
}


def test_first_request_has_the_whole_step(tmp_path):
    client, messages = make_client([
        tool_response(tool_use("t1", "finish", {"status": "done", "summary": "Ready."})),
    ])

    run_step(client, make_work_copy(tmp_path), STEP, "Step 1 added y.")

    request = messages.saved_requests[0]
    assert request["system"] == CODER_SYSTEM
    assert request["tools"] == CODER_TOOLS
    assert request["max_tokens"] == MAX_TOKENS
    prompt = request["messages"][0]["content"]
    assert "Change x to 2." in prompt
    assert "- x has the new value" in prompt
    assert "- quotes/calculator.py\n- tests/test_app.py" in prompt
    assert "- test_x checks the new value" in prompt
    assert "Step 1 added y." in prompt


def test_read_write_run_tests_finish_done(tmp_path):
    work = make_work_copy(tmp_path)
    new_test = "from quotes.calculator import x\n\ndef test_x(): assert x == 2\n"
    client, messages = make_client([
        tool_response(tool_use("t1", "read_file", {"path": "quotes/calculator.py"})),
        tool_response(
            tool_use("t2", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"}),
            tool_use("t3", "write_file", {"path": "tests/test_app.py", "content": new_test}),
        ),
        tool_response(tool_use("t4", "run_tests", {})),
        tool_response(tool_use("t5", "finish", {"status": "done", "summary": "Changed x to 2."})),
    ])

    result = run_step(client, work, STEP)

    assert result == StepResult(status="done", reason=None, summary="Changed x to 2.", rounds=4)
    assert (work / "quotes" / "calculator.py").read_text() == "x = 2"

    # The last request has the whole conversation, in order
    conversation = messages.saved_requests[-1]["messages"]
    assert [m["role"] for m in conversation] == ["user", "assistant"] * 3 + ["user"]
    assert conversation[1]["content"][0].id == "t1"
    assert conversation[2]["content"] == [{"type": "tool_result", "tool_use_id": "t1", "content": "x = 1"}]
    assert "1 passed" in conversation[6]["content"][0]["content"]


def test_file_outside_the_step_is_not_written(tmp_path):
    work = make_work_copy(tmp_path)
    step = {**STEP, "files": ["tests/test_app.py"]}
    client, messages = make_client([
        tool_response(tool_use("t1", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"})),
        tool_response(tool_use("t2", "finish", {"status": "abort", "summary": "I may not change it."})),
    ])

    run_step(client, work, step)

    assert messages.saved_requests[1]["messages"][-1]["content"][0]["is_error"] is True
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"


def test_invalid_finish_does_not_end_the_step(tmp_path):
    client, _ = make_client([
        tool_response(tool_use("t1", "finish", {"status": "maybe", "summary": "?"})),
        tool_response(tool_use("t2", "finish", {"status": "done", "summary": "Ready."})),
    ])

    assert run_step(client, make_work_copy(tmp_path), STEP).rounds == 2


def test_finish_abort_returns_summary_as_reason(tmp_path):
    work = make_work_copy(tmp_path)
    client, _ = make_client([
        tool_response(tool_use("t1", "finish", {"status": "abort", "summary": "The requirement is unclear."}))
    ])

    result = run_step(client, work, STEP)

    assert result == StepResult(status="aborted", reason="The requirement is unclear.", summary=None, rounds=1)


def test_never_finish_returns_out_of_budget_after_15_rounds(tmp_path):
    work = make_work_copy(tmp_path)
    client, _ = make_client([text_response("I need another round.") for _ in range(MAX_ROUNDS)])

    result = run_step(client, work, STEP)

    assert result == StepResult(
        status="out_of_budget", reason="No finish after 15 rounds.", summary=None, rounds=15
    )


def test_first_error_skips_all_later_calls_and_returns_one_result_each(tmp_path):
    work = make_work_copy(tmp_path)
    client, messages = make_client([
        tool_response(
            tool_use("bad", "read_file", {"path": "../../.env"}),
            tool_use("later", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"}),
        ),
        tool_response(tool_use("finish", "finish", {"status": "done", "summary": "Stopped after the error."})),
    ])

    result = run_step(client, work, STEP)

    assert result.status == "done"
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"

    tool_results = messages.saved_requests[1]["messages"][-1]["content"]
    assert [item["tool_use_id"] for item in tool_results] == ["bad", "later"]
    assert tool_results[0]["is_error"] is True
    assert tool_results[1] == {
        "type": "tool_result",
        "tool_use_id": "later",
        "content": "Skipped because an earlier tool call failed.",
        "is_error": True,
    }


def test_text_answer_continues_and_has_no_tool_use(tmp_path):
    work = make_work_copy(tmp_path)
    client, messages = make_client([
        text_response("I am thinking."),
        tool_response(tool_use("finish", "finish", {"status": "done", "summary": "Ready."})),
    ])

    result = run_step(client, work, STEP)

    assert result.status == "done"
    second_request = messages.saved_requests[1]["messages"]
    assert second_request[-1] == {
        "role": "user",
        "content": "Call a tool, or call finish to end the step.",
    }


# Limits for one step

def test_sixth_run_tests_call_is_refused_and_the_step_continues(tmp_path, monkeypatch):
    work = make_work_copy(tmp_path)
    started_runs = []

    def fake_run(command, **kwargs):
        started_runs.append(command)
        return SimpleNamespace(stdout="1 passed", returncode=0)

    monkeypatch.setattr("agents.coder_tools.subprocess.run", fake_run)
    client, messages = make_client([
        *[tool_response(tool_use(f"run{n}", "run_tests", {})) for n in range(1, 6)],
        tool_response(
            tool_use("run6", "run_tests", {}),
            tool_use("later", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"}),
        ),
        tool_response(tool_use("end", "finish", {"status": "done", "summary": "Ready."})),
    ])

    result = run_step(client, work, STEP)

    assert len(started_runs) == 5
    conversation = messages.saved_requests[-1]["messages"]
    assert conversation[-3]["content"] == [{"type": "tool_result", "tool_use_id": "run5", "content": "1 passed"}]
    assert conversation[-1]["content"] == [
        {
            "type": "tool_result",
            "tool_use_id": "run6",
            "content": "Test-run limit reached for this step.",
            "is_error": True,
        },
        {
            "type": "tool_result",
            "tool_use_id": "later",
            "content": "Skipped because an earlier tool call failed.",
            "is_error": True,
        },
    ]
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"
    assert result == StepResult(status="done", reason=None, summary="Ready.", rounds=7)


def test_finish_must_be_the_last_call(tmp_path):
    # If finish ended the step here, the write after it would be lost without a message
    work = make_work_copy(tmp_path)
    client, messages = make_client([
        tool_response(
            tool_use("early", "finish", {"status": "done", "summary": "Changed x."}),
            tool_use("late", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"}),
        ),
        finish_done(),
    ])

    result = run_step(client, work, STEP)

    assert (result.status, result.rounds) == ("done", 2)
    tool_results = messages.saved_requests[1]["messages"][-1]["content"]
    assert [(item["tool_use_id"], item["is_error"]) for item in tool_results] == [("early", True), ("late", True)]
    assert "finish must be the last call" in tool_results[0]["content"]
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"


def bad_path_type(tool_id):
    return tool_response(tool_use(tool_id, "read_file", {"path": 5}))


def finish_done():
    return tool_response(tool_use("end", "finish", {"status": "done", "summary": "Ready."}))


def test_three_invalid_calls_in_a_row_end_the_step_with_error(tmp_path):
    client, _ = make_client([
        bad_path_type("t1"),
        tool_response(tool_use("t2", "delete_file", {"path": "quotes/calculator.py"})),
        tool_response(tool_use("t3", "finish", {"status": "maybe", "summary": "?"})),
    ])

    result = run_step(client, make_work_copy(tmp_path), STEP)

    assert result == StepResult(status="error", reason="3 invalid tool calls in a row.", summary=None, rounds=3)


@pytest.mark.parametrize("path", ["quotes/calculator.py", "../../.env"], ids=["valid call", "rejected path"])
def test_a_well_formed_call_resets_the_invalid_count(tmp_path, path):
    client, _ = make_client([
        bad_path_type("t1"),
        bad_path_type("t2"),
        tool_response(tool_use("t3", "read_file", {"path": path})),
        bad_path_type("t4"),
        bad_path_type("t5"),
        finish_done(),
    ])

    result = run_step(client, make_work_copy(tmp_path), STEP)

    assert (result.status, result.rounds) == ("done", 6)


def test_rejected_paths_are_not_invalid_calls(tmp_path):
    rejected = [tool_response(tool_use(f"t{n}", "read_file", {"path": "../../.env"})) for n in range(3)]
    client, _ = make_client([*rejected, finish_done()])

    assert run_step(client, make_work_copy(tmp_path), STEP).status == "done"


def test_a_file_that_looks_like_an_error_is_not_an_invalid_call(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "notes.txt").write_text("Invalid tool input: this is only text in a file.")
    reads = [tool_response(tool_use(f"t{n}", "read_file", {"path": "notes.txt"})) for n in range(3)]
    client, _ = make_client([*reads, finish_done()])

    assert run_step(client, work, STEP).status == "done"


def test_a_new_step_starts_with_new_counts(tmp_path):
    work = make_work_copy(tmp_path)
    client, _ = make_client([
        bad_path_type("t1"), bad_path_type("t2"), finish_done(),
        bad_path_type("t3"), bad_path_type("t4"), finish_done(),
    ])

    assert run_step(client, work, STEP).status == "done"
    assert run_step(client, work, STEP).status == "done"


def always_time_out(command, **kwargs):
    raise subprocess.TimeoutExpired(command, kwargs["timeout"])


def test_two_test_timeouts_end_the_step_with_error(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.coder_tools.subprocess.run", always_time_out)
    client, _ = make_client([
        tool_response(tool_use("t1", "run_tests", {})),
        tool_response(tool_use("t2", "read_file", {"path": "quotes/calculator.py"})),   # does not reset the count
        tool_response(tool_use("t3", "run_tests", {})),
    ])

    result = run_step(client, make_work_copy(tmp_path), STEP)

    assert result == StepResult(status="error", reason="2 test runs timed out.", summary=None, rounds=3)


def test_one_test_timeout_does_not_end_the_step(tmp_path, monkeypatch):
    monkeypatch.setattr("agents.coder_tools.subprocess.run", always_time_out)
    client, _ = make_client([tool_response(tool_use("t1", "run_tests", {})), finish_done()])

    assert run_step(client, make_work_copy(tmp_path), STEP).status == "done"


def test_cut_off_answer_ends_the_step_with_error(tmp_path):
    cut_off = tool_response(tool_use("t2", "write_file", {"path": "quotes/calculator.py", "content": "x ="}))
    cut_off.stop_reason = "max_tokens"
    work = make_work_copy(tmp_path)
    client, _ = make_client([tool_response(tool_use("t1", "read_file", {"path": "quotes/calculator.py"})), cut_off])

    result = run_step(client, work, STEP)

    assert (result.status, result.rounds) == ("error", 2)
    assert "cut off" in result.reason
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"      # the cut-off call did not run
