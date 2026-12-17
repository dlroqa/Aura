"""Server-enforced stream leases (ADR-0014 §4, rev. 2.1 freshness addendum).

Each streamed turn holds a lease. A watcher task per turn — independent of the event stream, so a
stalled upstream that produces no events is still stopped — wakes at least every ``TICK`` seconds and:

- cancels the turn with ``unauthorized`` as soon as the device's token is revoked;
- cancels the turn with ``lease_expired`` when the lease is not renewed in time.

**Lease timing is anchored to server freshness, not to the request's arrival.** A start or renewal
proof signs a server epoch (``proofs.py``); the new expiry is ``min(now + LEASE, epoch_issued + LEASE)``.
Epochs are unpredictable, so a proof cannot be signed before its epoch was issued: a renewal that was
signed earlier and used later can never move the expiry beyond (time of the last signature + LEASE).
For a client that stops cooperating when the phone locks, the turn therefore ends at most
``LEASE + TICK`` seconds after the last signature the Secure Enclave allowed, i.e. after locking plus
the class-key grace period (≈ 10 s, Apple Platform Security; **UNVERIFIED on the owner's iPhone until
M1-9**). Renewals never shorten a lease.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from ..errors import ErrorCode
from .turns import ActiveTurn, EndedOutcome, TurnManager, ended_outcome

log = logging.getLogger("aura_server.leases")

LEASE_SECONDS = 20.0
TICK = 1.0
#: The native client renews this often; with epochs at most 10 s old this keeps ≥ 5 s of margin.
RENEW_INTERVAL = 5.0


@dataclass
class _Lease:
    turn: ActiveTurn
    expires_at: float
    task: asyncio.Task[None] | None = None


@dataclass
class LeaseManager:
    turns: TurnManager
    #: True while the device's token is valid (re-reads the token store: one ``stat`` per call).
    device_valid: Callable[[str], bool]
    clock: Callable[[], float] = time.monotonic
    lease: float = LEASE_SECONDS
    tick: float = TICK
    _leases: dict[str, _Lease] = field(default_factory=dict)

    def _expiry(self, anchor: float) -> float:
        return min(self.clock() + self.lease, anchor + self.lease)

    def attach(self, turn: ActiveTurn, anchor: float) -> float:
        """Starts the watcher for a new turn. ``anchor`` = issue time of the start proof's epoch."""
        lease = _Lease(turn, self._expiry(anchor))
        lease.task = asyncio.create_task(self._watch(lease), name=f"aura-lease-{turn.id}")
        self._leases[turn.id] = lease
        return lease.expires_at - self.clock()

    def renew(self, turn_id: str, anchor: float) -> float | None:
        """Extends a live lease; returns the remaining seconds. Returns None if the turn is not active,
        is already being cancelled, its terminal is committed (KI-043), or its lease has expired
        (KI-045): an expired lease is never renewed; the renewal stops the turn with ``lease_expired``
        itself, in the same synchronous step (an existing cancel reason is kept by ``ActiveTurn.cancel``)."""
        lease = self._leases.get(turn_id)
        if lease is None or lease.turn.done or lease.turn.cancel_code is not None:
            return None
        if self.clock() >= lease.expires_at:  # the watcher's own predicate, before the commit check:
            log.info("turn %s: lease expired (renewal refused)", turn_id)
            lease.turn.cancel(ErrorCode.LEASE_EXPIRED)  # after a commit this only records the expiry
            return None
        if lease.turn.committed_terminal is not None:  # KI-043: the outcome is irreversible
            return None
        lease.expires_at = max(lease.expires_at, self._expiry(anchor))
        return lease.expires_at - self.clock()

    def remaining(self, turn_id: str) -> float | None:
        lease = self._leases.get(turn_id)
        return None if lease is None else lease.expires_at - self.clock()

    def _device_still_valid(self, turn: ActiveTurn) -> bool:
        """The watcher's revocation check. An error reading the token store (R-2 item 9) is neither a
        confirmed revocation (``unauthorized`` makes the client delete its credential) nor a reason to
        stop watching: this tick's revocation check is skipped and expiry is still enforced below. The
        error never renews or extends a lease. Only the exception type is logged (a message may carry a
        file path)."""
        try:
            return self.device_valid(turn.device_id)
        except Exception as err:
            log.warning(
                "turn %s: device check failed (%s); lease expiry still enforced", turn.id, type(err).__name__
            )
            return True

    async def _watch(self, lease: _Lease) -> None:
        turn = lease.turn
        try:
            while not turn.done:
                if not self._device_still_valid(turn):
                    log.info("turn %s: device %s revoked, stopping", turn.id, turn.device_id)
                    self.turns.cancel_device(turn.device_id, ErrorCode.UNAUTHORIZED)
                    return
                now = self.clock()
                if now >= lease.expires_at:
                    log.info("turn %s: lease expired", turn.id)
                    turn.cancel(ErrorCode.LEASE_EXPIRED)
                    return
                await asyncio.sleep(min(self.tick, lease.expires_at - now))
        finally:
            self._leases.pop(turn.id, None)

    async def close(self) -> None:
        tasks = [lease.task for lease in self._leases.values() if lease.task is not None]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def refusal_for(turn: ActiveTurn, remaining: float | None) -> ErrorCode:
    """The answer to a refused renewal of the device's own **active** turn (KI-043, ADR-0014 §4 rev. 2.3).

    Security stops first: revoked → ``not_found`` (the middleware normally answers 401 before this);
    deadline reached or ``lease_expired`` → ``lease_expired`` (it outranks a user cancel). Then, only
    once the terminal is committed (irreversible), an allow-listed end → ``turn_ended``. Anything else,
    including a cancellation still in progress before the irreversible point → ``not_found``."""
    if turn.revoked or turn.cancel_code == ErrorCode.UNAUTHORIZED:
        return ErrorCode.NOT_FOUND
    if turn.cancel_code == ErrorCode.LEASE_EXPIRED or (remaining is not None and remaining <= 0):
        return ErrorCode.LEASE_EXPIRED
    if ended_outcome(turn, turn.committed_terminal) is EndedOutcome.ENDED:
        return ErrorCode.TURN_ENDED
    return ErrorCode.NOT_FOUND
