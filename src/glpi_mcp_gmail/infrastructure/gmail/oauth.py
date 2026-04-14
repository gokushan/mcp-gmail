"""OAuth 2.0 management for Gmail (Web Application credential type).

Responsibilities:
  - Load the persisted ``token.json`` and refresh it transparently via the
    saved refresh_token when the access_token expires.
  - Persist the refreshed credentials back to disk.

The one-time interactive flow (browser + authorization code exchange) lives
in ``scripts/bootstrap_oauth.py`` and runs outside the MCP server process.
At runtime the server only READS the token file produced by that bootstrap.
"""

from __future__ import annotations

import logging
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

logger = logging.getLogger(__name__)


class OAuthError(Exception):
    """Base class for OAuth-related errors."""


class OAuthNotInitializedError(OAuthError):
    """Raised when ``token.json`` does not exist yet.

    The operator must run ``scripts/bootstrap_oauth.py`` once to authorize
    the application and generate the refresh_token.
    """


class GoogleOAuthManager:
    """Loads and refreshes Gmail OAuth credentials from a JSON token file."""

    def __init__(
        self,
        client_secret_path: Path,
        token_path: Path,
        scope: str,
    ) -> None:
        self._client_secret_path = client_secret_path
        self._token_path = token_path
        self._scopes = [scope]

    def has_credentials(self) -> bool:
        """True if ``token.json`` already exists on disk."""
        return self._token_path.is_file()

    def load_credentials(self) -> Credentials:
        """Load credentials from ``token.json``, refreshing if expired.

        Raises:
            OAuthNotInitializedError: if ``token.json`` does not exist.
            OAuthError: if credentials cannot be refreshed (refresh_token
                revoked, scopes mismatch, etc.).
        """
        if not self.has_credentials():
            raise OAuthNotInitializedError(
                f"Token file not found at {self._token_path}. "
                f"Run scripts/bootstrap_oauth.py once to authorize."
            )

        try:
            creds = Credentials.from_authorized_user_file(
                str(self._token_path), self._scopes
            )
        except Exception as exc:  # malformed file, scope mismatch, etc.
            raise OAuthError(f"Failed to load token file: {exc}") from exc

        if creds.valid:
            logger.debug("OAuth credentials loaded from %s (valid)", self._token_path)
            return creds

        if creds.expired and creds.refresh_token:
            logger.info("OAuth access_token expired — refreshing")
            try:
                creds.refresh(Request())
            except Exception as exc:
                raise OAuthError(f"Failed to refresh token: {exc}") from exc
            self._persist(creds)
            return creds

        raise OAuthError(
            "Credentials are invalid and cannot be refreshed. "
            "Re-run scripts/bootstrap_oauth.py."
        )

    def _persist(self, creds: Credentials) -> None:
        """Atomically write credentials to disk with permissive-read perms."""
        self._token_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._token_path.with_suffix(self._token_path.suffix + ".tmp")
        tmp.write_text(creds.to_json())
        tmp.replace(self._token_path)
        try:
            self._token_path.chmod(0o600)
        except OSError:
            pass
        logger.debug("OAuth credentials persisted to %s", self._token_path)
