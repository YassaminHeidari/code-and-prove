from agents.llm_client import LlmClient
from pathlib import Path

PLANNER_SYSTEM = """You are a senior software engineer who writes implementation plans for a coding pipeline.
You never write code. You return exactly one plan by calling the submit_plan tool.
Rules:
- Keep each step small: one focused change.
- Every step lists the only files it may change, and the tests to add or update.
- Success criteria must be testable.
- If something in the task is unclear, add it to open_questions. Do not guess.
- Use file paths exactly as they appear in <repo_files>.
- Put a code change and its tests in the same step. Never create a step that only reads files or may change nothing.
- In success criteria and tests, describe what is checked, but do not calculate expected values yourself. Write "the premium for RESTAURANT uses its base price of 900", not "returns 1600"."""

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

def make_plan(task: str, repo_root: str, repo_files: list[str], client: LlmClient | None = None) -> dict:
    client = client or LlmClient()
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

Write the implementation plan for the task above."""
    return client.ask_with_tool(prompt, submit_plan_tool, system=PLANNER_SYSTEM)


def validate_plan(plan: dict, allowed_files: list[str]) -> list[str]:
    """Check a plan with simple rules. Return a list of problems; an empty list means it passed."""
    problems = []
    steps = plan.get("steps", [])

    if not steps:
        problems.append("The plan has no steps.")

    for number, step in enumerate(steps, start=1):
        files = step.get("files", [])

        # Check 2: only allowed files
        for path in files:
            if path not in allowed_files:
                problems.append(f"Step {number}: file '{path}' is not in the allowed files.")

        # Check 3: tests need a test file
        has_test_file = any(path.startswith("tests/") for path in files)
        if step.get("tests") and not has_test_file:
            problems.append(f"Step {number}: it lists tests, but no test file is in its files.")

        # Check 4: a code change needs tests
        changes_code = any(not path.startswith("tests/") for path in files)
        if changes_code and not step.get("tests"):
            problems.append(f"Step {number}: it changes code but lists no tests.")

    return problems

