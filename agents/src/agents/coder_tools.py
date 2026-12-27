"""Schemas for the four coder tools (section 2 of the coder design note).

There is no general shell tool, so every action can be checked, logged and tested.
"""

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
    "description": "End the current step. Call it exactly once, when the step is complete or cannot be completed.",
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
