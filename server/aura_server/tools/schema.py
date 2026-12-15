"""Aura's own JSON-schema subset for tool arguments (ADR-0016 §1; no new dependency).

Supported: a top-level ``object`` with ``properties``, ``required`` and ``additionalProperties: false``
(mandatory); property types ``string`` (``minLength``, ``maxLength``, ``enum``), ``integer`` and
``number`` (``minimum``, ``maximum``, ``enum``), ``boolean``. Anything else is refused when the tool is
registered, so a schema can never silently accept more than it says.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

_TOP_KEYS = {"type", "properties", "required", "additionalProperties", "description"}
_PROP_KEYS = {
    "string": {"type", "description", "minLength", "maxLength", "enum"},
    "integer": {"type", "description", "minimum", "maximum", "enum"},
    "number": {"type", "description", "minimum", "maximum", "enum"},
    "boolean": {"type", "description"},
}


class SchemaError(ValueError):
    pass


def check_schema(schema: Mapping[str, Any]) -> None:
    if set(schema) - _TOP_KEYS:
        raise SchemaError(f"unsupported schema keywords {sorted(set(schema) - _TOP_KEYS)}")
    if schema.get("type") != "object" or schema.get("additionalProperties") is not False:
        raise SchemaError("tool schemas must be objects with additionalProperties: false")
    properties = schema.get("properties", {})
    for name, prop in properties.items():
        kind = prop.get("type")
        if kind not in _PROP_KEYS:
            raise SchemaError(f"property {name!r}: unsupported type {kind!r}")
        if set(prop) - _PROP_KEYS[kind]:
            raise SchemaError(
                f"property {name!r}: unsupported keywords {sorted(set(prop) - _PROP_KEYS[kind])}"
            )
    for name in schema.get("required", []):
        if name not in properties:
            raise SchemaError(f"required property {name!r} is not defined")


def _type_ok(kind: str, value: object) -> bool:
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, int | float) and not isinstance(value, bool)


def validate(schema: Mapping[str, Any], value: object) -> list[str]:
    """Returns problems (empty when valid). Messages name fields, never echo values."""
    if not isinstance(value, dict):
        return ["arguments must be a JSON object"]
    properties: Mapping[str, Any] = schema.get("properties", {})
    problems = [f"unknown argument {key!r}" for key in value if key not in properties]
    problems += [f"missing argument {key!r}" for key in schema.get("required", []) if key not in value]
    for key, item in value.items():
        prop = properties.get(key)
        if prop is None:
            continue
        kind = prop["type"]
        if not _type_ok(kind, item):
            problems.append(f"argument {key!r} must be {kind}")
            continue
        if "enum" in prop and item not in prop["enum"]:
            problems.append(f"argument {key!r} is not an allowed value")
        if kind == "string":
            if len(item) > prop.get("maxLength", 10_000):
                problems.append(f"argument {key!r} is too long")
            if len(item) < prop.get("minLength", 0):
                problems.append(f"argument {key!r} is too short")
        if kind in ("integer", "number"):
            if "minimum" in prop and item < prop["minimum"]:
                problems.append(f"argument {key!r} is below the minimum")
            if "maximum" in prop and item > prop["maximum"]:
                problems.append(f"argument {key!r} is above the maximum")
    return problems
