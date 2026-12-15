"""Static tool registry (ADR-0016 §1). The production registry is **empty in M1A**: deterministic test
tools live under ``tests/`` and are passed to the app factory by tests only (ADR-0016 §8)."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from ..inference.base import ToolSpec
from .schema import check_schema

_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


class Location(StrEnum):
    NATIVE = "native"
    REMOTE = "remote"


class Permission(StrEnum):
    NONE = "none"
    USER_GRANT = "userGrant"
    PER_CALL_CONFIRMATION = "perCallConfirmation"


class Consequence(StrEnum):
    READ_ONLY = "readOnly"
    SENDS_DATA = "sendsData"
    CHANGES_STATE = "changesState"


RemoteExecutor = Callable[[Mapping[str, Any]], Awaitable[str]]


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    parameters: Mapping[str, Any]
    location: Location
    permission: Permission
    consequence: Consequence
    timeout: float
    idempotent: bool
    #: Confirmation must be signed with K_presence over a challenge (ADR-0014 §6).
    presence_required: bool = False
    executor: RemoteExecutor | None = field(default=None, compare=False)

    def __post_init__(self) -> None:
        if not _NAME.match(self.name):
            raise ValueError(f"invalid tool name {self.name!r}")
        if self.timeout <= 0:
            raise ValueError("tool timeout must be positive")
        if (self.location is Location.REMOTE) != (self.executor is not None):
            raise ValueError("remote tools need an executor; native tools must not have one")
        check_schema(self.parameters)

    def spec(self) -> ToolSpec:
        return ToolSpec(self.name, self.description, self.parameters)


class ToolRegistry:
    def __init__(self, tools: Iterable[ToolDefinition] = ()) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"duplicate tool {tool.name!r}")
            self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def specs(self) -> tuple[ToolSpec, ...]:
        return tuple(tool.spec() for tool in self._tools.values())

    def __len__(self) -> int:
        return len(self._tools)


#: The registry production builds use in M1A: no tool is enabled (owner decision O-7 is for M1B).
PRODUCTION_TOOLS = ToolRegistry()
