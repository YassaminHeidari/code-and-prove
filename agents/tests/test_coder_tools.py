import errno
from pathlib import Path

import pytest

from agents.coder_tools import (
    CODER_TOOLS,
    MAX_TEST_OUTPUT_CHARS,
    execute_coder_tool,
    finish_tool,
    run_tests_tool,
    write_file_tool,
)


def test_the_coder_has_exactly_four_tools():
    names = [tool["name"] for tool in CODER_TOOLS]
    assert names == ["read_file", "write_file", "run_tests", "finish"]


@pytest.mark.parametrize("tool", CODER_TOOLS, ids=lambda tool: tool["name"])
def test_every_tool_has_a_valid_structure(tool):
    schema = tool["input_schema"]
    assert tool["description"]
    assert schema["type"] == "object"
    # Every input is required, and every required name exists (finds spelling errors)
    assert set(schema["required"]) == set(schema["properties"])
    for field in schema["properties"].values():
        assert field["type"] == "string"
        assert field["description"]


def test_write_file_needs_path_and_content():
    assert set(write_file_tool["input_schema"]["properties"]) == {"path", "content"}


def test_run_tests_has_no_input():
    assert run_tests_tool["input_schema"]["properties"] == {}


def test_finish_accepts_only_done_and_abort():
    properties = finish_tool["input_schema"]["properties"]
    assert set(properties) == {"status", "summary"}
    assert properties["status"]["enum"] == ["done", "abort"]


def make_work_copy(tmp_path):
    work = tmp_path / "work"
    (work / "quotes").mkdir(parents=True)
    (work / "quotes" / "calculator.py").write_text("x = 1")
    return work


def test_execute_read_file_returns_tool_result(tmp_path):
    work = make_work_copy(tmp_path)
    result = execute_coder_tool(
        work,
        {"id": "tool_1", "name": "read_file", "input": {"path": "quotes/calculator.py"}},
        ["quotes/calculator.py"],
    )
    assert result == {
        "type": "tool_result",
        "tool_use_id": "tool_1",
        "content": "x = 1",
    }


def test_execute_write_file_changes_the_file(tmp_path):
    work = make_work_copy(tmp_path)
    result = execute_coder_tool(
        work,
        {"id": "tool_2", "name": "write_file", "input": {"path": "quotes/calculator.py", "content": "x = 42"}},
        ["quotes/calculator.py"],
    )
    assert "is_error" not in result
    assert result["content"] == "Wrote quotes/calculator.py"
    assert (work / "quotes" / "calculator.py").read_text() == "x = 42"


def test_execute_tool_error_has_clear_message(tmp_path):
    work = make_work_copy(tmp_path)
    result = execute_coder_tool(
        work,
        {"id": "tool_3", "name": "read_file", "input": {"path": "../../.env"}},
        ["quotes/calculator.py"],
    )
    assert result["type"] == "tool_result"
    assert result["tool_use_id"] == "tool_3"
    assert result["is_error"] is True
    assert ".." in result["content"]


def test_execute_unknown_tool_is_error(tmp_path):
    work = make_work_copy(tmp_path)
    result = execute_coder_tool(work, {"id": "tool_4", "name": "unknown", "input": {}}, [])
    assert result["is_error"] is True
    assert "Unknown tool" in result["content"]


ALLOWED = ["quotes/calculator.py"]


def run_tool(work, name, tool_input, **kwargs):
    return execute_coder_tool(work, {"id": "tool_1", "name": name, "input": tool_input}, ALLOWED, **kwargs)


def test_input_that_is_not_an_object_is_error(tmp_path):
    result = run_tool(make_work_copy(tmp_path), "read_file", "quotes/calculator.py")
    assert result["is_error"] is True
    assert "input must be an object" in result["content"]


# read_file

def test_read_missing_file_is_error(tmp_path):
    result = run_tool(make_work_copy(tmp_path), "read_file", {"path": "quotes/missing.py"})
    assert result["is_error"] is True
    assert "File not found" in result["content"]


def test_read_without_path_is_error(tmp_path):
    result = run_tool(make_work_copy(tmp_path), "read_file", {})
    assert result["is_error"] is True
    assert "path must be a string" in result["content"]


def test_read_binary_file_is_error(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "logo.png").write_bytes(b"\x89PNG\xff")
    result = run_tool(work, "read_file", {"path": "logo.png"})
    assert result["is_error"] is True
    assert "not valid UTF-8" in result["content"]


# write_file: a rejected write must not change any file

def test_write_outside_allowed_files_is_error(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "quotes" / "other.py").write_text("keep = True")
    result = run_tool(work, "write_file", {"path": "quotes/other.py", "content": "keep = False"})
    assert result["is_error"] is True
    assert "allowed files" in result["content"]
    assert (work / "quotes" / "other.py").read_text() == "keep = True"


@pytest.mark.parametrize("tool_input, message", [
    ({"path": "quotes/calculator.py"}, "content must be a string"),
    ({"content": "x = 2"}, "path must be a string"),
    ({"path": "quotes/calculator.py", "content": "x = '\ud800'"}, "not valid UTF-8"),
], ids=["no content", "no path", "invalid unicode"])
def test_invalid_write_is_error(tmp_path, tool_input, message):
    work = make_work_copy(tmp_path)
    result = run_tool(work, "write_file", tool_input)
    assert result["is_error"] is True
    assert message in result["content"]
    assert (work / "quotes" / "calculator.py").read_text() == "x = 1"


