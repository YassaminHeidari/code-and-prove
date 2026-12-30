import logging
from pathlib import Path

import pytest

from types import SimpleNamespace
from agents.llm_client import LlmClient
from agents.planner import make_plan, validate_plan, PlanRejectedError, plan_with_retries, with_canonical_paths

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

def bad_plan():
    plan = good_plan()
    plan["steps"][0]["tests"] = []        # code change without tests (like run 9)
    return plan


def fake_client(plans, prompts):
    """A client whose fake SDK returns the plans in order and saves each prompt."""
    class FakeMessages:
        def create(self, **kwargs):
            prompts.append(kwargs["messages"][0]["content"])
            return SimpleNamespace(
                content=[SimpleNamespace(type="tool_use", name="submit_plan", input=plans.pop(0))],
                stop_reason="tool_use",
                usage=SimpleNamespace(input_tokens=1, output_tokens=1),
            )
    return LlmClient(sdk_client=SimpleNamespace(messages=FakeMessages()))


def make_repo(tmp_path):
    """make_plan reads the files, so they must exist."""
    (tmp_path / "quotes").mkdir()
    (tmp_path / "tests").mkdir()
    for path in ALLOWED:
        (tmp_path / path).write_text("# file")
    return str(tmp_path)


def test_good_plan_has_no_problems(tmp_path):
    assert validate_plan(good_plan(), ALLOWED, make_repo(tmp_path)) == []


def test_empty_steps_is_a_problem(tmp_path):
    plan = good_plan()
    plan["steps"] = []
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1


def test_file_outside_allowed_list_is_a_problem(tmp_path):
    plan = good_plan()
    plan["steps"][0]["files"] = ["benchmark/quotes/calculator.py", "tests/test_calculator.py"]
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert any("benchmark/quotes/calculator.py" in p for p in problems)


def test_step_with_tests_but_no_test_file_is_a_problem(tmp_path):
    plan = good_plan()
    plan["steps"][0]["files"] = ["quotes/calculator.py"]       # tests listed, but no test file
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1

def test_code_change_without_tests_is_a_problem(tmp_path):
    plan = good_plan()
    plan["steps"][0]["files"] = ["quotes/calculator.py"]
    plan["steps"][0]["tests"] = []                 # like run 4, step 1
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert any("lists no tests" in p for p in problems)


def test_good_first_plan_is_returned_after_one_call(tmp_path):
    prompts = []
    client = fake_client([good_plan()], prompts)
    repo_root = make_repo(tmp_path)
    plan = plan_with_retries("Add RESTAURANT", repo_root, ALLOWED, client=client)
    assert plan == good_plan()
    assert len(prompts) == 1

def test_bad_plan_is_retried_with_its_problems(tmp_path):
    prompts = []
    client = fake_client([bad_plan(), good_plan()], prompts)
    repo_root = make_repo(tmp_path)
    plan = plan_with_retries("Add RESTAURANT", repo_root, ALLOWED, client=client)
    assert plan == good_plan()
    assert len(prompts) == 2
    assert "<problems>" not in prompts[0]
    assert "lists no tests" in prompts[1]

def test_three_bad_plans_raise_plan_rejected_error(tmp_path):
    prompts = []
    client = fake_client([bad_plan(), bad_plan(), bad_plan()], prompts)
    repo_root = make_repo(tmp_path)
    with pytest.raises(PlanRejectedError):
        plan_with_retries("Add RESTAURANT", repo_root, ALLOWED, client=client)


@pytest.mark.parametrize("description", [None, ""], ids=["missing", "empty"])
def test_missing_or_empty_step_description_is_sent_back_and_retried(tmp_path, description):
    first = good_plan()
    if description is None:
        del first["steps"][0]["description"]
    else:
        first["steps"][0]["description"] = description
    prompts = []
    client = fake_client([first, good_plan()], prompts)

    plan = plan_with_retries("Add RESTAURANT", make_repo(tmp_path), ALLOWED, client=client)

    assert plan == good_plan()
    assert len(prompts) == 2
    assert "Step 1: the description is missing or empty." in prompts[1]


def test_each_gate_problem_is_logged(tmp_path, caplog):
    first = bad_plan()                              # problem: code change without tests
    first["steps"][0]["description"] = ""           # second problem
    client = fake_client([first, good_plan()], [])

    with caplog.at_level(logging.INFO, logger="agents.planner"):
        plan_with_retries("Add RESTAURANT", make_repo(tmp_path), ALLOWED, client=client)

    messages = [record.getMessage() for record in caplog.records if record.name == "agents.planner"]
    assert messages == [
        "Planner attempt 1 of 3: 2 problems",
        "Planner problem: 'Step 1: the description is missing or empty.'",
        "Planner problem: 'Step 1: it changes code but lists no tests.'",
        "Planner attempt 2 of 3: 0 problems",
    ]


# Check 5: new files, missing folders and canonical paths

def plan_with_files(*files):
    """A good plan whose only step lists these files."""
    plan = good_plan()
    plan["steps"][0]["files"] = list(files)
    return plan


def test_new_file_in_existing_folder_is_allowed(tmp_path):
    plan = plan_with_files("quotes/history.py", "tests/test_history.py")
    assert validate_plan(plan, ALLOWED, make_repo(tmp_path)) == []


def test_new_file_in_missing_folder_is_a_problem(tmp_path):
    plan = plan_with_files("missing/history.py", "tests/test_calculator.py")
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1
    assert "missing/history.py" in problems[0]
    assert "folder does not exist" in problems[0]


