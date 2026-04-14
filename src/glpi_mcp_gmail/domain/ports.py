"""Ports — abstract interfaces between domain/application and infrastructure."""

from abc import ABC, abstractmethod
from pathlib import Path

from glpi_mcp_gmail.domain.models import AttachmentInfo, EmailSummary


class GmailPort(ABC):
    """Read-side + label-modification interface against Gmail."""

    @abstractmethod
    async def get_oldest_unread(self) -> EmailSummary | None:
        """Return metadata of the oldest unread message, or None if inbox has none."""

    @abstractmethod
    async def list_attachments(self, email_id: str) -> list[AttachmentInfo]:
        """List attachment metadata (without downloading the bytes)."""

    @abstractmethod
    async def download_attachment(
        self, email_id: str, attachment: AttachmentInfo
    ) -> bytes:
        """Download the raw bytes of a specific attachment."""

    @abstractmethod
    async def mark_as_read(self, email_id: str) -> bool:
        """Remove the UNREAD label. Returns True on success."""


class StoragePort(ABC):
    """Local filesystem interface for persisting attachments."""

    @abstractmethod
    def save(self, destination_folder: Path, filename: str, content: bytes) -> Path:
        """Write `content` to destination_folder/filename and return the absolute path."""

    @abstractmethod
    def ensure_folder(self, folder: Path) -> None:
        """Create folder (and parents) if it does not exist."""
