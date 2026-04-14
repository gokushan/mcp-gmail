"""[Composition Root] Application Entry Point.

Wires ports to concrete adapters and registers MCP tools. PR 1 only ensured
the server starts and exposed the tool names. PR 2 adds OAuth loading: the
server tries to load credentials at startup; if ``token.json`` is missing
the server still starts (so mcp-client can do service discovery), but the
tools will fail clearly until the operator runs ``scripts/bootstrap_oauth.py``.
Concrete tool logic lands in PR 3.
"""

from __future__ import annotations

import logging

from fastmcp import FastMCP

from glpi_mcp_gmail.application.use_cases import (
    FetchLatestUnreadUseCase,
    MarkAsReadUseCase,
)
from glpi_mcp_gmail.config import settings
from glpi_mcp_gmail.domain.ports import GmailPort
from glpi_mcp_gmail.infrastructure.gmail.client import GmailApiAdapter
from glpi_mcp_gmail.infrastructure.gmail.oauth import (
    GoogleOAuthManager,
    OAuthError,
    OAuthNotInitializedError,
)
from glpi_mcp_gmail.infrastructure.storage.local_fs import LocalFileSystemStorage
from glpi_mcp_gmail.tools.fetch_latest_unread import build_fetch_latest_unread
from glpi_mcp_gmail.tools.mark_as_read import build_mark_as_read

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class _UninitializedGmailAdapter(GmailPort):
    """Placeholder that fails fast with a helpful message if used.

    Installed when OAuth credentials cannot be loaded at startup, so the MCP
    server can still boot and advertise its tools — but any actual call
    surfaces a clear "run bootstrap" error instead of a cryptic one later.
    """

    def __init__(self, reason: str) -> None:
        self._reason = reason

    def _fail(self) -> None:
        raise OAuthNotInitializedError(
            f"Gmail is not authorized: {self._reason}. "
            f"Run scripts/bootstrap_oauth.py once and restart the server."
        )

    async def get_oldest_unread(self):  # type: ignore[override]
        self._fail()

    async def list_attachments(self, email_id: str):  # type: ignore[override]
        self._fail()

    async def download_attachment(self, email_id, attachment):  # type: ignore[override]
        self._fail()

    async def mark_as_read(self, email_id: str):  # type: ignore[override]
        self._fail()


def _build_gmail_adapter() -> GmailPort:
    """Try to load OAuth credentials; fall back to a noisy placeholder."""
    oauth = GoogleOAuthManager(
        client_secret_path=settings.gmail_client_secret_path,
        token_path=settings.gmail_token_path,
        scope=settings.gmail_oauth_scope,
    )
    try:
        creds = oauth.load_credentials()
    except OAuthNotInitializedError as exc:
        logger.warning("Gmail OAuth not initialized: %s", exc)
        return _UninitializedGmailAdapter(str(exc))
    except OAuthError as exc:
        logger.error("Gmail OAuth failed to load: %s", exc)
        return _UninitializedGmailAdapter(str(exc))

    logger.info("Gmail OAuth credentials loaded successfully")
    return GmailApiAdapter(credentials=creds)


# --- Wire dependencies ---
gmail_adapter: GmailPort = _build_gmail_adapter()
storage_adapter = LocalFileSystemStorage()

fetch_use_case = FetchLatestUnreadUseCase(
    gmail=gmail_adapter,
    storage=storage_adapter,
    allowed_extensions=settings.allowed_extensions_list,
    destination_folder=settings.attachment_dest_folder,
)
mark_use_case = MarkAsReadUseCase(gmail=gmail_adapter)


# --- MCP server ---
mcp = FastMCP("GLPI MCP Gmail")

mcp.tool(name="fetch_latest_unread")(build_fetch_latest_unread(fetch_use_case))
mcp.tool(name="mark_as_read")(build_mark_as_read(mark_use_case))


def main() -> None:
    """Run server."""
    logger.info(
        "Starting mcp-gmail on %s:%s (transport=%s, account=%s)",
        settings.mcp_host,
        settings.mcp_port,
        settings.mcp_transport,
        settings.gmail_account,
    )
    mcp.run(
        transport=settings.mcp_transport,
        host=settings.mcp_host,
        port=settings.mcp_port,
    )


if __name__ == "__main__":
    main()
