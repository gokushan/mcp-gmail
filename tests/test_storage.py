"""LocalFileSystemStorage adapter."""

from __future__ import annotations

from pathlib import Path

from glpi_mcp_gmail.infrastructure.storage.local_fs import LocalFileSystemStorage


class TestLocalFileSystemStorage:
    def test_save_writes_bytes_and_returns_absolute_path(self, tmp_path: Path):
        storage = LocalFileSystemStorage()
        dest = tmp_path / "inbox"

        path = storage.save(dest, "contract.pdf", b"hello")

        assert path.is_absolute()
        assert path.read_bytes() == b"hello"
        assert path.parent == dest.resolve()

    def test_save_creates_parent_folder_if_missing(self, tmp_path: Path):
        storage = LocalFileSystemStorage()
        dest = tmp_path / "deep" / "nested"

        storage.save(dest, "x.txt", b"1")

        assert dest.is_dir()

    def test_save_strips_path_components_from_filename(self, tmp_path: Path):
        """Mailers / malicious senders can smuggle path segments in filenames."""
        storage = LocalFileSystemStorage()

        path = storage.save(tmp_path, "../evil.pdf", b"x")

        assert path.parent == tmp_path.resolve()
        assert path.name == "evil.pdf"

    def test_save_unnamed_fallback_when_filename_is_empty(self, tmp_path: Path):
        storage = LocalFileSystemStorage()
        path = storage.save(tmp_path, "", b"data")
        assert path.name == "unnamed"

    def test_ensure_folder_is_idempotent(self, tmp_path: Path):
        storage = LocalFileSystemStorage()
        folder = tmp_path / "a"

        storage.ensure_folder(folder)
        storage.ensure_folder(folder)  # second call must not fail

        assert folder.is_dir()
