import copy
import json
from agents.coder_paths import PathRejectedError, check_path_shape, is_protected
from agents.llm_client import LlmClient
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

class PlanRejectedError(Exception):
    pass

PLANNER_SYSTEM = """You are a senior software engineer who writes implementation plans for a coding pipeline.
You never write code. You return exactly one plan by calling the submit_plan tool.
Rules:
- Keep each step small: one focused change.
- Every step lists the only files it may change, and the tests to add or update.
- Success criteria must be testable.
- If something in the task is unclear, add it to open_questions. Do not guess.
- Use file paths exactly as they appear in <repo_files>.
- Put a code change and its tests in the same step. Never create a step that only reads files or may change nothing.
- In success criteria and tests, describe what is checked, but do not calculate expected values yourself. Write "the premium for RESTAURANT uses its base price of 900", not "returns 1600".
- If there is a <previous_plan> with <problems>, fix only those problems and keep the rest of the plan."""

submit_plan_tool = {
    "name": "submit_plan",
    "description": "Submit the implementation plan for the coding task. Call it exactly once, with the complete plan.",
    "input_schema": {
        "type": "object",
        "properties": {
            "spec": {
                "type": "string",
                "description": "2 to 4 sentences: what will change in the code and why.",
            },
            "success_criteria": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Testable conditions that must be true when the task is done.",
            },
            "open_questions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Questions to answer before coding. Use an empty list if there are none.",
            },
            "steps": {
                "type": "array",
                "minItems": 1,
                "description": "Small, ordered steps. Each step is one focused change.",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {
                            "type": "string",
                            "description": "What this step changes.",
                        },
                        "acceptance_criteria": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Conditions that show this step is done.",
                        },
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Paths of the only files this step may change. If the step adds or changes tests, include the test file here too.",
                        },
                        "tests": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "The tests to add or update in this step, one sentence each.",
                        },
                    },
                    "required": ["description", "acceptance_criteria", "files", "tests"],
                },
            },
        },
        "required": ["spec", "success_criteria", "open_questions", "steps"],
    },
}

def make_plan(task: str, repo_root: str, repo_files: list[str], client: LlmClient | None = None,
              previous_plan: dict | None = None, problems: list[str] | None = None) -> dict:
    client = client or LlmClient()
    retry_xml = ""
    if previous_plan is not None:
        problems_text = "\n".join(f"- {problem}" for problem in problems or [])
        retry_xml = f"""
<previous_plan>
{json.dumps(previous_plan, indent=2)}
</previous_plan>
<problems>
{problems_text}
</problems>
"""
    files_xml = "\n".join(
        f'<file path="{path}">\n{(Path(repo_root) / path).read_text()}\n</file>'
        for path in repo_files
    )
    prompt = f"""<task>
{task}
</task>

<repo_files>
{files_xml}
</repo_files>
{retry_xml}
Write the implementation plan for the task above."""
    return client.ask_with_tool(prompt, submit_plan_tool, system=PLANNER_SYSTEM)

def validate_plan(plan: dict, allowed_files: list[str], repo_root: str) -> list[str]:
    """Check a plan with simple rules. Return a list of problems; an empty list means it passed."""
    problems = []
    steps = plan.get("steps", [])

    if not steps:
        problems.append("The plan has no steps.")

    for number, step in enumerate(steps, start=1):
        if not step.get("description"):
            problems.append(f"Step {number}: the description is missing or empty.")
        files = step.get("files", [])

        # Checks 2 and 5: allowed files, or new files in existing folders
        canonical_files = []
        for path in files:
            try:
                relative = check_path_shape(path)
                canonical_path = str(relative)
            except PathRejectedError as error:
                problems.append(f"Step {number}: {error}")
                continue
            if is_protected(relative):
                problems.append(f"Step {number}: Protected paths cannot be changed: '{canonical_path}'.")
                continue
            canonical_files.append(canonical_path)
            if canonical_path in allowed_files:
                continue

            full_path = Path(repo_root) / canonical_path
            if full_path.is_dir():
                problems.append(f"Step {number}: Not a file: '{canonical_path}'.")
            elif full_path.exists():
                problems.append(f"Step {number}: file '{canonical_path}' is not in the allowed files.")
            elif not full_path.parent.is_dir():
                problems.append(f"Step {number}: file '{canonical_path}' cannot be created: its folder does not exist.")

        # Check 3: tests need a test file
        has_test_file = any(path.startswith("tests/") for path in canonical_files)
        if step.get("tests") and not has_test_file:
            problems.append(f"Step {number}: it lists tests, but no test file is in its files.")

        # Check 4: a code change needs tests
        changes_code = any(not path.startswith("tests/") for path in canonical_files)
        if changes_code and not step.get("tests"):
            problems.append(f"Step {number}: it changes code but lists no tests.")

    return problems

def with_canonical_paths(plan: dict) -> dict:
    """Return a copy of the plan with every file path in canonical form ('./a.py' becomes 'a.py').
    Call it only on an accepted plan: a path with a bad shape raises PathRejectedError."""
    result = copy.deepcopy(plan)
    for step in result.get("steps", []):
        step["files"] = [str(check_path_shape(path)) for path in step.get("files", [])]
    return result

def plan_with_retries(task, repo_root, repo_files, client: LlmClient | None = None, max_attempts=3) -> dict:
    previous_plan = None
    problems = None
    for attempt in range(max_attempts):
        plan = make_plan(task, repo_root, repo_files, client=client,
                         previous_plan=previous_plan, problems=problems)
        problems = validate_plan(plan, repo_files, repo_root)
        logger.info("Planner attempt %d of %d: %d problems", attempt + 1, max_attempts, len(problems))
        for problem in problems:
            logger.info("Planner problem: %r", problem)    # %r keeps a line break in a path on one line
        if not problems:
            return with_canonical_paths(plan)
        previous_plan = plan
    raise PlanRejectedError(problems)
