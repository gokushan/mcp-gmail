"""Application-layer use cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from glpi_mcp_gmail.application.use_cases import (
    FetchLatestUnreadUseCase,
    MarkAsReadUseCase,
)
from tests.conftest import FakeGmail, InMemoryStorage, make_attachment

ALLOWED = ["pdf", "doc", "docx", "txt"]


def _make_fetch(
    gmail: FakeGmail,
    storage: InMemoryStorage,
    dest: Path,
    allowed: list[str] | None = None,
) -> FetchLatestUnreadUseCase:
    return FetchLatestUnreadUseCase(
        gmail=gmail,
        storage=storage,
        allowed_extensions=allowed if allowed is not None else ALLOWED,
        destination_folder=dest,
    )


class TestFetchLatestUnreadUseCase:
    async def test_returns_none_when_no_unread(self, memory_storage, tmp_path):
        gmail = FakeGmail(oldest=None)
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        result = await uc.execute()

        assert result.email is None
        assert result.attachments_downloaded == []
        assert result.attachments_rejected_count == 0

    async def test_does_not_mark_as_read(self, memory_storage, tmp_path, sample_email):
        """The use case must NEVER call mark_as_read — that is the caller's job,
        to be done only after downstream processing succeeds."""
        gmail = FakeGmail(oldest=sample_email)
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        await uc.execute()

        assert gmail.mark_as_read_calls == []

    async def test_downloads_only_allowed_extensions(
        self, memory_storage, tmp_path, sample_email
    ):
        attachments = [
            make_attachment("a1", "contract.pdf"),
            make_attachment("a2", "photo.jpg"),
            make_attachment("a3", "notes.docx"),
            make_attachment("a4", "virus.exe"),
        ]
        content = {
            "a1": b"pdf-bytes",
            "a3": b"docx-bytes",
        }
        gmail = FakeGmail(
            oldest=sample_email, attachments=attachments, content_by_id=content
        )
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        result = await uc.execute()

        assert [a.filename for a in result.attachments_downloaded] == [
            "contract.pdf",
            "notes.docx",
        ]
        assert result.attachments_rejected_count == 2
        # Bytes were persisted via the storage port for only allowed attachments.
        assert gmail.downloaded_ids == ["a1", "a3"]
        saved_names = {p.name for p in memory_storage.saved}
        assert saved_names == {"contract.pdf", "notes.docx"}

    async def test_allowed_extensions_are_case_insensitive(
        self, memory_storage, tmp_path, sample_email
    ):
        attachments = [make_attachment("a1", "REPORT.PDF")]
        gmail = FakeGmail(
            oldest=sample_email,
            attachments=attachments,
            content_by_id={"a1": b"x"},
        )
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        result = await uc.execute()

        assert len(result.attachments_downloaded) == 1
        assert result.attachments_rejected_count == 0

    async def test_ensures_destination_folder_via_storage_port(
        self, memory_storage, tmp_path, sample_email
    ):
        gmail = FakeGmail(oldest=sample_email)
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        await uc.execute()

        assert tmp_path in memory_storage.folders_created

    async def test_saved_path_is_attached_to_result(
        self, memory_storage, tmp_path, sample_email
    ):
        gmail = FakeGmail(
            oldest=sample_email,
            attachments=[make_attachment("a1", "a.pdf")],
            content_by_id={"a1": b"x"},
        )
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        result = await uc.execute()

        (downloaded,) = result.attachments_downloaded
        assert downloaded.saved_path == tmp_path / "a.pdf"

    async def test_email_without_attachments_returns_empty_list(
        self, memory_storage, tmp_path, sample_email
    ):
        gmail = FakeGmail(oldest=sample_email, attachments=[])
        uc = _make_fetch(gmail, memory_storage, tmp_path)

        result = await uc.execute()

        assert result.email is not None
        assert result.attachments_downloaded == []
        assert result.attachments_rejected_count == 0


class TestMarkAsReadUseCase:
    async def test_delegates_to_port(self):
        gmail = FakeGmail()
        uc = MarkAsReadUseCase(gmail=gmail)

        result = await uc.execute("msg-1")

        assert gmail.mark_as_read_calls == ["msg-1"]
        assert result.email_id == "msg-1"
        assert result.success is True

    async def test_propagates_port_failure(self):
        class FailingGmail(FakeGmail):
            async def mark_as_read(self, email_id: str) -> bool:
                raise RuntimeError("gmail down")

        uc = MarkAsReadUseCase(gmail=FailingGmail())

        with pytest.raises(RuntimeError, match="gmail down"):
            await uc.execute("msg-1")
