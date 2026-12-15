"""Device proof keys, client classes and enrollment codes (ADR-0014 §2, §7).

Stored next to the tokens file in ``device-auth.json`` (mode 0600), **separately** from ``tokens.json``
so the M1 entry-gate token format is unchanged: existing paired devices keep working after the M1
upgrade (``general`` routes only until they are enrolled), and a rolled-back gate image still reads
its tokens file.

- **Enrollment codes** (CLI ``tokens enroll <device-id>``): 128 random bits from ``secrets``, shown
  once, stored as SHA-256, bound to one token id, valid 10 minutes, at most 5 attempts, **single use**.
  Checking and consuming a code is one read-modify-write under an exclusive file lock (``flock``), so
  two concurrent enrollments (or the CLI and the server) cannot both succeed.
- **Keys**: two P-256 public keys per device (SubjectPublicKeyInfo DER, base64): K_unlock and
  K_presence. A second enrollment of the same token is refused (409). Revocation deletes the token
  **and** this entry.
- **Client class**: ``ios`` (default; also for every token issued before M1) or ``browser``. A browser
  token can never enroll and never reach ``sensitive``/``admin`` routes (ADR-0014 §7).
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import load_der_public_key

CODE_BYTES = 16
CODE_TTL_SECONDS = 600
CODE_MAX_ATTEMPTS = 5
MAX_KEY_DER_BYTES = 512


class ClientClass(StrEnum):
    IOS = "ios"
    BROWSER = "browser"


class EnrollmentResult(StrEnum):
    ENROLLED = "enrolled"
    NO_CODE = "no_code"
    EXPIRED = "expired"
    WRONG_CODE = "wrong_code"
    TOO_MANY_ATTEMPTS = "too_many_attempts"
    ALREADY_ENROLLED = "already_enrolled"
    BROWSER = "browser"


@dataclass(frozen=True)
class EnrolledKeys:
    unlock_key_id: str
    presence_key_id: str
    unlock_key: ec.EllipticCurvePublicKey
    presence_key: ec.EllipticCurvePublicKey
    enrolled_at: str


def key_id(der: bytes) -> str:
    """Key fingerprint: first 128 bits of SHA-256 over the SubjectPublicKeyInfo DER, lower-case hex."""
    return hashlib.sha256(der).hexdigest()[:32]


def load_p256(der: bytes) -> ec.EllipticCurvePublicKey:
    if len(der) > MAX_KEY_DER_BYTES:
        raise ValueError("public key too large")
    key = load_der_public_key(der)
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("not a P-256 public key")
    return key


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def format_code(raw: bytes) -> str:
    text = base64.b32encode(raw).decode("ascii").rstrip("=")
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def _code_digest(code: str) -> str:
    return hashlib.sha256(normalize_code(code).encode("ascii")).hexdigest()


def _now_iso(now: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


@contextmanager
def file_lock(directory: Path) -> Iterator[None]:
    """Exclusive lock shared by the server and the CLI for every auth-file write."""
    directory.mkdir(parents=True, exist_ok=True)
    fd = os.open(directory / ".aura-auth.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def write_private_json(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


class DeviceAuthStore:
    """``{"devices": {device_id: {client, unlock_key, presence_key, …, enrollment}}}``."""

    def __init__(self, path: Path | None, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.clock = clock
        self._mtime: int | None = None
        self._data: dict[str, dict[str, Any]] = {}
        self._keys: dict[str, EnrolledKeys] = {}

    # --- reading (mtime-cached, like TokenStore) ---

    def _load(self) -> dict[str, dict[str, Any]]:
        if self.path is None:
            return {}
        try:
            mtime = self.path.stat().st_mtime_ns
        except FileNotFoundError:
            self._mtime, self._data, self._keys = None, {}, {}
            return {}
        if mtime != self._mtime:
            self._data = json.loads(self.path.read_text(encoding="utf-8")).get("devices", {})
            self._keys = {}
            self._mtime = mtime
        return self._data

    def client_class(self, device_id: str) -> ClientClass:
        entry = self._load().get(device_id, {})
        return ClientClass(entry.get("client", ClientClass.IOS.value))

    def keys(self, device_id: str) -> EnrolledKeys | None:
        data = self._load()
        if device_id in self._keys:
            return self._keys[device_id]
        entry = data.get(device_id, {})
        if "unlock_key" not in entry:
            return None
        keys = EnrolledKeys(
            unlock_key_id=entry["unlock_key_id"],
            presence_key_id=entry["presence_key_id"],
            unlock_key=load_p256(base64.b64decode(entry["unlock_key"])),
            presence_key=load_p256(base64.b64decode(entry["presence_key"])),
            enrolled_at=entry["enrolled_at"],
        )
        self._keys[device_id] = keys
        return keys

    # --- writing (always under the file lock, re-reading the file inside it) ---

    @contextmanager
    def _mutate(self) -> Iterator[dict[str, dict[str, Any]]]:
        if self.path is None:
            raise RuntimeError("AURA_TOKENS_FILE is not set")
        with file_lock(self.path.parent):
            try:
                data: dict[str, dict[str, Any]] = json.loads(self.path.read_text(encoding="utf-8")).get(
                    "devices", {}
                )
            except FileNotFoundError:
                data = {}
            yield data
            write_private_json(self.path, {"devices": data})
            self._mtime = None  # force a reload on next read

    def set_client_class(self, device_id: str, client: ClientClass) -> None:
        with self._mutate() as data:
            data.setdefault(device_id, {})["client"] = client.value

    def issue_code(self, device_id: str) -> str:
        """New single-use enrollment code for ``device_id``; replaces any earlier one."""
        if self.client_class(device_id) is ClientClass.BROWSER:
            raise ValueError("browser tokens cannot be enrolled")
        code = format_code(secrets.token_bytes(CODE_BYTES))
        with self._mutate() as data:
            entry = data.setdefault(device_id, {})
            if "unlock_key" in entry:
                raise ValueError("device is already enrolled; revoke and pair again to re-enroll")
            entry["enrollment"] = {
                "code_sha256": _code_digest(code),
                "expires_at": self.clock() + CODE_TTL_SECONDS,
                "attempts": 0,
            }
        return code

    def enroll(self, device_id: str, code: str, unlock_der: bytes, presence_der: bytes) -> EnrollmentResult:
        """Check and consume the code and store both keys, atomically (one locked read-modify-write)."""
        with self._mutate() as data:
            entry = data.setdefault(device_id, {})
            if entry.get("client") == ClientClass.BROWSER.value:
                return EnrollmentResult.BROWSER
            if "unlock_key" in entry:
                return EnrollmentResult.ALREADY_ENROLLED
            pending = entry.get("enrollment")
            if pending is None:
                return EnrollmentResult.NO_CODE
            if self.clock() > pending["expires_at"]:
                del entry["enrollment"]
                return EnrollmentResult.EXPIRED
            if pending["attempts"] >= CODE_MAX_ATTEMPTS:
                del entry["enrollment"]
                return EnrollmentResult.TOO_MANY_ATTEMPTS
            if not hmac.compare_digest(pending["code_sha256"], _code_digest(code)):
                pending["attempts"] += 1
                if pending["attempts"] >= CODE_MAX_ATTEMPTS:
                    del entry["enrollment"]
                return EnrollmentResult.WRONG_CODE
            del entry["enrollment"]  # single use: consumed before the keys are stored
            entry.update(
                unlock_key=base64.b64encode(unlock_der).decode("ascii"),
                presence_key=base64.b64encode(presence_der).decode("ascii"),
                unlock_key_id=key_id(unlock_der),
                presence_key_id=key_id(presence_der),
                enrolled_at=_now_iso(self.clock()),
            )
            return EnrollmentResult.ENROLLED

    def remove(self, device_id: str) -> None:
        with self._mutate() as data:
            data.pop(device_id, None)

    def summary(self, device_id: str) -> dict[str, Any]:
        entry = self._load().get(device_id, {})
        return {
            "client": entry.get("client", ClientClass.IOS.value),
            "unlock_key_id": entry.get("unlock_key_id"),
            "enrolled_at": entry.get("enrolled_at"),
            "code_pending": "enrollment" in entry,
        }
