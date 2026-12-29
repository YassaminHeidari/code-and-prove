import logging
import time
from dataclasses import dataclass

import anthropic


logger = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-haiku-5-5"


class TruncatedResponseError(Exception):
    """The answer was cut off because it reached max_tokens. It still costs tokens."""

    def __init__(self, message: str, usage):
        super().__init__(message)
        self.input_tokens = usage.input_tokens
        self.output_tokens = usage.output_tokens


class LlmCallError(Exception):
    """The API call failed, after all the retries of the SDK."""


@dataclass(frozen=True)
class LlmResult:
    text: str
    stop_reason: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


class LlmClient:
    def __init__(self, model=DEFAULT_MODEL, max_retries=3, timeout_seconds=30.0, sdk_client=None, stage: str = "unknown"):
        self._model = model
        # Tests pass a fake sdk_client. Real code creates the real one.
        self._sdk = sdk_client or anthropic.Anthropic(max_retries=max_retries, timeout=timeout_seconds)
        self._stage = stage


    def _log_call(self, message, latency_ms: float) -> None:
        usage = message.usage
        logger.info(
            "stage=%s model=%s returned_model=%s input_tokens=%d output_tokens=%d "
            "cache_read=%d cache_write=%d latency_ms=%.0f stop_reason=%s",
            self._stage,
            self._model,
            getattr(message, "model", None),
            usage.input_tokens,
            usage.output_tokens,
            getattr(usage, "cache_read_input_tokens", None) or 0,
            getattr(usage, "cache_creation_input_tokens", None) or 0,
            latency_ms,
            message.stop_reason,
        )

    def ask_with_tool(self, prompt: str, tool: dict, max_tokens: int = 2000, system: str | None = None) -> dict:
        request = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "tools": [tool],
            "tool_choice": {"type": "tool", "name": tool["name"]},     # force this tool
        }
        if system:
            request["system"] = system

        start = time.perf_counter()
        try:
            message = self._sdk.messages.create(**request)
        except anthropic.APIError as error:
            raise LlmCallError(f"The API call failed: {error}") from error
        latency_ms = (time.perf_counter() - start) * 1000
        self._log_call(message, latency_ms)

        if message.stop_reason == "max_tokens":
            raise TruncatedResponseError(f"Tool input cut off at max_tokens={max_tokens}.", message.usage)

        for block in message.content:
            if block.type == "tool_use" and block.name == tool["name"]:
                return block.input
        raise LlmCallError(f"Claude did not call the {tool['name']} tool.")

    def ask(self, prompt: str, max_tokens: int = 1000, system: str | None = None) -> LlmResult:
        request = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            request["system"] = system

        start = time.perf_counter()
        message = self._sdk.messages.create(**request)
        latency_ms = (time.perf_counter() - start) * 1000

        # Join all text blocks. Skip blocks of other types.
        text = "".join(block.text for block in message.content if block.type == "text")

        self._log_call(message, latency_ms)

        if message.stop_reason == "max_tokens":
            raise TruncatedResponseError(
                f"Answer cut off at max_tokens={max_tokens}. Raise the limit or shorten the task.",
                message.usage,
            )

        return LlmResult(
            text=text,
            stop_reason=message.stop_reason,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            latency_ms=latency_ms,
        )

    def ask_with_tools(self, messages: list[dict], tools: list[dict], max_tokens: int = 2000, system: str | None = None):
        """Send a full conversation. Claude may use any offered tool or answer in text."""
        request = {
            "model": self._model,
            "max_tokens": max_tokens,
            "messages": messages,
            "tools": tools,
        }
        if system:
            request["system"] = system

        start = time.perf_counter()
        try:
            message = self._sdk.messages.create(**request)
        except anthropic.APIError as error:
            raise LlmCallError(f"The API call failed: {error}") from error
        latency_ms = (time.perf_counter() - start) * 1000
        self._log_call(message, latency_ms)

        if message.stop_reason == "max_tokens":
            raise TruncatedResponseError(f"Answer cut off at max_tokens={max_tokens}.", message.usage)

        return message

