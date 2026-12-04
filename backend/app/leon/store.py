"""Conversations and data-sharing consent, kept in the API process.

Leon adds no table to the database, so nothing here changes the Supabase
schema. A conversation and a consent flag belong to exactly one user id, the
one taken from the verified access token, and are only ever looked up with
that id: a conversation cannot be read or continued by anybody else.

Everything is in memory and is lost when the API restarts. Consent then
returns to its default, which is off.
"""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List

# Messages kept per user. The oldest are dropped beyond this.
MAX_MESSAGES_PER_USER = 100
# Users remembered. The least recently active user is dropped beyond this.
MAX_TRACKED_USERS = 1000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class LeonMessage:
    id: str
    role: str
    content: str
    created_at: str
    # What the answer was based on ("securescope", "general", "no_consent",
    # "unavailable", "refusal", "scope"), for the user. None for a question.
    evidence: str | None = None
    scans: List[str] = field(default_factory=list)
    # True when the SecureScope summary behind the answer was cut short.
    truncated: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "role": self.role,
            "content": self.content,
            "created_at": self.created_at,
            "evidence": self.evidence,
            "scans": list(self.scans),
            "truncated": self.truncated,
        }


@dataclass
class _UserState:
    messages: List[LeonMessage] = field(default_factory=list)
    consent: bool = False


class LeonStore:
    """One conversation and one consent flag per user."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users: "OrderedDict[str, _UserState]" = OrderedDict()

    def _state(self, user_id: str) -> _UserState:
        state = self._users.get(user_id)
        if state is None:
            state = _UserState()
            self._users[user_id] = state
        self._users.move_to_end(user_id)
        while len(self._users) > MAX_TRACKED_USERS:
            self._users.popitem(last=False)
        return state

    def add(self, user_id: str, role: str, content: str, evidence: str | None = None,
            scans: List[str] | None = None, truncated: bool = False) -> LeonMessage:
        """Append a message to the user's conversation and return it."""
        message = LeonMessage(
            id=uuid.uuid4().hex,
            role=role,
            content=content,
            created_at=_now(),
            evidence=evidence,
            scans=list(scans or []),
            truncated=bool(truncated),
        )
        with self._lock:
            state = self._state(user_id)
            state.messages.append(message)
            del state.messages[:-MAX_MESSAGES_PER_USER]
        return message

    def messages(self, user_id: str) -> List[LeonMessage]:
        """Return the user's conversation, oldest first."""
        with self._lock:
            state = self._users.get(user_id)
            return list(state.messages) if state else []

    def history(self, user_id: str, limit: int) -> List[LeonMessage]:
        """Return the last ``limit`` messages of the user's conversation."""
        return self.messages(user_id)[-limit:] if limit > 0 else []

    def clear(self, user_id: str) -> None:
        """Forget the user's conversation. Consent is not changed."""
        with self._lock:
            state = self._users.get(user_id)
            if state is not None:
                state.messages.clear()

    def consent(self, user_id: str) -> bool:
        """Whether the user allows their scan data to be sent to the provider."""
        with self._lock:
            state = self._users.get(user_id)
            return state.consent if state else False

    def set_consent(self, user_id: str, consent: bool) -> bool:
        with self._lock:
            self._state(user_id).consent = bool(consent)
            return self._state(user_id).consent

    def reset(self) -> None:
        """Forget every conversation and consent flag. Used by the tests."""
        with self._lock:
            self._users.clear()


# The store the routes use.
store = LeonStore()
