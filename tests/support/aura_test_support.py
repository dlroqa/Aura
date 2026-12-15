"""Test-only helpers (never part of the installed package or the image; ADR-0014 §8, ADR-0016 §8).

Deterministic test tools: ``echo`` and ``clock_fixed`` (remote, read-only), ``fake_native_echo``
(native, read-only), ``fake_state_change`` (remote, changes state: always needs confirmation) and
``fake_slow`` (remote, exceeds its timeout).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from typing import Any

from aura_server.tools.registry import Consequence, Location, Permission, ToolDefinition, ToolRegistry

TEXT_ARG = {
    "type": "object",
    "properties": {"text": {"type": "string", "maxLength": 200}},
    "required": ["text"],
    "additionalProperties": False,
}
NO_ARGS = {"type": "object", "properties": {}, "additionalProperties": False}

state_changes: list[Mapping[str, Any]] = []


async def _echo(arguments: Mapping[str, Any]) -> str:
    return f"echo: {arguments['text']}"


async def _clock(arguments: Mapping[str, Any]) -> str:
    return "2026-12-15T12:00:00Z"


async def _state_change(arguments: Mapping[str, Any]) -> str:
    state_changes.append(dict(arguments))
    return "changed"


async def _slow(arguments: Mapping[str, Any]) -> str:
    await asyncio.sleep(10)
    return "too late"


def tool(name: str, **overrides: Any) -> ToolDefinition:
    base: dict[str, Any] = {
        "name": name,
        "description": f"synthetic test tool {name}",
        "parameters": TEXT_ARG,
        "location": Location.REMOTE,
        "permission": Permission.NONE,
        "consequence": Consequence.READ_ONLY,
        "timeout": 1.0,
        "idempotent": True,
        "executor": _echo,
    }
    base.update(overrides)
    return ToolDefinition(**base)


def synthetic_tool_registry() -> ToolRegistry:
    return ToolRegistry(
        [
            tool("echo"),
            tool("clock_fixed", parameters=NO_ARGS, executor=_clock),
            tool("fake_native_echo", location=Location.NATIVE, executor=None),
            tool(
                "fake_state_change",
                consequence=Consequence.CHANGES_STATE,
                idempotent=False,
                executor=_state_change,
            ),
            tool("fake_slow", timeout=0.05, executor=_slow),
        ]
    )
