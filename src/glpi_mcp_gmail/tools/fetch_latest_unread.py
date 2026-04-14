"""MCP tool: fetch_latest_unread.

Reads the oldest unread email from the configured Gmail account, saves allowed
attachments (pdf/doc/docx/txt) to the destination folder, and returns metadata.
The email is NOT marked as read here — the caller decides when to mark it,
after downstream processing has been attempted.

Always returns a dict. On failure, the dict has an ``error: {code, message}``
field; on success, the dict has the use case result fields. See ``errors.py``
for the list of error codes.
"""

import logging

from glpi_mcp_gmail.application.use_cases import FetchLatestUnreadUseCase
from glpi_mcp_gmail.tools.errors import classify

logger = logging.getLogger(__name__)


def build_fetch_latest_unread(use_case: FetchLatestUnreadUseCase):
    """Return the MCP tool callable wired to the given use case."""

    async def fetch_latest_unread() -> dict:
        """Fetch the oldest unread email and download allowed attachments.

        Returns:
            Success:
              {email: {...} | null, attachments_downloaded: [...],
               attachments_rejected_count: int}
            Failure:
              {error: {code, message}}
        """
        try:
            result = await use_case.execute()
        except Exception as exc:
            logger.exception("fetch_latest_unread failed")
            return {"error": classify(exc)}
        return result.model_dump(mode="json")

    return fetch_latest_unread
