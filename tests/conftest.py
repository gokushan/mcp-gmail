"""Shared fixtures.

These are intentionally simple: in-memory fakes for the domain ports so the
use case tests run without touching Gmail, the network, or the filesystem
(except for ``tmp_path``, which pytest gives us).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from glpi_mcp_gmail.domain.models import AttachmentInfo, EmailSummary
from glpi_mcp_gmail.domain.ports import GmailPort, StoragePort


class FakeGmail(GmailPort):
    """In-memory GmailPort double.

    Configured per-test via attributes. Records calls so tests can assert on
    ordering (e.g. that ``mark_as_read`` was NOT called by the fetch use case).
    """

    def __init__(
        self,
        oldest: EmailSummary | None = None,
        attachments: list[AttachmentInfo] | None = None,
        content_by_id: dict[str, bytes] | None = None,
    ) -> None:
        self.oldest = oldest
        self.attachments = attachments or []
        self.content_by_id = content_by_id or {}
        self.mark_as_read_calls: list[str] = []
        self.downloaded_ids: list[str] = []

    async def get_oldest_unread(self) -> EmailSummary | None:
        return self.oldest

    async def list_attachments(self, email_id: str) -> list[AttachmentInfo]:
        return list(self.attachments)

    async def download_attachment(
        self, email_id: str, attachment: AttachmentInfo
    ) -> bytes:
        self.downloaded_ids.append(attachment.attachment_id)
        return self.content_by_id.get(attachment.attachment_id, b"")

    async def mark_as_read(self, email_id: str) -> bool:
        self.mark_as_read_calls.append(email_id)
        return True


class InMemoryStorage(StoragePort):
    """StoragePort double that writes to a dict instead of disk."""

    def __init__(self) -> None:
        self.saved: dict[Path, bytes] = {}
        self.folders_created: list[Path] = []

    def ensure_folder(self, folder: Path) -> None:
        self.folders_created.append(folder)

    def save(self, destination_folder: Path, filename: str, content: bytes) -> Path:
        target = destination_folder / filename
        self.saved[target] = content
        return target


@pytest.fixture
def fake_gmail() -> FakeGmail:
    return FakeGmail()


@pytest.fixture
def memory_storage() -> InMemoryStorage:
    return InMemoryStorage()


@pytest.fixture
def sample_email() -> EmailSummary:
    return EmailSummary(
        email_id="msg-123",
        thread_id="thr-9",
        subject="Contratos abril",
        sender="Proveedor <p@example.com>",
    )


def make_attachment(
    attachment_id: str, filename: str, size_bytes: int = 100
) -> AttachmentInfo:
    """Helper used across tests to build AttachmentInfo quickly."""
    return AttachmentInfo(
        attachment_id=attachment_id,
        filename=filename,
        mime_type="application/octet-stream",
        size_bytes=size_bytes,
    )
