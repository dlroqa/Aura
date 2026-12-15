"""Enrollment and challenge routes (ADR-0014 §2, §5).

``POST /api/device/keys`` (``general`` + enrollment code): the native app posts both public keys and a
code issued by ``python -m aura_server.tokens enroll <device-id>``. The request carries a proof signed
with the **submitted** K_unlock key (proof of possession, same canonical format). The code is checked
and consumed atomically with storing the keys.

``GET /api/auth/challenge?op=…`` (``sensitive``): a single-use challenge for one privileged operation,
bound to this token, valid 60 s. The privileged request must carry a K_presence proof over it.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging

from fastapi import FastAPI, Request
from starlette.responses import JSONResponse, Response

from .access import AccessClass, api_route
from .auth import Device
from .device_auth import DeviceAuthStore, EnrolledKeys, EnrollmentResult, key_id, load_p256
from .errors import ErrorCode, error_response
from .proofs import PROOF_HEADER, ProofError, ProofVerifier, request_target

log = logging.getLogger("aura_server.security")

#: Privileged operations that need a K_presence proof over a challenge (ADR-0014 §5).
PRIVILEGED_OPERATIONS = frozenset({"delete_all"})

_ENROLL_ERRORS = {
    EnrollmentResult.NO_CODE: ErrorCode.ENROLLMENT_INVALID,
    EnrollmentResult.EXPIRED: ErrorCode.ENROLLMENT_INVALID,
    EnrollmentResult.WRONG_CODE: ErrorCode.ENROLLMENT_INVALID,
    EnrollmentResult.TOO_MANY_ATTEMPTS: ErrorCode.ENROLLMENT_INVALID,
    EnrollmentResult.ALREADY_ENROLLED: ErrorCode.ALREADY_ENROLLED,
    EnrollmentResult.BROWSER: ErrorCode.FORBIDDEN_CLIENT,
}


def register(app: FastAPI, device_auth: DeviceAuthStore, verifier: ProofVerifier | None) -> None:
    @api_route(app, "/api/device/keys", AccessClass.GENERAL, methods=("POST",))
    async def enroll(request: Request) -> Response:
        device: Device = request.scope["state"]["device"]
        body = await request.body()
        try:
            payload = json.loads(body)
            code = str(payload["code"])
            unlock_der = base64.b64decode(payload["unlock_key"], validate=True)
            presence_der = base64.b64decode(payload["presence_key"], validate=True)
            temp = EnrolledKeys(
                unlock_key_id=key_id(unlock_der),
                presence_key_id=key_id(presence_der),
                unlock_key=load_p256(unlock_der),
                presence_key=load_p256(presence_der),
                enrolled_at="",
            )
        except ValueError, KeyError, TypeError, binascii.Error:
            return error_response(ErrorCode.INVALID_REQUEST)
        if unlock_der == presence_der or len(code) > 64:
            return error_response(ErrorCode.INVALID_REQUEST)
        if verifier is None:
            return error_response(ErrorCode.PROOF_INVALID)
        try:
            proof = verifier.verify(
                header=request.headers.get(PROOF_HEADER),
                keys=temp,
                device_id=device.id,
                method="POST",
                target=request_target(request.scope.get("raw_path") or b"/api/device/keys", b""),
                body=body,
            )
        except ProofError as err:
            log.warning("enrollment for device %s refused: %s", device.id, err.reason)
            return error_response(err.code)
        if proof.key_id != temp.unlock_key_id:
            return error_response(ErrorCode.PROOF_INVALID)
        result = device_auth.enroll(device.id, code, unlock_der, presence_der)
        if result is not EnrollmentResult.ENROLLED:
            log.warning("enrollment for device %s refused: %s", device.id, result)
            return error_response(_ENROLL_ERRORS[result])
        keys = device_auth.keys(device.id)
        assert keys is not None  # noqa: S101 (just stored)
        log.info("device %s enrolled (key %s)", device.id, keys.unlock_key_id)
        return JSONResponse(
            {
                "unlock_key_id": keys.unlock_key_id,
                "presence_key_id": keys.presence_key_id,
                "enrolled_at": keys.enrolled_at,
            },
            status_code=201,
        )

    @api_route(app, "/api/auth/challenge", AccessClass.SENSITIVE)
    async def challenge(request: Request, op: str) -> Response:
        device: Device = request.scope["state"]["device"]
        if op not in PRIVILEGED_OPERATIONS or verifier is None:
            return error_response(ErrorCode.INVALID_REQUEST)
        value = verifier.challenges.issue(device.id, op)
        return JSONResponse({"challenge": value, "operation": op, "expires_in": int(verifier.challenges.ttl)})
