"""Request proofs (ADR-0014 §3, §5 and the rev. 2.1 freshness addendum).

Header (one line, ``;``-separated, 7 fields)::

    Aura-Proof: v1;<key-id>;<epoch>;<timestamp>;<nonce>;<challenge-id or empty>;<signature>

Canonical string (fields joined by ``\\n``, no trailing newline), signed with ECDSA P-256 / SHA-256,
signature DER, base64url without padding::

    aura-proof-v1
    <origin>                 https://host[:port], lower-case, one of AURA_PUBLIC_ORIGINS
    <METHOD>                 upper-case
    <path>[?<query>]         raw path as sent (percent-encoding preserved) and raw query
    <sha256(body) hex>       of the exact body bytes (of b"" for no body)
    <token id>               the server's device id, never the token
    <epoch>                  server-issued, see below
    <timestamp>              integer Unix seconds
    <nonce>                  16 random bytes, base64url without padding
    <challenge id>           for privileged operations, else empty

**Freshness (rev. 2.1, reconciles proof freshness with lease timing).** A signer-chosen timestamp
alone cannot bound when a proof is *used*: a compromised but unlocked client could pre-sign proofs
with future timestamps. So every proof also signs a **server epoch**: 16 random bytes issued every
``EPOCH_ROTATION`` seconds and accepted for at most ``EPOCH_VALIDITY`` seconds after issue. Future
epochs are unpredictable, so a proof is always used within ``EPOCH_VALIDITY`` of its signature, and
leases anchored to the epoch's issue time (``harness/leases.py``) cannot be extended by a renewal that
was signed earlier. Epochs live in memory: a restart invalidates every earlier proof.

Checks, in order: version and field syntax; key enrolled for this token (K_unlock or K_presence;
``admin`` requires K_presence); timestamp within ±30 s and not before process start; epoch known and
fresh; signature over the canonical string for one configured origin; nonce unused for this token
(registered only after the signature verified, under a lock, so two concurrent uses of the same proof
cannot both pass); for ``admin``: a single-use challenge for this token and operation, consumed.
Failures per device are rate-limited. Nothing here logs a proof, token or body.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from .device_auth import EnrolledKeys
from .errors import ErrorCode

PROOF_HEADER = "Aura-Proof"
EPOCH_HEADER = "Aura-Proof-Epoch"
VERSION = "v1"
CANONICAL_PREFIX = "aura-proof-v1"
TIMESTAMP_WINDOW = 30
EPOCH_ROTATION = 5.0
EPOCH_VALIDITY = 10.0
NONCE_TTL = 60.0
MAX_NONCES_PER_DEVICE = 4096
CHALLENGE_TTL = 60.0
MAX_CHALLENGES_PER_DEVICE = 16
FAILURES_PER_MINUTE = 20

_B64URL = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
_HEX = set("0123456789abcdef")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(text: str) -> bytes:
    if not text or set(text) - _B64URL:
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def body_sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def canonical_string(
    *,
    origin: str,
    method: str,
    target: str,
    body_hash: str,
    token_id: str,
    epoch: str,
    timestamp: int,
    nonce: str,
    challenge_id: str = "",
) -> str:
    return "\n".join(
        (
            CANONICAL_PREFIX,
            origin.lower(),
            method.upper(),
            target,
            body_hash,
            token_id,
            epoch,
            str(timestamp),
            nonce,
            challenge_id,
        )
    )


def request_target(raw_path: bytes, query_string: bytes) -> str:
    path = raw_path.decode("latin-1")
    query = query_string.decode("latin-1")
    return f"{path}?{query}" if query else path


@dataclass(frozen=True)
class ProofHeader:
    key_id: str
    epoch: str
    timestamp: int
    nonce: str
    challenge_id: str
    signature: bytes

    @classmethod
    def parse(cls, value: str) -> ProofHeader:
        parts = value.split(";")
        if len(parts) != 7 or parts[0] != VERSION:
            raise ValueError("bad proof header")
        _, kid, epoch, ts, nonce, challenge, sig = parts
        if len(kid) != 32 or set(kid) - _HEX:
            raise ValueError("bad key id")
        if not ts.isdigit() or len(ts) > 12:
            raise ValueError("bad timestamp")
        if len(b64url_decode(epoch)) != 16 or len(b64url_decode(nonce)) != 16:
            raise ValueError("bad epoch or nonce")
        if challenge and len(b64url_decode(challenge)) != 16:
            raise ValueError("bad challenge id")
        signature = b64url_decode(sig)
        if len(signature) > 80:
            raise ValueError("bad signature")
        return cls(kid, epoch, int(ts), nonce, challenge, signature)


class KeyKind(StrEnum):
    UNLOCK = "unlock"
    PRESENCE = "presence"


@dataclass(frozen=True)
class VerifiedProof:
    key_kind: KeyKind
    key_id: str
    epoch_issued_at: float
    origin: str
    challenge_id: str


class ProofError(Exception):
    def __init__(self, code: ErrorCode, reason: str) -> None:
        super().__init__(reason)
        self.code = code
        self.reason = reason


@dataclass
class EpochSource:
    """Rotating, unpredictable server values that every proof must sign (monotonic clock)."""

    rotation: float = EPOCH_ROTATION
    validity: float = EPOCH_VALIDITY
    clock: Callable[[], float] = time.monotonic
    _issued: deque[tuple[str, float]] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def current(self) -> str:
        with self._lock:
            now = self.clock()
            if not self._issued or now - self._issued[-1][1] >= self.rotation:
                self._issued.append((b64url(secrets.token_bytes(16)), now))
            while self._issued and now - self._issued[0][1] > self.validity:
                self._issued.popleft()
            return self._issued[-1][0]

    def issued_at(self, epoch: str) -> float | None:
        """Issue time of a still-valid epoch, else None."""
        with self._lock:
            now = self.clock()
            for value, issued in self._issued:
                if secrets.compare_digest(value, epoch) and now - issued <= self.validity:
                    return issued
            return None


@dataclass
class NonceCache:
    ttl: float = NONCE_TTL
    max_per_device: int = MAX_NONCES_PER_DEVICE
    clock: Callable[[], float] = time.monotonic
    _seen: dict[str, OrderedDict[str, float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def register(self, device_id: str, nonce: str) -> ErrorCode | None:
        """Atomically: None if the nonce was new (now recorded), else the refusal code."""
        with self._lock:
            now = self.clock()
            seen = self._seen.setdefault(device_id, OrderedDict())
            while seen and next(iter(seen.values())) <= now:
                seen.popitem(last=False)
            if nonce in seen:
                return ErrorCode.PROOF_INVALID
            if len(seen) >= self.max_per_device:
                return ErrorCode.RATE_LIMITED  # refuse rather than forget nonces
            seen[nonce] = now + self.ttl
            return None

    def forget_device(self, device_id: str) -> None:
        with self._lock:
            self._seen.pop(device_id, None)


@dataclass
class ChallengeStore:
    """Single-use challenges bound to a token and an operation name (ADR-0014 §5)."""

    ttl: float = CHALLENGE_TTL
    max_per_device: int = MAX_CHALLENGES_PER_DEVICE
    clock: Callable[[], float] = time.monotonic
    _pending: dict[str, OrderedDict[str, tuple[str, float]]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def issue(self, device_id: str, operation: str) -> str:
        with self._lock:
            pending = self._pending.setdefault(device_id, OrderedDict())
            self._expire(pending)
            while len(pending) >= self.max_per_device:
                pending.popitem(last=False)
            challenge = b64url(secrets.token_bytes(16))
            pending[challenge] = (operation, self.clock() + self.ttl)
            return challenge

    def consume(self, device_id: str, operation: str, challenge: str) -> bool:
        with self._lock:
            pending = self._pending.get(device_id)
            if not pending:
                return False
            self._expire(pending)
            entry = pending.get(challenge)
            if entry is None or entry[0] != operation:
                return False
            del pending[challenge]
            return True

    def forget_device(self, device_id: str) -> None:
        with self._lock:
            self._pending.pop(device_id, None)

    def _expire(self, pending: OrderedDict[str, tuple[str, float]]) -> None:
        now = self.clock()
        for key in [k for k, (_, expires) in pending.items() if expires <= now]:
            del pending[key]


@dataclass
class FailureLimiter:
    per_minute: int = FAILURES_PER_MINUTE
    clock: Callable[[], float] = time.monotonic
    _failures: dict[str, deque[float]] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def blocked(self, device_id: str) -> bool:
        with self._lock:
            hits = self._failures.get(device_id)
            if not hits:
                return False
            now = self.clock()
            while hits and hits[0] <= now - 60:
                hits.popleft()
            return len(hits) >= self.per_minute

    def record(self, device_id: str) -> None:
        with self._lock:
            self._failures.setdefault(device_id, deque()).append(self.clock())


def verify_signature(key: ec.EllipticCurvePublicKey, signature: bytes, message: str) -> bool:
    try:
        key.verify(signature, message.encode("utf-8"), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


@dataclass
class ProofVerifier:
    """Production verifier. Tests may inject a different verifier into ``create_app``; production code
    has no switch that accepts unproven requests (ADR-0014 §8)."""

    origins: tuple[str, ...]
    epochs: EpochSource = field(default_factory=EpochSource)
    nonces: NonceCache = field(default_factory=NonceCache)
    challenges: ChallengeStore = field(default_factory=ChallengeStore)
    failures: FailureLimiter = field(default_factory=FailureLimiter)
    wall_clock: Callable[[], float] = time.time
    started_at: float = field(default_factory=time.time)

    def current_epoch(self) -> str:
        return self.epochs.current()

    def verify(
        self,
        *,
        header: str | None,
        keys: EnrolledKeys | None,
        device_id: str,
        method: str,
        target: str,
        body: bytes,
        require_presence_for: str | None = None,
    ) -> VerifiedProof:
        """Raises ``ProofError``. ``require_presence_for`` names the privileged operation, if any."""
        if self.failures.blocked(device_id):
            raise ProofError(ErrorCode.RATE_LIMITED, "too many proof failures")
        try:
            return self._verify(header, keys, device_id, method, target, body, require_presence_for)
        except ProofError as err:
            if err.code not in (ErrorCode.PROOF_REQUIRED, ErrorCode.ENROLLMENT_REQUIRED):
                self.failures.record(device_id)
            raise

    def _verify(
        self,
        header: str | None,
        keys: EnrolledKeys | None,
        device_id: str,
        method: str,
        target: str,
        body: bytes,
        operation: str | None,
    ) -> VerifiedProof:
        if keys is None:
            raise ProofError(ErrorCode.ENROLLMENT_REQUIRED, "device not enrolled")
        if not header:
            raise ProofError(ErrorCode.PROOF_REQUIRED, "missing proof")
        try:
            proof = ProofHeader.parse(header)
        except ValueError:
            raise ProofError(ErrorCode.PROOF_INVALID, "malformed proof") from None
        if proof.key_id == keys.unlock_key_id:
            kind, key = KeyKind.UNLOCK, keys.unlock_key
        elif proof.key_id == keys.presence_key_id:
            kind, key = KeyKind.PRESENCE, keys.presence_key
        else:
            raise ProofError(ErrorCode.PROOF_INVALID, "unknown key")
        if operation is not None and (kind is not KeyKind.PRESENCE or not proof.challenge_id):
            raise ProofError(ErrorCode.PRESENCE_REQUIRED, "presence proof over a challenge required")
        now = self.wall_clock()
        if abs(proof.timestamp - now) > TIMESTAMP_WINDOW or proof.timestamp < int(self.started_at):
            raise ProofError(ErrorCode.PROOF_STALE, "timestamp outside the window")
        issued = self.epochs.issued_at(proof.epoch)
        if issued is None:
            raise ProofError(ErrorCode.PROOF_STALE, "unknown or expired epoch")
        return self.check_signature(proof, kind, key, issued, device_id, method, target, body, operation)

    def check_signature(
        self,
        proof: ProofHeader,
        kind: KeyKind,
        key: ec.EllipticCurvePublicKey,
        epoch_issued_at: float,
        device_id: str,
        method: str,
        target: str,
        body: bytes,
        operation: str | None,
    ) -> VerifiedProof:
        digest = body_sha256(body)
        origin = next(
            (
                o
                for o in self.origins
                if verify_signature(
                    key,
                    proof.signature,
                    canonical_string(
                        origin=o,
                        method=method,
                        target=target,
                        body_hash=digest,
                        token_id=device_id,
                        epoch=proof.epoch,
                        timestamp=proof.timestamp,
                        nonce=proof.nonce,
                        challenge_id=proof.challenge_id,
                    ),
                )
            ),
            None,
        )
        if origin is None:
            raise ProofError(ErrorCode.PROOF_INVALID, "signature does not verify")
        refusal = self.nonces.register(device_id, proof.nonce)
        if refusal is not None:
            raise ProofError(
                refusal, "nonce reused" if refusal is ErrorCode.PROOF_INVALID else "nonce cache full"
            )
        if operation is not None and not self.challenges.consume(device_id, operation, proof.challenge_id):
            raise ProofError(
                ErrorCode.PRESENCE_REQUIRED, "challenge unknown, used, expired or for another op"
            )
        return VerifiedProof(kind, proof.key_id, epoch_issued_at, origin, proof.challenge_id)

    def forget_device(self, device_id: str) -> None:
        self.nonces.forget_device(device_id)
        self.challenges.forget_device(device_id)


def normalize_origins(origins: Iterable[str]) -> tuple[str, ...]:
    result = []
    for origin in origins:
        origin = origin.strip().lower().rstrip("/")
        if not origin.startswith("https://") or "/" in origin.removeprefix("https://"):
            raise ValueError(f"public origin must be https://host[:port]: {origin!r}")
        result.append(origin)
    return tuple(result)
