def files_not_allowed(steps: list[dict], allowed_files: list[str]) -> list[str]:
    allowed = set(allowed_files)
    bad = {path for step in steps for path in step.get("files", []) if path not in allowed}
    return sorted(bad)