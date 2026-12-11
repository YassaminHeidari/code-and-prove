from day3_functions import check_code_has_tests, check_has_steps, run_checks


def good_plan():
    return {
        "steps": [
            {
                "files": ["quotes/calculator.py", "tests/test_calculator.py"],
                "tests": ["test_restaurant_premium"],
            }
        ]
    }


def test_good_plan_has_no_problems():
    assert run_checks(good_plan()) == []


def test_plan_without_steps():
    assert run_checks({"steps": []}) == ["The plan has no steps."]


def test_code_change_without_tests():
    plan = good_plan()
    plan["steps"][0]["tests"] = []
    assert check_code_has_tests(plan) == ["Step 1: it changes code but lists no tests."]


def test_custom_checks_replace_the_defaults():
    custom = [lambda plan: ["custom problem"]]
    assert run_checks(good_plan(), checks=custom) == ["custom problem"]


def test_empty_checks_list_means_no_checks():
    assert run_checks({"steps": []}, checks=[]) == []

def test_steps_none_is_reported_not_crashing():
    assert run_checks({"steps": None}) == ["The plan has no steps."]