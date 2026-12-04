"""Leon AI settings, read from the backend environment.

Leon is off until ``LEON_API_BASE_URL`` and ``LEON_MODEL`` are both set, so an
API that has not been configured for Leon never calls an AI provider and
answers with a setup message instead.

Only the provider label, the model name and whether the provider is outside
the deployment are ever shown to a user. ``LEON_API_KEY`` is read from the
environment, sent to the provider and never logged or returned.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urlparse

DEFAULT_TIMEOUT_SECONDS = 30.0
# The longest a provider call may take. The browser waits 20 seconds longer
# than the provider call, and the hosting proxy ends a request after 120
# seconds, so a call that is given up on is always reported by the API itself
# instead of the browser or the proxy giving up first.
MAX_TIMEOUT_SECONDS = 100.0
DEFAULT_MAX_MESSAGE_CHARS = 4000
DEFAULT_MAX_REQUEST_BYTES = 16 * 1024
DEFAULT_MAX_CONTEXT_CHARS = 6000
DEFAULT_MAX_HISTORY_MESSAGES = 12
DEFAULT_RATE_LIMIT = 20
DEFAULT_RATE_WINDOW_SECONDS = 60
# Tokens the model may generate for one answer. Gemini models think before
# they answer and the thinking tokens count towards this limit, so it is set
# well above the length of a typical answer.
DEFAULT_MAX_OUTPUT_TOKENS = 4096
MAX_OUTPUT_TOKENS = 8192

# Hosts that are part of the deployment: what is sent to them does not leave it.
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"})

# Providers whose data-handling terms SecureScope can describe to the user. The
# identifier is returned by the status route; the wording lives in the frontend.
_GEMINI_HOSTS = frozenset({"generativelanguage.googleapis.com"})

NOT_CONFIGURED_MESSAGE = (
    "Leon AI is not configured. Set LEON_API_BASE_URL and LEON_MODEL in the backend "
    "environment (and LEON_API_KEY for a hosted provider), then restart the API."
)
INVALID_BASE_URL_MESSAGE = (
    "Leon AI is not configured. LEON_API_BASE_URL must be an http:// or https:// address."
)

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}


def _text(env: Mapping[str, str], name: str) -> str:
    return (env.get(name) or "").strip()


def _int(env: Mapping[str, str], name: str, default: int, minimum: int, maximum: int) -> int:
    raw = _text(env, name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _float(env: Mapping[str, str], name: str, default: float, minimum: float, maximum: float) -> float:
    raw = _text(env, name)
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _flag(env: Mapping[str, str], name: str) -> bool | None:
    raw = _text(env, name).lower()
    if raw in _TRUE:
        return True
    if raw in _FALSE:
        return False
    return None


@dataclass(frozen=True)
class LeonConfig:
    api_base_url: str
    api_key: str
    model: str
    provider_label: str
    external: bool
    base_url_valid: bool
    timeout_seconds: float
    max_message_chars: int
    max_request_bytes: int
    max_context_chars: int
    max_history_messages: int
    max_output_tokens: int
    rate_limit: int
    rate_window_seconds: int
    # "gemini" when the provider is Google's Gemini API, otherwise None.
    provider_terms: str | None

    @property
    def configured(self) -> bool:
        return bool(self.api_base_url and self.model and self.base_url_valid)

    @property
    def setup_message(self) -> str | None:
        """Why Leon cannot answer, or ``None`` when it is configured."""
        if self.configured:
            return None
        if self.api_base_url and not self.base_url_valid:
            return INVALID_BASE_URL_MESSAGE
        return NOT_CONFIGURED_MESSAGE


def load_config(env: Mapping[str, str] | None = None) -> LeonConfig:
    """Build the settings from ``env`` (the process environment by default)."""
    env = os.environ if env is None else env

    base_url = _text(env, "LEON_API_BASE_URL").rstrip("/")
    model = _text(env, "LEON_MODEL")
    parsed = urlparse(base_url) if base_url else None
    valid = bool(parsed and parsed.scheme in {"http", "https"} and parsed.hostname)
    host = (parsed.hostname or "") if valid else ""

    # Whether data sent to the provider leaves the deployment. A local address
    # is inside it; LEON_EXTERNAL overrides the guess for anything else.
    override = _flag(env, "LEON_EXTERNAL")
    external = override if override is not None else host not in _LOCAL_HOSTS

    # What the user is shown. The host is not named unless the operator sets a
    # label, so the provider's address does not appear in the interface. The
    # Gemini API is named by default, so the disclosure shown before anything
    # is sent says who receives it without the operator having to set a label.
    label = _text(env, "LEON_PROVIDER_LABEL")
    if not label and valid:
        if host in _LOCAL_HOSTS:
            label = "Local model"
        elif host in _GEMINI_HOSTS:
            label = "Google Gemini"
        else:
            label = "Hosted provider"

    return LeonConfig(
        api_base_url=base_url,
        api_key=_text(env, "LEON_API_KEY"),
        model=model,
        provider_label=label,
        external=external,
        base_url_valid=valid,
        timeout_seconds=_float(
            env, "LEON_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS, 1.0, MAX_TIMEOUT_SECONDS
        ),
        max_message_chars=_int(env, "LEON_MAX_MESSAGE_CHARS", DEFAULT_MAX_MESSAGE_CHARS, 100, 20000),
        max_request_bytes=_int(env, "LEON_MAX_REQUEST_BYTES", DEFAULT_MAX_REQUEST_BYTES, 1024, 262144),
        max_context_chars=_int(env, "LEON_MAX_CONTEXT_CHARS", DEFAULT_MAX_CONTEXT_CHARS, 500, 50000),
        max_history_messages=_int(env, "LEON_MAX_HISTORY_MESSAGES", DEFAULT_MAX_HISTORY_MESSAGES, 0, 50),
        max_output_tokens=_int(
            env, "LEON_MAX_OUTPUT_TOKENS", DEFAULT_MAX_OUTPUT_TOKENS, 100, MAX_OUTPUT_TOKENS
        ),
        rate_limit=_int(env, "LEON_RATE_LIMIT_PER_MINUTE", DEFAULT_RATE_LIMIT, 1, 1000),
        rate_window_seconds=DEFAULT_RATE_WINDOW_SECONDS,
        provider_terms="gemini" if host in _GEMINI_HOSTS else None,
    )
