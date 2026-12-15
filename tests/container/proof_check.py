"""Authentication checks inside the production container (ADR-0014; M1 acceptance A-12, A-15).

    docker exec -i aura python -I - < tests/container/proof_check.py

Uses the image's own Python, ``cryptography`` and CLI. A software P-256 key stands in for the Secure
Enclave keys (synthetic). Requires the container to run with ``AURA_PUBLIC_ORIGINS=https://aura.test``.
Prints no token, code or proof.
"""

import base64
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from aura_server.proofs import EPOCH_HEADER, b64url, canonical_string

BASE = "http://127.0.0.1:8000"
STATE = Path(os.environ["AURA_TOKENS_FILE"]).with_name("device-auth.json")
ORIGIN = "https://aura.test"


def cli(*args: str) -> str:
    return subprocess.run(  # noqa: S603 (fixed argv: this interpreter and the Aura CLI)
        [sys.executable, "-m", "aura_server.tokens", *args], check=True, capture_output=True, text=True
    ).stdout


def call(
    method: str, path: str, token: str, body: bytes = b"", proof: str | None = None
) -> tuple[int, dict[str, str], dict[str, Any]]:
    headers = {"Authorization": f"Bearer {token}", "Aura-Access-Context": "unlocked"}
    if body:
        headers["Content-Type"] = "application/json"
    if proof:
        headers["Aura-Proof"] = proof
    request = urllib.request.Request(BASE + path, data=body or None, method=method, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 (fixed local URL)
            return (
                response.status,
                {k.lower(): v for k, v in response.headers.items()},
                json.loads(response.read() or b"{}"),
            )
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, json.loads(err.read() or b"{}")


def der(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def proof(
    key: ec.EllipticCurvePrivateKey, device_id: str, epoch: str, method: str, target: str, body: bytes
) -> str:
    kid = hashlib.sha256(der(key)).hexdigest()[:32]
    ts, nonce = int(time.time()), b64url(secrets.token_bytes(16))
    text = canonical_string(
        origin=ORIGIN,
        method=method,
        target=target,
        body_hash=hashlib.sha256(body).hexdigest(),
        token_id=device_id,
        epoch=epoch,
        timestamp=ts,
        nonce=nonce,
    )
    signature = key.sign(text.encode(), ec.ECDSA(hashes.SHA256()))
    return f"v1;{kid};{epoch};{ts};{nonce};;{b64url(signature)}"


out = cli("issue", "ci-proof-device").splitlines()
device_id, token = out[0].split()[2], out[-1]
target = "/api/auth/challenge?op=delete_all"

status, headers, body = call("GET", target, token)
assert status == 403 and body["error"]["code"] == "enrollment_required", (status, body)
print("unenrolled token: sensitive route refused (enrollment_required)")

unlock, presence = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
code = cli("enroll", device_id).splitlines()[-1]
payload = json.dumps(
    {
        "code": code,
        "unlock_key": base64.b64encode(der(unlock)).decode(),
        "presence_key": base64.b64encode(der(presence)).decode(),
    }
).encode()
epoch = call("GET", "/api/session", token)[1][EPOCH_HEADER.lower()]
status, _, body = call(
    "POST",
    "/api/device/keys",
    token,
    payload,
    proof(unlock, device_id, epoch, "POST", "/api/device/keys", payload),
)
assert status == 201, (status, body)
print("enrollment with a CLI code: 201")

status, headers, body = call("GET", target, token)
assert status == 403 and body["error"]["code"] == "proof_required", (status, body)
print("enrolled token without proof: refused (proof_required)")

epoch = headers[EPOCH_HEADER.lower()]
signed = proof(unlock, device_id, epoch, "GET", target, b"")
status, _, body = call("GET", target, token, proof=signed)
assert status == 200 and len(body["challenge"]) == 22, (status, body)
status, _, body = call("GET", target, token, proof=signed)
assert status == 403 and body["error"]["code"] == "proof_invalid", (status, body)
print("valid proof accepted once; replay refused")

state = STATE.read_text(encoding="utf-8")
assert code not in state and token not in state
cli("revoke", device_id)
status, _, _ = call("GET", "/api/session", token)
assert status == 401
assert device_id not in STATE.read_text(encoding="utf-8")
print("revocation: token refused, enrolled keys deleted")
print("container proof check passed")
