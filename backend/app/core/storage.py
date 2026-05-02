"""
Storage abstraction layer.

Swap LocalStorageProvider for S3StorageProvider (or any other) by changing
`_provider` at the bottom — nothing else needs to change.
"""
from abc import ABC, abstractmethod
from pathlib import Path

from fastapi import UploadFile


class StorageProvider(ABC):
    @abstractmethod
    async def save(self, file: UploadFile, course_id: int, upload_id: int) -> str:
        """Persist file and return the location string stored in DB."""

    @abstractmethod
    def resolve(self, location: str) -> Path | None:
        """Return absolute Path for local providers; None for cloud providers."""

    @abstractmethod
    def delete(self, location: str) -> None:
        """Remove the file at *location*."""


class LocalStorageProvider(StorageProvider):
    def __init__(self, base_dir: Path) -> None:
        self._base = base_dir

    async def save(self, file: UploadFile, course_id: int, upload_id: int) -> str:
        ext = Path(file.filename).suffix if file.filename else ""
        rel = f"data/course_uploads/{course_id}/{upload_id}{ext}"
        abs_path = self._base / rel
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(await file.read())
        await file.seek(0)
        return rel

    def resolve(self, location: str) -> Path | None:
        return self._base / location

    def delete(self, location: str) -> None:
        path = self.resolve(location)
        if path and path.exists():
            path.unlink()


# ── module-level singleton ──────────────────────────────────────────────────
_backend_dir = Path(__file__).parent.parent.parent  # …/backend/
_provider: StorageProvider = LocalStorageProvider(_backend_dir)


def get_storage() -> StorageProvider:
    return _provider
