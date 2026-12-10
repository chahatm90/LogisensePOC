"""File storage: local folder now, Azure Blob Storage later (STORAGE_MODE=azure)."""
from pathlib import Path

from .config import settings


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, path: str, data: bytes) -> str:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return path

    def read(self, path: str) -> bytes:
        return (self.root / path).read_bytes()


class BlobStorage:
    """Uses DefaultAzureCredential: `az login` locally, Managed Identity in the cloud."""

    def __init__(self, account_url: str, container: str):
        from azure.identity import DefaultAzureCredential
        from azure.storage.blob import BlobServiceClient

        service = BlobServiceClient(account_url=account_url, credential=DefaultAzureCredential())
        self.container = service.get_container_client(container)

    def save(self, path: str, data: bytes) -> str:
        self.container.upload_blob(name=path, data=data, overwrite=True)
        return path

    def read(self, path: str) -> bytes:
        return self.container.download_blob(path).readall()


def get_storage():
    if settings.storage_mode == "azure":
        if not settings.blob_account_url:
            raise RuntimeError("STORAGE_MODE=azure needs BLOB_ACCOUNT_URL in .env")
        return BlobStorage(settings.blob_account_url, settings.blob_container)
    return LocalStorage(settings.local_storage_dir)


storage = get_storage()
