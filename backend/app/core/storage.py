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


def tenant_key(institution_id: Optional[int], key: str) -> str:
    """Prefix a storage key with the owning institution (``i<id>/``). Keys written before
    multi-institution support have no prefix and stay valid."""
    key = key.replace("\\", "/").lstrip("/")
    if institution_id is None or key.startswith(f"i{institution_id}/"):
        return key
    return f"i{institution_id}/{key}"


def key_institution(key: str) -> Optional[int]:
    """Institution id encoded in a key's ``i<id>/`` prefix (also after a leading ``data/``)."""
    normalized = (key or "").replace("\\", "/").lstrip("/")
    if normalized.startswith("data/"):
        normalized = normalized[len("data/"):]
    head = normalized.split("/", 1)[0]
    if head.startswith("i") and head[1:].isdigit():
        return int(head[1:])
    return None


class StorageProvider(ABC):
    @abstractmethod
    async def save(
        self, file: UploadFile, course_id: int, upload_id: int, institution_id: Optional[int] = None
    ) -> str:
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

    @abstractmethod
    def delete_prefix(self, prefix: str) -> None:
        """Remove every object under *prefix* (used when an institution is deleted)."""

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

    async def save(
        self, file: UploadFile, course_id: int, upload_id: int, institution_id: Optional[int] = None
    ) -> str:
        ext = Path(file.filename).suffix if file.filename else ""
        rel = "data/" + tenant_key(institution_id, f"course_uploads/{course_id}/{upload_id}{ext}")
        abs_path = self._safe(rel)
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(await file.read())
        await file.seek(0)
        return rel

    def _safe(self, location: str) -> Path:
        """Path under the storage root; refuses anything that escapes it (``..``, absolute)."""
        candidate = (self._base / location).resolve()
        if not candidate.is_relative_to(self._base.resolve()):
            raise ValueError("Storage key escapes the storage root")
        return candidate

    def save_path(self, local_path: Path, key: str, content_type: Optional[str] = None) -> str:
        dest = self._safe(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        src = Path(local_path)
        if dest.resolve() != src.resolve():
            shutil.copy(src, dest)
        return key

    def resolve(self, location: str) -> Optional[Path]:
        """Local path for ``location``. Uploads are saved under ``data/`` while callers
        often pass the bare key (``course_uploads/…``, as Supabase keys look), so try both."""
        if ".." in Path(location.replace("\\", "/")).parts:
            return None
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

    def delete_prefix(self, prefix: str) -> None:
        import shutil as _shutil

        normalized = prefix.replace("\\", "/").strip("/")
        if not normalized or ".." in normalized.split("/"):
            return
        for root in (self._base / normalized, self._base / "data" / normalized):
            try:
                target = root.resolve()
            except OSError:
                continue
            if target.is_relative_to(self._base.resolve()) and target.is_dir() and target != self._base.resolve():
                _shutil.rmtree(target, ignore_errors=True)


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

    async def save(
        self, file: UploadFile, course_id: int, upload_id: int, institution_id: Optional[int] = None
    ) -> str:
        ext = Path(file.filename).suffix if file.filename else ""
        key = tenant_key(institution_id, f"course_uploads/{course_id}/{upload_id}{ext}")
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

    def delete_prefix(self, prefix: str) -> None:
        prefix = prefix.strip("/")
        if not prefix:
            return
        listing = requests.post(
            f"{self._url}/storage/v1/object/list/{self._bucket}",
            headers={**self._headers, "Content-Type": "application/json"},
            json={"prefix": prefix, "limit": 1000, "offset": 0},
            timeout=30,
        )
        if listing.status_code >= 400:
            logger.warning("Supabase list failed [%s]: %s", listing.status_code, listing.text)
            return
        for entry in listing.json():
            name = entry.get("name")
            if not name:
                continue
            if entry.get("id") is None:  # a folder: recurse
                self.delete_prefix(f"{prefix}/{name}")
            else:
                self.delete(f"{prefix}/{name}")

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
