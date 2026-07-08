"""ACTIVE storage flow: AWS S3 via boto3 (lazy-imported).

Supports large audio via multipart upload in the scribe slice. Fails clearly
if credentials/bucket are missing rather than silently degrading.
"""

import asyncio

from config.env_config import settings
from src.infrastructure.storage.base import StorageService


class S3Storage(StorageService):
    def __init__(self) -> None:
        if not settings.aws_s3_bucket:
            raise RuntimeError("AWS_S3_BUCKET is required when ACTIVE_ENV=ACTIVE.")
        import boto3  # lazy import so TEST mode needs no boto3 credentials

        self._bucket = settings.aws_s3_bucket
        self._client = boto3.client(
            "s3",
            region_name=settings.aws_region,
            aws_access_key_id=settings.aws_access_key_id,
            aws_secret_access_key=settings.aws_secret_access_key,
        )

    async def save_bytes(
        self, key: str, data: bytes, content_type: str | None = None
    ) -> str:
        extra = {"ContentType": content_type} if content_type else {}
        await asyncio.to_thread(
            self._client.put_object, Bucket=self._bucket, Key=key, Body=data, **extra
        )
        return await self.get_url(key)

    async def get_url(self, key: str, expires: int = 3600) -> str:
        return await asyncio.to_thread(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=expires,
        )

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(
            self._client.delete_object, Bucket=self._bucket, Key=key
        )