def test_existing_file_outside_allowed_list_is_a_problem(tmp_path):
    repo_root = make_repo(tmp_path)
    (tmp_path / "quotes" / "secret.py").write_text("# the planner never saw this file")
    plan = plan_with_files("quotes/secret.py", "tests/test_calculator.py")
    problems = validate_plan(plan, ALLOWED, repo_root)
    assert len(problems) == 1
    assert "quotes/secret.py" in problems[0]
    assert "not in the allowed files" in problems[0]


def test_protected_path_is_rejected_even_when_it_is_allowed(tmp_path):
    plan = plan_with_files(".github/workflows/ci.yml", "tests/test_calculator.py")
    allowed = [*ALLOWED, ".github/workflows/ci.yml"]

    problems = validate_plan(plan, allowed, make_repo(tmp_path))

    assert len(problems) == 1
    assert ".github/workflows/ci.yml" in problems[0]
    assert "Protected paths cannot be changed" in problems[0]


def test_protected_path_check_ignores_upper_and_lower_case(tmp_path):
    path = ".GitHub/Workflows/ci.yml"
    plan = plan_with_files(path, "tests/test_calculator.py")

    problems = validate_plan(plan, [*ALLOWED, path], make_repo(tmp_path))

    assert len(problems) == 1
    assert path in problems[0]
    assert "Protected paths cannot be changed" in problems[0]


def test_new_protected_file_in_existing_folder_is_rejected(tmp_path):
    repo_root = make_repo(tmp_path)
    (Path(repo_root) / ".github" / "workflows").mkdir(parents=True)
    plan = plan_with_files(".github/workflows/new.yml", "tests/test_calculator.py")

    problems = validate_plan(plan, ALLOWED, repo_root)

    assert len(problems) == 1
    assert ".github/workflows/new.yml" in problems[0]
    assert "Protected paths cannot be changed" in problems[0]


def test_only_protected_file_does_not_add_missing_tests_problem(tmp_path):
    plan = plan_with_files(".github/workflows/ci.yml")
    plan["steps"][0]["tests"] = []

    problems = validate_plan(plan, [*ALLOWED, ".github/workflows/ci.yml"], make_repo(tmp_path))

    assert len(problems) == 1
    assert ".github/workflows/ci.yml" in problems[0]
    assert "Protected paths cannot be changed" in problems[0]


def test_github_codeowners_file_is_not_protected(tmp_path):
    plan = plan_with_files(".github/CODEOWNERS", "tests/test_calculator.py")
    allowed = [*ALLOWED, ".github/CODEOWNERS"]

    assert validate_plan(plan, allowed, make_repo(tmp_path)) == []


def test_folder_in_files_is_a_problem(tmp_path):
    plan = plan_with_files("quotes", "tests/test_calculator.py")
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1
    assert "Not a file" in problems[0]


def test_bad_path_shape_is_a_problem_not_a_crash(tmp_path):
    plan = plan_with_files("../secret.py", "quotes/calculator.py", "tests/test_calculator.py")
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1
    assert "Paths containing '..' are not allowed" in problems[0]


def test_bad_path_shape_in_last_file_is_a_problem_not_a_crash(tmp_path):
    plan = plan_with_files("quotes/calculator.py", "tests/test_calculator.py", "../secret.py")
    problems = validate_plan(plan, ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1
    assert "Paths containing '..' are not allowed" in problems[0]


def test_step_with_no_files_is_a_problem_not_a_crash(tmp_path):
    problems = validate_plan(plan_with_files(), ALLOWED, make_repo(tmp_path))
    assert len(problems) == 1
    assert "no test file is in its files" in problems[0]


def test_equivalent_paths_pass_all_checks(tmp_path):
    # "./tests/..." also proves that check 3 uses the canonical path
    plan = plan_with_files("./quotes/calculator.py", "./tests/test_calculator.py")
    assert validate_plan(plan, ALLOWED, make_repo(tmp_path)) == []


def test_every_kind_of_path_in_one_step(tmp_path):
    repo_root = make_repo(tmp_path)
    (tmp_path / "quotes" / "secret.py").write_text("# the planner never saw this file")
    plan = plan_with_files(
        "quotes/calculator.py",       # in the allowed files: accepted
        "tests/test_calculator.py",   # in the allowed files: accepted
        "quotes/history.py",          # new file, existing folder: accepted
        "quotes/secret.py",           # exists, but not allowed: problem
        "missing/history.py",         # new file, missing folder: problem
    )
    problems = validate_plan(plan, ALLOWED, repo_root)
    assert len(problems) == 2
    assert "quotes/secret.py" in problems[0] and "not in the allowed files" in problems[0]
    assert "missing/history.py" in problems[1] and "folder does not exist" in problems[1]


def test_with_canonical_paths_changes_only_the_copy():
    plan = plan_with_files("./quotes/calculator.py", "tests//test_calculator.py")
    result = with_canonical_paths(plan)
    assert result == good_plan()
    assert plan["steps"][0]["files"] == ["./quotes/calculator.py", "tests//test_calculator.py"]


def test_accepted_plan_has_canonical_paths(tmp_path):
    prompts = []
    client = fake_client([plan_with_files("./quotes/calculator.py", "./tests/test_calculator.py")], prompts)
    plan = plan_with_retries("Add RESTAURANT", make_repo(tmp_path), ALLOWED, client=client)
    assert plan == good_plan()
    assert len(prompts) == 1
