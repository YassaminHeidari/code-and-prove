from types import SimpleNamespace

from agents.llm_client import LlmClient
from agents.planner import make_plan, validate_plan

def test_make_plan_sends_task_and_file_contents(tmp_path):
    (tmp_path / "quotes").mkdir()
    (tmp_path / "quotes" / "calculator.py").write_text("BASE_PRICES = {}")

    sent = {}

    class FakeMessages:
        def create(self, **kwargs):
            sent.update(kwargs)
            return SimpleNamespace(
                content=[SimpleNamespace(type="tool_use", name="submit_plan", input={"steps": []})],
                stop_reason="tool_use",
                usage=SimpleNamespace(input_tokens=1, output_tokens=1),
            )

    client = LlmClient(sdk_client=SimpleNamespace(messages=FakeMessages()))
    plan = make_plan("Add RESTAURANT", str(tmp_path), ["quotes/calculator.py"], client=client)

    prompt = sent["messages"][0]["content"]
    assert "<task>\nAdd RESTAURANT\n</task>" in prompt
    assert '<file path="quotes/calculator.py">' in prompt
    assert "BASE_PRICES = {}" in prompt
    assert plan == {"steps": []}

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

def test_code_change_without_tests_is_a_problem():
    plan = good_plan()
    plan["steps"][0]["files"] = ["quotes/calculator.py"]
    plan["steps"][0]["tests"] = []                 # like run 4, step 1
    problems = validate_plan(plan, ALLOWED)
    assert any("lists no tests" in p for p in problems)