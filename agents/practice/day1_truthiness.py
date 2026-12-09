def describe_problems(problems: list[str] | None) -> str:
    if problems is None:
        return "Not checked"
    if not problems:
        return "No problems"
    word = "problem" if len(problems) == 1 else "problems"
    return f"{len(problems)} {word}: {'; '.join(problems)}"
        