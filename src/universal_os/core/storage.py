"""Path-safe local object storage adapter for tenant document binaries."""
from collections.abc import Callable
from hashlib import sha256
import json
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from universal_os.config import get_settings
from universal_os.core.crypto import _candidate_secrets, _derive_key

MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
ALLOWED_CONTENT_TYPES = frozenset({
    "application/pdf",
    "text/plain",
    "text/csv",
    "application/json",
    "image/png",
    "image/jpeg",
})
_ENCRYPTED_PREFIX = b"UOSENC1:"
_EICAR_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
_DISALLOWED_BINARY_PREFIXES = (
    b"MZ",        # Windows PE executable
    b"\x7fELF",   # Linux ELF binary
    b"\xfe\xed\xfa\xce",  # Mach-O
    b"\xfe\xed\xfa\xcf",
    b"\xca\xfe\xba\xbe",  # Mach-O fat / Java class
    b"#!",        # Shebang script
)


class StorageError(ValueError):
    """Raised when document storage validation or I/O fails."""


def default_malware_scan(data: bytes) -> None:
    """Reject known test malware signatures (EICAR); integrate ClamAV/AV hook in production."""
    if _EICAR_SIGNATURE in data:
        raise StorageError("Document rejected by malware scanner.")


def validate_content_signature(data: bytes, content_type: str) -> None:
    """Verify declared MIME type matches basic file magic bytes and rejects executable payloads."""
    if any(data.startswith(prefix) for prefix in _DISALLOWED_BINARY_PREFIXES):
        raise StorageError("Executable or script payloads are not permitted.")
    if content_type == "application/pdf":
        if not data.startswith(b"%PDF-"):
            raise StorageError("Document content does not match application/pdf signature.")
    elif content_type == "image/png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise StorageError("Document content does not match image/png signature.")
    elif content_type == "image/jpeg":
        if not data.startswith(b"\xff\xd8\xff"):
            raise StorageError("Document content does not match image/jpeg signature.")
    elif content_type in {"text/plain", "text/csv"}:
        if b"\x00" in data:
            raise StorageError("Text document contains unexpected null bytes.")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise StorageError("Text document must be valid UTF-8.") from exc
    elif content_type == "application/json":
        try:
            json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise StorageError("Document content is not valid JSON.") from exc


def _encrypt_blob(data: bytes, *, aad: bytes) -> bytes:
    nonce = os.urandom(12)
    aes = AESGCM(_derive_key(b"document-blob"))
    return _ENCRYPTED_PREFIX + nonce + aes.encrypt(nonce, data, aad)


def _decrypt_blob(raw: bytes, *, aad: bytes) -> bytes:
    if not raw.startswith(_ENCRYPTED_PREFIX):
        # Legacy plaintext object compatibility.
        return raw
    body = raw[len(_ENCRYPTED_PREFIX):]
    if len(body) < 13:
        raise StorageError("Encrypted document envelope is corrupted.")
    nonce, ciphertext = body[:12], body[12:]
    for secret_material in _candidate_secrets():
        aes = AESGCM(_derive_key(b"document-blob", secret_material=secret_material))
        try:
            return aes.decrypt(nonce, ciphertext, aad)
        except InvalidTag:
            continue
    raise StorageError("Stored document decryption failed.")


class LocalObjectStorage:
    """Tenant-isolated local filesystem object store with encryption-at-rest and SHA-256 verification."""

    def __init__(
        self,
        root_dir: str | Path | None = None,
        *,
        malware_scanner: Callable[[bytes], None] | None = None,
    ) -> None:
        configured = root_dir if root_dir is not None else get_settings().storage_local_dir
        self.root = Path(configured).resolve()
        self._malware_scanner = malware_scanner or default_malware_scan

    def _object_path(self, tenant_id: str, document_id: str) -> Path:
        if not tenant_id or "/" in tenant_id or "\\" in tenant_id or ".." in tenant_id:
            raise StorageError("Invalid tenant storage scope.")
        if not document_id or "/" in document_id or "\\" in document_id or ".." in document_id:
            raise StorageError("Invalid document identifier.")
        target = (self.root / tenant_id / f"{document_id}.bin").resolve()
        if not target.is_relative_to(self.root):
            raise StorageError("Resolved path escapes storage root.")
        return target

    def put(self, tenant_id: str, document_id: str, data: bytes, content_type: str) -> str:
        if content_type not in ALLOWED_CONTENT_TYPES:
            raise StorageError("Unsupported document content type.")
        if not data or len(data) > MAX_DOCUMENT_BYTES:
            raise StorageError(f"Document must be between 1 byte and {MAX_DOCUMENT_BYTES} bytes.")
        validate_content_signature(data, content_type)
        try:
            self._malware_scanner(data)
        except StorageError:
            raise
        except Exception as exc:
            raise StorageError("Document malware scan failed.") from exc
        target = self._object_path(tenant_id, document_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = sha256(data).hexdigest()
        encrypted = _encrypt_blob(data, aad=f"doc:{tenant_id}:{document_id}".encode("utf-8"))
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(encrypted)
        tmp.replace(target)
        return digest

    def get(self, tenant_id: str, document_id: str, *, expected_sha256: str | None = None) -> bytes:
        target = self._object_path(tenant_id, document_id)
        if not target.is_file():
            raise FileNotFoundError("Stored document content not found.")
        raw = target.read_bytes()
        data = _decrypt_blob(raw, aad=f"doc:{tenant_id}:{document_id}".encode("utf-8"))
        if expected_sha256 is not None and sha256(data).hexdigest() != expected_sha256:
            raise StorageError("Stored document integrity check failed.")
        return data

    def delete(self, tenant_id: str, document_id: str) -> None:
        target = self._object_path(tenant_id, document_id)
        if target.exists():
            target.unlink()
