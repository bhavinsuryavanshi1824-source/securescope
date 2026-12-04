"""How often one user may ask Leon.

The API runs as a single process (``docs/DEPLOYMENT.md``, section 8), so the
counter lives in memory here, the same way ``backend.app.scan_limits`` counts
scan requests. With more than one API instance each instance counts its own.
"""

from __future__ import annotations

import math
import threading
import time
from collections import OrderedDict, deque
from typing import Deque, Optional

# Users the counter remembers. The least recently seen user is dropped beyond
# this, so the counter cannot grow without bound.
MAX_TRACKED_USERS = 10_000

_lock = threading.Lock()
_requests: "OrderedDict[str, Deque[float]]" = OrderedDict()


class RateLimitExceeded(Exception):
    """The user sent more Leon requests than the window allows."""

    def __init__(self, retry_after: int):
        super().__init__(f"retry after {retry_after} seconds")
        self.retry_after = retry_after


def check_rate_limit(
    user_id: str,
    limit: int,
    window_seconds: int,
    now: Optional[float] = None,
) -> None:
    """Count one request from ``user_id``.

    Raises :class:`RateLimitExceeded` when the user has already sent ``limit``
    requests in the last ``window_seconds``.
    """
    moment = time.monotonic() if now is None else now
    with _lock:
        timestamps = _requests.get(user_id)
        if timestamps is None:
            timestamps = deque()
            _requests[user_id] = timestamps
        _requests.move_to_end(user_id)

        while timestamps and moment - timestamps[0] >= window_seconds:
            timestamps.popleft()
        if len(timestamps) >= limit:
            waited = moment - timestamps[0]
            retry_after = max(1, math.ceil(window_seconds - waited))
            raise RateLimitExceeded(retry_after)

        timestamps.append(moment)
        while len(_requests) > MAX_TRACKED_USERS:
            _requests.popitem(last=False)


def reset() -> None:
    """Forget every counter. Used by the tests."""
    with _lock:
        _requests.clear()
