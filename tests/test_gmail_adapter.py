"""GmailApiAdapter — focus on the logic we control.

We don't test the Google client itself (its behavior is external). We test:
  - helpers (``_iter_parts``, ``_header``)
  - FIFO pagination in ``_get_oldest_unread_sync`` — the design claim is that
    the oldest unread is the last item of the last page
  - base64 URL-safe decoding in ``_download_attachment_sync``
  - body shape passed to ``messages.modify`` in ``_mark_as_read_sync``

The Gmail service is mocked with a small hand-rolled double that mirrors the
builder pattern (``.users().messages().list(...).execute()``).
"""

from __future__ import annotations

import base64
from typing import Any
from unittest.mock import patch

from glpi_mcp_gmail.infrastructure.gmail.client import (
    GmailApiAdapter,
    _header,
    _iter_parts,
)

# ---- Helpers --------------------------------------------------------------


class _Call:
    """Captures one API call and returns a canned response from ``.execute()``.

    The Google client uses a double-call idiom: ``x.list(...).execute()``.
    This double lets us record the kwargs passed to ``list``/``get``/``modify``
    while returning a prepared response from ``.execute()``.
    """

    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def __call__(self, **kwargs: Any) -> _Call:
        self.kwargs = kwargs
        return self

    def execute(self) -> Any:
        return self.response


class _MessagesApi:
    """Fake for ``service.users().messages()`` with scripted list responses."""

    def __init__(
        self,
        list_responses: list[dict],
        get_response: dict | None = None,
        attachment_response: dict | None = None,
    ) -> None:
        self._list_responses = list(list_responses)
        self._get_response = get_response or {}
        self._attachment_response = attachment_response or {}
        self.list_calls: list[dict] = []
        self.modify_calls: list[dict] = []

    # messages.list — one response per call, in order
    def list(self, **kwargs: Any) -> _Call:
        self.list_calls.append(kwargs)
        resp = self._list_responses.pop(0) if self._list_responses else {}
        return _Call(resp)

    def get(self, **kwargs: Any) -> _Call:
        return _Call(self._get_response)

    def modify(self, **kwargs: Any) -> _Call:
        self.modify_calls.append(kwargs)
        return _Call({})

    def attachments(self) -> _AttachmentsApi:
        return _AttachmentsApi(self._attachment_response)


class _AttachmentsApi:
    def __init__(self, response: dict) -> None:
        self._response = response

    def get(self, **kwargs: Any) -> _Call:
        return _Call(self._response)


class _Service:
    """Top-level fake for the object returned by ``build('gmail', 'v1', ...)``."""

    def __init__(self, messages_api: _MessagesApi) -> None:
        self._messages_api = messages_api

    def users(self) -> _Service:
        return self

    def messages(self) -> _MessagesApi:
        return self._messages_api


def _adapter_with(messages_api: _MessagesApi) -> GmailApiAdapter:
    """Patch ``build`` so the adapter receives our fake service."""
    with patch(
        "glpi_mcp_gmail.infrastructure.gmail.client.build",
        return_value=_Service(messages_api),
    ):
        return GmailApiAdapter(credentials=object())  # type: ignore[arg-type]


# ---- Pure helper tests ----------------------------------------------------


class TestIterParts:
    def test_walks_nested_parts_depth_first(self):
        tree = [
            {"filename": "a"},
            {
                "parts": [
                    {"filename": "b"},
                    {"parts": [{"filename": "c"}]},
                ]
            },
        ]
        names = [p["filename"] for p in _iter_parts(tree)]
        assert names == ["a", "b", "c"]

    def test_handles_none_and_empty(self):
        assert list(_iter_parts(None)) == []
        assert list(_iter_parts([])) == []


class TestHeader:
    def test_case_insensitive_match(self):
        headers = [{"name": "Subject", "value": "Hola"}]
        assert _header(headers, "subject") == "Hola"

    def test_missing_header_returns_empty_string(self):
        assert _header([], "From") == ""


# ---- Sync implementation tests --------------------------------------------


