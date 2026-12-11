"""Auth primitives: scrypt passwords, signed tokens, TOTP (RFC 6238), citizen report tokens, EXIF strip."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time

from .config import settings


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"{salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, dk_hex = stored.split("$")
    dk = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1)
    return hmac.compare_digest(dk.hex(), dk_hex)


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_random_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def new_mfa_secret() -> str:
    return base64.b32encode(os.urandom(10)).decode()


def generate_recovery_codes(count: int = 10) -> tuple[list[str], list[str]]:
    plain = [f"{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}" for _ in range(count)]
    hashed = [hash_token(c) for c in plain]
    return plain, hashed


def _sign(body: str) -> str:
    return hmac.new(settings.secret_key.encode(), body.encode(), hashlib.sha256).hexdigest()


def make_token(sub: str, role: str, ttl: int = 900, sid: str | None = None, kind: str = "access") -> str:
    payload: dict[str, str | int] = {"sub": sub, "role": role, "kind": kind, "exp": int(time.time()) + ttl}
    if sid:
        payload["sid"] = sid
    raw = json.dumps(payload).encode()
    body = base64.urlsafe_b64encode(raw).decode()
    return f"{body}.{_sign(body)}"


def read_token(token: str) -> dict[str, str | int] | None:
    try:
        body, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(body)):
            return None
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
        return data if data["exp"] > time.time() else None
    except (ValueError, KeyError, json.JSONDecodeError):
        return None


def report_token(idempotency_key: str) -> str:
    """Capability token that lets the submitting device (only) read its own report."""
    return _sign("report:" + idempotency_key)[:40]


def totp(secret_b32: str, at: float | None = None, step: int = 30, digits: int = 6) -> str:
    key = base64.b32decode(secret_b32)
    counter = int((at if at is not None else time.time()) // step)
    h = hmac.new(key, struct.pack(">Q", counter), "sha1").digest()
    o = h[-1] & 0x0F
    code = (struct.unpack(">I", h[o : o + 4])[0] & 0x7FFFFFFF) % 10**digits
    return str(code).zfill(digits)


def verify_totp(secret_b32: str, code: str) -> bool:
    now_ = time.time()
    return any(hmac.compare_digest(totp(secret_b32, now_ + d * 30), code) for d in (-1, 0, 1))


def strip_jpeg_exif(data: bytes) -> bytes:
    """Remove APP1/EXIF segments (including GPS tags) from JPEG images (EQ-SEC-003)."""
    if not data.startswith(b"\xff\xd8"):
        return data
    out = bytearray(b"\xff\xd8")
    i = 2
    n = len(data)
    while i + 1 < n:
        if data[i] != 0xFF:
            out.extend(data[i:])
            break
        marker = data[i + 1]
        if marker == 0xDA:  # Start of Scan: copy rest verbatim
            out.extend(data[i:])
            break
        if marker in (0xD8, 0xD9) or (0xD0 <= marker <= 0xD7) or marker == 0x01:
            out.extend(data[i : i + 2])
            i += 2
            continue
        if i + 4 > n:
            break
        seg_len = int.from_bytes(data[i + 2 : i + 4], "big")
        if marker == 0xE1:  # APP1 (EXIF / XMP): drop it
            i += 2 + seg_len
            continue
        out.extend(data[i : i + 2 + seg_len])
        i += 2 + seg_len
    return bytes(out)
