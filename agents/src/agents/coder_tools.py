"""Schemas and execution for the four coder tools (section 2 of the coder design note).

There is no general shell tool, so every action can be checked, logged and tested.
"""

import os
import subprocess
import sys
from pathlib import Path

from agents.coder_paths import PathRejectedError, check_readable, write_text_safely

# -P keeps the work copy off the search path while Python imports the real pytest, so a local
# pytest.py cannot replace it. After that, the tests need the work copy to import the product code.
START_PYTEST = "import os, sys, pytest; sys.path.insert(0, os.getcwd()); sys.exit(pytest.main())"
TEST_COMMAND = [sys.executable, "-P", "-c", START_PYTEST, "-p", "no:cacheprovider"]
MAX_TEST_OUTPUT_CHARS = 10_000

# The coder loop recognizes these messages to count invalid calls and timeouts.
INVALID_INPUT_PREFIX = "Invalid tool input:"
UNKNOWN_TOOL_PREFIX = "Unknown tool:"
TIMEOUT_MESSAGE = "Test run timed out."

read_file_tool = {
    "name": "read_file",
    "description": "Read one text file from the repo. You may read files that are not in the current step's files. Files larger than 100 KB are rejected.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Path relative to the repo root, for example quotes/calculator.py.",
            },
        },
        "required": ["path"],
    },
}

write_file_tool = {
    "name": "write_file",
    "description": "Replace the whole content of a file, or create a new file in an existing folder. It cannot create folders. Only the current step's files can be written. Read an existing file before you replace it.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Path relative to the repo root. It must be one of the current step's files.",
            },
            "content": {
                "type": "string",
                "description": "The complete new content of the file, not only the changed lines.",
            },
        },
        "required": ["path", "content"],
    },
}

run_tests_tool = {
    "name": "run_tests",
    "description": "Run the repo's tests and return the summary and the failures. Use it to check your work before you finish. At most 5 calls per step.",
    "input_schema": {
        "type": "object",
        "properties": {},
        "required": [],
    },
}

finish_tool = {
    "name": "finish",
    "description": "End the current step. Call it exactly once, as the last call, when the step is complete or cannot be completed.",
    "input_schema": {
        "type": "object",
        "properties": {
            "status": {
                "type": "string",
                "enum": ["done", "abort"],
                "description": "done: the step is complete. abort: the step cannot be completed. Abort is better than a false done.",
            },
            "summary": {
                "type": "string",
                "description": "1 to 3 sentences. For done: what changed and why. For abort: why the step cannot be completed.",
            },
        },
        "required": ["status", "summary"],
    },
}

CODER_TOOLS = [read_file_tool, write_file_tool, run_tests_tool, finish_tool]


def _tool_result(tool_use_id: str, content: str, is_error: bool = False) -> dict:
    result = {
        "type": "tool_result",
        "tool_use_id": tool_use_id,
        "content": content,
    }
    if is_error:
        result["is_error"] = True
    return result


def _invalid_input(tool_use_id: str, reason: str) -> dict:
    return _tool_result(tool_use_id, f"{INVALID_INPUT_PREFIX} {reason}", True)


def _read_file(tool_use_id: str, tool_input: dict, work_root: Path) -> dict:
    path = tool_input.get("path")
    if not isinstance(path, str):
        return _invalid_input(tool_use_id, "path must be a string.")
    try:
        content = check_readable(work_root, path).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return _tool_result(tool_use_id, "File is not valid UTF-8 text.", True)
    except OSError as error:
        return _tool_result(tool_use_id, f"Cannot read the file: {error.strerror}", True)
    return _tool_result(tool_use_id, content)


def _write_file(tool_use_id: str, tool_input: dict, work_root: Path, allowed_files: list[str]) -> dict:
    path = tool_input.get("path")
    content = tool_input.get("content")
    if not isinstance(path, str):
        return _invalid_input(tool_use_id, "path must be a string.")
    if not isinstance(content, str):
        return _invalid_input(tool_use_id, "content must be a string.")
    write_text_safely(work_root, path, content, allowed_files)
    return _tool_result(tool_use_id, f"Wrote {path}")


def _test_environment() -> dict[str, str]:
    """Only what pytest needs. The model writes the code that runs here, so it must not see secrets."""
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "PYTHONHASHSEED": "0",
        "PYTHONDONTWRITEBYTECODE": "1",      # an old .pyc file can hide the newest change
    }


def shorten(output: str) -> str:
    """Keep the end of a long output, because pytest prints its summary last."""
    if len(output) <= MAX_TEST_OUTPUT_CHARS:
        return output
    return f"[The start of the output was cut.]\n{output[-MAX_TEST_OUTPUT_CHARS:]}"


def run_test_suite(
    work_root: Path,
    timeout_seconds: float = 30.0,
    test_path: Path | None = None,
) -> subprocess.CompletedProcess:
    """Run the fixed visible test command in the controlled test environment."""
    command = [*TEST_COMMAND]
    if test_path is not None:
        command.append(str(test_path))
    return subprocess.run(
        command,
        cwd=work_root,
        env=_test_environment(),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
        check=False,
    )


def _run_tests(tool_use_id: str, work_root: Path, timeout_seconds: float) -> dict:
    """Run the fixed test command. Failing tests are a normal result, not a tool error."""
    try:
        completed = run_test_suite(work_root, timeout_seconds)
    except subprocess.TimeoutExpired:
        return _tool_result(tool_use_id, TIMEOUT_MESSAGE, True)
    except OSError as error:
        return _tool_result(tool_use_id, f"Cannot start test run: {error.strerror}", True)
    output = shorten(completed.stdout) or "Test run completed with no output."
    return _tool_result(tool_use_id, f"Exit code: {completed.returncode}\n{output}")


def _finish(tool_use_id: str, tool_input: dict) -> dict:
    status = tool_input.get("status")
    summary = tool_input.get("summary")
    if status not in ("done", "abort"):
        return _invalid_input(tool_use_id, "status must be 'done' or 'abort'.")
    if not isinstance(summary, str):
        return _invalid_input(tool_use_id, "summary must be a string.")
    return _tool_result(tool_use_id, f"Finished {status}: {summary}")


def execute_coder_tool(
    work_root: Path,
    tool_use: dict,
    allowed_files: list[str],
    test_timeout_seconds: float = 30.0,
) -> dict:
    """Run one coder tool call and return one tool_result dict.
    A wrong call from the model becomes an error result, never an exception."""
    tool_use_id = str(tool_use.get("id", ""))
    name = tool_use.get("name")
    tool_input = tool_use.get("input")
    if not isinstance(tool_input, dict):
        return _invalid_input(tool_use_id, "input must be an object.")

    try:
        if name == "read_file":
            return _read_file(tool_use_id, tool_input, work_root)
        if name == "write_file":
            return _write_file(tool_use_id, tool_input, work_root, allowed_files)
        if name == "run_tests":
            return _run_tests(tool_use_id, work_root, test_timeout_seconds)
        if name == "finish":
            return _finish(tool_use_id, tool_input)
    except PathRejectedError as error:
        return _tool_result(tool_use_id, str(error), True)
    except OSError as error:        # for example a full disk, or a folder name that is too long
        return _tool_result(tool_use_id, f"File operation failed: {error.strerror}", True)
    return _tool_result(tool_use_id, f"{UNKNOWN_TOOL_PREFIX} {name}", True)
