def build_request(model: str, prompt: str, *, max_tokens: int = 1000,
                  system: str | None = None, tools: list[dict] | None = None) -> dict:

    """Return the request dict for messages.create.
        Always include model, max_tokens and messages.
        Add "system" and "tools" only when they are not None."""


    request_dict = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ]
    }
    if system is not None:
        request_dict["system"] = system
    if tools is not None:
        request_dict["tools"] = tools
    return request_dict

def send(create, request: dict):
    """Call the function `create` with the request unpacked as keyword arguments,
    and return what it returns."""
    return create(**request)

def merge_problems(*problem_lists: list[str]) -> list[str]:
    """Join any number of problem lists into one list, in order."""
    combined = []
    for problem_list in problem_lists:
        combined = combined + problem_list
    return combined