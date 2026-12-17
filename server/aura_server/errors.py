"""The M1 error model (`milestones/M1.md` §11; ADR-0011, ADR-0012, ADR-0014).

Every error a client sees is ``{"error": {"code", "message", "retryable"}}``: a fixed code, a fixed,
content-free message from this table and a retry hint. Never raw provider output, never a key, token,
proof or message content.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from starlette.responses import JSONResponse


class ErrorCode(StrEnum):
    UNAUTHORIZED = "unauthorized"
    LOCKED = "locked"
    PROOF_REQUIRED = "proof_required"
    PROOF_INVALID = "proof_invalid"
    PROOF_STALE = "proof_stale"
    ENROLLMENT_REQUIRED = "enrollment_required"
    ENROLLMENT_INVALID = "enrollment_invalid"
    ALREADY_ENROLLED = "already_enrolled"
    PRESENCE_REQUIRED = "presence_required"
    FORBIDDEN_CLIENT = "forbidden_client"
    NOT_FOUND = "not_found"
    INVALID_REQUEST = "invalid_request"
    TURN_IN_PROGRESS = "turn_in_progress"
    RATE_LIMITED = "rate_limited"
    LEASE_EXPIRED = "lease_expired"
    CANCELLED = "cancelled"
    TOOL_REJECTED = "tool_rejected"
    TOOL_TIMEOUT = "tool_timeout"
    CONFIRMATION_DECLINED = "confirmation_declined"
    STORAGE_FULL = "storage_full"
    STORAGE_UNAVAILABLE = "storage_unavailable"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PROVIDER_TIMEOUT = "provider_timeout"
    PROVIDER_AUTH = "provider_auth"
    PROVIDER_MISCONFIGURED = "provider_misconfigured"
    STREAM_INTERRUPTED = "stream_interrupted"
    TURN_DEADLINE = "turn_deadline"
    TURN_ENDED = "turn_ended"


@dataclass(frozen=True)
class ErrorSpec:
    status: int
    message: str
    retryable: bool


SPECS: dict[ErrorCode, ErrorSpec] = {
    ErrorCode.UNAUTHORIZED: ErrorSpec(401, "This device is not paired or its pairing was revoked.", False),
    ErrorCode.LOCKED: ErrorSpec(403, "Unlock to continue.", False),
    ErrorCode.PROOF_REQUIRED: ErrorSpec(403, "Unlock to continue.", False),
    ErrorCode.PROOF_INVALID: ErrorSpec(403, "Unlock to continue.", False),
    ErrorCode.PROOF_STALE: ErrorSpec(403, "The device clock and the server disagree; retrying.", True),
    ErrorCode.ENROLLMENT_REQUIRED: ErrorSpec(403, "This device needs to be enrolled.", False),
    ErrorCode.ENROLLMENT_INVALID: ErrorSpec(403, "The enrollment code is not valid.", False),
    ErrorCode.ALREADY_ENROLLED: ErrorSpec(409, "This device is already enrolled.", False),
    ErrorCode.PRESENCE_REQUIRED: ErrorSpec(403, "Confirm with Face ID or your passcode.", False),
    ErrorCode.FORBIDDEN_CLIENT: ErrorSpec(403, "Not available on this kind of device.", False),
    ErrorCode.NOT_FOUND: ErrorSpec(404, "Not found.", False),
    ErrorCode.INVALID_REQUEST: ErrorSpec(422, "The request is not valid.", False),
    ErrorCode.TURN_IN_PROGRESS: ErrorSpec(409, "A reply is still in progress.", False),
    ErrorCode.RATE_LIMITED: ErrorSpec(429, "Too many requests; try again shortly.", True),
    ErrorCode.LEASE_EXPIRED: ErrorSpec(
        409, "The reply was stopped because the device stopped responding.", True
    ),
    ErrorCode.CANCELLED: ErrorSpec(409, "The reply was cancelled.", False),
    ErrorCode.TOOL_REJECTED: ErrorSpec(200, "The tool request was rejected.", False),
    ErrorCode.TOOL_TIMEOUT: ErrorSpec(200, "The tool did not answer in time.", True),
    ErrorCode.CONFIRMATION_DECLINED: ErrorSpec(200, "The action was declined.", False),
    ErrorCode.STORAGE_FULL: ErrorSpec(507, "Storage is full; delete or archive conversations.", False),
    ErrorCode.STORAGE_UNAVAILABLE: ErrorSpec(503, "Conversation storage is not available.", True),
    ErrorCode.PROVIDER_UNAVAILABLE: ErrorSpec(502, "The model provider is unavailable.", True),
    ErrorCode.PROVIDER_TIMEOUT: ErrorSpec(504, "The model provider did not answer in time.", True),
    ErrorCode.PROVIDER_AUTH: ErrorSpec(502, "The model provider refused the server's credentials.", False),
    ErrorCode.PROVIDER_MISCONFIGURED: ErrorSpec(
        502, "The model provider is not configured correctly.", False
    ),
    ErrorCode.STREAM_INTERRUPTED: ErrorSpec(502, "The reply was interrupted.", True),
    ErrorCode.TURN_DEADLINE: ErrorSpec(504, "The reply took too long and was stopped.", True),
    # Lease renewal and cancel only (KI-043): the device's own turn has already ended (or its outcome is
    # committed); nothing to renew or stop. The terminal event follows on the stream.
    ErrorCode.TURN_ENDED: ErrorSpec(409, "The reply has already ended.", False),
}


def error_body(code: ErrorCode) -> dict[str, Any]:
    spec = SPECS[code]
    return {"error": {"code": code.value, "message": spec.message, "retryable": spec.retryable}}


def error_response(
    code: ErrorCode,
    headers: dict[str, str] | None = None,
    *,
    status_override: int | None = None,
    **extra: Any,
) -> JSONResponse:
    body = error_body(code)
    body["error"].update(extra)
    return JSONResponse(body, status_code=status_override or SPECS[code].status, headers=headers)


class AuraError(Exception):
    """Raised inside request handling; rendered with ``error_response``."""

    def __init__(self, code: ErrorCode, headers: dict[str, str] | None = None, **extra: Any) -> None:
        super().__init__(code.value)
        self.code = code
        self.headers = headers
        self.extra = extra