class TestGetOldestUnread:
    def test_returns_none_when_inbox_empty(self):
        api = _MessagesApi(list_responses=[{"messages": []}])
        adapter = _adapter_with(api)

        assert adapter._get_oldest_unread_sync() is None

    def test_picks_last_item_of_last_page(self):
        """Gmail returns newest-first. Paginate to the last page, then the
        last item on that page is the oldest — no per-message fetch needed."""
        page1 = {
            "messages": [{"id": "newest"}, {"id": "m2"}],
            "nextPageToken": "t1",
        }
        page2 = {"messages": [{"id": "m3"}, {"id": "oldest"}]}
        get_response = {
            "id": "oldest",
            "threadId": "thr-1",
            "internalDate": "1700000000000",
            "payload": {
                "headers": [
                    {"name": "Subject", "value": "Oldest subject"},
                    {"name": "From", "value": "sender@example.com"},
                ]
            },
        }
        api = _MessagesApi(
            list_responses=[page1, page2], get_response=get_response
        )
        adapter = _adapter_with(api)

        summary = adapter._get_oldest_unread_sync()

        assert summary is not None
        assert summary.email_id == "oldest"
        assert summary.thread_id == "thr-1"
        assert summary.subject == "Oldest subject"
        assert summary.sender == "sender@example.com"
        assert summary.received_at is not None
        # Both pages were fetched.
        assert len(api.list_calls) == 2
        assert api.list_calls[1].get("pageToken") == "t1"

    def test_handles_single_page(self):
        page = {"messages": [{"id": "newest"}, {"id": "oldest"}]}
        get_response = {
            "id": "oldest",
            "threadId": "thr",
            "payload": {"headers": []},
        }
        api = _MessagesApi(list_responses=[page], get_response=get_response)
        adapter = _adapter_with(api)

        summary = adapter._get_oldest_unread_sync()

        assert summary is not None
        assert summary.email_id == "oldest"
        assert len(api.list_calls) == 1


class TestListAttachments:
    def test_extracts_attachments_skipping_inline_body_parts(self):
        message = {
            "payload": {
                "parts": [
                    # Body part — no filename, no attachmentId
                    {"filename": "", "body": {"size": 10}},
                    # Attachment
                    {
                        "filename": "contract.pdf",
                        "mimeType": "application/pdf",
                        "body": {"attachmentId": "att-1", "size": 1024},
                    },
                    # Nested multipart with another attachment
                    {
                        "parts": [
                            {
                                "filename": "notes.docx",
                                "mimeType": "application/vnd.docx",
                                "body": {"attachmentId": "att-2", "size": 500},
                            }
                        ]
                    },
                ]
            }
        }
        api = _MessagesApi(list_responses=[], get_response=message)
        adapter = _adapter_with(api)

        out = adapter._list_attachments_sync("msg-1")

        assert [(a.attachment_id, a.filename, a.size_bytes) for a in out] == [
            ("att-1", "contract.pdf", 1024),
            ("att-2", "notes.docx", 500),
        ]

    def test_empty_payload_returns_empty_list(self):
        api = _MessagesApi(list_responses=[], get_response={"payload": {}})
        adapter = _adapter_with(api)

        assert adapter._list_attachments_sync("msg-1") == []


class TestDownloadAttachment:
    def test_decodes_url_safe_base64(self):
        payload = b"pdf bytes with / and + chars"
        encoded = base64.urlsafe_b64encode(payload).decode("ascii")
        api = _MessagesApi(
            list_responses=[],
            attachment_response={"data": encoded},
        )
        adapter = _adapter_with(api)

        out = adapter._download_attachment_sync("msg-1", "att-1")

        assert out == payload


class TestMarkAsRead:
    def test_removes_unread_label(self):
        api = _MessagesApi(list_responses=[])
        adapter = _adapter_with(api)

        ok = adapter._mark_as_read_sync("msg-1")

        assert ok is True
        assert len(api.modify_calls) == 1
        body = api.modify_calls[0]["body"]
        assert body == {"removeLabelIds": ["UNREAD"]}
        assert api.modify_calls[0]["id"] == "msg-1"


# ---- Async wiring ---------------------------------------------------------


class TestAsyncWiring:
    """Each async method must delegate to its sync counterpart via to_thread."""

    async def test_get_oldest_unread_awaits_sync(self):
        api = _MessagesApi(list_responses=[{"messages": []}])
        adapter = _adapter_with(api)

        assert await adapter.get_oldest_unread() is None

    async def test_mark_as_read_awaits_sync(self):
        api = _MessagesApi(list_responses=[])
        adapter = _adapter_with(api)

        assert await adapter.mark_as_read("msg-1") is True
