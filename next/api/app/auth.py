import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

from .config import PROJECT_ROOT

AUTH_DIR = PROJECT_ROOT / ".mindvault-next" / "auth"
PASSWORD_FILE = AUTH_DIR / "owner.json"
SESSION_KEY_FILE = AUTH_DIR / "session.key"
SESSION_COOKIE = "mindvault_session"
SESSION_MAX_AGE = 7 * 24 * 60 * 60


def _private_write(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "wb") as target:
        target.write(content)
    os.chmod(path, 0o600)


def password_is_configured() -> bool:
    return PASSWORD_FILE.is_file()


def set_owner_password(password: str) -> None:
    if len(password) < 14:
        raise ValueError("Use a password or passphrase with at least 14 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    _private_write(PASSWORD_FILE, json.dumps({"salt": salt.hex(), "hash": digest.hex()}).encode())
    _private_write(SESSION_KEY_FILE, secrets.token_bytes(32))


def verify_owner_password(password: str) -> bool:
    try:
        stored = json.loads(PASSWORD_FILE.read_text())
        salt = bytes.fromhex(stored["salt"])
        expected = bytes.fromhex(stored["hash"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return hmac.compare_digest(actual, expected)


def session_key() -> bytes:
    try:
        key = SESSION_KEY_FILE.read_bytes()
        if len(key) >= 32:
            return key
    except OSError:
        pass
    key = secrets.token_bytes(32)
    _private_write(SESSION_KEY_FILE, key)
    return key


def create_session() -> str:
    issued = str(int(time.time()))
    signature = hmac.new(session_key(), issued.encode(), hashlib.sha256).hexdigest()
    return f"{issued}.{signature}"


def valid_session(token: str | None, now: int | None = None) -> bool:
    if not token or "." not in token:
        return False
    issued, signature = token.split(".", 1)
    if not issued.isdigit():
        return False
    age = (now or int(time.time())) - int(issued)
    if age < 0 or age > SESSION_MAX_AGE:
        return False
    expected = hmac.new(session_key(), issued.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)
