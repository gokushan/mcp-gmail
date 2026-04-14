"""Use cases — orchestrate domain ports."""

from __future__ import annotations

from pathlib import Path

from glpi_mcp_gmail.domain.models import AttachmentInfo, FetchResult, MarkAsReadResult
from glpi_mcp_gmail.domain.ports import GmailPort, StoragePort


def _extension_of(filename: str) -> str:
    _, _, ext = filename.rpartition(".")
    return ext.lower() if ext and "." in filename else ""


class FetchLatestUnreadUseCase:
    """Read oldest unread email, download allowed attachments, leave it unread.

    The email is intentionally NOT marked as read here: the orchestrator (mcp-client)
    only marks it as read after the downstream GLPI processing has been attempted,
    so transient failures do not silently lose messages.
    """

    def __init__(
        self,
        gmail: GmailPort,
        storage: StoragePort,
        allowed_extensions: list[str],
        destination_folder: Path,
    ) -> None:
        self._gmail = gmail
        self._storage = storage
        self._allowed_extensions = {ext.lower().lstrip(".") for ext in allowed_extensions}
        self._destination_folder = destination_folder

    async def execute(self) -> FetchResult:
        email = await self._gmail.get_oldest_unread()
        if email is None:
            return FetchResult(email=None)

        attachments = await self._gmail.list_attachments(email.email_id)
        self._storage.ensure_folder(self._destination_folder)

        downloaded: list[AttachmentInfo] = []
        rejected = 0

        for att in attachments:
            if _extension_of(att.filename) not in self._allowed_extensions:
                rejected += 1
                continue
            content = await self._gmail.download_attachment(email.email_id, att)
            saved = self._storage.save(
                self._destination_folder, att.filename, content
            )
            downloaded.append(att.model_copy(update={"saved_path": saved}))

        return FetchResult(
            email=email,
            attachments_downloaded=downloaded,
            attachments_rejected_count=rejected,
        )


class MarkAsReadUseCase:
    """Remove the UNREAD label from a specific email."""

    def __init__(self, gmail: GmailPort) -> None:
        self._gmail = gmail

    async def execute(self, email_id: str) -> MarkAsReadResult:
        success = await self._gmail.mark_as_read(email_id)
        return MarkAsReadResult(email_id=email_id, success=success)
