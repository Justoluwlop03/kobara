"""Encrypt secrets stored in the database (e.g. AI API keys added by an admin).

The encryption key is derived from SECRET_KEY. If SECRET_KEY changes, keys saved
earlier can no longer be read and must be added again in Settings.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.config import get_settings


class DecryptError(Exception):
    pass


def _fernet() -> Fernet:
    digest = hashlib.sha256(("kobara-db-secrets:" + get_settings().secret_key).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(plain: str) -> str:
    return _fernet().encrypt(plain.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, ValueError) as e:
        raise DecryptError("Stored secret cannot be decrypted (was SECRET_KEY changed?)") from e


def last4(secret: str) -> str:
    return secret[-4:] if len(secret) >= 4 else "****"
