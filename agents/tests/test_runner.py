from pathlib import Path
from types import SimpleNamespace
import subprocess

import anthropic
import pytest

from agents.coder import CoderResult
from agents.llm_client import LlmClient
from agents.planner import submit_plan_tool
from agents.runner import run_task


class FakeClient:
    pass


def usage():
    return SimpleNamespace(input_tokens=12, output_tokens=8)


def tool_answer(name, tool_name, tool_input, stop_reason="tool_use"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=tool_name, id=f"{name}-id", input=tool_input)],
        stop_reason=stop_reason,
        usage=usage(),
    )


def text_answer(text):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason="end_turn",
        usage=usage(),
    )


class FakeMessages:
    def __init__(self, answers):
        self.answers = list(answers)
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer


def real_clients(planner_answers, coder_answers):
    planner_messages = FakeMessages(planner_answers)
    coder_messages = FakeMessages(coder_answers)
    planner = LlmClient(model="planner-test", sdk_client=SimpleNamespace(messages=planner_messages))
    coder = LlmClient(model="coder-test", sdk_client=SimpleNamespace(messages=coder_messages))
    return planner, coder, planner_messages, coder_messages


def valid_plan():
    return {
        "spec": "Update app and its visible test.",
        "success_criteria": ["answer is correct"],
        "open_questions": [],
        "steps": [{
            "description": "Set the answer.",
            "acceptance_criteria": ["The answer is 42."],
            "files": ["app.py", "tests/test_app.py"],
            "tests": ["Check answer."],
        }],
    }


def coder_write_and_finish():
    return [
        tool_answer("coder-write", "write_file", {
            "path": "app.py",
            "content": "def answer():\n    return 42\n",
        }),
        tool_answer("coder-finish", "finish", {"status": "done", "summary": "Updated app."}),
    ]


def setup_task(tmp_path: Path, hidden_source: str):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "app.py").write_text("def answer():\n    return 42\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_app.py").write_text("from app import answer\ndef test_answer(): assert answer() == 42\n")
    task_dir = tmp_path / "001-example"
    task_dir.mkdir()
    (task_dir / "task.md").write_text("Check the answer.")
    (task_dir / "hidden_test.py").write_text(hidden_source)
    return repo, task_dir, tmp_path / "work"


def done_coder_result():
    return CoderResult("done", None, None, [], visible_tests={"exit_code": 0, "passed": 1})


def test_correct_code_passes_hidden_test(tmp_path, monkeypatch):
    repo, task_dir, work = setup_task(
        tmp_path,
        "from app import answer\ndef test_hidden_answer(): assert answer() == 42\n",
    )
    monkeypatch.setattr("agents.runner.plan_with_retries", lambda *args, **kwargs: {"steps": []})

    def fake_run_coder(coder, repo_root, plan, work_root):
        from shutil import copytree
        copytree(repo_root, work_root)
        assert not (work_root / "hidden_test.py").exists()
        return done_coder_result()

    monkeypatch.setattr("agents.runner.run_coder", fake_run_coder)
    result = run_task(FakeClient(), FakeClient(), task_dir, repo, work)

    assert result.task_name == "001-example"
    assert result.passed is True
    assert result.status == "passed"
    assert result.hidden_tests["passed"] == 1


def test_visible_pass_but_hidden_failure_fails_task(tmp_path, monkeypatch):
    repo, task_dir, work = setup_task(
        tmp_path,
        "from app import answer\ndef test_hidden_answer(): assert answer() == 0\n",
    )
    monkeypatch.setattr("agents.runner.plan_with_retries", lambda *args, **kwargs: {"steps": []})
    def fake_run_coder(coder, repo_root, plan, work_root):
        from shutil import copytree
        copytree(repo_root, work_root)
        return done_coder_result()

    monkeypatch.setattr("agents.runner.run_coder", fake_run_coder)

    result = run_task(FakeClient(), FakeClient(), task_dir, repo, work)

    assert result.passed is False
    assert result.status == "hidden_tests_failed"
    assert result.hidden_tests["failed"] == 1
    assert "hidden test run" in result.reason


def test_coder_abort_skips_hidden_test_run(tmp_path, monkeypatch):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    monkeypatch.setattr("agents.runner.plan_with_retries", lambda *args, **kwargs: {"steps": []})
    aborted = CoderResult("aborted", 1, "stop", [])
    monkeypatch.setattr("agents.runner.run_coder", lambda *args: aborted)
    hidden_runs = []
    monkeypatch.setattr("agents.runner.run_test_suite", lambda *args, **kwargs: hidden_runs.append(args))

    result = run_task(FakeClient(), FakeClient(), task_dir, repo, work)

    assert result.status == "aborted"
    assert result.coder_result is aborted
    assert result.plan == {"steps": []}
    assert result.passed is False
    assert hidden_runs == []


def test_hidden_test_file_stays_outside_work_copy(tmp_path, monkeypatch):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    monkeypatch.setattr("agents.runner.plan_with_retries", lambda *args, **kwargs: {"steps": []})

    def fake_run_coder(coder, repo_root, plan, work_root):
        from shutil import copytree
        copytree(repo_root, work_root)
        return done_coder_result()

    monkeypatch.setattr("agents.runner.run_coder", fake_run_coder)
    original_runner = __import__("agents.runner", fromlist=["run_test_suite"]).run_test_suite
    seen = []

    def record_hidden_run(work_root, timeout_seconds=30.0, test_path=None):
        seen.append(test_path)
        assert not (work_root / "hidden_test.py").exists()
        return original_runner(work_root, timeout_seconds, test_path)

    monkeypatch.setattr("agents.runner.run_test_suite", record_hidden_run)
    result = run_task(FakeClient(), FakeClient(), task_dir, repo, work)

    assert result.passed is True
    assert seen == [task_dir / "hidden_test.py"]


