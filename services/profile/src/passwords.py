"""Password hashing with scrypt from the standard library."""

import hashlib
import hmac
import secrets
import threading

# About 16 MiB and 50 ms per hash
N, R, P = 2**14, 8, 1
# Bounds the memory that concurrent logins can claim
_SLOTS = threading.BoundedSemaphore(4)


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    with _SLOTS:
        return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p, dklen=32)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt, N, R, P)
    return f"scrypt${N}${R}${P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt, digest = stored.split("$")
        if scheme != "scrypt":
            return False
        actual = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except ValueError:
        return False


# Checked when the email is unknown, so that both failures take the same time
UNKNOWN_USER_HASH = hash_password(secrets.token_urlsafe(16))
