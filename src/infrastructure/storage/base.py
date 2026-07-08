"""Storage adapter interface.

Concrete flows: LocalStorage (TEST) / S3Storage (ACTIVE).
"""

from abc import ABC, abstractmethod


class StorageService(ABC):
    provider_name: str

    @abstractmethod
    async def save_bytes(self, key: str, data: bytes, content_type: str) -> str:
        """Persist bytes at `key` and return the canonical storage key."""

    @abstractmethod
    async def get_url(self, key: str) -> str:
        """Return a browser-accessible URL for a stored object."""
