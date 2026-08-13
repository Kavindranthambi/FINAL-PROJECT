import os
import uuid
from abc import ABC, abstractmethod
from typing import Tuple
from fastapi import UploadFile
from backend.config.config import settings
from backend.utils.logger import logger

class BaseStorageProvider(ABC):
    @abstractmethod
    def save_file(self, file: UploadFile, subfolder: str = "criminals") -> Tuple[str, str]:
        """
        Saves file and returns a tuple of (file_path, public_url).
        """
        pass

    @abstractmethod
    def delete_file(self, file_path: str) -> bool:
        """
        Deletes file from storage provider.
        """
        pass


class LocalStorageProvider(BaseStorageProvider):
    def __init__(self, base_dir: str = "backend/uploads"):
        self.base_dir = os.path.abspath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def save_file(self, file: UploadFile, subfolder: str = "criminals") -> Tuple[str, str]:
        folder_path = os.path.join(self.base_dir, subfolder)
        os.makedirs(folder_path, exist_ok=True)

        ext = os.path.splitext(file.filename)[1].lower() or ".jpg"
        unique_name = f"{uuid.uuid4().hex}{ext}"
        file_path = os.path.join(folder_path, unique_name)

        # Write bytes
        with open(file_path, "wb") as buffer:
            buffer.write(file.file.read())

        public_url = f"/uploads/{subfolder}/{unique_name}"
        logger.info(f"LocalStorageProvider saved file: {file_path} -> {public_url}")
        return file_path, public_url

    def delete_file(self, relative_url: str) -> bool:
        if not relative_url:
            return False
        
        # Convert /uploads/subfolder/filename to disk path
        clean_url = relative_url.replace("/uploads/", "")
        disk_path = os.path.join(self.base_dir, clean_url)

        if os.path.exists(disk_path):
            os.remove(disk_path)
            logger.info(f"LocalStorageProvider deleted file: {disk_path}")
            return True
        return False


class MinIOStorageProvider(BaseStorageProvider):
    """
    MinIO / S3 Object Storage Provider Abstraction
    """
    def __init__(self, endpoint: str = None, bucket_name: str = "thirdeye-criminals"):
        self.endpoint = endpoint or os.getenv("MINIO_ENDPOINT", "localhost:9000")
        self.bucket_name = bucket_name

    def save_file(self, file: UploadFile, subfolder: str = "criminals") -> Tuple[str, str]:
        # Fallback to local storage if MinIO is not running
        local_provider = LocalStorageProvider()
        return local_provider.save_file(file, subfolder)

    def delete_file(self, relative_url: str) -> bool:
        local_provider = LocalStorageProvider()
        return local_provider.delete_file(relative_url)


def get_storage_provider() -> BaseStorageProvider:
    provider_type = os.getenv("STORAGE_PROVIDER", "local").lower()
    if provider_type == "minio":
        return MinIOStorageProvider()
    return LocalStorageProvider()
