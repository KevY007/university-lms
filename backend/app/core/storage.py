"""
Storage abstraction.

Two providers available; pick via env var `STORAGE_PROVIDER` (= "local" or
"supabase"). Defaults to local for backwards compatibility.

Cloud providers persist files outside the container so they survive restarts
on ephemeral hosts (e.g. Hugging Face Spaces free tier).
"""
from __future__ import annotations

import hashlib
import logging
import os
import shutil
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional

import requests
from fastapi import UploadFile

logger = logging.getLogger(__name__)


class StorageProvider(ABC):
    @abstractmethod
    async def save(self, file: UploadFile, course_id: int, upload_id: int) -> str:
        """Persist file and return the location string stored in DB."""

    @abstractmethod
    def save_path(self, local_path: Path, key: str, content_type: Optional[str] = None) -> str:
        """Upload an already-on-disk file to *key* and return *key*.
        Used by background jobs that produce files locally and then
        need to persist them."""

    @abstractmethod
    def resolve(self, location: str) -> Optional[Path]:
        """Return a local Path. For cloud providers this downloads the file
        to a local temp cache the first time it is asked for."""

    @abstractmethod
    def delete(self, location: str) -> None:
        """Remove the file at *location*."""

    def get_signed_url(self, location: str, expires_in: int = 3600) -> Optional[str]:
        """Return a URL the browser can fetch directly. Local provider returns
        None so callers fall back to streaming via the API."""
        return None

    def get_size(self, location: str) -> Optional[int]:
        p = self.resolve(location)
        return p.stat().st_size if p and p.exists() else None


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

    def save_path(self, local_path: Path, key: str, content_type: Optional[str] = None) -> str:
        dest = self._base / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = Path(local_path)
        if dest.resolve() != src.resolve():
            shutil.copy(src, dest)
        return key

    def resolve(self, location: str) -> Optional[Path]:
        """Local path for ``location``. Uploads are saved under ``data/`` while callers
        often pass the bare key (``course_uploads/…``, as Supabase keys look), so try both."""
        direct = self._base / location
        if direct.exists():
            return direct
        normalized = location.replace("\\", "/").lstrip("/")
        if not normalized.startswith("data/"):
            under_data = self._base / "data" / normalized
            if under_data.exists():
                return under_data
        return direct

    def delete(self, location: str) -> None:
        path = self.resolve(location)
        if path and path.exists():
            path.unlink()


class SupabaseStorageProvider(StorageProvider):
    """Supabase Storage backend.

    Object key shape: `course_uploads/<course_id>/<upload_id><ext>` (no leading
    `data/` so DB locations stay short and predictable).

    `resolve()` downloads to `<tempdir>/unilms-cache/<sha1-of-key>.<ext>` and
    re-uses the cached copy on subsequent calls in the same container.
    """

    def __init__(self, url: str, service_key: str, bucket: str) -> None:
        self._url = url.rstrip("/")
        self._key = service_key
        self._bucket = bucket
        self._headers = {
            "Authorization": f"Bearer {service_key}",
            "apikey": service_key,
        }
        self._cache = Path(tempfile.gettempdir()) / "unilms-cache"
        self._cache.mkdir(parents=True, exist_ok=True)

    def _object_url(self, location: str) -> str:
        return f"{self._url}/storage/v1/object/{self._bucket}/{location}"

    async def save(self, file: UploadFile, course_id: int, upload_id: int) -> str:
        ext = Path(file.filename).suffix if file.filename else ""
        key = f"course_uploads/{course_id}/{upload_id}{ext}"
        data = await file.read()
        await file.seek(0)
        mime = file.content_type or "application/octet-stream"
        r = requests.post(
            self._object_url(key),
            headers={**self._headers, "Content-Type": mime, "x-upsert": "true"},
            data=data,
            timeout=60,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Supabase upload failed [{r.status_code}]: {r.text}")
        return key

    def save_path(self, local_path: Path, key: str, content_type: Optional[str] = None) -> str:
        data = Path(local_path).read_bytes()
        mime = content_type or "application/octet-stream"
        r = requests.post(
            self._object_url(key),
            headers={**self._headers, "Content-Type": mime, "x-upsert": "true"},
            data=data,
            timeout=120,
        )
        if r.status_code >= 400:
            raise RuntimeError(f"Supabase upload failed [{r.status_code}]: {r.text}")
        return key

    def resolve(self, location: str) -> Optional[Path]:
        if not location:
            return None
        cache_key = hashlib.sha1(location.encode()).hexdigest()
        ext = Path(location).suffix
        cached = self._cache / f"{cache_key}{ext}"
        if cached.exists():
            return cached
        r = requests.get(self._object_url(location), headers=self._headers, timeout=60)
        if r.status_code >= 400:
            logger.warning("Supabase download failed [%s]: %s", r.status_code, r.text)
            return None
        cached.write_bytes(r.content)
        return cached

    def delete(self, location: str) -> None:
        if not location:
            return
        r = requests.delete(self._object_url(location), headers=self._headers, timeout=30)
        if r.status_code >= 400 and r.status_code != 404:
            logger.warning("Supabase delete failed [%s]: %s", r.status_code, r.text)
        cache_key = hashlib.sha1(location.encode()).hexdigest()
        ext = Path(location).suffix
        cached = self._cache / f"{cache_key}{ext}"
        if cached.exists():
            cached.unlink()

    def get_signed_url(self, location: str, expires_in: int = 3600) -> Optional[str]:
        if not location:
            return None
        r = requests.post(
            f"{self._url}/storage/v1/object/sign/{self._bucket}/{location}",
            headers={**self._headers, "Content-Type": "application/json"},
            json={"expiresIn": expires_in},
            timeout=15,
        )
        if r.status_code >= 400:
            logger.warning("Supabase sign failed [%s]: %s", r.status_code, r.text)
            return None
        body = r.json()
        signed_path = body.get("signedURL") or body.get("signedUrl") or ""
        if not signed_path:
            return None
        return f"{self._url}/storage/v1{signed_path}" if signed_path.startswith("/") else signed_path


def _build_provider() -> StorageProvider:
    provider = os.getenv("STORAGE_PROVIDER", "local").lower()
    if provider == "supabase":
        url = os.getenv("SUPABASE_URL")
        key = os.getenv("SUPABASE_SERVICE_KEY")
        bucket = os.getenv("SUPABASE_BUCKET", "files")
        if not (url and key):
            raise RuntimeError("STORAGE_PROVIDER=supabase requires SUPABASE_URL + SUPABASE_SERVICE_KEY")
        logger.info("[Storage] Using Supabase Storage bucket=%s", bucket)
        return SupabaseStorageProvider(url=url, service_key=key, bucket=bucket)
    backend_dir = Path(__file__).parent.parent.parent
    logger.info("[Storage] Using local filesystem at %s", backend_dir)
    return LocalStorageProvider(backend_dir)


_provider: StorageProvider = _build_provider()


def get_storage() -> StorageProvider:
    return _provider
