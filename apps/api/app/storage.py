"""Server-only private Supabase Storage client for photographic evidence."""

from __future__ import annotations

from typing import Protocol

import httpx


class StorageError(RuntimeError):
    """Raised when private object storage upload, download, or delete fails."""


class EvidenceStorage(Protocol):
    def upload_object(
        self, object_path: str, data: bytes, content_type: str
    ) -> None: ...

    def download_object(self, object_path: str) -> tuple[bytes, str]: ...

    def delete_object(self, object_path: str) -> None: ...


class SupabaseStorageClient:
    """HTTP adapter for Supabase private Storage using server-only secret key."""

    def __init__(
        self,
        *,
        supabase_url: str,
        secret_key: str,
        bucket: str = "evidence",
        timeout: float = 20.0,
    ) -> None:
        self.supabase_url = supabase_url.strip().rstrip("/")
        self.secret_key = secret_key.strip()
        self.bucket = bucket.strip()
        self.timeout = timeout

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        if not self.supabase_url or not self.secret_key:
            raise StorageError("storage_not_configured")
        headers = {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
        }
        if extra:
            headers.update(extra)
        return headers

    def upload_object(self, object_path: str, data: bytes, content_type: str) -> None:
        url = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{object_path}"
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                resp = client.post(
                    url,
                    headers=self._headers(
                        {"Content-Type": content_type, "x-upsert": "false"}
                    ),
                    content=data,
                )
                resp.raise_for_status()
        except Exception as exc:
            raise StorageError(f"storage_upload_failed:{type(exc).__name__}") from exc

    def download_object(self, object_path: str) -> tuple[bytes, str]:
        url = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{object_path}"
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                resp = client.get(url, headers=self._headers())
                resp.raise_for_status()
                media_type = resp.headers.get("content-type") or "image/jpeg"
                return resp.content, media_type
        except Exception as exc:
            raise StorageError(f"storage_download_failed:{type(exc).__name__}") from exc

    def delete_object(self, object_path: str) -> None:
        url = f"{self.supabase_url}/storage/v1/object/{self.bucket}/{object_path}"
        try:
            with httpx.Client(timeout=self.timeout, follow_redirects=False) as client:
                resp = client.delete(url, headers=self._headers())
                if resp.status_code not in (200, 204, 404):
                    resp.raise_for_status()
        except Exception:
            # Cleanup failure must not obscure primary error or leak secrets.
            return
