"""Password hashing, session tokens and encryption of stored API tokens.

Passwords are stored as bcrypt hashes. Session tokens are random values; only their
SHA-256 hash is stored in the database, so a leaked database cannot be used to log in.
"""
import base64
import hashlib
import secrets

import bcrypt
from cryptography.fernet import Fernet, InvalidToken


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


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
