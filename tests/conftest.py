"""Shared helpers. SoftKey is a software passkey: the real WebAuthn checks run against it."""

import hashlib
import json
import os
import struct

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2 import cbor
from fido2.cose import ES256
from fido2.utils import websafe_encode

from yesgate.authority import Authority
from yesgate.config import parse
from yesgate.journal import Journal
from yesgate.signing import load_or_create
from yesgate.storage import Storage

ORIGIN = "http://localhost:8765"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


class SoftKey:
    def __init__(self, origin: str = ORIGIN, rp_id: str = "localhost", verified: bool = True, counting: bool = False):
        self.origin, self.rp_id, self.verified, self.counting = origin, rp_id, verified, counting
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(32)
        self.counter = 0
        self.cross_origin = False

    def _client(self, kind: str, options: dict) -> bytes:
        return json.dumps({"type": kind, "challenge": options["publicKey"]["challenge"], "origin": self.origin,
                           "crossOrigin": self.cross_origin}).encode()

    def _head(self, flags: int) -> bytes:
        self.counter += self.counting
        flags |= 0x01 | (0x04 if self.verified else 0)
        return hashlib.sha256(self.rp_id.encode()).digest() + struct.pack(">BI", flags, self.counter)

    def create(self, options: dict) -> dict:
        client = self._client("webauthn.create", options)
        public = cbor.encode(dict(ES256.from_cryptography_key(self.key.public_key())))
        data = self._head(0x40) + bytes(16) + struct.pack(">H", len(self.id)) + self.id + public
        attestation = cbor.encode({"fmt": "none", "attStmt": {}, "authData": data})
        return self._answer({"clientDataJSON": websafe_encode(client),
                             "attestationObject": websafe_encode(attestation)})

    def get(self, options: dict) -> dict:
        client = self._client("webauthn.get", options)
        data = self._head(0)
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return self._answer({"clientDataJSON": websafe_encode(client), "authenticatorData": websafe_encode(data),
                             "signature": websafe_encode(signature)})

    def _answer(self, response: dict) -> dict:
        ident = websafe_encode(self.id)
        return {"id": ident, "rawId": ident, "type": "public-key", "clientExtensionResults": {}, "response": response}


class World:
    """An authority with one passkey, on a temporary folder."""

    def __init__(self, folder, actions: str = "", setup: bool = True):
        self.folder = folder
        self.config = parse(f"""
            [[folders]]
            name = "notes"
            path = "{folder}/notes"
            [[actions]]
            name = "hello"
            description = "Say hello"
            command = ["/bin/echo", "hello world"]
            cwd = "{folder}"
            {actions}
        """)
        (folder / "notes").mkdir(exist_ok=True)
        self.log = str(folder / "audit.log")
        self.signer = load_or_create(str(folder / "signing.key"))
        self.storage = Storage(str(folder / "authority.db"))
        self.journal = Journal(self.log, self.signer.sign)
        self.clock = Clock()
        self.wall = Clock()
        self.wall.now = 1_800_000_000.0
        self.key = SoftKey()
        self.start()
        if setup:
            self.setup(self.key)

    def start(self) -> None:
        self.authority = Authority(self.config, self.storage, self.journal, monotonic=self.clock, wall=self.wall)

    def setup(self, key: SoftKey, label: str = "Laptop") -> None:
        begun = self.authority.begin("setup", {"code": self.authority.new_setup_code(), "label": label})
        self.authority.complete(begun["ceremony"], key.create(begun["options"]))

    def prove(self, kind: str, key: SoftKey | None = None, **data) -> dict:
        begun = self.authority.begin(kind, data)
        return self.authority.complete(begun["ceremony"], (key or self.key).get(begun["options"]))

    def ask(self, action: str = "hello") -> str:
        return self.authority.request(action, "because")["request"]

    def digest(self, ident: str) -> str:
        return next(r["digest"] for r in self.authority.overview()["requests"] if r["id"] == ident)

    def approve(self, ident: str, key: SoftKey | None = None) -> dict:
        return self.prove("approve", key, request=ident, digest=self.digest(ident))

    def state(self, ident: str) -> str:
        return self.authority.status(ident)["state"]

    def events(self) -> list[dict]:
        with open(self.log) as file:
            return [json.loads(line) for line in file]


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


@pytest.fixture
def make_world(tmp_path):
    return lambda **options: World(tmp_path, **options)


