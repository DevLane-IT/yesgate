"""Yesgate: explicit permissions, passkey approval, signed audit log."""

VERSION = "0.1.0"


class Refusal(Exception):
    """An operation was refused. `reason` is a short fixed word that never contains user data."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason
