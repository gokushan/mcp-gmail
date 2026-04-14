"""MCP tool: mark_as_read.

Removes the UNREAD label from a specific Gmail message.
Called by the orchestrator after attempting downstream processing.

Always returns a dict. On failure, the dict has an ``error: {code, message}``
field; on success, ``{email_id, success: true}``.
"""

import logging

from glpi_mcp_gmail.application.use_cases import MarkAsReadUseCase
from glpi_mcp_gmail.tools.errors import classify

logger = logging.getLogger(__name__)


def build_mark_as_read(use_case: MarkAsReadUseCase):
    """Return the MCP tool callable wired to the given use case."""

    async def mark_as_read(email_id: str) -> dict:
        """Mark a Gmail message as read.

        Args:
            email_id: Gmail message id previously returned by fetch_latest_unread.

        Returns:
            Success: {email_id, success: true}
            Failure: {error: {code, message}, email_id}
        """
        try:
            result = await use_case.execute(email_id)
        except Exception as exc:
            logger.exception("mark_as_read failed for email_id=%s", email_id)
            return {"error": classify(exc), "email_id": email_id}
        return result.model_dump(mode="json")

    return mark_as_read
