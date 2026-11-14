import asyncio
from typing import Protocol

import boto3  # type: ignore[import-untyped]
from botocore.client import BaseClient  # type: ignore[import-untyped]

from localmate.core.config import Settings


class PrivateObjectStore(Protocol):
    async def put(self, key: str, content: bytes, content_type: str) -> None: ...

    async def delete(self, key: str) -> None: ...

    async def signed_get_url(self, key: str, expires_seconds: int) -> str: ...


class S3PrivateObjectStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        common = {
            "aws_access_key_id": settings.object_storage_access_key,
            "aws_secret_access_key": settings.object_storage_secret_key,
            "region_name": "us-east-1",
        }
        self.internal: BaseClient = boto3.client(
            "s3", endpoint_url=settings.object_storage_endpoint, **common
        )
        self.public: BaseClient = boto3.client(
            "s3", endpoint_url=settings.object_storage_public_endpoint, **common
        )

    async def ensure_bucket(self) -> None:
        def create() -> None:
            try:
                self.internal.head_bucket(Bucket=self.settings.object_storage_bucket)
            except Exception:
                self.internal.create_bucket(Bucket=self.settings.object_storage_bucket)

        await asyncio.to_thread(create)

    async def put(self, key: str, content: bytes, content_type: str) -> None:
        await self.ensure_bucket()
        await asyncio.to_thread(
            self.internal.put_object,
            Bucket=self.settings.object_storage_bucket,
            Key=key,
            Body=content,
            ContentType=content_type,
        )

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(
            self.internal.delete_object, Bucket=self.settings.object_storage_bucket, Key=key
        )

    async def signed_get_url(self, key: str, expires_seconds: int) -> str:
        return str(
            await asyncio.to_thread(
                self.public.generate_presigned_url,
                "get_object",
                Params={"Bucket": self.settings.object_storage_bucket, "Key": key},
                ExpiresIn=expires_seconds,
            )
        )


def object_store(settings: Settings) -> PrivateObjectStore:
    return S3PrivateObjectStore(settings)
