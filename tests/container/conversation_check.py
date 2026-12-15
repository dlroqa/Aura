"""Conversation checks inside the production container (M1 acceptance A-2, A-5; ADR-0012, ADR-0013).

    docker exec -i aura python -I - phase1 < tests/container/conversation_check.py
    docker restart aura
    docker exec -i aura python -I - phase2 < tests/container/conversation_check.py

Phase 1 enrolls a software key (stand-in for the Secure Enclave keys), creates a conversation and
streams a turn from the fake provider with a synthetic canary in the message. Phase 2 (after a
restart) finds the history, deletes everything with a K_presence proof over a ``delete_all`` challenge
and checks that the canary is gone from the database file. State between the phases (token, software
keys) is kept in ``/data/ci-conversation-state.json`` — CI-only synthetic material on a CI volume.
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
ORIGIN = "https://aura.test"
DATA = Path(os.environ["AURA_TOKENS_FILE"]).parent
STATE = DATA / "ci-conversation-state.json"
CANARY = "AURA-CONTAINER-CONVERSATION-CANARY-3b9f"


def der(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )


def key_bytes(key: ec.EllipticCurvePrivateKey) -> str:
    raw = key.private_bytes(
        serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    return base64.b64encode(raw).decode()


def load_key(text: str) -> ec.EllipticCurvePrivateKey:
    key = serialization.load_der_private_key(base64.b64decode(text), password=None)
    assert isinstance(key, ec.EllipticCurvePrivateKey)
    return key


class Client:
    def __init__(self, token: str, device_id: str, unlock: Any, presence: Any) -> None:
        self.token, self.device_id, self.unlock, self.presence = token, device_id, unlock, presence
        self.epoch = ""

    def open(
        self, method: str, target: str, payload: Any = None, *, presence: bool = False, challenge: str = ""
    ) -> Any:
        if not self.epoch:
            self.refresh_epoch()
        body = b"" if payload is None else json.dumps(payload).encode()
        key = self.presence if presence else self.unlock
        ts, nonce = int(time.time()), b64url(secrets.token_bytes(16))
        text = canonical_string(
            origin=ORIGIN,
            method=method,
            target=target,
            body_hash=hashlib.sha256(body).hexdigest(),
            token_id=self.device_id,
            epoch=self.epoch,
            timestamp=ts,
            nonce=nonce,
            challenge_id=challenge,
        )
        signature = b64url(key.sign(text.encode(), ec.ECDSA(hashes.SHA256())))
        kid = hashlib.sha256(der(key)).hexdigest()[:32]
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Aura-Access-Context": "unlocked",
            "Aura-Proof": f"v1;{kid};{self.epoch};{ts};{nonce};{challenge};{signature}",
            "Content-Type": "application/json",
        }
        request = urllib.request.Request(BASE + target, data=body or None, method=method, headers=headers)  # noqa: S310
        try:
            response = urllib.request.urlopen(request, timeout=30)  # noqa: S310 (fixed local URL)
        except urllib.error.HTTPError as err:
            response = err
        epoch = response.headers.get(EPOCH_HEADER)
        if epoch:
            self.epoch = epoch
        return response

    def json(self, method: str, target: str, payload: Any = None, **kw: Any) -> tuple[int, Any]:
        response = self.open(method, target, payload, **kw)
        raw = response.read()
        return response.status if hasattr(response, "status") else response.code, json.loads(raw or b"null")

    def refresh_epoch(self) -> None:
        url = BASE + "/api/session"
        request = urllib.request.Request(url, headers={"Authorization": f"Bearer {self.token}"})  # noqa: S310
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
            self.epoch = response.headers[EPOCH_HEADER]


def cli(*args: str) -> str:
    return subprocess.run(  # noqa: S603 (fixed argv: this interpreter and the Aura CLI)
        [sys.executable, "-m", "aura_server.tokens", *args], check=True, capture_output=True, text=True
    ).stdout


def phase1() -> None:
    out = cli("issue", "ci-conversation-device").splitlines()
    device_id, token = out[0].split()[2], out[-1]
    unlock, presence = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    client = Client(token, device_id, unlock, presence)
    payload = {
        "code": cli("enroll", device_id).splitlines()[-1],
        "unlock_key": base64.b64encode(der(unlock)).decode(),
        "presence_key": base64.b64encode(der(presence)).decode(),
    }
    status, _ = client.json("POST", "/api/device/keys", payload)
    assert status == 201, status
    status, conversation = client.json("POST", "/api/conversations", {})
    assert status == 201, (status, conversation)
    cid = conversation["id"]
    response = client.open("POST", f"/api/conversations/{cid}/turns", {"text": f"synthetic {CANARY} " * 10})
    assert response.status == 200 and response.headers["Content-Type"].startswith("text/event-stream")
    events = []
    name = ""
    for raw in response:
        line = raw.decode().rstrip("\n")
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            events.append((name, json.loads(line[6:])))
    kinds = [n for n, _ in events]
    assert kinds[0] == "turn.started" and kinds[-1] == "turn.completed" and "delta" in kinds, kinds
    assert sum(k in ("turn.completed", "turn.failed") for k in kinds) == 1
    print(f"streamed turn: {kinds.count('delta')} deltas, one terminal event")
    STATE.write_text(
        json.dumps(
            {
                "token": token,
                "device_id": device_id,
                "cid": cid,
                "unlock": key_bytes(unlock),
                "presence": key_bytes(presence),
            }
        )
    )
    os.chmod(STATE, 0o600)
    assert CANARY.encode() in (DATA / "aura.db").read_bytes()
    print("phase 1 passed")


def phase2() -> None:
    state = json.loads(STATE.read_text())
    client = Client(
        state["token"], state["device_id"], load_key(state["unlock"]), load_key(state["presence"])
    )
    status, conversation = client.json("GET", f"/api/conversations/{state['cid']}")
    assert status == 200, status
    roles = [(m["role"], m["status"]) for m in conversation["messages"]]
    assert roles == [("user", "complete"), ("assistant", "complete")], roles
    print("history present after restart")
    status, body = client.json("DELETE", "/api/conversations")
    assert status == 403 and body["error"]["code"] == "presence_required", (status, body)
    status, body = client.json("GET", "/api/auth/challenge?op=delete_all")
    assert status == 200, (status, body)
    status, body = client.json("DELETE", "/api/conversations", presence=True, challenge=body["challenge"])
    assert status == 200 and body == {"deleted": 1}, (status, body)
    assert client.json("GET", "/api/conversations")[1] == {"conversations": []}
    assert CANARY.encode() not in (DATA / "aura.db").read_bytes(), "canary survived delete-all"
    STATE.unlink()
    print("delete all with presence proof: rows gone, canary absent from the database file")
    print("phase 2 passed")


{"phase1": phase1, "phase2": phase2}[sys.argv[1]]()
