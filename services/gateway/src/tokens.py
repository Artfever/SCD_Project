"""Stateless login tokens signed with HMAC-SHA256, so every replica can check them."""

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass

PREFIX = "v1"


class InvalidTokenError(Exception):
    """The token is malformed, forged or expired."""


@dataclass(frozen=True)
class Identity:
    user_id: str
    email: str


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: bytes, message: str) -> str:
    return _encode(hmac.new(secret, message.encode(), hashlib.sha256).digest())


def issue(secret: bytes, identity: Identity, ttl: int, now: float) -> str:
    claims = {"sub": identity.user_id, "email": identity.email, "exp": int(now) + ttl}
    message = f"{PREFIX}.{_encode(json.dumps(claims, separators=(',', ':')).encode())}"
    return f"{message}.{_sign(secret, message)}"


def verify(secret: bytes, token: str, now: float) -> Identity:
    message, _, signature = token.rpartition(".")
    # The signature is checked before anything in the token is read
    if not message or not hmac.compare_digest(signature.encode(), _sign(secret, message).encode()):
        raise InvalidTokenError("invalid token")
    prefix, _, payload = message.partition(".")
    try:
        claims = json.loads(_decode(payload))
        identity = Identity(user_id=str(claims["sub"]), email=str(claims["email"]))
        expires = int(claims["exp"])
    except (binascii.Error, ValueError, KeyError, TypeError) as error:
        raise InvalidTokenError("invalid token") from error
    if prefix != PREFIX or expires <= now:
        raise InvalidTokenError("expired token")
    return identity
