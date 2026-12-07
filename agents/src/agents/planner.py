submit_plan_tool = {
    "name": "submit_plan",
    "description": "Submit the implementation plan for the coding task. Call it exactly once, with the complete plan.",
    "input_schema": {
        "type": "object",
        "properties": {
            "spec": {
                "type": "string",
                "description": "2 to 4 sentences: what will change in the code and why.",
            },
            "success_criteria": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Testable conditions that must be true when the task is done.",
            },
            "open_questions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Questions to answer before coding. Use an empty list if there are none.",
            },
            "steps": {
                "type": "array",
                "minItems": 1,
                "description": "Small, ordered steps. Each step is one focused change.",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {
                            "type": "string",
                            "description": "What this step changes.",
                        },
                        "acceptance_criteria": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Conditions that show this step is done.",
                        },
                        "files": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Paths of the only files this step may change.",
                        },
                        "tests": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "The tests to add or update in this step, one sentence each.",
                        },
                    },
                    "required": ["description", "acceptance_criteria", "files", "tests"],
                },
            },
        },
        "required": ["spec", "success_criteria", "open_questions", "steps"],
    },
}