from pathlib import Path
from urllib.parse import quote

from config.env_config import settings
from src.infrastructure.storage.base import StorageService


def _clean_key(key: str) -> str:
    key = key.replace("\\", "/").lstrip("/")
    parts = [part for part in key.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("Invalid storage key")
    return "/".join(parts)


class LocalStorage(StorageService):
    provider_name = "local"

    def __init__(self) -> None:
        self._root = Path(settings.local_storage_dir)
        self._root.mkdir(parents=True, exist_ok=True)

    async def save_bytes(self, key: str, data: bytes, content_type: str) -> str:
        clean_key = _clean_key(key)
        path = self._root / clean_key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return clean_key

    async def get_url(self, key: str) -> str:
        clean_key = _clean_key(key)
        quoted_key = quote(clean_key, safe="/")
        return f"{settings.app_base_url.rstrip('/')}/storage/{quoted_key}"
