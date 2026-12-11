def check_has_steps(plan: dict) -> list[str]:
    """Return ["The plan has no steps."] if the plan has no steps, else []."""
    if plan.get("steps") is None:
        return ["The plan has no steps."]
    if not plan.get("steps"):
        return ["The plan has no steps."]
    return []
    

def check_code_has_tests(plan: dict) -> list[str]:
    """For each step that changes a non-test file but lists no tests,
    return "Step N: it changes code but lists no tests." """
    problems = []
    for number, step in enumerate(plan.get("steps") or [], start=1):
        files = step.get("files", [])
        changes_code = any(not path.startswith("tests/") for path in files)
        if changes_code and not step.get("tests"):
            problems.append(f"Step {number}: it changes code but lists no tests.")
    return problems


CHECKS = [check_has_steps, check_code_has_tests]

def run_checks(plan: dict, checks: list | None = None) -> list[str]:
    """Run every check and return all problems, in order.
    If checks is None, use CHECKS."""
    if checks is None:
        checks = CHECKS
    problems = []
    for check in checks:
        problems.extend(check(plan))
    return problems