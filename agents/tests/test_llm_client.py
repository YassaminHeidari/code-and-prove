from types import SimpleNamespace

import pytest

from agents.llm_client import LlmClient, TruncatedResponseError


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.last_kwargs = None

    def create(self, **kwargs):
        self.last_kwargs = kwargs
        return self.response


def fake_response(text, stop_reason="end_turn", input_tokens=10, output_tokens=20):
    return SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)],
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=input_tokens, output_tokens=output_tokens),
    )


def make_client(response):
    messages = FakeMessages(response)
    fake_sdk = SimpleNamespace(messages=messages)
    return LlmClient(sdk_client=fake_sdk), messages


def test_returns_text_and_usage():
    client, _ = make_client(fake_response("Hello", input_tokens=12, output_tokens=3))
    result = client.ask("Say hello")
    assert result.text == "Hello"
    assert result.input_tokens == 12
    assert result.output_tokens == 3
    assert result.latency_ms >= 0


def test_sends_model_prompt_and_max_tokens():
    client, messages = make_client(fake_response("ok"))
    client.ask("Plan this task", max_tokens=300)
    assert messages.last_kwargs["model"] == "claude-haiku-5-5"
    assert messages.last_kwargs["max_tokens"] == 300
    assert messages.last_kwargs["messages"] == [{"role": "user", "content": "Plan this task"}]


def test_sends_system_prompt_only_when_given():
    client, messages = make_client(fake_response("ok"))
    client.ask("Hi")
    assert "system" not in messages.last_kwargs
    client.ask("Hi", system="You are a planner.")
    assert messages.last_kwargs["system"] == "You are a planner."


def test_truncated_answer_raises():
    client, _ = make_client(fake_response("A verification", stop_reason="max_tokens"))
    with pytest.raises(TruncatedResponseError):
        client.ask("Explain", max_tokens=5)

def test_uses_the_max_tokens_given():
    client, messages = make_client(fake_response("ok"))
    client.ask("Plan this task", max_tokens=1234)
    assert messages.last_kwargs["max_tokens"] == 1234