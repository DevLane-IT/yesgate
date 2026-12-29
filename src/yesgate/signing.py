"""The authority's Ed25519 key. It is made on first start and never leaves the authority's state folder."""

import os
import stat

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

SIZE = 32


class KeyFileError(Exception):
    """The key file is not usable."""


def write_private(path: str, data: bytes) -> None:
    """Create a file that only its owner can read. Never overwrites and never follows a link."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    with os.fdopen(fd, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def read_private(path: str, limit: int) -> bytes:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o077:
            raise KeyFileError("the file must be readable by its owner only")
        return file.read(limit + 1)


class Signer:
    def __init__(self, key: Ed25519PrivateKey):
        self._key = key

    def sign(self, message: bytes) -> bytes:
        return self._key.sign(message)

    def public_hex(self) -> str:
        return self._key.public_key().public_bytes_raw().hex()

    def check(self, signature: bytes, message: bytes) -> bool:
        return check_with(self.public_hex(), signature, message)


def check_with(public_hex: str, signature: bytes, message: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(signature, message)
    except (InvalidSignature, ValueError):
        return False
    return True


def load_key(path: str) -> Signer:
    raw = read_private(path, SIZE)
    if len(raw) != SIZE:
        raise KeyFileError("the key file has a wrong size")
    return Signer(Ed25519PrivateKey.from_private_bytes(raw))


def load_or_create(path: str) -> Signer:
    try:
        return load_key(path)
    except FileNotFoundError:
        key = Ed25519PrivateKey.generate()
        write_private(path, key.private_bytes_raw())
        return Signer(key)
