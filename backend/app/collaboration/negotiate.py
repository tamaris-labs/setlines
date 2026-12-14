"""Dossier réseau au nom de chaque personne (1.0.8, lot 2) : acceptation du jeton SPNEGO.

Sur les seules routes du dossier réseau, quelle que soit la façon dont la personne s'est
connectée à Setlines, le navigateur présente un ticket Kerberos (en-tête `Authorization:
Negotiate`). Le serveur l'accepte avec la table de clés de son compte de service, vérifie que le
ticket est bien celui de la personne connectée, et obtient en retour l'identité déléguée
(S4U2Proxy, délégation « Kerberos uniquement ») qui ouvre le partage en son nom (`smb.py`).

Refusés : NTLM (aucune délégation possible, et le navigateur se rabat dessus quand il n'a pas de
ticket), un ticket d'une autre personne que celle connectée, un compte qui ne permet pas la
délégation. Rien n'est gardé après la requête : ni ticket, ni identité déléguée, ni en-tête
`Authorization` au journal.
"""

from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from typing import Any, Protocol

from fastapi import status

from app.core.kerberos import KerberosConfig
from app.core.refusals import Refusal

#: Jeton présenté au-delà : refusé avant toute analyse (un ticket AD avec un gros PAC tient
#: dans 48 Ko, limite par défaut des en-têtes de Windows)
MAX_TOKEN = 64 * 1024
#: Identifiant NTLMSSP en DER (1.3.6.1.4.1.311.2.2.10), proposé dans un SPNEGO sans Kerberos
NTLM_OID = bytes.fromhex("060a2b06010401823702020a")
#: Kerberos v5 (1.2.840.113554.1.2.2) et sa variante historique de Microsoft (1.2.840.48018.1.2.2)
KERBEROS_OIDS = (
    bytes.fromhex("06092a864886f712010202"),
    bytes.fromhex("06092a864882f712010202"),
)

#: Raisons d'un refus : code stable et message montré à la personne (l'interface propose
#: alors le chemin à copier, la version simple)
REASONS: dict[str, tuple[int, str, str]] = {
    "negotiate": (
        status.HTTP_401_UNAUTHORIZED,
        "network_folder.negotiate",
        "Ticket Windows attendu : ouvrez Setlines depuis un poste du domaine",
    ),
    "ntlm": (
        status.HTTP_403_FORBIDDEN,
        "network_folder.ntlm",
        "Votre navigateur a présenté NTLM : seul Kerberos ouvre le dossier réseau. Demandez à "
        "votre service informatique d'ajouter Setlines aux sites autorisés du navigateur",
    ),
    "invalid": (
        status.HTTP_403_FORBIDDEN,
        "network_folder.ticket_refused",
        "Ticket Windows refusé par Setlines",
    ),
    "other_person": (
        status.HTTP_403_FORBIDDEN,
        "network_folder.other_person",
        "Le ticket Windows de ce poste n'est pas celui de la personne connectée à Setlines",
    ),
    "no_delegation": (
        status.HTTP_403_FORBIDDEN,
        "network_folder.no_delegation",
        "Votre compte Windows ne permet pas la délégation (compte sensible ou groupe Protected "
        "Users) : le dossier réseau reste accessible par son chemin",
    ),
}


class NegotiateRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason

    def refusal(self) -> Refusal:
        code_http, code, message = REASONS[self.reason]
        # Défi seulement quand aucun ticket n'a été présenté : après un ticket refusé ou NTLM,
        # un nouveau défi ferait tourner le navigateur en boucle
        headers = {"WWW-Authenticate": "Negotiate"} if self.reason == "negotiate" else None
        return Refusal(code_http, code, message, headers=headers)


@dataclass
class Accepted:
    """Ticket accepté : nom Kerberos de la personne (`jdupont@AD.EXEMPLE.FR`), identité déléguée
    (opaque, propre à la bibliothèque), réponse d'authentification mutuelle éventuelle."""

    principal: str
    delegated: Any
    reply: bytes | None = None


