"""Resolve the storage implementation from ACTIVE_ENV in exactly one place."""

from functools import lru_cache

from config.env_config import settings
from src.infrastructure.storage.base import StorageService


@lru_cache
def get_storage_service() -> StorageService:
    if settings.flow_for("storage") == "ACTIVE":
        from src.infrastructure.storage.s3 import S3Storage

        return S3Storage()
    from src.infrastructure.storage.local import LocalStorage

    return LocalStorage()
