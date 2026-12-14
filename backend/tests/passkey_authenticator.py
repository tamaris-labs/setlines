"""Faux authentificateur pour les tests (repris de la console) : produit les réponses qu'un
navigateur renvoie pour une passkey, avec une vraie clé ES256 ou Ed25519."""

from __future__ import annotations

import hashlib
import json
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.identity.webauthn import b64url, unb64url


def cbor(value) -> bytes:
    def head(major: int, arg: int) -> bytes:
        if arg < 24:
            return bytes([major << 5 | arg])
        for info, size in ((24, 1), (25, 2), (26, 4), (27, 8)):
            if arg < 1 << (8 * size):
                return bytes([major << 5 | info]) + arg.to_bytes(size, "big")
        raise ValueError(arg)

    if value is None:
        return b"\xf6"
    if isinstance(value, bool):
        return bytes([0xF5 if value else 0xF4])
    if isinstance(value, int):
        return head(0, value) if value >= 0 else head(1, -1 - value)
    if isinstance(value, bytes):
        return head(2, len(value)) + value
    if isinstance(value, str):
        raw = value.encode()
        return head(3, len(raw)) + raw
    if isinstance(value, list):
        return head(4, len(value)) + b"".join(cbor(v) for v in value)
    if isinstance(value, dict):
        return head(5, len(value)) + b"".join(cbor(k) + cbor(v) for k, v in value.items())
    raise TypeError(value)


class Authenticator:
    def __init__(self, rp_id: str, origin: str, kind: str = "es256"):
        self.rp_id, self.origin, self.kind = rp_id, origin, kind
        self.credential_id = os.urandom(16)
        self.count = 0
        self.user_handle: bytes | None = None
        if kind == "es256":
            self.key = ec.generate_private_key(ec.SECP256R1())
            numbers = self.key.public_key().public_numbers()
            self.cose = cbor(
                {
                    1: 2,
                    3: -7,
                    -1: 1,
                    -2: numbers.x.to_bytes(32, "big"),
                    -3: numbers.y.to_bytes(32, "big"),
                }
            )
        else:
            self.key = ed25519.Ed25519PrivateKey.generate()
            from cryptography.hazmat.primitives import serialization

            raw = self.key.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw
            )
            self.cose = cbor({1: 1, 3: -8, -1: 6, -2: raw})

    def _auth_data(self, flags: int, attested: bool) -> bytes:
        data = hashlib.sha256(self.rp_id.encode()).digest() + bytes([flags])
        data += struct.pack(">I", self.count)
        if attested:
            data += bytes(16) + struct.pack(">H", len(self.credential_id))
            data += self.credential_id + self.cose
        return data

    def _client(self, kind: str, challenge: str, origin: str | None = None) -> bytes:
        return json.dumps(
            {"type": kind, "challenge": challenge, "origin": origin or self.origin}
        ).encode()

    def create(self, options: dict, *, flags: int = 0x45, origin: str | None = None) -> dict:
        public = options["publicKey"]
        self.user_handle = unb64url(public["user"]["id"])
        client = self._client("webauthn.create", public["challenge"], origin)
        attestation = cbor({"fmt": "none", "attStmt": {}, "authData": self._auth_data(flags, True)})
        return {
            "id": b64url(self.credential_id),
            "rawId": b64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(client),
                "attestationObject": b64url(attestation),
            },
        }

    def get(self, options: dict, *, flags: int = 0x05, count: int | None = None) -> dict:
        self.count = self.count + 1 if count is None else count
        client = self._client("webauthn.get", options["publicKey"]["challenge"])
        auth = self._auth_data(flags, False)
        signed = auth + hashlib.sha256(client).digest()
        if self.kind == "es256":
            signature = self.key.sign(signed, ec.ECDSA(hashes.SHA256()))
        else:
            signature = self.key.sign(signed)
        return {
            "id": b64url(self.credential_id),
            "rawId": b64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": b64url(client),
                "authenticatorData": b64url(auth),
                "signature": b64url(signature),
                "userHandle": b64url(self.user_handle or b""),
            },
        }
