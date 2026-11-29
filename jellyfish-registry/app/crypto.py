"""Encryption utilities for storing sensitive tokens."""
import base64
import os
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from app.config import get_settings


_settings = get_settings()


def _get_fernet() -> Fernet:
    """Get Fernet instance from encryption key."""
    key = _settings.encryption_key
    if not key:
        # Generate a key from JWT_SECRET as fallback (not ideal for production)
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"jellyfish-salt",
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(_settings.jwt_secret.encode()))
    elif not isinstance(key, bytes):
        key = key.encode()
    return Fernet(key)


def encrypt_token(token: str) -> str:
    """Encrypt a token for storage."""
    f = _get_fernet()
    return f.encrypt(token.encode()).decode()


def decrypt_token(encrypted: str) -> str:
    """Decrypt a stored token."""
    f = _get_fernet()
    return f.decrypt(encrypted.encode()).decode()


def generate_encryption_key() -> str:
    """Generate a new encryption key (run once and store in .env)."""
    return Fernet.generate_key().decode()