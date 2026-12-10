import day1_truthiness


def test_none_problems():
    assert day1_truthiness.describe_problems(None) == "Not checked"


def test_empty_problems():
    assert day1_truthiness.describe_problems([]) == "No problems"


def test_problem():
    problems = ["wrong path"]
    assert day1_truthiness.describe_problems(problems) == "1 problem: wrong path"

def test_problems():
    problems = ["wrong path", "invalid syntax"]
    assert day1_truthiness.describe_problems(problems) == "2 problems: wrong path; invalid syntax"
