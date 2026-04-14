"""Gmail adapter — concrete implementation of GmailPort.

Uses the synchronous google-api-python-client wrapped in ``asyncio.to_thread``
so the event loop is never blocked by HTTP calls.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from glpi_mcp_gmail.domain.models import AttachmentInfo, EmailSummary
from glpi_mcp_gmail.domain.ports import GmailPort

_UNREAD_QUERY = "is:unread in:inbox"


def _iter_parts(parts: Iterable[dict] | None) -> Iterable[dict]:
    """Depth-first walk over a Gmail message payload tree."""
    for part in parts or []:
        if part.get("parts"):
            yield from _iter_parts(part["parts"])
        else:
            yield part


def _header(headers: list[dict], name: str) -> str:
    lower = name.lower()
    for h in headers or []:
        if h.get("name", "").lower() == lower:
            return h.get("value", "")
    return ""


class GmailApiAdapter(GmailPort):
    """Wraps the Google Gmail API client.

    Gmail's ``messages.list`` returns results newest-first. To find the oldest
    unread we paginate to the last page and take its last item — cheaper than
    fetching ``internalDate`` for every message.
    """

    def __init__(self, credentials: Credentials) -> None:
        # ``cache_discovery=False`` avoids noisy warnings and unneeded disk IO.
        self._service = build(
            "gmail", "v1", credentials=credentials, cache_discovery=False
        )

    # ---- GmailPort ---------------------------------------------------------

    async def get_oldest_unread(self) -> EmailSummary | None:
        return await asyncio.to_thread(self._get_oldest_unread_sync)

    async def list_attachments(self, email_id: str) -> list[AttachmentInfo]:
        return await asyncio.to_thread(self._list_attachments_sync, email_id)

    async def download_attachment(
        self, email_id: str, attachment: AttachmentInfo
    ) -> bytes:
        return await asyncio.to_thread(
            self._download_attachment_sync, email_id, attachment.attachment_id
        )

    async def mark_as_read(self, email_id: str) -> bool:
        return await asyncio.to_thread(self._mark_as_read_sync, email_id)

    # ---- Sync helpers ------------------------------------------------------

    def _get_oldest_unread_sync(self) -> EmailSummary | None:
        messages_api = self._service.users().messages()
        resp = messages_api.list(
            userId="me", q=_UNREAD_QUERY, maxResults=500
        ).execute()
        messages: list[dict] = resp.get("messages", []) or []
        next_token = resp.get("nextPageToken")
        while next_token:
            resp = messages_api.list(
                userId="me",
                q=_UNREAD_QUERY,
                maxResults=500,
                pageToken=next_token,
            ).execute()
            messages = resp.get("messages", []) or []
            next_token = resp.get("nextPageToken")

        if not messages:
            return None

        oldest_id = messages[-1]["id"]
        detail = messages_api.get(
            userId="me",
            id=oldest_id,
            format="metadata",
            metadataHeaders=["Subject", "From"],
        ).execute()

        headers = detail.get("payload", {}).get("headers", [])
        internal_ms = detail.get("internalDate")
        received_at = (
            datetime.fromtimestamp(int(internal_ms) / 1000, tz=timezone.utc)
            if internal_ms
            else None
        )

        return EmailSummary(
            email_id=detail["id"],
            thread_id=detail.get("threadId", ""),
            subject=_header(headers, "Subject"),
            sender=_header(headers, "From"),
            received_at=received_at,
        )

    def _list_attachments_sync(self, email_id: str) -> list[AttachmentInfo]:
        message = (
            self._service.users()
            .messages()
            .get(userId="me", id=email_id, format="full")
            .execute()
        )
        payload: dict[str, Any] = message.get("payload", {}) or {}
        roots = payload.get("parts") or [payload]

        out: list[AttachmentInfo] = []
        for part in _iter_parts(roots):
            filename = part.get("filename") or ""
            body = part.get("body") or {}
            attachment_id = body.get("attachmentId")
            if not filename or not attachment_id:
                continue
            out.append(
                AttachmentInfo(
                    attachment_id=attachment_id,
                    filename=filename,
                    mime_type=part.get("mimeType", "application/octet-stream"),
                    size_bytes=int(body.get("size") or 0),
                )
            )
        return out

    def _download_attachment_sync(self, email_id: str, attachment_id: str) -> bytes:
        resp = (
            self._service.users()
            .messages()
            .attachments()
            .get(userId="me", messageId=email_id, id=attachment_id)
            .execute()
        )
        data = resp.get("data", "")
        # Gmail returns attachment bytes in URL-safe base64.
        return base64.urlsafe_b64decode(data.encode("ascii"))

    def _mark_as_read_sync(self, email_id: str) -> bool:
        self._service.users().messages().modify(
            userId="me",
            id=email_id,
            body={"removeLabelIds": ["UNREAD"]},
        ).execute()
        return True
