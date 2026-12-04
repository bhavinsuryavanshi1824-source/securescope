"""Conversations and the two sharing choices, kept in the API process.

Leon adds no table to the database, so nothing here changes the Supabase
schema. A conversation and the two consent flags belong to exactly one user
id, the one taken from the verified access token, and are only ever looked
up with that id: a conversation cannot be read or continued by anybody else.

The two choices are separate on purpose:

``chat``
    Allows the user's messages, and the recent conversation, to be sent to
    the AI provider. Without it Leon makes no provider request at all.
``data``
    Allows a bounded summary of the user's SecureScope data to be sent with
    a question that is about that data. It only matters when ``chat`` is on.

Both are off until the user turns one on, and nothing but an explicit change
from the user for that one purpose ever writes them: asking a question,
clearing the conversation or another user's choices leave them as they are.

Conversations are kept in memory and are lost when the API restarts. Consent
is kept in memory too, so after a restart it is off again; while the process
runs it is never dropped.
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
# Users whose conversation is remembered. The least recently active user is
# dropped beyond this. Only messages are dropped: a user's choices are kept.
MAX_TRACKED_USERS = 1000

# The two purposes a user can allow, each on its own.
CONSENT_PURPOSES = ("chat", "data")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Consent:
    """What the user allows. Both purposes are off until the user turns one on."""

    chat: bool = False
    data: bool = False

    def as_dict(self) -> Dict[str, bool]:
        return {"chat": self.chat, "data": self.data}


# What a user who has never chosen anything allows: nothing.
NO_CONSENT = Consent()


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


class LeonStore:
    """One conversation and two consent flags per user."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._messages: "OrderedDict[str, List[LeonMessage]]" = OrderedDict()
        # Never evicted while the process runs. Forgetting a choice would turn
        # sharing off (or leave it on) without the user doing anything, so a
        # busy server must not be able to change what somebody allowed.
        self._consent: Dict[str, Consent] = {}

    def _history(self, user_id: str) -> List[LeonMessage]:
        """The user's message list, created and marked as recently used."""
        messages = self._messages.get(user_id)
        if messages is None:
            messages = []
            self._messages[user_id] = messages
        self._messages.move_to_end(user_id)
        while len(self._messages) > MAX_TRACKED_USERS:
            self._messages.popitem(last=False)
        return messages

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
            messages = self._history(user_id)
            messages.append(message)
            del messages[:-MAX_MESSAGES_PER_USER]
        return message

    def messages(self, user_id: str) -> List[LeonMessage]:
        """Return the user's conversation, oldest first."""
        with self._lock:
            messages = self._messages.get(user_id)
            return list(messages) if messages else []

    def history(self, user_id: str, limit: int) -> List[LeonMessage]:
        """Return the last ``limit`` messages of the user's conversation."""
        return self.messages(user_id)[-limit:] if limit > 0 else []

    def clear(self, user_id: str) -> None:
        """Forget the user's conversation. Neither consent flag is changed."""
        with self._lock:
            messages = self._messages.get(user_id)
            if messages is not None:
                messages.clear()

    def consent(self, user_id: str) -> Consent:
        """What this user allows. Both purposes are off until they choose."""
        with self._lock:
            return self._consent.get(user_id, NO_CONSENT)

    def set_consent(self, user_id: str, purpose: str, granted: bool) -> Consent:
        """Change one purpose and return both. The other purpose is untouched."""
        if purpose not in CONSENT_PURPOSES:
            raise ValueError(f"Unknown consent purpose: {purpose}")
        with self._lock:
            current = self._consent.get(user_id, NO_CONSENT)
            if purpose == "chat":
                updated = Consent(chat=bool(granted), data=current.data)
            else:
                updated = Consent(chat=current.chat, data=bool(granted))
            self._consent[user_id] = updated
            return updated

    def reset(self) -> None:
        """Forget every conversation and consent flag. Used by the tests."""
        with self._lock:
            self._messages.clear()
            self._consent.clear()


# The store the routes use.
store = LeonStore()
