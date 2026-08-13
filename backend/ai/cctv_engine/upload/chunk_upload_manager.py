"""
ChunkUploadManager - resumable chunked upload of large CCTV recordings.

Protocol
--------
1.  ``init(filename, total_size)``                     -> upload_id, chunk_size, chunk_count
2.  ``upload_chunk(upload_id, index, bytes)``          -> received / total (repeatable,
                                                           idempotent per chunk index)
3.  ``complete(upload_id)``                            -> finalized part file + sha256
4.  ``cancel(upload_id)``                              -> discards the partial upload

Design notes
------------
* Chunks are written at fixed offsets ``index * chunk_size`` using a
  random-access file handle, so chunks may legally arrive out of order
  (the client drives an ordered pipeline, but the protocol tolerates
  retries and parallel uploads).
* A session is an in-memory record plus a ``.part`` file on disk; the
  manager enforces per-chunk and total size limits, idempotency, and
  TTL expiry for abandoned sessions.
* ``complete`` returns the SHA-256 digest computed over the full file so
  the caller can run duplicate detection before persisting the video.
* Thread-safe: every public method serializes on an internal lock.
"""
from __future__ import annotations

import hashlib
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Dict, Optional, Set

from backend.config.config import settings
from backend.utils.exceptions import (
    FileTooLargeError,
    InvalidFileTypeError,
    NotFoundError,
    ValidationError,
)
from backend.utils.logger import logger


@dataclass
class ChunkUploadSession:
    """State of one in-flight chunked upload."""
    upload_id: str
    filename: str
    part_path: str
    total_size: int
    chunk_size: int
    chunk_count: int
    received: Set[int] = field(default_factory=set)
    received_bytes: int = 0
    created_at: float = field(default_factory=time.time)


