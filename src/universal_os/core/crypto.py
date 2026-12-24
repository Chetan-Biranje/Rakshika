"""At-rest authenticated encryption and RFC 6238 TOTP helpers."""
import base64
from hashlib import sha256
import hmac
import os
import secrets
import struct
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from universal_os.config import get_settings


def _derive_key(purpose: bytes, *, secret_material: str | None = None) -> bytes:
    settings = get_settings()
    raw = secret_material if secret_material is not None else (settings.data_encryption_key or settings.jwt_secret_key)
    return sha256(b"universal-os-crypto-v1\x00" + purpose + b"\x00" + raw.encode("utf-8")).digest()


def _candidate_secrets() -> list[str]:
    settings = get_settings()
    primary = settings.data_encryption_key or settings.jwt_secret_key
    candidates = [primary]
    for fallback in (settings.previous_data_encryption_key, settings.jwt_secret_key):
        if fallback and fallback not in candidates:
            candidates.append(fallback)
    return candidates


def encrypt_secret(plaintext: str, *, aad: str) -> str:
    """Encrypt a sensitive string with AES-256-GCM and authenticated context."""
    nonce = os.urandom(12)
    aes = AESGCM(_derive_key(b"at-rest-secret"))
    ciphertext = aes.encrypt(nonce, plaintext.encode("utf-8"), aad.encode("utf-8"))
    return base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")


def decrypt_secret(token: str, *, aad: str) -> str:
    """Decrypt a previously encrypted secret, supporting safe key migration fallbacks."""
    try:
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        if len(raw) < 13:
            raise ValueError("Invalid encrypted payload.")
        nonce, ciphertext = raw[:12], raw[12:]
        aad_bytes = aad.encode("utf-8")
        for secret_material in _candidate_secrets():
            aes = AESGCM(_derive_key(b"at-rest-secret", secret_material=secret_material))
            try:
                plain = aes.decrypt(nonce, ciphertext, aad_bytes)
                return plain.decode("utf-8")
            except InvalidTag:
                continue
        raise ValueError("Secret decryption failed.")
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Secret decryption failed.") from exc


def rotate_secret_ciphertext(token: str, *, aad: str) -> str:
    """Re-encrypt an existing ciphertext under the active primary encryption key."""
    plaintext = decrypt_secret(token, aad=aad)
    return encrypt_secret(plaintext, aad=aad)


def generate_totp_secret() -> str:
    """Generate a 160-bit Base32 TOTP seed."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _normalize_b32(secret_b32: str) -> bytes:
    clean = secret_b32.strip().replace(" ", "").upper()
    padded = clean + "=" * (-len(clean) % 8)
    return base64.b32decode(padded, casefold=False)


def totp_code(secret_b32: str, *, for_time: int | None = None, step: int = 30, digits: int = 6) -> str:
    """Compute an RFC 6238 SHA-1 6-digit TOTP value."""
    timestamp = int(time.time()) if for_time is None else int(for_time)
    counter = timestamp // step
    key = _normalize_b32(secret_b32)
    digest = hmac.new(key, struct.pack(">Q", counter), "sha1").digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(binary % (10**digits)).zfill(digits)


def verify_totp_code(secret_b32: str, code: str, *, for_time: int | None = None, window: int = 1) -> bool:
    """Verify a TOTP code within +/- window time steps using constant-time compare."""
    cleaned = code.strip()
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False
    base_time = int(time.time()) if for_time is None else int(for_time)
    matched = False
    for step_offset in range(-window, window + 1):
        expected = totp_code(secret_b32, for_time=base_time + step_offset * 30)
        if hmac.compare_digest(expected, cleaned):
            matched = True
    return matched
