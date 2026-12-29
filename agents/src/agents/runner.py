"""Run one benchmark task through planning, coding, and hidden verification."""

from dataclasses import dataclass
from pathlib import Path
import subprocess

from agents.coder import CoderResult, evaluate_test_result, run_coder
from agents.coder_tools import run_test_suite
from agents.llm_client import LlmCallError, LlmClient, TruncatedResponseError
from agents.planner import PlanRejectedError, plan_with_retries
from agents.work_copy import IGNORED_NAMES


@dataclass(frozen=True)
class TaskResult:
    task_name: str
    status: str
    coder_result: CoderResult | None
    hidden_tests: dict | None
    passed: bool
    reason: str | None = None
    plan: dict | None = None    # the accepted plan, or None if there is none


def run_task(
    planner: LlmClient,
    coder: LlmClient,
    task_dir: Path,
    repo_root: Path,
    work_root: Path,
) -> TaskResult:
    """Run one task. Hidden tests run only after the coder's visible proof passes."""
    task_name = task_dir.name
    task_file = task_dir / "task.md"
    task_text = task_file.read_text(encoding="utf-8")
    repo_files = sorted(
        path.relative_to(repo_root).as_posix()
        for path in repo_root.rglob("*")
        if path.is_file() and not path.is_symlink()
        and not any(part in IGNORED_NAMES for part in path.relative_to(repo_root).parts)
    )

    try:
        plan = plan_with_retries(task_text, str(repo_root), repo_files, client=planner)
    except PlanRejectedError as error:
        return TaskResult(task_name, "plan_rejected", None, None, False, str(error))
    except (LlmCallError, TruncatedResponseError) as error:
        return TaskResult(task_name, "error", None, None, False, str(error))

    coder_result = run_coder(coder, repo_root, plan, work_root)
    if coder_result.status != "done":
        return TaskResult(
            task_name,
            coder_result.status,
            coder_result,
            None,
            False,
            coder_result.reason,
            plan=plan,
        )

    hidden_test = task_dir / "hidden_test.py"
    if not hidden_test.is_file():
        return TaskResult(task_name, "error", coder_result, None, False, "Hidden test file not found.", plan=plan)
    try:
        completed = run_test_suite(work_root, test_path=hidden_test)
    except subprocess.TimeoutExpired:
        return TaskResult(task_name, "error", coder_result, None, False, "Hidden test run timed out.", plan=plan)
    except OSError as error:
        return TaskResult(task_name, "error", coder_result, None, False, f"Could not start hidden tests: {error}", plan=plan)

    status, reason, hidden_tests = evaluate_test_result(completed, test_kind="hidden")
    passed = status == "done"
    return TaskResult(
        task_name,
        "passed" if passed else "hidden_tests_failed",
        coder_result,
        hidden_tests,
        passed,
        reason,
        plan=plan,
    )
