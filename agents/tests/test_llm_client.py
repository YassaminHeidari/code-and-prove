import logging
from types import SimpleNamespace

import anthropic
import pytest

from agents.llm_client import LlmCallError, LlmClient, TruncatedResponseError

PLAN_TOOL = {"name": "submit_plan", "description": "Submit a plan.", "input_schema": {"type": "object"}}


def fake_tool_response(tool_input, name="submit_plan", stop_reason="tool_use"):
    return SimpleNamespace(
        content=[SimpleNamespace(type="tool_use", name=name, input=tool_input)],
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=10, output_tokens=20),
    )


def test_ask_with_tool_returns_the_tool_input():
    client, _ = make_client(fake_tool_response({"spec": "Add RESTAURANT"}))
    assert client.ask_with_tool("Plan it", PLAN_TOOL) == {"spec": "Add RESTAURANT"}


def test_ask_with_tool_forces_the_tool():
    client, messages = make_client(fake_tool_response({}))
    client.ask_with_tool("Plan it", PLAN_TOOL)
    assert messages.last_kwargs["tools"] == [PLAN_TOOL]
    assert messages.last_kwargs["tool_choice"] == {"type": "tool", "name": "submit_plan"}


def test_ask_with_tool_raises_when_no_tool_call():
    client, _ = make_client(fake_response("I will not use the tool"))
    with pytest.raises(LlmCallError):
        client.ask_with_tool("Plan it", PLAN_TOOL)


def test_ask_with_tool_raises_when_truncated():
    client, _ = make_client(fake_tool_response({"spec": "Add"}, stop_reason="max_tokens"))
    with pytest.raises(TruncatedResponseError):
        client.ask_with_tool("Plan it", PLAN_TOOL)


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

def test_log_line_has_stage(caplog):
    caplog.set_level(logging.INFO)
    fake_sdk = SimpleNamespace(messages=FakeMessages(fake_response("Hello", input_tokens=12, output_tokens=3)))
    client = LlmClient(sdk_client=fake_sdk, stage="planner")
    client.ask("hi")
    assert "stage=planner" in caplog.text

def test_default_sdk_gets_retries_and_timeout(monkeypatch):
    saved_kwargs = {}

    class FakeAnthropic:
        def __init__(self, **kwargs):
            saved_kwargs.update(kwargs)

    monkeypatch.setattr("anthropic.Anthropic", FakeAnthropic)
    LlmClient(max_retries=5, timeout_seconds=12.0)
    assert saved_kwargs["max_retries"] == 5
    assert saved_kwargs["timeout"] == 12.0


def test_ask_with_tools_sends_full_conversation_and_free_choice():
    client, messages = make_client(fake_tool_response({"path": "quotes/calculator.py"}, name="read_file"))
    conversation = [{"role": "user", "content": "Read the file."}]
    result = client.ask_with_tools(conversation, [PLAN_TOOL], max_tokens=456, system="Coder.")
    assert result.stop_reason == "tool_use"
    assert messages.last_kwargs["messages"] is conversation
    assert messages.last_kwargs["tools"] == [PLAN_TOOL]
    assert "tool_choice" not in messages.last_kwargs
    assert messages.last_kwargs["max_tokens"] == 456
    assert messages.last_kwargs["system"] == "Coder."


def test_ask_with_tools_raises_when_truncated():
    client, _ = make_client(fake_tool_response({}, stop_reason="max_tokens"))
    with pytest.raises(TruncatedResponseError) as caught:
        client.ask_with_tools([{"role": "user", "content": "Work."}], [PLAN_TOOL])
    assert (caught.value.input_tokens, caught.value.output_tokens) == (10, 20)


def test_ask_with_tools_turns_an_sdk_error_into_llm_call_error():
    class FailingMessages:
        def create(self, **kwargs):
            raise anthropic.APIConnectionError(message="Connection lost.", request=None)

    client = LlmClient(sdk_client=SimpleNamespace(messages=FailingMessages()))
    with pytest.raises(LlmCallError, match="Connection lost."):
        client.ask_with_tools([{"role": "user", "content": "Work."}], [PLAN_TOOL])
