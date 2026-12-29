import pytest

from agents import try_runner
from agents.coder import CoderResult
from agents.llm_client import DEFAULT_MODEL
from agents.runner import TaskResult


def test_find_task_dir_returns_existing_task(tmp_path, monkeypatch):
    tasks = tmp_path / "tasks"
    (tasks / "001-example").mkdir(parents=True)
    monkeypatch.setattr(try_runner, "TASKS_ROOT", tasks)

    assert try_runner.find_task_dir("001-example") == tasks / "001-example"


def test_find_task_dir_returns_none_for_unknown_task(tmp_path, monkeypatch):
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    monkeypatch.setattr(try_runner, "TASKS_ROOT", tasks)

    assert try_runner.find_task_dir("missing-task") is None


def test_find_task_dir_rejects_path_traversal(tmp_path, monkeypatch):
    tasks = tmp_path / "tasks"
    tasks.mkdir()
    monkeypatch.setattr(try_runner, "TASKS_ROOT", tasks)

    with pytest.raises(ValueError, match="Invalid task name"):
        try_runner.find_task_dir("../target-repo")


def test_create_clients_uses_expected_models_stages_and_timeouts(monkeypatch):
    created = []

    class FakeLlmClient:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(try_runner, "LlmClient", FakeLlmClient)

    try_runner.create_clients()

    assert created == [
        {"model": DEFAULT_MODEL, "stage": "planner"},
        {"model": "claude-sonnet-5-5", "timeout_seconds": 120.0, "stage": "coder"},
    ]


def test_importing_try_runner_does_not_call_the_api():
    assert callable(try_runner.main)


def run_main(tmp_path, monkeypatch, task_name, passed=False):
    """Run main with fakes. Return the exit code and the calls that it made.
    The fake load_dotenv keeps the real .env out of the tests."""
    tasks = tmp_path / "tasks"
    (tasks / "001-example").mkdir(parents=True)
    monkeypatch.setattr(try_runner, "TASKS_ROOT", tasks)
    monkeypatch.setattr(try_runner, "load_dotenv", lambda: None)
    calls = []

    def fake_create_clients():
        calls.append("create_clients")
        return "planner-client", "coder-client"

    def fake_run_task(planner, coder, task_dir, repo_root, work_root):
        calls.append((planner, coder, task_dir, repo_root))
        assert work_root.parent.is_dir()
        assert not work_root.exists()       # make_work_copy needs a new path
        status = "passed" if passed else "plan_rejected"
        return TaskResult(task_dir.name, status, None, None, passed)

    monkeypatch.setattr(try_runner, "create_clients", fake_create_clients)
    monkeypatch.setattr(try_runner, "run_task", fake_run_task)
    return try_runner.main([task_name]), calls


@pytest.mark.parametrize("passed, exit_code", [(True, 0), (False, 1)])
def test_main_runs_a_known_task(tmp_path, monkeypatch, passed, exit_code):
    code, calls = run_main(tmp_path, monkeypatch, "001-example", passed)

    assert code == exit_code
    assert calls == [
        "create_clients",
        ("planner-client", "coder-client", tmp_path / "tasks" / "001-example", try_runner.REPO_ROOT),
    ]


def test_main_stops_before_the_clients_for_an_unknown_task(tmp_path, monkeypatch, capsys):
    code, calls = run_main(tmp_path, monkeypatch, "missing-task")

    assert code == 2
    assert calls == []
    assert "Unknown task" in capsys.readouterr().out


def test_print_result_shows_failed_output_with_line_breaks(tmp_path, capsys):
    visible = {"exit_code": 0, "passed": 4, "output": "all visible tests passed"}
    hidden = {"exit_code": 1, "passed": 0, "failed": 1, "output": "first line\nsecond line"}
    coder_result = CoderResult("done", None, None, ["app.py"], visible_tests=visible)

    try_runner.print_result(
        TaskResult("001-example", "hidden_tests_failed", coder_result, hidden, False), tmp_path
    )

    printed = capsys.readouterr().out
    assert "Visible tests: {'exit_code': 0, 'passed': 4}" in printed
    assert "all visible tests passed" not in printed        # output only for a failed run
    assert "Hidden tests: {'exit_code': 1, 'passed': 0, 'failed': 1}\nfirst line\nsecond line\n" in printed


def test_print_result_shows_failed_visible_tests(tmp_path, capsys):
    visible = {"exit_code": 1, "passed": 0, "failed": 1, "output": "visible failure"}
    coder_result = CoderResult("tests_failed", None, "reason", [], visible_tests=visible)

    try_runner.print_result(
        TaskResult("001-example", "tests_failed", coder_result, None, False), tmp_path
    )

    printed = capsys.readouterr().out
    assert "visible failure" in printed
    assert "Hidden tests: (not run)" in printed


def test_print_result_shows_the_plan_only_when_there_is_one(tmp_path, capsys):
    plan = {"spec": "Add RESTAURANT.", "steps": []}
    try_runner.print_result(TaskResult("001-example", "aborted", None, None, False, plan=plan), tmp_path)
    assert 'Plan:\n{\n  "spec": "Add RESTAURANT.",\n  "steps": []\n}\n' in capsys.readouterr().out

    try_runner.print_result(TaskResult("001-example", "plan_rejected", None, None, False), tmp_path)
    assert "Plan:" not in capsys.readouterr().out


def test_print_test_run_shows_the_output_when_no_test_passed(capsys):
    only_skipped = {"exit_code": 0, "passed": 0, "skipped": 2, "output": "2 skipped in 0.01s"}

    try_runner.print_test_run("Visible", only_skipped)

    assert "2 skipped in 0.01s" in capsys.readouterr().out
