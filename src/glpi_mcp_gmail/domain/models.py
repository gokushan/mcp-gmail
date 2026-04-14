"""Domain models — pure data shapes, no framework dependencies."""

from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, Field


class AttachmentInfo(BaseModel):
    """Metadata of a single email attachment."""

    attachment_id: str = Field(
        ...,
        description="Gmail-internal id needed to fetch the bytes (users.messages.attachments.get)",
    )
    filename: str = Field(..., description="Original filename of the attachment")
    mime_type: str = Field(..., description="MIME type declared by Gmail")
    size_bytes: int = Field(..., ge=0, description="Size in bytes")
    saved_path: Path | None = Field(
        default=None,
        description="Absolute path where the attachment was saved. None if not downloaded.",
    )


class EmailSummary(BaseModel):
    """Minimum metadata of a Gmail message processed by this server."""

    email_id: str = Field(..., description="Gmail message id")
    thread_id: str = Field(..., description="Gmail thread id")
    subject: str = Field(default="", description="Email subject header")
    sender: str = Field(default="", description="From header, raw")
    received_at: datetime | None = Field(
        default=None, description="Internal date reported by Gmail"
    )


class FetchResult(BaseModel):
    """Result of fetch_latest_unread use case."""

    email: EmailSummary | None = Field(
        default=None,
        description="None when there are no unread emails",
    )
    attachments_downloaded: list[AttachmentInfo] = Field(
        default_factory=list,
        description="Attachments saved to the destination folder",
    )
    attachments_rejected_count: int = Field(
        default=0,
        ge=0,
        description="Attachments ignored because their extension/mime was not allowed",
    )


class MarkAsReadResult(BaseModel):
    """Result of mark_as_read use case."""

    email_id: str
    success: bool
