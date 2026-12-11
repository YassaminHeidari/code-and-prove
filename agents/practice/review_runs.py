def summerize_runs(runs: list[dict]) -> dict:
    """Group planner runs by their validate_plan result.

    Each run is a dict: {"run": int, "problems": list[str] | None}
      - problems is None   -> the plan was not checked
      - problems is []     -> the plan passed
      - problems has items -> the plan failed

    Return:
    {
        "not_checked": [run numbers, in input order],
        "passed":      [run numbers, in input order],
        "failed":      {run number: number of problems},
    }
    """
    not_checked = [run["run"] for run in runs if run["problems"] is None]
    passed = [run["run"] for run in runs if run["problems"] is not None and not run["problems"]]
    failed = {run["run"]: len(run["problems"]) for run in runs if run["problems"]}
    return {
        "not_checked": not_checked,
        "passed": passed,
        "failed": failed,
    }