import asyncio

import boto3

from config.env_config import settings
from src.infrastructure.storage.base import StorageService


def _clean_key(key: str) -> str:
    key = key.replace("\\", "/").lstrip("/")
    parts = [part for part in key.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("Invalid storage key")
    return "/".join(parts)


class S3Storage(StorageService):
    provider_name = "s3"

    def __init__(self) -> None:
        if not settings.aws_s3_bucket:
            raise ValueError("AWS_S3_BUCKET is required when STORAGE_ENV=ACTIVE")
        if bool(settings.aws_access_key_id) != bool(settings.aws_secret_access_key):
            raise ValueError("Set both AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, or neither")

        kwargs: dict[str, str] = {"region_name": settings.aws_region}
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            kwargs["aws_access_key_id"] = settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = settings.aws_secret_access_key

        self._bucket = settings.aws_s3_bucket
        self._client = boto3.client("s3", **kwargs)

    async def save_bytes(self, key: str, data: bytes, content_type: str) -> str:
        clean_key = _clean_key(key)
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self._bucket,
            Key=clean_key,
            Body=data,
            ContentType=content_type,
        )
        return clean_key

    async def get_url(self, key: str) -> str:
        clean_key = _clean_key(key)
        return await asyncio.to_thread(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": self._bucket, "Key": clean_key},
            ExpiresIn=3600,
        )
