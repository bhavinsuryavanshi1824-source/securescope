"""Leon AI settings, read from the backend environment.

Leon is off until it has an address and a model, so an API that has not been
configured for Leon never calls an AI provider and answers with a setup message
instead. ``LEON_PROVIDER`` says which provider that is:

``ollama``
    a local Ollama server. Its OpenAI-compatible address and a small model are
    used when ``LEON_API_BASE_URL`` and ``LEON_MODEL`` are not set, and no API
    key is needed.
``groq``
    Groq. ``LEON_API_BASE_URL`` and ``LEON_MODEL`` are required, as before.
``auto`` (the default, and the behaviour of earlier versions)
    the provider is worked out from the address.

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
# Tokens the model may generate for one answer. Reasoning models such as
# OpenAI's gpt-oss on Groq think before they answer and the thinking tokens
# count towards this limit, so it is set well above the length of a typical
# answer.
DEFAULT_MAX_OUTPUT_TOKENS = 4096
MAX_OUTPUT_TOKENS = 8192

# Hosts that are part of the deployment: what is sent to them does not leave it.
_LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "0.0.0.0", "host.docker.internal"})

# Providers whose data-handling terms SecureScope can describe to the user. The
# identifier is returned by the status route; the wording lives in the frontend.
_GROQ_HOSTS = frozenset({"api.groq.com"})

# What LEON_PROVIDER may say. "auto" is what an unset variable means.
PROVIDER_AUTO = "auto"
PROVIDER_GROQ = "groq"
PROVIDER_OLLAMA = "ollama"
PROVIDERS = frozenset({PROVIDER_AUTO, PROVIDER_GROQ, PROVIDER_OLLAMA})

# What Ollama needs when the operator sets nothing else: its local
# OpenAI-compatible address (the adapter adds /chat/completions) and a small
# model that runs on an ordinary computer. No key is sent.
OLLAMA_BASE_URL = "http://127.0.0.1:11434/v1"
OLLAMA_MODEL = "llama3.2:3b"
OLLAMA_LABEL = "Ollama (Local)"
GROQ_LABEL = "Groq"

NOT_CONFIGURED_MESSAGE = (
    "Leon AI is not configured. Set LEON_API_BASE_URL and LEON_MODEL in the backend "
    "environment (and LEON_API_KEY for a hosted provider), then restart the API. "
    "For a local Ollama model, set LEON_PROVIDER=ollama."
)
INVALID_BASE_URL_MESSAGE = (
    "Leon AI is not configured. LEON_API_BASE_URL must be an http:// or https:// address."
)
INVALID_PROVIDER_MESSAGE = (
    "Leon AI is not configured. LEON_PROVIDER must be auto, groq or ollama."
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
    # False when LEON_PROVIDER names something that is not a provider.
    provider_valid: bool
    # "groq" or "ollama" when the provider is one SecureScope can describe to
    # the user, otherwise None.
    provider_terms: str | None

    @property
    def configured(self) -> bool:
        return bool(
            self.provider_valid and self.api_base_url and self.model and self.base_url_valid
        )

    @property
    def setup_message(self) -> str | None:
        """Why Leon cannot answer, or ``None`` when it is configured."""
        if self.configured:
            return None
        if not self.provider_valid:
            return INVALID_PROVIDER_MESSAGE
        if self.api_base_url and not self.base_url_valid:
            return INVALID_BASE_URL_MESSAGE
        return NOT_CONFIGURED_MESSAGE


def load_config(env: Mapping[str, str] | None = None) -> LeonConfig:
    """Build the settings from ``env`` (the process environment by default)."""
    env = os.environ if env is None else env

    # Which provider the operator asked for. An unset variable keeps the
    # behaviour of earlier versions, so a working Groq setup stays working.
    requested = _text(env, "LEON_PROVIDER").lower() or PROVIDER_AUTO
    provider_valid = requested in PROVIDERS
    ollama = requested == PROVIDER_OLLAMA

    base_url = _text(env, "LEON_API_BASE_URL").rstrip("/")
    model = _text(env, "LEON_MODEL")
    if ollama:
        # Ollama's own address and a small model, unless the operator chose
        # others (another machine on the network, or a larger model).
        base_url = base_url or OLLAMA_BASE_URL
        model = model or OLLAMA_MODEL
    parsed = urlparse(base_url) if base_url else None
    valid = bool(parsed and parsed.scheme in {"http", "https"} and parsed.hostname)
    host = (parsed.hostname or "") if valid else ""

    # Whether data sent to the provider leaves the deployment. A local address
    # is inside it; LEON_EXTERNAL overrides the guess for anything else.
    override = _flag(env, "LEON_EXTERNAL")
    external = override if override is not None else host not in _LOCAL_HOSTS

    # Which provider's terms the interface can describe, and the name the user
    # is shown when the operator sets no label. The host is never named, so
    # the provider's address does not appear in the interface; a provider
    # SecureScope knows is named by default, so the disclosure shown before
    # anything is sent says who receives it.
    if ollama:
        terms, default_label = "ollama", OLLAMA_LABEL
    elif requested == PROVIDER_GROQ:
        terms, default_label = "groq", GROQ_LABEL
    elif host in _GROQ_HOSTS:
        terms, default_label = "groq", GROQ_LABEL
    elif host in _LOCAL_HOSTS:
        terms, default_label = None, "Local model"
    else:
        terms, default_label = None, "Hosted provider"

    label = _text(env, "LEON_PROVIDER_LABEL")
    if not label and valid:
        label = default_label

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
        provider_valid=provider_valid,
        provider_terms=terms,
    )
