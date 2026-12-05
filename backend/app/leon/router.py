"""The authenticated Leon routes, under ``/api/leon``.

Every route depends on ``get_current_user``: the request must carry a valid
Supabase access token, and the user id is the subject of that verified token.
No route accepts a user id from the client, and no route uses the service-role
key. ``/api`` is already forwarded to the API in development and production,
so no new proxy rule is needed.

The user allows two separate things, each with its own route, and both are off
until the user turns one on:

``PUT /consent/chat``
    their messages and the recent conversation may be sent to the provider.
    ``POST /chat`` answers ``403`` and makes no provider request without it.
``PUT /consent/data``
    a bounded summary of their SecureScope data may be sent with a question
    that is about that data.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict

from backend.app.auth import get_current_user

from . import limits, safety, service
from .config import LeonConfig, load_config
from .providers import (
    ProviderError,
    ProviderModelNotFound,
    ProviderRateLimited,
    ProviderTimeout,
    ProviderUnavailable,
    build_provider,
)
from .store import CONSENT_PURPOSES, store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/leon", tags=["leon"])

# What the user is told when the provider could not produce an answer. The
# provider's address is never named.
PROVIDER_FAILED_MESSAGE = "Leon could not get an answer from the AI provider. Please try again."


def provider_failure(config: LeonConfig, exc: ProviderError) -> tuple[str, str]:
    """The code and the wording for a provider failure.

    A local Ollama server is something the user runs and can fix, so it gets a
    message that says what to do. Every other provider keeps the one general
    message: its failures are for the operator, and the detail is in the log.
    The model is named for Ollama because the status route already shows it and
    ``ollama pull`` needs it.
    """
    if config.provider_terms != "ollama":
        return "leon_provider_failed", PROVIDER_FAILED_MESSAGE
    if isinstance(exc, ProviderUnavailable):
        return (
            "leon_provider_unavailable",
            "Leon could not reach Ollama. Make sure the Ollama application is running on "
            "the computer that hosts this API, then try again.",
        )
    if isinstance(exc, ProviderModelNotFound):
        return (
            "leon_provider_model_missing",
            f"Ollama does not have the model {config.model}. "
            f"Run: ollama pull {config.model} — then try again.",
        )
    if isinstance(exc, ProviderTimeout):
        return (
            "leon_provider_timeout",
            "Ollama did not answer in time. The model may still be loading, so wait a "
            "moment and try again.",
        )
    return (
        "leon_provider_failed",
        "Leon could not get an answer from Ollama. Check that Ollama is running, that "
        "ollama list shows the model, and that LEON_API_BASE_URL ends with /v1, then "
        "try again.",
    )


class ChatRequest(BaseModel):
    # Only the message is accepted. A user id, a scan id or anything else in
    # the body is refused, so ownership can never be claimed from the client.
    model_config = ConfigDict(extra="forbid")

    message: str


class ConsentRequest(BaseModel):
    # One purpose per request, named by the route. A body cannot name a
    # purpose, so one choice can never change the other.
    model_config = ConfigDict(extra="forbid")

    consent: bool


@router.get("/status")
def leon_status(current_user: dict = Depends(get_current_user)):
    """Whether Leon is configured, and what the caller has allowed.

    Never contains the API key or the provider address.
    """
    config = load_config()
    return {
        "configured": config.configured,
        "setup_message": config.setup_message,
        "provider": config.provider_label if config.configured else None,
        "model": config.model if config.configured else None,
        "external": config.external,
        # Which provider's data-handling terms the interface can describe
        # ("groq", "ollama" or null). Never the provider's address or key.
        "provider_terms": config.provider_terms if config.configured else None,
        # The two choices, each on its own. Both are off until the user turns
        # one on.
        "consent": store.consent(current_user["id"]).as_dict(),
        "limits": {
            "max_message_chars": config.max_message_chars,
            "max_history_messages": config.max_history_messages,
            # How much SecureScope data may be sent with one question.
            "max_context_chars": config.max_context_chars,
            "requests_per_minute": config.rate_limit,
            # How long the provider call may take, so the browser can wait
            # long enough to hear the API's own answer.
            "timeout_seconds": config.timeout_seconds,
        },
    }


@router.get("/conversation")
def leon_conversation(current_user: dict = Depends(get_current_user)):
    """The caller's conversation, oldest message first."""
    return {"messages": [message.as_dict() for message in store.messages(current_user["id"])]}


@router.delete("/conversation", status_code=204)
def leon_clear_conversation(current_user: dict = Depends(get_current_user)):
    """Forget the caller's conversation. Neither consent flag is changed."""
    store.clear(current_user["id"])
    return None


@router.put("/consent/{purpose}")
def leon_consent(
    purpose: str, body: ConsentRequest, current_user: dict = Depends(get_current_user)
):
    """Allow or stop one purpose for the caller. The other purpose is untouched.

    Returns both flags, so the interface shows what the server now holds.
    """
    if purpose not in CONSENT_PURPOSES:
        raise HTTPException(status_code=404, detail="There is no such consent purpose.")
    return store.set_consent(current_user["id"], purpose, body.consent).as_dict()


@router.post("/chat")
def leon_chat(body: ChatRequest, current_user: dict = Depends(get_current_user)):
    """Answer one message from the caller."""
    config = load_config()
    if not config.configured:
        raise HTTPException(status_code=503, detail=config.setup_message)

    # Without the user's permission to send their messages, nothing is sent,
    # read or stored. The request does not count towards the rate limit.
    if not store.consent(current_user["id"]).chat:
        raise HTTPException(status_code=403, detail=service.CHAT_CONSENT_MESSAGE)

    try:
        limits.check_rate_limit(
            current_user["id"], config.rate_limit, config.rate_window_seconds
        )
    except limits.RateLimitExceeded as exc:
        raise HTTPException(
            status_code=429,
            detail=(
                f"Too many Leon requests. Please wait {exc.retry_after} seconds "
                "before asking again."
            ),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc

    try:
        return service.reply(
            current_user["id"],
            current_user["token"],
            body.message,
            config=config,
            provider=build_provider(config),
            store=store,
        )
    except service.ChatConsentRequired as exc:
        # The service checks again right before it would call the provider.
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except safety.InvalidMessage as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ProviderRateLimited as exc:
        # The provider's own limit, for example the requests per minute of a
        # free tier. The user is told to wait; nothing is stored.
        logger.warning("Leon provider rate limit for user %s", current_user["id"])
        raise HTTPException(
            status_code=429,
            detail=(
                "The AI provider is limiting requests right now. "
                "Please wait a moment and try again."
            ),
        ) from exc
    except ProviderError as exc:
        # The provider's own wording could carry its address, key or the
        # request, so it stays in the log.
        logger.warning("Leon provider failure for user %s: %s", current_user["id"], exc)
        code, detail = provider_failure(config, exc)
        # The code lets the Leon page show this wording, and only this wording,
        # in place of its general "the backend could not complete the request".
        return JSONResponse(status_code=502, content={"detail": detail, "code": code})
