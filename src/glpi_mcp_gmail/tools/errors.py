"""Error classification for MCP tool wrappers.

Tools in this project return a dict on every call (never raise). Known
failure modes are mapped to a stable ``error.code`` so mcp-client can
decide how to react (re-authorize, retry, surface to UI) without parsing
free-form strings.
"""

from __future__ import annotations

from typing import TypedDict

from googleapiclient.errors import HttpError

from glpi_mcp_gmail.infrastructure.gmail.oauth import (
    OAuthError,
    OAuthNotInitializedError,
)


class ErrorPayload(TypedDict):
    """Shape of the ``error`` field returned by tool wrappers on failure."""

    code: str
    message: str


def classify(exc: BaseException) -> ErrorPayload:
    """Map an exception to the stable ``{code, message}`` error shape."""
    if isinstance(exc, OAuthNotInitializedError):
        return {"code": "oauth_not_initialized", "message": str(exc)}
    if isinstance(exc, OAuthError):
        return {"code": "oauth_error", "message": str(exc)}
    if isinstance(exc, HttpError):
        status = getattr(getattr(exc, "resp", None), "status", None)
        code = "gmail_auth_error" if status in (401, 403) else "gmail_api_error"
        return {"code": code, "message": str(exc)}
    return {"code": "internal_error", "message": f"{type(exc).__name__}: {exc}"}
