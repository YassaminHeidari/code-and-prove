import copy
import logging
import subprocess
from types import SimpleNamespace

import anthropic
import pytest

from agents.coder import (
    CODER_SYSTEM,
    MAX_ROUNDS,
    MAX_TOKENS,
    StepResult,
    run_coder,
    run_step,
)
from agents.coder_tools import CODER_TOOLS
from agents.llm_client import LlmClient


class FakeMessages:
    def __init__(self, responses):
        self.responses = list(responses)
        self.saved_requests = []

    def create(self, **kwargs):
        self.saved_requests.append(copy.deepcopy(kwargs))
        return self.responses.pop(0)


def fake_usage(input_tokens=10, output_tokens=20):
    return SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens)


def tokens(rounds):
    """The token counts of a StepResult after this many rounds with the default fake usage."""
    return {"input_tokens": 10 * rounds, "output_tokens": 20 * rounds}


def tool_response(*blocks, usage=None):
    return SimpleNamespace(
        content=list(blocks),
        stop_reason="tool_use",
        usage=usage or fake_usage(),
    )


def tool_use(tool_id, name, tool_input):
    return SimpleNamespace(type="tool_use", id=tool_id, name=name, input=tool_input)


def text_response(text, usage=None):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason="end_turn",
        usage=usage or fake_usage(),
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

    assert result == StepResult(status="done", reason=None, summary="Changed x to 2.", rounds=4, **tokens(4))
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

    assert result == StepResult(status="aborted", reason="The requirement is unclear.", summary=None, rounds=1, **tokens(1))


