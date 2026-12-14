"""Dossier réseau au nom de chaque personne (1.0.8, lot 3) : client SMB délégué.

Ouvre le partage Windows avec l'identité déléguée de la personne (`negotiate.py`) : Windows
applique ses propres droits, Setlines n'en a aucun. Chaque requête a son cache de tickets en
mémoire et son cache de connexions SMB ; les deux sont détruits à la fin de la requête, si bien
qu'aucune session SMB ni aucun ticket ne passe d'une personne à une autre.

Garde-fous : seuls les serveurs de fichiers déclarés (SETLINE_SMB_SERVERS) sont joints ; un nom
de fichier ou de sous-dossier est un seul segment (ni `..`, ni séparateur) ; le dépôt ne
remplace jamais un fichier existant et respecte le plafond des pièces jointes.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

#: Délai d'établissement de la connexion au serveur de fichiers, en secondes
CONNECT_TIMEOUT = 10
#: Lecture en flux, par morceaux
CHUNK = 256 * 1024
#: Caractères interdits dans un nom Windows, plus les caractères de contrôle
FORBIDDEN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
#: Noms réservés de Windows
RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?$", re.I)
UNC = re.compile(r"^\\\\([^\\]+)\\([^\\]+)((?:\\[^\\]+)*)\\?$")

# Codes NTSTATUS rendus par le serveur de fichiers
ACCESS_DENIED = (0xC0000022, 0xC000006D, 0xC00000CC)  # refusé, ouverture de session, partage
MISSING = (0xC0000034, 0xC000003A, 0xC000000F)  # nom, chemin, fichier introuvables
COLLISION = (0xC0000035,)


class SmbError(Exception):
    """Refus ou panne du partage. `status` reprend la convention des sources de documents
    (403 refusé, 404 disparu, 409 existe déjà, 422 nom refusé, 502 injoignable, 504 lent)."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Location:
    """Emplacement d'un dossier réseau : serveur (nom complet), partage, chemin dans le partage."""

    server: str
    share: str
    parts: tuple[str, ...]

    def unc(self, *more: str) -> str:
        return "\\\\" + "\\".join((self.server, self.share, *self.parts, *more))


@dataclass(frozen=True)
class Entry:
    name: str
    folder: bool
    size: int
    modified: datetime | None


def segment(name: str) -> str:
    """Nom de fichier ou de sous-dossier : un seul segment, sans séparateur ni `..` ; 422 sinon."""
    name = (name or "").strip()
    if (
        not name
        or name in (".", "..")
        or len(name) > 255
        or FORBIDDEN.search(name)
        or RESERVED.match(name)
        or name.endswith((".", " "))
    ):
        raise SmbError(422, 'Nom refusé : un seul nom, sans \\ / : * ? " < > |')
    return name


def locate(path: str, servers: tuple[str, ...]) -> Location:
    """Chemin `\\\\serveur\\partage\\dossier` relié au projet → emplacement, si le serveur est
    déclaré. Le nom court d'un serveur (`\\\\fichiers\\…`) est complété par le domaine quand un
    seul serveur déclaré porte ce nom."""
    m = UNC.match((path or "").strip())
    if not m:
        raise SmbError(422, "Chemin réseau invalide")
    server = m.group(1).lower()
    if "." not in server:
        matches = [s for s in servers if s.split(".", 1)[0] == server]
        server = matches[0] if len(matches) == 1 else server
    if server not in servers:
        raise SmbError(403, "Serveur de fichiers non déclaré pour le dossier réseau")
    parts = tuple(segment(p) for p in m.group(3).split("\\") if p)
    return Location(server, segment(m.group(2)), parts)


class Share(Protocol):
    def list(self, *sub: str) -> list[Entry]: ...

    def read(self, *path: str) -> Iterator[bytes]: ...

    def write(self, data: bytes, *path: str) -> None: ...

    def close(self) -> None: ...


