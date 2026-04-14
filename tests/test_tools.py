"""Tool wrappers: they must always return a dict, never raise."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

from googleapiclient.errors import HttpError

from glpi_mcp_gmail.application.use_cases import (
    FetchLatestUnreadUseCase,
    MarkAsReadUseCase,
)
from glpi_mcp_gmail.infrastructure.gmail.oauth import OAuthNotInitializedError
from glpi_mcp_gmail.tools.fetch_latest_unread import build_fetch_latest_unread
from glpi_mcp_gmail.tools.mark_as_read import build_mark_as_read
from tests.conftest import FakeGmail, InMemoryStorage, make_attachment


class _ExplodingGmail(FakeGmail):
    def __init__(self, exc: BaseException) -> None:
        super().__init__()
        self._exc = exc

    async def get_oldest_unread(self):
        raise self._exc

    async def mark_as_read(self, email_id: str) -> bool:
        raise self._exc


def _http_error(status: int) -> HttpError:
    resp = Mock()
    resp.status = status
    resp.reason = "err"
    return HttpError(resp=resp, content=b"{}")


class TestFetchLatestUnreadTool:
    async def test_success_returns_plain_dict(self, tmp_path: Path, sample_email):
        gmail = FakeGmail(
            oldest=sample_email,
            attachments=[make_attachment("a1", "c.pdf")],
            content_by_id={"a1": b"x"},
        )
        uc = FetchLatestUnreadUseCase(
            gmail=gmail,
            storage=InMemoryStorage(),
            allowed_extensions=["pdf"],
            destination_folder=tmp_path,
        )
        tool = build_fetch_latest_unread(uc)

        result = await tool()

        assert "error" not in result
        assert result["email"]["email_id"] == "msg-123"
        assert result["attachments_rejected_count"] == 0
        assert len(result["attachments_downloaded"]) == 1

    async def test_no_unread_returns_null_email_not_error(self, tmp_path: Path):
        """``email: null`` is the signal for an empty inbox — not an error payload."""
        uc = FetchLatestUnreadUseCase(
            gmail=FakeGmail(oldest=None),
            storage=InMemoryStorage(),
            allowed_extensions=["pdf"],
            destination_folder=tmp_path,
        )
        tool = build_fetch_latest_unread(uc)

        result = await tool()

        assert "error" not in result
        assert result["email"] is None

    async def test_oauth_not_initialized_mapped_to_error_code(self, tmp_path: Path):
        uc = FetchLatestUnreadUseCase(
            gmail=_ExplodingGmail(OAuthNotInitializedError("missing token.json")),
            storage=InMemoryStorage(),
            allowed_extensions=["pdf"],
            destination_folder=tmp_path,
        )
        tool = build_fetch_latest_unread(uc)

        result = await tool()

        assert result["error"]["code"] == "oauth_not_initialized"

    async def test_http_403_mapped_to_gmail_auth_error(self, tmp_path: Path):
        uc = FetchLatestUnreadUseCase(
            gmail=_ExplodingGmail(_http_error(403)),
            storage=InMemoryStorage(),
            allowed_extensions=["pdf"],
            destination_folder=tmp_path,
        )
        tool = build_fetch_latest_unread(uc)

        result = await tool()

        assert result["error"]["code"] == "gmail_auth_error"

    async def test_unexpected_exception_mapped_to_internal_error(
        self, tmp_path: Path
    ):
        uc = FetchLatestUnreadUseCase(
            gmail=_ExplodingGmail(RuntimeError("boom")),
            storage=InMemoryStorage(),
            allowed_extensions=["pdf"],
            destination_folder=tmp_path,
        )
        tool = build_fetch_latest_unread(uc)

        result = await tool()

        assert result["error"]["code"] == "internal_error"


class TestMarkAsReadTool:
    async def test_success_returns_plain_dict(self):
        gmail = FakeGmail()
        tool = build_mark_as_read(MarkAsReadUseCase(gmail=gmail))

        result = await tool("msg-42")

        assert result == {"email_id": "msg-42", "success": True}
        assert gmail.mark_as_read_calls == ["msg-42"]

    async def test_oauth_error_mapped_and_email_id_preserved(self):
        tool = build_mark_as_read(
            MarkAsReadUseCase(
                gmail=_ExplodingGmail(OAuthNotInitializedError("no token"))
            )
        )

        result = await tool("msg-42")

        assert result["error"]["code"] == "oauth_not_initialized"
        # email_id echoed so the caller can still correlate the failure.
        assert result["email_id"] == "msg-42"

    async def test_generic_failure_does_not_raise(self):
        tool = build_mark_as_read(
            MarkAsReadUseCase(gmail=_ExplodingGmail(ValueError("odd")))
        )

        # Assertion: no exception escapes the wrapper.
        result = await tool("msg-42")
        assert "error" in result
