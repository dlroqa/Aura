"""Inference adapters (ADR-0011). M1A: the contract, the deterministic fake adapter, the stream guard
and secure provider configuration. No network adapter and no HTTP client dependency in M1A."""

from .base import (
    Capabilities,
    ChatMessage,
    Completed,
    Event,
    Failed,
    InferenceAdapter,
    InferenceRequest,
    TextDelta,
    ToolCallRequested,
    ToolSpec,
    Usage,
)
from .guard import Timeouts, guarded_stream

__all__ = [
    "Capabilities",
    "ChatMessage",
    "Completed",
    "Event",
    "Failed",
    "InferenceAdapter",
    "InferenceRequest",
    "TextDelta",
    "Timeouts",
    "ToolCallRequested",
    "ToolSpec",
    "Usage",
    "guarded_stream",
]
