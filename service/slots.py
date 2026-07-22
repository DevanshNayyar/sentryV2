"""Fair per-user concurrency for the scan service.

Two caps under one lock: a global ceiling (excess → ``Busy`` → 503) and a per-principal cap
(excess → ``QuotaExceeded`` → 429) so one caller cannot starve others. Counters + a lock (not
semaphores) so the state is inspectable and the tests are deterministic without threads. The
per-user cap is checked first: a user at their quota is told 429 ("it's you") even if the
system has global room.
"""
from __future__ import annotations

import threading


class Busy(Exception):
    """Global capacity reached — retry shortly. Maps to 503."""


class QuotaExceeded(Exception):
    """This principal already holds its per-user cap. Maps to 429."""


class SlotManager:
    def __init__(self, global_cap: int, per_user_cap: int) -> None:
        self._global_cap = global_cap
        self._per_user_cap = per_user_cap
        self._lock = threading.Lock()
        self._global = 0
        self._per_user: dict[str, int] = {}

    def acquire(self, principal_id: str) -> None:
        with self._lock:
            if self._per_user.get(principal_id, 0) >= self._per_user_cap:
                raise QuotaExceeded(f"you already have {self._per_user_cap} scan(s) running")
            if self._global >= self._global_cap:
                raise Busy(f"busy: {self._global_cap} scans already running, retry shortly")
            self._per_user[principal_id] = self._per_user.get(principal_id, 0) + 1
            self._global += 1

    def release(self, principal_id: str) -> None:
        with self._lock:
            n = self._per_user.get(principal_id, 0)
            if n <= 1:
                self._per_user.pop(principal_id, None)   # evict zeroed one-off users
            else:
                self._per_user[principal_id] = n - 1
            if self._global > 0:
                self._global -= 1
