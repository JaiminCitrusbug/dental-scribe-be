"""TEST storage flow: writes to a local folder treated as the bucket.

Files land under `settings.local_storage_dir` and are served by the app's
static mount at `/storage/...`. Git-ignored - never pushed.
"""

import asyncio
from pathlib import Path

from config.env_config import settings
from src.infrastructure.storage.base import StorageService


class LocalStorage(StorageService):
    def __init__(self) -> None:
        self._root = Path(settings.local_storage_dir)
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        target = self._root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        return target

    async def save_bytes(
        self, key: str, data: bytes, content_type: str | None = None
    ) -> str:
        path = self._path(key)
        await asyncio.to_thread(path.write_bytes, data)
        return await self.get_url(key)

    async def get_url(self, key: str, expires: int = 3600) -> str:
        return f"{settings.app_base_url}/storage/{key}"

    async def delete(self, key: str) -> None:
        path = self._root / key
        await asyncio.to_thread(lambda: path.unlink(missing_ok=True))