class ChunkUploadManager:
    """Registry of resumable upload sessions (one shared instance)."""

    _instance: Optional["ChunkUploadManager"] = None

    def __new__(cls) -> "ChunkUploadManager":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init()
        return cls._instance

    @classmethod
    def get_instance(cls) -> "ChunkUploadManager":
        return cls()

    # ------------------------------------------------------------------
    def _init(self) -> None:
        self._lock = threading.Lock()
        self._sessions: Dict[str, ChunkUploadSession] = {}

    @property
    def _root(self) -> str:
        root = os.path.join(settings.CCTV_UPLOAD_DIR, "chunks")
        os.makedirs(root, exist_ok=True)
        return root

    # ------------------------------------------------------------------
    # Session lifecycle
    # ------------------------------------------------------------------
    def init(
        self,
        filename: str,
        total_size: int,
        chunk_size: Optional[int] = None,
    ) -> dict:
        """Open a new upload session for ``filename`` of ``total_size`` bytes."""
        from backend.ai.cctv_engine.utils.video_utils import extension_allowed

        total_size = int(total_size)
        if total_size <= 0:
            raise ValidationError("total_size must be greater than zero")
        if total_size > settings.CCTV_MAX_VIDEO_BYTES:
            raise FileTooLargeError(
                f"Video exceeds the {settings.CCTV_MAX_VIDEO_BYTES // (1024 * 1024)} MB upload limit"
            )
        if not extension_allowed(filename):
            raise InvalidFileTypeError(
                f"Unsupported file format. Allowed: {settings.CCTV_ALLOWED_EXTENSIONS}"
            )

        chunk_size = int(chunk_size or settings.CCTV_CHUNK_SIZE)
        if chunk_size <= 0:
            raise ValidationError("chunk_size must be greater than zero")
        chunk_size = min(chunk_size, settings.CCTV_MAX_VIDEO_BYTES)

        upload_id = uuid.uuid4().hex
        part_path = os.path.abspath(os.path.join(self._root, f"{upload_id}.part"))
        open(part_path, "wb").close()  # reserve the part file

        session = ChunkUploadSession(
            upload_id=upload_id,
            filename=filename,
            part_path=part_path,
            total_size=total_size,
            chunk_size=chunk_size,
            chunk_count=-(-total_size // chunk_size),  # ceil division
        )
        with self._lock:
            self._sessions[upload_id] = session
        logger.info("cctv.chunk.init | id=%s | file=%s | %d bytes", upload_id, filename, total_size)
        return {
            "upload_id": upload_id,
            "chunk_size": chunk_size,
            "chunk_count": session.chunk_count,
            "total_size": total_size,
        }

    # ------------------------------------------------------------------
    def upload_chunk(self, upload_id: str, index: int, data: bytes) -> dict:
        """Persist one chunk; returns cumulative progress for the session."""
        session = self._session(upload_id, keep_alive=False)
        index = int(index)
        if index < 0 or index >= session.chunk_count:
            raise ValidationError(
                f"Chunk index {index} out of range [0, {session.chunk_count})"
            )
        # every chunk except the last must be exactly chunk_size long
        expected = session.chunk_size
        if index == session.chunk_count - 1:
            expected = session.total_size - (session.chunk_count - 1) * session.chunk_size
        if len(data) != expected:
            raise ValidationError(
                f"Chunk {index} has {len(data)} bytes; expected {expected}"
            )

        with self._lock:
            if index in session.received:
                # idempotent retry - do not double count
                return self._progress(session)
            offset = index * session.chunk_size
            with open(session.part_path, "r+b") as fh:
                fh.seek(offset)
                fh.write(data)
            session.received.add(index)
            session.received_bytes += len(data)
            return self._progress(session)

    # ------------------------------------------------------------------
    def complete(self, upload_id: str) -> dict:
        """Finalize the upload: verify integrity, hash, and return paths."""
        session = self._session(upload_id, keep_alive=True)
        with self._lock:
            missing = [i for i in range(session.chunk_count) if i not in session.received]
            if missing:
                raise ValidationError(
                    f"Upload incomplete: {len(missing)} chunk(s) missing "
                    f"(e.g. index {missing[0]})"
                )
            if session.received_bytes != session.total_size:
                raise ValidationError(
                    f"Upload size mismatch: received {session.received_bytes} of "
                    f"{session.total_size} bytes"
                )
            digest = _hash_file(session.part_path)
            self._sessions.pop(upload_id, None)
        logger.info(
            "cctv.chunk.complete | id=%s | %s | sha256=%s",
            upload_id, session.filename, digest,
        )
        return {
            "filename": session.filename,
            "part_path": session.part_path,
            "file_size": session.total_size,
            "sha256": digest,
        }

    # ------------------------------------------------------------------
    def cancel(self, upload_id: str) -> bool:
        """Abort an upload and delete its partial file."""
        with self._lock:
            session = self._sessions.pop(upload_id, None)
        if session is None:
            return False
        self._remove_part(session.part_path)
        logger.info("cctv.chunk.cancel | id=%s | %s", upload_id, session.filename)
        return True

    def status(self, upload_id: str) -> dict:
        return self._progress(self._session(upload_id))

    # ------------------------------------------------------------------
    # internals
    # ------------------------------------------------------------------
    def _progress(self, session: ChunkUploadSession) -> dict:
        return {
            "upload_id": session.upload_id,
            "received_chunks": len(session.received),
            "total_chunks": session.chunk_count,
            "received_bytes": session.received_bytes,
            "total_bytes": session.total_size,
        }

    def _session(self, upload_id: str, keep_alive: bool = False) -> ChunkUploadSession:
        session: Optional[ChunkUploadSession] = None
        with self._lock:
            session = self._sessions.get(upload_id)
            if session is None:
                raise NotFoundError(f"Upload session {upload_id} not found or expired")
            if self._expired(session):
                self._sessions.pop(upload_id, None)
                self._remove_part(session.part_path)
                raise NotFoundError(f"Upload session {upload_id} expired")
            if keep_alive:
                session.created_at = time.time()
        return session

    @staticmethod
    def _expired(session: ChunkUploadSession) -> bool:
        ttl = getattr(settings, "CCTV_UPLOAD_TTL_SECONDS", 3600)
        return (time.time() - session.created_at) > ttl

    @staticmethod
    def _remove_part(path: str) -> None:
        try:
            if path and os.path.exists(path):
                os.remove(path)
        except OSError as exc:
            logger.warning("cctv.chunk | cleanup failed for %s: %s", path, exc)


def _hash_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()