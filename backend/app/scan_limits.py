"""Limits on how often, and how many, scans may be started.

The API is run as a single process (``docs/DEPLOYMENT.md``, section 8), so the
request counter and the process-wide scan counter live in memory here. The
per-user limit on active jobs is read from the ``jobs`` table instead, so it
also holds after a restart.

With more than one API instance:

* the request rate limit is counted per instance, so N instances accept up to
  N times the configured number of requests per window;
* the process-wide cap on running scans is per instance as well;
* the per-user cap on active jobs is shared through the database, but two
  instances can accept the last free slot at the same moment.

Making all three exact across instances needs a shared store (for example
Redis) or a database function; neither is used here.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque
from typing import Deque, Optional

# Scan requests a single user may send per window.
SCAN_RATE_LIMIT = 10
SCAN_RATE_WINDOW_SECONDS = 60

# Jobs a single user may have queued or running at the same time.
MAX_ACTIVE_SCANS_PER_USER = 2

# Scans this process runs at the same time, across all users. Each real scan
# is one Nmap process for up to 90 seconds, so this keeps the API responsive.
MAX_ACTIVE_SCANS_TOTAL = 8

# Users the request counter remembers. The least recently seen user is dropped
# beyond this, so the counter cannot grow without bound.
_MAX_TRACKED_USERS = 10_000

_lock = threading.Lock()
_requests: "OrderedDict[str, Deque[float]]" = OrderedDict()
_active_total = 0

# Serialises "count, then insert" for one user, so two requests that arrive
# together cannot both pass the per-user limit. A fixed set of locks keeps
# memory bounded; two users may share a lock, which only makes them wait for
# each other for a moment.
_USER_LOCKS = tuple(threading.Lock() for _ in range(64))


class RateLimitExceeded(Exception):
    """The user sent more scan requests than the window allows."""

    def __init__(self, retry_after: int):
        super().__init__(f"retry after {retry_after} seconds")
        self.retry_after = retry_after


def user_lock(user_id: str) -> threading.Lock:
    """Return the lock that serialises scan requests from ``user_id``."""
    return _USER_LOCKS[hash(user_id) % len(_USER_LOCKS)]


def check_rate_limit(user_id: str, now: Optional[float] = None) -> None:
    """Count one request from ``user_id``.

    Raises :class:`RateLimitExceeded` when the user has already sent
    ``SCAN_RATE_LIMIT`` requests in the last ``SCAN_RATE_WINDOW_SECONDS``.
    """
    moment = time.monotonic() if now is None else now
    with _lock:
        timestamps = _requests.get(user_id)
        if timestamps is None:
            timestamps = deque()
            _requests[user_id] = timestamps
        _requests.move_to_end(user_id)

        while timestamps and moment - timestamps[0] >= SCAN_RATE_WINDOW_SECONDS:
            timestamps.popleft()
        if len(timestamps) >= SCAN_RATE_LIMIT:
            waited = moment - timestamps[0]
            retry_after = max(1, math.ceil(SCAN_RATE_WINDOW_SECONDS - waited))
            raise RateLimitExceeded(retry_after)

        timestamps.append(moment)
        while len(_requests) > _MAX_TRACKED_USERS:
            _requests.popitem(last=False)


def reserve_slot() -> bool:
    """Take one of the process-wide scan slots; ``False`` when all are in use."""
    global _active_total
    with _lock:
        if _active_total >= MAX_ACTIVE_SCANS_TOTAL:
            return False
        _active_total += 1
        return True


def release_slot() -> None:
    """Give back a slot taken by :func:`reserve_slot`."""
    global _active_total
    with _lock:
        _active_total = max(0, _active_total - 1)


def active_total() -> int:
    """Return the number of scan slots currently taken in this process."""
    with _lock:
        return _active_total


def reset() -> None:
    """Forget every counter. Used by the tests."""
    global _active_total
    with _lock:
        _requests.clear()
        _active_total = 0
