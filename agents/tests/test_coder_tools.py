import pytest

from agents.coder_tools import CODER_TOOLS, finish_tool, run_tests_tool, write_file_tool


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
