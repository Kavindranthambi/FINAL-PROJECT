"""
Credential protection helpers for camera access.

RTSP passwords and camera credentials are encrypted at rest with Fernet
(symmetric AEAD) using a key derived from the application SECRET_KEY.
They are only decrypted in-memory at the moment a camera source opens.
"""
from __future__ import annotations

import base64
import hashlib

from backend.config.config import settings

try:
    from cryptography.fernet import Fernet, InvalidToken
except ImportError:  # pragma: no cover - cryptography ships with python-jose[cryptography]
    Fernet = None
    InvalidToken = Exception


def _fernet() -> "Fernet":
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_credentials(username: str, password: str) -> str:
    """Encrypt ``user:password`` into a single Fernet token."""
    if Fernet is None:
        raise RuntimeError("cryptography package is required for credential encryption")
    payload = f"{username or ''}\x00{password or ''}".encode("utf-8")
    return _fernet().encrypt(payload).decode("utf-8")


def decrypt_credentials(token: str):
    """Return ``(username, password)`` from an encrypted token."""
    if not token or Fernet is None:
        return None, None
    try:
        raw = _fernet().decrypt(token.encode("utf-8"))
        username, _, password = raw.decode("utf-8").partition("\x00")
        return username or None, password
    except InvalidToken:
        return None, None


def build_rtsp_url(source: str, username: str, password: str) -> str:
    """Merge credentials into an rtsp:// URL if they are not already present."""
    if not source.lower().startswith("rtsp://"):
        return source
    if not username and not password:
        return source
    import urllib.parse
    scheme, _, rest = source.partition("://")
    host, _, tail = rest.partition("/")
    if "@" in host:
        return source
    creds = ""
    if username:
        creds += urllib.parse.quote(username, safe="")
        if password:
            creds += ":" + urllib.parse.quote(password, safe="")
        creds += "@"
    return f"{scheme}://{creds}{host}/{tail}"
