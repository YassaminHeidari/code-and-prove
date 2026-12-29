"""Run one named benchmark task with live planner and coder clients."""

import argparse
import json
import logging
from pathlib import Path
import tempfile

from dotenv import load_dotenv

from agents.coder import CoderResult
from agents.llm_client import DEFAULT_MODEL, LlmClient
from agents.runner import TaskResult, run_task


PROJECT_ROOT = Path(__file__).resolve().parents[3]
TASKS_ROOT = PROJECT_ROOT / "benchmark" / "tasks"
REPO_ROOT = PROJECT_ROOT / "benchmark" / "target-repo"


def find_task_dir(name: str) -> Path | None:
    """Return a direct child task folder, or None when the task is unknown."""
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError(f"Invalid task name: {name!r}")
    tasks_root = TASKS_ROOT.resolve()
    candidate = (tasks_root / name).resolve()
    if candidate.parent != tasks_root:
        raise ValueError(f"Invalid task name: {name!r}")
    return candidate if candidate.is_dir() else None


def create_clients() -> tuple[LlmClient, LlmClient]:
    """Create the planner and coder clients with their stage settings."""
    planner = LlmClient(model=DEFAULT_MODEL, stage="planner")
    coder = LlmClient(model="claude-sonnet-5-5", timeout_seconds=120.0, stage="coder")
    return planner, coder


def print_test_run(label: str, test_run: dict | None) -> None:
    """Print the counts on one line, then the pytest output with real line breaks."""
    if test_run is None:
        print(f"{label} tests: (not run)")
        return
    counts = {key: value for key, value in test_run.items() if key != "output"}
    print(f"{label} tests: {counts}")
    if test_run["exit_code"] != 0 or test_run["passed"] == 0:    # the opposite of the pass rule
        print(test_run.get("output", ""))


def print_result(result: TaskResult, work_root: Path) -> None:
    print(f"Task: {result.task_name}")
    print(f"Status: {result.status}")
    print(f"Reason: {result.reason or '(none)'}")
    if result.plan is not None:
        print(f"Plan:\n{json.dumps(result.plan, indent=2)}")
    if result.coder_result is not None:
        coder_result: CoderResult = result.coder_result
        print(f"Changed files: {coder_result.changed_files}")
        print(f"Needs review: {coder_result.needs_review}")
        print(f"Rounds: {coder_result.rounds}")
        print(f"Coder tokens: input={coder_result.input_tokens}, output={coder_result.output_tokens}")
        print_test_run("Visible", coder_result.visible_tests)
    print_test_run("Hidden", result.hidden_tests)
    print(f"Work copy: {work_root}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run one CodeAndProve benchmark task.")
    parser.add_argument("task_name", help="Task folder name, for example 001-restaurant")
    args = parser.parse_args(argv)

    try:
        task_dir = find_task_dir(args.task_name)
    except ValueError as error:
        parser.error(str(error))
    if task_dir is None:
        print(f"Unknown task {args.task_name!r}. No API calls were made.")
        return 2

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    planner, coder = create_clients()
    work_root = Path(tempfile.mkdtemp()) / "work"
    result = run_task(planner, coder, task_dir, REPO_ROOT, work_root)
    print_result(result, work_root)
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