def test_write_with_a_very_long_folder_name_is_error(tmp_path):
    path = "q" * 300 + "/calculator.py"
    work = make_work_copy(tmp_path)
    result = execute_coder_tool(
        work, {"id": "t", "name": "write_file", "input": {"path": path, "content": "x"}}, [path]
    )
    assert result["is_error"] is True
    assert "File operation failed" in result["content"]


def test_failed_write_is_error(tmp_path, monkeypatch):
    def disk_full(*args):
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("agents.coder_tools.write_text_safely", disk_full)
    result = run_tool(make_work_copy(tmp_path), "write_file", {"path": "quotes/calculator.py", "content": "x"})
    assert result["is_error"] is True
    assert result["content"] == "File operation failed: No space left on device"


# run_tests

def add_test_file(work, code):
    (work / "tests").mkdir()
    (work / "tests" / "test_app.py").write_text(code)


def test_run_tests_reports_a_pass(tmp_path):
    work = make_work_copy(tmp_path)
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 1\n")
    result = run_tool(work, "run_tests", {})
    assert "is_error" not in result
    assert "1 passed" in result["content"]


def test_fake_pytest_module_in_work_copy_does_not_shadow_pytest(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "pytest.py").write_text("raise SystemExit(23)\n")
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 1\n")

    result = run_tool(work, "run_tests", {})

    assert "is_error" not in result
    assert "Exit code: 0" in result["content"]
    assert "1 passed" in result["content"]


def test_run_tests_works_when_the_work_path_has_a_space(tmp_path):
    folder = tmp_path / "Claude Apps"
    folder.mkdir()
    work = make_work_copy(folder)
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 1\n")

    result = run_tool(work, "run_tests", {})

    assert "Exit code: 0" in result["content"]
    assert "1 passed" in result["content"]


def test_run_tests_works_with_a_relative_work_root(tmp_path, monkeypatch):
    work = make_work_copy(tmp_path)
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 1\n")
    monkeypatch.chdir(tmp_path)

    result = run_tool(Path("work"), "run_tests", {})

    assert "Exit code: 0" in result["content"]
    assert "1 passed" in result["content"]


def test_run_tests_keeps_the_pythonpath_of_the_repo(tmp_path):
    work = make_work_copy(tmp_path)
    (work / "src").mkdir()
    (work / "src" / "rates.py").write_text("rate = 2\n")
    (work / "pyproject.toml").write_text('[tool.pytest.ini_options]\npythonpath = ["src"]\n')
    # One import needs the repo's own setting, the other needs the root of the work copy
    add_test_file(work, "from quotes.calculator import x\nfrom rates import rate\n"
                        "def test_both(): assert x + rate == 3\n")

    result = run_tool(work, "run_tests", {})

    assert "Exit code: 0" in result["content"]
    assert "1 passed" in result["content"]


def test_run_tests_reports_a_failure(tmp_path):
    work = make_work_copy(tmp_path)
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 2\n")
    result = run_tool(work, "run_tests", {})
    assert "is_error" not in result       # the tool worked; the failure is its answer
    assert "1 failed" in result["content"]
    assert "Exit code: 1" in result["content"]      # the pass rule needs the real exit code


def test_run_tests_timeout_is_error(tmp_path):
    work = make_work_copy(tmp_path)
    add_test_file(work, "import time\ndef test_slow(): time.sleep(30)\n")
    result = run_tool(work, "run_tests", {}, test_timeout_seconds=0.5)
    assert result["is_error"] is True
    assert "timed out" in result["content"]


def test_run_tests_hides_secrets_from_the_test_code(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake-key")
    work = make_work_copy(tmp_path)
    add_test_file(work, "import os\ndef test_env(): assert 'ANTHROPIC_API_KEY' not in os.environ\n")
    assert "1 passed" in run_tool(work, "run_tests", {})["content"]


def test_run_tests_leaves_no_files_behind(tmp_path, monkeypatch):
    # A saved .pyc can make the next run test old code, and it would appear in changed_files
    monkeypatch.delenv("PYTHONDONTWRITEBYTECODE", raising=False)
    work = make_work_copy(tmp_path)
    add_test_file(work, "from quotes.calculator import x\ndef test_x(): assert x == 1\n")
    before = sorted(work.rglob("*"))
    run_tool(work, "run_tests", {})
    assert sorted(work.rglob("*")) == before


def test_run_tests_cuts_long_output_but_keeps_the_summary(tmp_path):
    work = make_work_copy(tmp_path)
    add_test_file(work, "def test_loud():\n    print('z' * 100_000)\n    assert False\n")
    content = run_tool(work, "run_tests", {})["content"]
    assert len(content) < MAX_TEST_OUTPUT_CHARS + 100
    assert "cut" in content
    assert "1 failed" in content


# finish

@pytest.mark.parametrize("status", ["done", "abort"])
def test_finish_returns_status_and_summary(tmp_path, status):
    result = run_tool(make_work_copy(tmp_path), "finish", {"status": status, "summary": "Why."})
    assert "is_error" not in result
    assert result["content"] == f"Finished {status}: Why."


@pytest.mark.parametrize("tool_input, message", [
    ({"status": "maybe", "summary": "Why."}, "status must be"),
    ({"status": "done"}, "summary must be a string"),
], ids=["bad status", "no summary"])
def test_invalid_finish_is_error(tmp_path, tool_input, message):
    result = run_tool(make_work_copy(tmp_path), "finish", tool_input)
    assert result["is_error"] is True
    assert message in result["content"]
