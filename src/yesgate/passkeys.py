"""Passkey ceremonies (WebAuthn).

A ceremony is prepared here for one purpose and one exact object, and its challenge can be used once, for two minutes.
What a ceremony allows is read from this side when it completes, never from what the browser sends back.
"""

import secrets
from dataclasses import dataclass, field

from fido2.server import Fido2Server, reject_cross_origin
from fido2.utils import websafe_encode
from fido2.webauthn import (
    AttestedCredentialData,
    AuthenticationResponse,
    PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity,
    RegistrationResponse,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from . import Refusal
from .storage import Passkey, Storage

LIFETIME_S = 120
MAX_PENDING = 32
RP_ID = "localhost"


@dataclass
class Ceremony:
    purpose: str
    subject: dict
    expires: float
    state: object = field(repr=False, default=None)


class Passkeys:
    """Called under the authority's lock."""

    def __init__(self, storage: Storage, origin: str, monotonic):
        self._storage = storage
        self._clock = monotonic
        self._pending: dict[str, Ceremony] = {}
        # The port is part of the comparison: another program on localhost must not be able to relay a passkey.
        self._server = Fido2Server(
            PublicKeyCredentialRpEntity(id=RP_ID, name="Yesgate"), verify_origin=lambda value: value == origin,
            verify_top_origin=reject_cross_origin)

    def open(self, purpose: str, subject: dict, state: object) -> str:
        now = self._clock()
        self._pending = {key: c for key, c in self._pending.items() if c.expires > now}
        while len(self._pending) >= MAX_PENDING:
            del self._pending[next(iter(self._pending))]
        ident = secrets.token_urlsafe(24)
        self._pending[ident] = Ceremony(purpose, subject, now + LIFETIME_S, state)
        return ident

    def take(self, ident: str) -> Ceremony:
        """Remove the ceremony before checking anything: a failed attempt cannot be tried again."""
        ceremony = self._pending.pop(ident, None)
        if ceremony is None or ceremony.expires <= self._clock():
            raise Refusal("ceremony-expired")
        return ceremony

    def begin_registration(self, subject: dict) -> tuple[str, dict]:
        user = PublicKeyCredentialUserEntity(id=self._storage.user_handle(), name="owner", display_name="Owner")
        options, state = self._server.register_begin(
            user,
            credentials=[AttestedCredentialData(p.data) for p in self._storage.passkeys()],
            resident_key_requirement=ResidentKeyRequirement.PREFERRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        )
        return self.open("register", subject, state), dict(options)

    def begin_proof(self, purpose: str, subject: dict) -> tuple[str, dict]:
        known = [AttestedCredentialData(p.data) for p in self._storage.passkeys()]
        if not known:
            raise Refusal("no-passkey")
        options, state = self._server.authenticate_begin(
            known, user_verification=UserVerificationRequirement.REQUIRED)
        return self.open(purpose, subject, state), dict(options)

    def finish_registration(self, ceremony: Ceremony, response: object, label: str, created: int) -> Passkey:
        try:
            data = self._server.register_complete(ceremony.state, RegistrationResponse.from_dict(response))
            credential = data.credential_data
            ident = websafe_encode(credential.credential_id)
        except Exception:  # The library raises many kinds of errors on hostile input: all mean "refused".
            raise Refusal("passkey-refused") from None
        if self._storage.known(ident):
            raise Refusal("passkey-already-known")
        return Passkey(ident, bytes(credential), data.counter, label, created)

    def finish_proof(self, ceremony: Ceremony, response: object) -> tuple[Passkey, int]:
        """Return the passkey that signed, and its new counter."""
        known = {p.id: p for p in self._storage.passkeys()}
        try:
            answer = AuthenticationResponse.from_dict(response)
            used = self._server.authenticate_complete(
                ceremony.state, [AttestedCredentialData(p.data) for p in known.values()], answer)
            passkey = known[websafe_encode(used.credential_id)]
            counter = answer.response.authenticator_data.counter
        except Exception:
            raise Refusal("passkey-refused") from None
        # A counter that does not move forward means a copied key. Synchronised passkeys always send 0.
        if (counter or passkey.counter) and counter <= passkey.counter:
            raise Refusal("passkey-refused")
        return passkey, counter
