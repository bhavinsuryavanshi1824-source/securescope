"""Caller-facing messages for failures whose cause must stay server-side.

The report and project endpoints answer with a fixed message and keep the
database's own wording, configuration detail and traceback in the server log
only. The status code is kept, so a caller can still tell "not found" from
"not authorized" from "try again".
"""

import logging

from fastapi import HTTPException

from .supabase_client import SupabaseError

logger = logging.getLogger(__name__)


def supabase_http_error(
    exc: SupabaseError,
    context: str,
    not_found: str = "Not found.",
) -> HTTPException:
    """Return the response for a failed Supabase call, without its message.

    A PostgREST message can name tables, columns and constraints, so it is
    logged and never returned.
    """
    logger.warning("%s failed (status %s): %s", context, exc.status_code, exc)

    if exc.status_code == 404:
        detail = not_found
    elif exc.status_code in (401, 403):
        detail = "Not authorized."
    elif exc.status_code < 500:
        detail = "The request could not be processed. Please try again."
    else:
        detail = "The service is temporarily unavailable. Please try again."
    return HTTPException(status_code=exc.status_code, detail=detail)
