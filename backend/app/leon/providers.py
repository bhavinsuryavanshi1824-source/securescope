"""The AI provider Leon talks to.

The abstraction is one method, ``complete``, so a different provider (a local
model, another hosted API) can be added without touching the conversation
service. The only adapter today speaks the OpenAI-compatible chat API, which
covers hosted providers and a local Ollama server (``/v1/chat/completions``).

A provider failure is reported as :class:`ProviderError` with a message that
is safe to log: it never contains the API key, the request or the provider's
response body.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Protocol, Sequence

import httpx

from .config import DEFAULT_MAX_OUTPUT_TOKENS, LeonConfig

ClientFactory = Callable[[], httpx.Client]


class ProviderError(Exception):
    """The provider could not produce an answer."""


class ProviderRateLimited(ProviderError):
    """The provider refused the request because of its own rate limit."""


class LeonProvider(Protocol):
    """What the conversation service needs from an AI provider."""

    def complete(self, system_prompt: str, messages: Sequence[Mapping[str, str]]) -> str:
        """Return the assistant's reply to ``messages`` under ``system_prompt``."""
        ...


class OpenAICompatibleProvider:
    """An OpenAI-compatible ``/chat/completions`` endpoint."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout_seconds: float = 30.0,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        client_factory: ClientFactory | None = None,
    ):
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_output_tokens = max_output_tokens
        # Injectable so the tests can answer without a network.
        self._client_factory = client_factory or (lambda: httpx.Client(timeout=self._timeout))

    def complete(self, system_prompt: str, messages: Sequence[Mapping[str, str]]) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "temperature": 0.2,
            "max_tokens": self._max_output_tokens,
            "stream": False,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            with self._client_factory() as client:
                response = client.post(self._url, json=payload, headers=headers)
        except httpx.RequestError as exc:
            raise ProviderError("The AI provider could not be reached.") from exc

        if response.status_code == 429:
            # The provider's own limit (a free tier's requests per minute, for
            # example). It is reported separately so the user is told to wait.
            raise ProviderRateLimited("The AI provider is limiting requests.")
        if response.status_code != 200:
            # The body can echo the request or the key, so only the status is kept.
            raise ProviderError(f"The AI provider answered with status {response.status_code}.")

        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderError("The AI provider returned an unexpected response.") from exc

        text = content.strip() if isinstance(content, str) else ""
        if not text:
            raise ProviderError("The AI provider returned an empty answer.")
        return text


def build_provider(config: LeonConfig) -> LeonProvider:
    """Return the provider described by ``config``.

    Raises :class:`ProviderError` when Leon is not configured; callers check
    ``config.configured`` first and answer with the setup message.
    """
    if not config.configured:
        raise ProviderError(config.setup_message or "Leon AI is not configured.")
    return OpenAICompatibleProvider(
        base_url=config.api_base_url,
        model=config.model,
        api_key=config.api_key,
        timeout_seconds=config.timeout_seconds,
        max_output_tokens=config.max_output_tokens,
    )
