from agents.planner import validate_plan

ALLOWED = ["quotes/calculator.py", "quotes/__init__.py", "tests/test_calculator.py"]


def good_plan():
    return {
        "spec": "Add RESTAURANT.",
        "success_criteria": ["BASE_PRICES[RESTAURANT] == 900"],
        "open_questions": [],
        "steps": [
            {
                "description": "Add RESTAURANT and its test.",
                "acceptance_criteria": ["RESTAURANT exists"],
                "files": ["quotes/calculator.py", "tests/test_calculator.py"],
                "tests": ["test_restaurant_base_price_is_900"],
            }
        ],
    }


def test_good_plan_has_no_problems():
    assert validate_plan(good_plan(), ALLOWED) == []


def test_empty_steps_is_a_problem():
    plan = good_plan()
    plan["steps"] = []
    problems = validate_plan(plan, ALLOWED)
    assert len(problems) == 1


def test_file_outside_allowed_list_is_a_problem():
    plan = good_plan()
    plan["steps"][0]["files"] = ["benchmark/quotes/calculator.py", "tests/test_calculator.py"]
    problems = validate_plan(plan, ALLOWED)
    assert any("benchmark/quotes/calculator.py" in p for p in problems)


def test_step_with_tests_but_no_test_file_is_a_problem():
    plan = good_plan()
    plan["steps"][0]["files"] = ["quotes/calculator.py"]       # tests listed, but no test file
    problems = validate_plan(plan, ALLOWED)
    assert len(problems) == 1