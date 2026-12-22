"""Password hashing, session tokens and encryption of stored API tokens.

Passwords are stored as bcrypt hashes. Session tokens are random values; only their
SHA-256 hash is stored in the database, so a leaked database cannot be used to log in.
"""
import base64
import hashlib
import secrets
from functools import lru_cache

import bcrypt
from cryptography.fernet import Fernet, InvalidToken


def _password_bytes(password: str) -> bytes:
    """bcrypt reads at most 72 bytes; a longer password is first reduced to a fixed-length hash, so
    every character still counts."""
    raw = password.encode("utf-8")
    return raw if len(raw) <= 72 else base64.b64encode(hashlib.sha256(raw).digest())


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_password_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(_password_bytes(password), password_hash.encode("utf-8"))
    except ValueError:
        return False


@lru_cache
def _nobody() -> str:
    return hash_password(secrets.token_urlsafe(16))


def verify_nobody(password: str) -> None:
    """Spend the same time as a real check, so the response time does not reveal whether an account exists."""
    verify_password(password, _nobody())


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def fernet_for(purpose: str) -> Fernet:
    """An encryption key derived from SECRET_KEY, different for every purpose."""
    from app.core.config import get_settings
    key = hashlib.sha256((purpose + ":" + get_settings().secret_key).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def _fernet() -> Fernet:
    return fernet_for("stored-secrets")


def encrypt_secret(value: str) -> str:
    """Encrypt a third-party token before it goes into the database (key derived from SECRET_KEY)."""
    return _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_secret(value: str) -> str | None:
    """None when it can't be read, e.g. after SECRET_KEY changed: the token must then be entered again."""
    try:
        return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