def test_never_finish_returns_out_of_budget_after_15_rounds(tmp_path):
    work = make_work_copy(tmp_path)
    client, _ = make_client([text_response("I need another round.") for _ in range(MAX_ROUNDS)])

    result = run_step(client, work, STEP)

    assert result == StepResult(
        status="out_of_budget", reason="No finish after 15 rounds.", summary=None, rounds=15, **tokens(15)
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
    assert conversation[-3]["content"] == [{"type": "tool_result", "tool_use_id": "run5", "content": "Exit code: 0\n1 passed"}]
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
    assert result == StepResult(status="done", reason=None, summary="Ready.", rounds=7, **tokens(7))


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


def tool_log_lines(caplog):
    return [record.getMessage() for record in caplog.records if record.name == "agents.coder"]


def test_each_tool_call_is_logged_without_file_content(tmp_path, caplog):
    client, _ = make_client([
        tool_response(
            tool_use("t1", "write_file", {"path": "quotes/calculator.py", "content": "SECRET_CONTENT = 1"}),
            tool_use("t2", "read_file", {"path": "../x"}),      # rejected
            tool_use("t3", "run_tests", {}),                    # skipped
        ),
        tool_response(tool_use("t4", "finish", {"status": "done", "summary": "Ready."})),
    ])

    with caplog.at_level(logging.INFO):
        run_step(client, make_work_copy(tmp_path), STEP)

    assert tool_log_lines(caplog) == [
        "tool='write_file' path='quotes/calculator.py' is_error=False",
        "tool='read_file' path='../x' is_error=True",
        "tool='run_tests' path=None is_error=True",
        "tool='finish' path=None is_error=False",
    ]
    assert "SECRET_CONTENT" not in caplog.text


def test_a_tool_call_with_a_wrong_input_type_is_logged(tmp_path, caplog):
    client, _ = make_client([
        tool_response(tool_use("t1", "read_file", "not a dict")),
        tool_response(tool_use("t2", "finish", {"status": "done", "summary": "Ready."})),
    ])

    with caplog.at_level(logging.INFO):
        run_step(client, make_work_copy(tmp_path), STEP)

    assert tool_log_lines(caplog)[0] == "tool='read_file' path=None is_error=True"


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

    assert result == StepResult(status="error", reason="3 invalid tool calls in a row.", summary=None, rounds=3, **tokens(3))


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

    assert result == StepResult(status="error", reason="2 test runs timed out.", summary=None, rounds=3, **tokens(3))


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
    assert (result.input_tokens, result.output_tokens) == (20, 40)      # the cut-off answer also costs tokens
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"      # the cut-off call did not run


def test_two_steps_second_request_has_first_summary(tmp_path):
    repo = tmp_path / "repo"
    (repo / "quotes").mkdir(parents=True)
    (repo / "quotes" / "calculator.py").write_text("x = 1")
    (repo / "test_smoke.py").write_text("def test_smoke():\n    assert True\n")
    work = tmp_path / "work"
    plan = {"steps": [
        {"description": "First step.", "acceptance_criteria": [], "files": ["quotes/calculator.py"], "tests": []},
        {"description": "Second step.", "acceptance_criteria": [], "files": ["quotes/calculator.py"], "tests": []},
    ]}
    client, messages = make_client([
        tool_response(tool_use("t1", "finish", {"status": "done", "summary": "First summary."})),
        tool_response(tool_use("t2", "finish", {"status": "done", "summary": "Second summary."})),
    ])

    result = run_coder(client, repo, plan, work)

    assert result.status == "done"
    assert "First summary." in messages.saved_requests[1]["messages"][0]["content"]


def test_step_two_abort_fails_step_two_and_keeps_step_one_change(tmp_path):
    repo = tmp_path / "repo"
    (repo / "quotes").mkdir(parents=True)
    (repo / "quotes" / "calculator.py").write_text("x = 1")
    work = tmp_path / "work"
    plan = {"steps": [
        {"description": "First step.", "acceptance_criteria": [], "files": ["quotes/calculator.py"], "tests": []},
        {"description": "Second step.", "acceptance_criteria": [], "files": ["quotes/calculator.py"], "tests": []},
    ]}
    client, _ = make_client([
        tool_response(tool_use("t1", "write_file", {"path": "quotes/calculator.py", "content": "x = 2"})),
        tool_response(tool_use("t2", "finish", {"status": "done", "summary": "Step 1 done."})),
        tool_response(tool_use("t3", "finish", {"status": "abort", "summary": "Cannot finish step 2."})),
    ])

    result = run_coder(client, repo, plan, work)

    assert result.failed_step == 2
    assert result.status == "aborted"
    assert result.changed_files == ["quotes/calculator.py"]
    assert result.rounds == {1: 2, 2: 1}
    assert (repo / "quotes" / "calculator.py").read_text() == "x = 1"      # the original never changes


def test_step_one_failure_stops_before_step_two_request(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    work = tmp_path / "work"
    plan = {"steps": [
        {"description": "First step.", "acceptance_criteria": [], "files": [], "tests": []},
        {"description": "Second step.", "acceptance_criteria": [], "files": [], "tests": []},
    ]}
    client, messages = make_client([
        tool_response(tool_use("t1", "finish", {"status": "abort", "summary": "Stop here."})),
    ])

    result = run_coder(client, repo, plan, work)

    assert result.failed_step == 1
    assert len(messages.saved_requests) == 1


def test_coder_token_counts_sum_over_steps_and_rounds(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    work = tmp_path / "work"
    plan = {"steps": [
        {"description": "Step 1.", "acceptance_criteria": [], "files": [], "tests": []},
        {"description": "Step 2.", "acceptance_criteria": [], "files": [], "tests": []},
    ]}
    usage1 = fake_usage(input_tokens=11, output_tokens=7)
    usage2 = fake_usage(input_tokens=13, output_tokens=9)
    usage3 = fake_usage(input_tokens=17, output_tokens=5)
    client, _ = make_client([
        tool_response(tool_use("t1", "finish", {"status": "done", "summary": "One."}), usage=usage1),
        text_response("Thinking.", usage=usage2),
        tool_response(tool_use("t2", "finish", {"status": "done", "summary": "Two."}), usage=usage3),
    ])

    result = run_coder(client, repo, plan, work)

    assert result.input_tokens == 41
    assert result.output_tokens == 21


def make_plan(steps):
    """A plan with this many steps. The steps only call finish, so they need no files."""
    return {"steps": [
        {"description": f"Step {n}.", "acceptance_criteria": [], "files": [], "tests": []}
        for n in range(1, steps + 1)
    ]}


def finish_with(summary):
    return tool_response(tool_use("t", "finish", {"status": "done", "summary": summary}))


def make_empty_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_smoke.py").write_text("def test_smoke():\n    assert True\n")
    return repo


def test_each_step_gets_the_summaries_of_all_earlier_steps(tmp_path):
    client, messages = make_client([finish_with("Added x."), finish_with("Added y."), finish_with("Added z.")])

    run_coder(client, make_empty_repo(tmp_path), make_plan(3), tmp_path / "work")

    third_prompt = messages.saved_requests[2]["messages"][0]["content"]
    assert "Step 1: Added x.\nStep 2: Added y." in third_prompt


def test_final_visible_test_failure_overrides_model_done(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_failure.py").write_text("def test_failure():\n    assert False\n")
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "tests_failed"
    assert result.visible_tests["exit_code"] != 0
    assert "1 failed" in result.visible_tests["output"]


def test_final_visible_test_pass_gives_done(tmp_path):
    repo = make_empty_repo(tmp_path)
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "done"
    assert result.visible_tests["exit_code"] == 0
    assert "1 passed" in result.visible_tests["output"]


def test_no_visible_tests_is_tests_failed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "tests_failed"
    assert result.visible_tests["exit_code"] == 5
    assert "no tests ran" in result.visible_tests["output"].lower()


def test_os_exit_zero_without_running_tests_is_tests_failed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("import os\nos._exit(0)\n")
    (repo / "test_app.py").write_text("import app\ndef test_never_runs():\n    assert True\n")
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "tests_failed"
    assert result.visible_tests["exit_code"] == 0
    assert result.visible_tests["passed"] == 0


def test_only_skipped_tests_is_tests_failed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_skip.py").write_text("import pytest\n@pytest.mark.skip\ndef test_skip(): pass\n")
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "tests_failed"
    assert result.visible_tests["exit_code"] == 0
    assert result.visible_tests["passed"] == 0
    assert result.visible_tests["skipped"] == 1


def test_one_pass_and_one_failure_is_tests_failed(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_mixed.py").write_text(
        "def test_pass():\n    assert True\n\ndef test_fail():\n    assert False\n"
    )
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "tests_failed"
    assert result.visible_tests["exit_code"] != 0
    assert result.visible_tests["passed"] == 1
    assert result.visible_tests["failed"] == 1


def test_one_pass_with_warning_is_done(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_warning.py").write_text(
        "import warnings\ndef test_warns():\n    warnings.warn('old')\n    assert True\n"
    )
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "done"
    assert result.visible_tests["passed"] == 1


def test_atexit_output_after_pytest_summary_does_not_hide_counts(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "test_atexit.py").write_text(
        "import atexit\n"
        "atexit.register(lambda: print('bye after pytest'))\n"
        "def test_passes():\n    assert True\n"
    )
    client, _ = make_client([finish_with("Step complete.")])

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "done"
    assert result.visible_tests["passed"] == 1


def test_final_output_is_shortened_after_counts_are_read(tmp_path, monkeypatch):
    repo = make_empty_repo(tmp_path)
    client, _ = make_client([finish_with("Step complete.")])
    output = "x" * 2_000_000 + "\n=== 2 passed, 3 skipped in 0.02s ===\n"
    monkeypatch.setattr(
        "agents.coder.run_test_suite",
        lambda work_root: SimpleNamespace(returncode=0, stdout=output),
    )

    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "done"
    assert result.visible_tests["passed"] == 2
    assert result.visible_tests["skipped"] == 3
    assert len(result.visible_tests["output"]) < 10_100
    assert "[The start of the output was cut.]" in result.visible_tests["output"]


@pytest.mark.parametrize("failure", [
    subprocess.TimeoutExpired(["pytest"], 30),
    OSError("cannot start pytest"),
], ids=["timeout", "os error"])
def test_final_test_execution_errors_give_error(tmp_path, monkeypatch, failure):
    repo = make_empty_repo(tmp_path)
    client, _ = make_client([finish_with("Step complete.")])

    def fail_test_run(work_root):
        raise failure

    monkeypatch.setattr("agents.coder.run_test_suite", fail_test_run)
    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "error"
    assert result.visible_tests is None


def test_run_coder_marks_existing_test_line_changes_for_review(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    test_file = repo / "test_app.py"
    test_file.write_text("def test_value():\n    assert 1 == 1\n")
    step = {
        "description": "Change the existing assertion.",
        "acceptance_criteria": [],
        "files": ["test_app.py"],
        "tests": [],
    }
    client, _ = make_client([
        tool_response(tool_use("write", "write_file", {
            "path": "test_app.py",
            "content": "def test_value():\n    assert 1 == 2\n",
        })),
        finish_with("Changed assertion."),
    ])

    result = run_coder(client, repo, {"steps": [step]}, tmp_path / "work")

    assert result.needs_review is True


def test_aborted_step_skips_final_visible_test_run(tmp_path, monkeypatch):
    repo = make_empty_repo(tmp_path)
    client, _ = make_client([tool_response(tool_use("abort", "finish", {"status": "abort", "summary": "Blocked."}))])
    calls = []

    def record_test_run(*args, **kwargs):
        calls.append((args, kwargs))
        raise AssertionError("final test run must not start after an abort")

    monkeypatch.setattr("agents.coder.run_test_suite", record_test_run)
    result = run_coder(client, repo, make_plan(1), tmp_path / "work")

    assert result.status == "aborted"
    assert result.visible_tests is None
    assert calls == []


# Every fake answer costs 30 tokens (10 input and 20 output)

def test_budget_reached_in_middle_of_step_stops_run(tmp_path):
    repo = make_empty_repo(tmp_path)
    plan = make_plan(1)
    plan["steps"][0]["files"] = ["new.py"]
    client, messages = make_client([
        text_response("Thinking."),
        tool_response(tool_use("t1", "write_file", {"path": "new.py", "content": "x = 1"})),
        finish_done(),
    ])

    result = run_coder(client, repo, plan, tmp_path / "work", token_budget=59)

    assert (result.status, result.failed_step, result.rounds) == ("out_of_budget", 1, {1: 2})
    assert result.reason == "Task token budget reached."
    assert result.changed_files == []           # the calls of the last answer did not run
    assert len(messages.saved_requests) == 2


def test_tokens_of_earlier_steps_count_for_the_budget(tmp_path):
    client, _ = make_client([finish_with("One."), finish_with("Two.")])

    result = run_coder(client, make_empty_repo(tmp_path), make_plan(2), tmp_path / "work", token_budget=59)

    assert (result.status, result.failed_step) == ("out_of_budget", 2)
    assert (result.input_tokens, result.output_tokens) == (20, 40)


def test_a_run_may_use_the_exact_budget(tmp_path):
    client, _ = make_client([finish_with("One."), finish_with("Two.")])

    result = run_coder(client, make_empty_repo(tmp_path), make_plan(2), tmp_path / "work", token_budget=60)

    assert result.status == "done"


def test_api_failure_ends_the_run_with_error_and_keeps_the_result(tmp_path):
    client, messages = make_client([finish_with("One.")])
    first_answer = messages.create

    def fail_on_second_call(**kwargs):
        if messages.saved_requests:
            raise anthropic.APIConnectionError(message="Connection lost.", request=None)
        return first_answer(**kwargs)

    messages.create = fail_on_second_call

    result = run_coder(client, make_empty_repo(tmp_path), make_plan(2), tmp_path / "work")

    assert (result.status, result.failed_step) == ("error", 2)
    assert "Connection lost." in result.reason
    assert (result.input_tokens, result.output_tokens) == (10, 20)
