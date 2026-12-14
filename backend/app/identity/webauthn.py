"""Passkeys (WebAuthn niveau 2), au plus juste (0.7.0) : reprise du module de la console
(`console/setline_console/webauthn.py`, relu en rc.26), mêmes vérifications.

- Enregistrement : attestation non demandée (`none`) et non vérifiée ; on ne cherche pas à
  savoir quel appareil porte la clé, seulement à garder sa clé publique. On vérifie le défi,
  l'origine, l'empreinte du domaine, la présence et la vérification de la personne (biométrie
  ou code de l'appareil : la passkey vaut alors deux facteurs).
- Connexion : mêmes vérifications, plus la signature et le compteur de l'authentificateur
  (un compteur qui recule trahit une clé copiée).
- Algorithmes : ES256 (-7), EdDSA (-8), RS256 (-257), ceux des appareils courants.

Seule dépendance : `cryptography`, déjà utilisée. Le décodeur CBOR ne lit que ce que produisent
les authentificateurs (entiers, octets, textes, listes, tables, booléens) : toute autre forme
est refusée.

La console et l'application sont deux paquets séparés : le module de la console est exclu du
contrôle des doublons (`.jscpd.json`) ; une correction de l'un se reporte dans l'autre.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import struct
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, padding, rsa

ALGORITHMS = (-7, -8, -257)

FLAG_UP = 0x01
FLAG_UV = 0x04
FLAG_AT = 0x40


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64url(text: str) -> bytes:
    if not isinstance(text, str):
        raise WebAuthnError("Réponse du navigateur illisible")
    try:
        return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except (binascii.Error, ValueError) as exc:
        raise WebAuthnError("Réponse du navigateur illisible") from exc


class WebAuthnError(ValueError):
    """Cérémonie refusée ; le message reste général pour ne rien apprendre à un attaquant."""


# --- CBOR (RFC 8949), lecture seulement ---


def cbor_decode(data: bytes, offset: int = 0, depth: int = 0) -> tuple[object, int]:
    """Valeur lue à `offset` et position qui suit."""
    if depth > 8:
        raise WebAuthnError("CBOR trop imbriqué")
    try:
        initial = data[offset]
    except IndexError as exc:
        raise WebAuthnError("CBOR tronqué") from exc
    major, info = initial >> 5, initial & 0x1F
    offset += 1
    if info < 24:
        arg = info
    elif info in (24, 25, 26, 27):
        size = 1 << (info - 24)
        if offset + size > len(data):
            raise WebAuthnError("CBOR tronqué")
        arg = int.from_bytes(data[offset : offset + size], "big")
        offset += size
    else:
        raise WebAuthnError("CBOR non pris en charge")

    if major == 0:
        return arg, offset
    if major == 1:
        return -1 - arg, offset
    if major in (2, 3):
        if offset + arg > len(data):
            raise WebAuthnError("CBOR tronqué")
        raw = data[offset : offset + arg]
        offset += arg
        if major == 2:
            return bytes(raw), offset
        try:
            return bytes(raw).decode("utf-8"), offset
        except UnicodeDecodeError as exc:
            raise WebAuthnError("CBOR : texte illisible") from exc
    if major == 4:
        items = []
        for _ in range(arg):
            item, offset = cbor_decode(data, offset, depth + 1)
            items.append(item)
        return items, offset
    if major == 5:
        table: dict = {}
        for _ in range(arg):
            key, offset = cbor_decode(data, offset, depth + 1)
            if isinstance(key, (list, dict)):
                raise WebAuthnError("CBOR non pris en charge")
            # Clé répétée (revue rc.26) : le CBOR des authentificateurs est canonique ; deux
            # lectures d'une même table ne doivent pas pouvoir diverger
            if key in table:
                raise WebAuthnError("CBOR non pris en charge")
            table[key], offset = cbor_decode(data, offset, depth + 1)
        return table, offset
    if major == 7 and info in (20, 21, 22):
        return {20: False, 21: True, 22: None}[info], offset
    raise WebAuthnError("CBOR non pris en charge")


# --- Clés COSE ---


def cose_public_key(raw: bytes):
    key, end = cbor_decode(raw)
    if not isinstance(key, dict) or end != len(raw):
        raise WebAuthnError("Clé publique illisible")
    kty, alg = key.get(1), key.get(3)
    if kty == 2 and alg == -7 and key.get(-1) == 1:
        x, y = key.get(-2), key.get(-3)
        if not (isinstance(x, bytes) and isinstance(y, bytes) and len(x) == len(y) == 32):
            raise WebAuthnError("Clé publique illisible")
        return alg, ec.EllipticCurvePublicNumbers(
            int.from_bytes(x, "big"), int.from_bytes(y, "big"), ec.SECP256R1()
        ).public_key()
    if kty == 1 and alg == -8 and key.get(-1) == 6:
        x = key.get(-2)
        if not (isinstance(x, bytes) and len(x) == 32):
            raise WebAuthnError("Clé publique illisible")
        return alg, ed25519.Ed25519PublicKey.from_public_bytes(x)
    if kty == 3 and alg == -257:
        n, e = key.get(-1), key.get(-2)
        if not (isinstance(n, bytes) and isinstance(e, bytes) and len(n) >= 256):
            raise WebAuthnError("Clé publique illisible")
        return alg, rsa.RSAPublicNumbers(
            int.from_bytes(e, "big"), int.from_bytes(n, "big")
        ).public_key()
    raise WebAuthnError("Algorithme de clé non pris en charge")


def verify_signature(cose: bytes, signature: bytes, signed: bytes) -> None:
    alg, key = cose_public_key(cose)
    try:
        if alg == -7:
            key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
        elif alg == -8:
            key.verify(signature, signed)
        else:
            key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature as exc:
        raise WebAuthnError("Signature refusée") from exc


# --- Données de l'authentificateur ---


@dataclass
class AuthData:
    flags: int
    sign_count: int
    credential_id: bytes | None = None
    public_key: bytes | None = None


def parse_auth_data(raw: bytes, rp_id: str, *, attested: bool) -> AuthData:
    if len(raw) < 37:
        raise WebAuthnError("Données de l'authentificateur tronquées")
    if not hmac.compare_digest(raw[:32], hashlib.sha256(rp_id.encode()).digest()):
        raise WebAuthnError("Domaine de la passkey inattendu")
    flags = raw[32]
    (count,) = struct.unpack(">I", raw[33:37])
    if not flags & FLAG_UP or not flags & FLAG_UV:
        raise WebAuthnError("Présence et vérification de la personne exigées")
    data = AuthData(flags=flags, sign_count=count)
    if attested:
        if not flags & FLAG_AT or len(raw) < 55:
            raise WebAuthnError("Clé absente de l'enregistrement")
        (length,) = struct.unpack(">H", raw[53:55])
        start = 55
        data.credential_id = raw[start : start + length]
        if len(data.credential_id) != length or length == 0:
            raise WebAuthnError("Identifiant de clé tronqué")
        _, end = cbor_decode(raw, start + length)
        data.public_key = raw[start + length : end]
    return data


def check_client_data(raw: bytes, kind: str, challenge: str, origin: str) -> None:
    try:
        client = json.loads(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise WebAuthnError("Réponse du navigateur illisible") from exc
    if not isinstance(client, dict) or client.get("type") != kind:
        raise WebAuthnError("Cérémonie inattendue")
    if not hmac.compare_digest(str(client.get("challenge", "")), challenge):
        raise WebAuthnError("Défi inattendu")
    if client.get("origin") != origin or client.get("crossOrigin"):
        raise WebAuthnError("Origine inattendue")


# --- Cérémonies ---


def same_id(credential: dict, raw_id: bytes) -> None:
    """`id` (base64url) et `rawId` désignent la même clé (relecture sécurité de la 0.7.0)."""
    if not hmac.compare_digest(str(credential.get("id", "")), b64url(raw_id)):
        raise WebAuthnError("Identifiant de clé incohérent")


@dataclass
class Registered:
    credential_id: bytes
    public_key: bytes
    algorithm: int
    sign_count: int


def verify_registration(credential: dict, *, challenge: str, origin: str, rp_id: str) -> Registered:
    try:
        response = credential["response"]
        client_raw = unb64url(response["clientDataJSON"])
        attestation = unb64url(response["attestationObject"])
        raw_id = unb64url(credential["rawId"])
    except (KeyError, TypeError, ValueError) as exc:
        raise WebAuthnError("Réponse du navigateur incomplète") from exc
    same_id(credential, raw_id)
    check_client_data(client_raw, "webauthn.create", challenge, origin)
    obj, end = cbor_decode(attestation)
    if not isinstance(obj, dict) or end != len(attestation):
        raise WebAuthnError("Attestation illisible")
    auth_raw = obj.get("authData")
    if not isinstance(auth_raw, bytes):
        raise WebAuthnError("Attestation illisible")
    data = parse_auth_data(auth_raw, rp_id, attested=True)
    if not hmac.compare_digest(data.credential_id or b"", raw_id):
        raise WebAuthnError("Identifiant de clé incohérent")
    if data.credential_id is None or data.public_key is None:
        raise WebAuthnError("Clé absente de l'enregistrement")
    algorithm, _ = cose_public_key(data.public_key)
    return Registered(data.credential_id, data.public_key, algorithm, data.sign_count)


def verify_assertion(
    credential: dict, *, challenge: str, origin: str, rp_id: str, public_key: bytes, sign_count: int
) -> int:
    """Nouveau compteur si la connexion est valable."""
    try:
        response = credential["response"]
        client_raw = unb64url(response["clientDataJSON"])
        auth_raw = unb64url(response["authenticatorData"])
        signature = unb64url(response["signature"])
    except (KeyError, TypeError, ValueError) as exc:
        raise WebAuthnError("Réponse du navigateur incomplète") from exc
    check_client_data(client_raw, "webauthn.get", challenge, origin)
    data = parse_auth_data(auth_raw, rp_id, attested=False)
    verify_signature(public_key, signature, auth_raw + hashlib.sha256(client_raw).digest())
    if (data.sign_count or sign_count) and data.sign_count <= sign_count:
        raise WebAuthnError("Compteur de la passkey en recul : clé possiblement copiée")
    return data.sign_count
