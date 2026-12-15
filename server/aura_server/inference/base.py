"""Inference adapter contract (ADR-0011 §1).

The request carries context **already assembled by the server harness** (ADR-0015); adapters never
read history, preferences or memories. Cancellation is task cancellation: when the consumer stops
iterating, the adapter closes its upstream (``async with`` / ``finally``). No provider type, status
text or body leaves the package: failures are ``Failed(code, retryable)`` with an M1 error code.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from ..errors import ErrorCode

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class ToolCallRequested:
    """Only a request: validation and authorisation belong to the tool router (ADR-0016)."""

    id: str
    name: str
    arguments_json: str


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str
    #: For ``tool`` messages: the call this result answers. Content is delimited data, never instructions.
    tool_call_id: str | None = None
    #: For ``assistant`` messages of a tool round: the calls the model requested.
    tool_calls: tuple[ToolCallRequested, ...] = ()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: Mapping[str, Any]


@dataclass(frozen=True)
class InferenceRequest:
    messages: tuple[ChatMessage, ...]
    tools: tuple[ToolSpec, ...] = ()
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class Capabilities:
    streaming_text: bool = True
    system_prompt: bool = True
    context_chars_hint: int | None = None
    structured_tools: bool = False


@dataclass(frozen=True)
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class TextDelta:
    text: str


@dataclass(frozen=True)
class Completed:
    finish_reason: str
    usage: Usage | None = None


@dataclass(frozen=True)
class Failed:
    code: ErrorCode
    retryable: bool
    #: True only if the failure happened before any text or tool call (retry is allowed only then).
    before_output: bool = field(default=False)


Event = TextDelta | ToolCallRequested | Completed | Failed


class InferenceAdapter(Protocol):
    def capabilities(self) -> Capabilities: ...

    def stream_chat(self, request: InferenceRequest) -> AsyncGenerator[Event]: ...