class Acceptor(Protocol):
    def accept(self, token: bytes) -> Accepted: ...


def read_token(header: str | None) -> bytes:
    """Jeton SPNEGO de l'en-tête `Authorization`. NTLM refusé, qu'il arrive seul ou proposé
    dans SPNEGO sans Kerberos."""
    if not header or not header.strip():
        raise NegotiateRefused("negotiate")
    scheme, _, value = header.strip().partition(" ")
    if scheme.lower() == "ntlm":
        raise NegotiateRefused("ntlm")
    if scheme.lower() != "negotiate" or not value.strip():
        raise NegotiateRefused("negotiate")
    if len(value) > MAX_TOKEN * 4 // 3 + 4:
        raise NegotiateRefused("invalid")
    try:
        token = base64.b64decode(value.strip(), validate=True)
    except (binascii.Error, ValueError):
        raise NegotiateRefused("invalid") from None
    if not token:
        raise NegotiateRefused("invalid")
    if token.startswith(b"NTLMSSP\x00"):
        raise NegotiateRefused("ntlm")
    if NTLM_OID in token and not any(oid in token for oid in KERBEROS_OIDS):
        raise NegotiateRefused("ntlm")
    return token


def same_person(principal: str, realm: str, known: str | None, email: str | None) -> bool:
    """Le ticket est-il celui de la personne connectée ? Son nom Kerberos connu (saisi par
    l'administrateur ou reçu à la connexion unique), sinon son adresse quand l'organisation
    donne l'adresse pour nom Windows (UPN). Jamais appris au premier ticket présenté : un ticket
    ne fait pas un compte. Le royaume doit être celui du serveur."""
    name, _, ticket_realm = principal.rpartition("@")
    if not name or ticket_realm.upper() != realm.upper():
        return False
    if known:
        return principal.casefold() == known.strip().casefold()
    return bool(email) and principal.casefold() == (email or "").strip().casefold()


class GssAcceptor:
    """Acceptation par la bibliothèque Kerberos du serveur (MIT, `gssapi`), avec la table de clés
    du compte de service, en usage « both » : c'est ce qui permet à la bibliothèque de demander,
    à l'acceptation, le ticket délégué (S4U2Proxy) vers les seuls services déclarés."""

    def __init__(self, cfg: KerberosConfig) -> None:
        self.cfg = cfg

    def accept(self, token: bytes) -> Accepted:
        import gssapi

        # Tout l'échange sous le même filet : la bibliothèque peut aussi lever son erreur en
        # lisant l'état du contexte (`complete`), pas seulement à `step` (essai réel du 12/12 :
        # ticket chiffré en RC4, refusé). Jamais de 500 : un ticket refusé est invalide.
        try:
            name = gssapi.Name(self.cfg.principal, gssapi.NameType.kerberos_principal)
            creds = gssapi.Credentials(name=name, usage="both")
            ctx = gssapi.SecurityContext(creds=creds, usage="accept")
            reply = ctx.step(token)
            # Kerberos s'accepte en un seul échange : un contexte inachevé (NTLM négocié par
            # SPNEGO, mécanisme inconnu) est refusé
            if not ctx.complete:
                raise NegotiateRefused("ntlm")
            delegated = ctx.delegated_creds
            principal = str(ctx.initiator_name)
        except gssapi.exceptions.GSSError:
            raise NegotiateRefused("invalid") from None
        if delegated is None:
            raise NegotiateRefused("no_delegation")
        return Accepted(principal, delegated, reply)


def accept(
    acceptor: Acceptor,
    header: str | None,
    realm: str,
    known: str | None,
    email: str | None,
) -> Accepted:
    """Jeton lu, accepté, puis rapproché de la personne connectée ; NegotiateRefused sinon."""
    accepted = acceptor.accept(read_token(header))
    if not same_person(accepted.principal, realm, known, email):
        raise NegotiateRefused("other_person")
    return accepted
