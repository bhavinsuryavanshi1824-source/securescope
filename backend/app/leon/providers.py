"""The AI provider Leon talks to.

The abstraction is one method, ``complete``, so a different provider (a local
model, another hosted API) can be added without touching the conversation
service. The only adapter today speaks the OpenAI-compatible chat API, which
covers hosted providers such as Groq and a local Ollama server
(``/v1/chat/completions``).

A provider failure is reported as :class:`ProviderError` with a message that
is safe to log: it never contains the API key, the request or the provider's
response body.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Protocol, Sequence

import httpx

from .config import DEFAULT_MAX_OUTPUT_TOKENS, LeonConfig

ClientFactory = Callable[[], httpx.Client]

# Groq's reasoning models think before they answer, and the reasoning tokens
# count towards the output limit. Left alone, Groq's default format ("raw")
# puts the reasoning inside <think> tags in the answer text. These two
# documented parameters are sent only to the two models for which Groq
# documents "reasoning_effort": the answer text then holds the final answer
# only, and a low effort keeps the answer within the output limit and within
# the tokens-per-minute cap of Groq's free plan.
GROQ_REASONING_BODY: dict[str, Any] = {"reasoning_format": "hidden", "reasoning_effort": "low"}
GROQ_REASONING_MODELS = frozenset({"openai/gpt-oss-120b", "openai/gpt-oss-20b"})


def groq_extra_body(config: LeonConfig) -> dict[str, Any] | None:
    """The Groq-only request parameters for ``config``, or ``None``.

    Groq documents ``reasoning_effort`` for GPT-OSS 20B and GPT-OSS 120B only;
    any other model keeps the plain OpenAI-compatible request.
    """
    if config.provider_terms == "groq" and config.model in GROQ_REASONING_MODELS:
        return dict(GROQ_REASONING_BODY)
    return None


class ProviderError(Exception):
    """The provider could not produce an answer."""


class ProviderRateLimited(ProviderError):
    """The provider refused the request because of its own rate limit."""


class ProviderUnavailable(ProviderError):
    """The provider could not be reached at all."""


class ProviderTimeout(ProviderError):
    """The provider was reached but did not answer in time."""


class ProviderModelNotFound(ProviderError):
    """The provider answered that it does not have the model that was asked for."""


def _says_the_model_is_missing(response: httpx.Response) -> bool:
    """Whether a failed answer says the model is not installed.

    Only the shape of the body is read, never its text: a provider's body can
    echo the request or the key, so nothing from it reaches a log or the user.
    Ollama answers a missing model with 404 and an error that names the model;
    an address that points at the wrong path answers 404 with something else.
    """
    if response.status_code != 404:
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    error = body.get("error") if isinstance(body, dict) else None
    message = error.get("message") if isinstance(error, dict) else error
    text = message.lower() if isinstance(message, str) else ""
    return "model" in text and "not found" in text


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
        extra_body: Mapping[str, Any] | None = None,
    ):
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._max_output_tokens = max_output_tokens
        # Provider-specific parameters, added to the standard request. Empty
        # for every provider that documents only the OpenAI fields.
        self._extra_body = dict(extra_body or {})
        # Injectable so the tests can answer without a network.
        self._client_factory = client_factory or (lambda: httpx.Client(timeout=self._timeout))

    def complete(self, system_prompt: str, messages: Sequence[Mapping[str, str]]) -> str:
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "temperature": 0.2,
            "max_tokens": self._max_output_tokens,
            "stream": False,
            **self._extra_body,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        try:
            with self._client_factory() as client:
                response = client.post(self._url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            # Nothing was answered: the connection, or the model, took too long.
            raise ProviderTimeout("The AI provider did not answer in time.") from exc
        except httpx.RequestError as exc:
            # Connection refused, name not resolved, connection reset: nothing
            # is listening at the address, or it cannot be reached from here.
            raise ProviderUnavailable("The AI provider could not be reached.") from exc

        if response.status_code == 429:
            # The provider's own limit (a free tier's requests per minute, for
            # example). It is reported separately so the user is told to wait.
            raise ProviderRateLimited("The AI provider is limiting requests.")
        if response.status_code != 200:
            # The body can echo the request or the key, so only the status is kept.
            status = f"The AI provider answered with status {response.status_code}."
            if _says_the_model_is_missing(response):
                raise ProviderModelNotFound(status)
            raise ProviderError(status)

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
        extra_body=groq_extra_body(config),
    )