def test_full_run_uses_task_text_and_separate_planner_and_coder_clients(tmp_path):
    repo, task_dir, work = setup_task(
        tmp_path,
        "from app import answer\ndef test_hidden_answer(): assert answer() == 42\n",
    )
    (repo / "app.py").write_text("def answer():\n    return 41\n")    # only the coder's change makes it 42
    planner, coder, planner_messages, coder_messages = real_clients(
        [tool_answer("planner", submit_plan_tool["name"], valid_plan())],
        coder_write_and_finish(),
    )

    result = run_task(planner, coder, task_dir, repo, work)

    assert result.passed is True
    assert result.coder_result.changed_files == ["app.py"]
    assert result.plan == valid_plan()
    assert "Check the answer." in planner_messages.requests[0]["messages"][0]["content"]
    assert len(planner_messages.requests) == 1
    assert len(coder_messages.requests) == 2
    assert planner_messages.requests[0]["model"] == "planner-test"
    assert all(request["model"] == "coder-test" for request in coder_messages.requests)


def test_planner_does_not_receive_ignored_env_or_bytecode(tmp_path):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    (repo / ".env").write_text("FAKE_SECRET=not-for-the-planner")
    (repo / "__pycache__").mkdir()
    (repo / "__pycache__" / "cached.pyc").write_bytes(b"\x00\xffbinary-bytecode")
    planner, coder, planner_messages, coder_messages = real_clients(
        [tool_answer("planner", submit_plan_tool["name"], valid_plan())],
        coder_write_and_finish(),
    )
    result = run_task(planner, coder, task_dir, repo, work)

    prompt = planner_messages.requests[0]["messages"][0]["content"]
    assert result.passed is True
    assert "FAKE_SECRET" not in prompt
    assert "cached.pyc" not in prompt
    assert "binary-bytecode" not in prompt
    assert len(coder_messages.requests) == 2


def test_real_planner_rejection_uses_three_attempts_and_never_calls_coder(tmp_path):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    bad_plan = {**valid_plan(), "steps": []}
    planner, coder, planner_messages, coder_messages = real_clients(
        [tool_answer(f"planner-{n}", submit_plan_tool["name"], bad_plan) for n in range(3)],
        [],
    )

    result = run_task(planner, coder, task_dir, repo, work)

    assert result.status == "plan_rejected"
    assert result.plan is None
    assert "no steps" in result.reason.lower()
    assert len(planner_messages.requests) == 3
    assert coder_messages.requests == []


def test_planner_text_without_tool_returns_error_and_skips_coder(tmp_path):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    planner, coder, planner_messages, coder_messages = real_clients(
        [text_answer("I cannot make a plan.")], [],
    )

    result = run_task(planner, coder, task_dir, repo, work)

    assert result.status == "error"
    assert result.reason
    assert len(planner_messages.requests) == 1
    assert coder_messages.requests == []


def test_missing_step_description_causes_planner_retry(tmp_path):
    repo, task_dir, work = setup_task(
        tmp_path,
        "from app import answer\ndef test_hidden_answer(): assert answer() == 42\n",
    )
    missing_description = valid_plan()
    del missing_description["steps"][0]["description"]
    planner, coder, planner_messages, coder_messages = real_clients(
        [
            tool_answer("planner-bad", submit_plan_tool["name"], missing_description),
            tool_answer("planner-good", submit_plan_tool["name"], valid_plan()),
        ],
        coder_write_and_finish(),
    )

    result = run_task(planner, coder, task_dir, repo, work)

    assert result.passed is True
    assert len(planner_messages.requests) == 2
    assert "description is missing or empty" in planner_messages.requests[1]["messages"][0]["content"]
    assert len(coder_messages.requests) == 2


@pytest.mark.parametrize("planner_answer, expected_reason", [
    (anthropic.APIConnectionError(message="connection lost", request=None), "connection lost"),
    (tool_answer("planner-cutoff", submit_plan_tool["name"], valid_plan(), stop_reason="max_tokens"), "cut off"),
], ids=["api-error", "truncated-response"])
def test_planner_api_failure_or_cutoff_returns_error(tmp_path, planner_answer, expected_reason):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    planner, coder, planner_messages, coder_messages = real_clients([planner_answer], [])

    result = run_task(planner, coder, task_dir, repo, work)

    assert result.status == "error"
    assert expected_reason in result.reason
    assert result.passed is False
    assert len(planner_messages.requests) == 1
    assert coder_messages.requests == []


def test_hidden_test_timeout_returns_error(tmp_path, monkeypatch):
    repo, task_dir, work = setup_task(tmp_path, "def test_hidden(): assert True\n")
    monkeypatch.setattr("agents.runner.plan_with_retries", lambda *args, **kwargs: {"steps": []})

    def fake_run_coder(coder, repo_root, plan, work_root):
        from shutil import copytree
        copytree(repo_root, work_root)
        return done_coder_result()

    def fake_test_run(work_root, timeout_seconds=30.0, test_path=None):
        if test_path is not None:
            raise subprocess.TimeoutExpired(["pytest"], timeout_seconds)
        return SimpleNamespace(returncode=0, stdout="=== 1 passed in 0.01s ===\n")

    monkeypatch.setattr("agents.runner.run_coder", fake_run_coder)
    monkeypatch.setattr("agents.runner.run_test_suite", fake_test_run)

    result = run_task(FakeClient(), FakeClient(), task_dir, repo, work)

    assert result.status == "error"
    assert result.passed is False
    assert result.reason == "Hidden test run timed out."
    assert result.plan == {"steps": []}
