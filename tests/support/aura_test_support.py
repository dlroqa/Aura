"""Test-only helpers (never part of the installed package or the image; ADR-0014 §8, ADR-0016 §8).

Deterministic test tools: ``echo`` and ``clock_fixed`` (remote, read-only), ``fake_native_echo``
(native, read-only), ``fake_state_change`` (remote, changes state: always needs confirmation) and
``fake_slow`` (remote, exceeds its timeout).
"""

from __future__ import annotations

import asyncio
import json as _json
import secrets as _secrets
import time as _time
from collections.abc import Mapping
from typing import Any

from cryptography.hazmat.primitives import hashes as _hashes
from cryptography.hazmat.primitives import serialization as _serialization
from cryptography.hazmat.primitives.asymmetric import ec as _ec
from fastapi.testclient import TestClient as _TestClient
from httpx2 import Response as _Response

from aura_server.device_auth import DeviceAuthStore, EnrollmentResult, key_id
from aura_server.proofs import EPOCH_HEADER, b64url, body_sha256, canonical_string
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


# --- ADR-0014 proofs with SOFTWARE P-256 keys (stand-ins for the Secure Enclave keys; synthetic) ---

ORIGIN = "https://aura.test"


def public_der(key: _ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        _serialization.Encoding.DER, _serialization.PublicFormat.SubjectPublicKeyInfo
    )


class SoftwareDevice:
    """Two software P-256 keys standing in for K_unlock and K_presence."""

    def __init__(self) -> None:
        self.unlock = _ec.generate_private_key(_ec.SECP256R1())
        self.presence = _ec.generate_private_key(_ec.SECP256R1())
        self.unlock_der = public_der(self.unlock)
        self.presence_der = public_der(self.presence)
        self.unlock_id = key_id(self.unlock_der)
        self.presence_id = key_id(self.presence_der)

    def proof(
        self,
        *,
        device_id: str,
        epoch: str,
        method: str,
        target: str,
        body: bytes = b"",
        presence: bool = False,
        challenge: str = "",
        timestamp: int | None = None,
        nonce: str | None = None,
        origin: str = ORIGIN,
        key: _ec.EllipticCurvePrivateKey | None = None,
        key_id_override: str | None = None,
    ) -> str:
        signer = key or (self.presence if presence else self.unlock)
        kid = key_id_override or (self.presence_id if presence else self.unlock_id)
        ts = int(_time.time()) if timestamp is None else timestamp
        nonce = nonce or b64url(_secrets.token_bytes(16))
        message = canonical_string(
            origin=origin,
            method=method,
            target=target,
            body_hash=body_sha256(body),
            token_id=device_id,
            epoch=epoch,
            timestamp=ts,
            nonce=nonce,
            challenge_id=challenge,
        )
        signature = signer.sign(message.encode("utf-8"), _ec.ECDSA(_hashes.SHA256()))
        return f"v1;{kid};{epoch};{ts};{nonce};{challenge};{b64url(signature)}"


def enroll_directly(device_auth: DeviceAuthStore, device_id: str, device: SoftwareDevice) -> None:
    """Enrollment through the store (code issued and consumed), without the HTTP route."""
    code = device_auth.issue_code(device_id)
    result = device_auth.enroll(device_id, code, device.unlock_der, device.presence_der)
    assert result is EnrollmentResult.ENROLLED, result


class ProofClient:
    """A test client that behaves like the native iOS client: bearer token, unlocked context, a fresh
    epoch from the server and a new proof per request."""

    def __init__(self, client: _TestClient, token: str, device_id: str, device: SoftwareDevice) -> None:
        self.client = client
        self.token = token
        self.device_id = device_id
        self.device = device

    def epoch(self) -> str:
        return self.client.get("/api/session", headers=self.headers()).headers[EPOCH_HEADER]

    def headers(self, proof: str | None = None) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.token}", "Aura-Access-Context": "unlocked"}
        if proof is not None:
            headers["Aura-Proof"] = proof
        return headers

    def request(
        self,
        method: str,
        path: str,
        payload: object = None,
        *,
        presence: bool = False,
        challenge: str = "",
        **proof_options: object,
    ) -> _Response:
        body = b"" if payload is None else _json.dumps(payload).encode("utf-8")
        proof = self.device.proof(
            device_id=self.device_id,
            epoch=self.epoch(),
            method=method,
            target=path,
            body=body,
            presence=presence,
            challenge=challenge,
            **proof_options,  # type: ignore[arg-type]
        )
        headers = self.headers(proof)
        if payload is not None:
            headers["Content-Type"] = "application/json"
        return self.client.request(method, path, content=body, headers=headers)
