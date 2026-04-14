"""Local filesystem adapter — concrete implementation of StoragePort."""

from pathlib import Path

from glpi_mcp_gmail.domain.ports import StoragePort


class LocalFileSystemStorage(StoragePort):
    """Writes attachment bytes under a configured destination folder."""

    def ensure_folder(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)

    def save(self, destination_folder: Path, filename: str, content: bytes) -> Path:
        self.ensure_folder(destination_folder)
        # Strip any path components an attacker (or a weird mailer) could inject.
        safe_name = Path(filename).name or "unnamed"
        target = destination_folder / safe_name
        target.write_bytes(content)
        return target.resolve()