def _error(exc: BaseException) -> SmbError:
    """Exception de la pile SMB ou Kerberos → refus lisible ; le détail technique n'est pas
    rendu à la personne."""
    status = getattr(exc, "ntstatus", None)
    if status in ACCESS_DENIED:
        return SmbError(403, "Vous n'avez pas accès à ce dossier")
    if status in MISSING:
        return SmbError(404, "Dossier ou fichier introuvable sur le partage")
    if status in COLLISION:
        return SmbError(409, "Un fichier porte déjà ce nom dans le dossier")
    if isinstance(exc, TimeoutError):
        return SmbError(504, "Serveur de fichiers trop lent à répondre : réessayez")
    name = type(exc).__name__
    if name in ("GSSError", "SpnegoError", "BadMechanismError", "InvalidTokenError"):
        # Ticket vers cifs/<serveur> refusé par le contrôleur : délégation non déclarée
        return SmbError(403, "Délégation refusée par le domaine pour ce serveur de fichiers")
    return SmbError(502, "Serveur de fichiers injoignable")


class DelegatedShare:
    """Partage ouvert au nom de la personne, pour la durée d'une requête. À fermer (`close`, ou
    `with`) : connexion SMB coupée, cache de tickets détruit."""

    def __init__(self, location: Location, delegated: Any) -> None:
        import gssapi.raw
        import spnego

        self.location = location
        self._ccache = f"MEMORY:setlines-{uuid.uuid4().hex}"
        try:
            gssapi.raw.store_cred_into(
                {b"ccache": self._ccache.encode()}, delegated, usage="initiate", overwrite=True
            )
        except Exception as exc:  # noqa: BLE001 - ticket expiré ou refusé : refus, pas d'erreur 500
            destroy_ccache(self._ccache)
            raise _error(exc) from None
        self._cache: dict[str, Any] = {}
        self._auth = {
            "username": spnego.KerberosCCache(ccache=self._ccache),
            "auth_protocol": "kerberos",
            "connection_cache": self._cache,
            "connection_timeout": CONNECT_TIMEOUT,
        }

    def __enter__(self) -> DelegatedShare:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def list(self, *sub: str) -> list[Entry]:
        import smbclient

        try:
            entries = []
            for e in smbclient.scandir(self.location.unc(*sub), **self._auth):
                info = e.stat()
                entries.append(
                    Entry(
                        e.name,
                        e.is_dir(),
                        0 if e.is_dir() else int(info.st_size),
                        datetime.fromtimestamp(info.st_mtime, UTC) if info.st_mtime else None,
                    )
                )
            return entries
        except Exception as exc:  # noqa: BLE001 - toute panne de la pile devient un refus lisible
            raise _error(exc) from None

    def read(self, *path: str) -> Iterator[bytes]:
        """Ouvre le fichier tout de suite (un refus arrive avant la réponse), puis le rend en
        flux ; fermé à la fin du flux ou s'il est abandonné."""
        import smbclient

        try:
            f = smbclient.open_file(self.location.unc(*path), mode="rb", **self._auth)
        except Exception as exc:  # noqa: BLE001
            raise _error(exc) from None

        def chunks() -> Iterator[bytes]:
            try:
                while chunk := f.read(CHUNK):
                    yield chunk
            finally:
                f.close()

        return chunks()

    def write(self, data: bytes, *path: str) -> None:
        import smbclient

        try:
            # « x » : création seule, jamais un fichier existant remplacé
            with smbclient.open_file(self.location.unc(*path), mode="xb", **self._auth) as f:
                f.write(data)
        except Exception as exc:  # noqa: BLE001
            raise _error(exc) from None

    def close(self) -> None:
        import smbclient

        try:
            smbclient.reset_connection_cache(connection_cache=self._cache)
        except Exception:  # noqa: BLE001, S110 - fermeture au mieux, le cache est jeté
            pass
        self._cache.clear()
        destroy_ccache(self._ccache)


def destroy_ccache(name: str) -> None:
    """Détruit le cache de tickets en mémoire de la requête (bibliothèque krb5)."""
    import krb5

    try:
        ctx = krb5.init_context()
        krb5.cc_destroy(ctx, krb5.cc_resolve(ctx, name.encode()))
    except krb5.Krb5Error:
        pass
