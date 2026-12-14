"""Clients des sources du stockage de l'entreprise (1.0.3) : une seule façon de parler à chacune.

Le stockage d'un projet (`storage`), la connexion de chaque personne (`docauth`) et le réglage
de l'administration (`storage_admin`) ne connaissent que ce contrat ; chaque source le remplit :
Nextcloud, ownCloud et serveur WebDAV au socle ; Microsoft 365 (Graph : SharePoint et OneDrive)
et Google Drive (1.0.7) dans la version Pro, qui s'inscrivent au registre des extensions
(`hooks["documents.graph"]`, `hooks["documents.google"]`) et que la licence ouvre
(`documents_m365`, `documents_google`). Sans elle, une source Pro est ignorée : les fichiers des
projets vivent alors dans Setlines, et rien n'est effacé chez la source.

Un élément se désigne par deux chaînes opaques pour l'appelant :
- `ref`, sa référence stable, gardée sur le lien d'un projet (Nextcloud : `fileid` ; Graph :
  `driveId:itemId`) ;
- `href`, l'adresse où la personne l'atteint (Nextcloud : chemin WebDAV dans son arbre, qui
  dépend d'elle ; Graph : la référence elle-même).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, cast

import httpx

from app.core.config import Settings
from app.core.extensions import REGISTRY, licence_allows


class SourceError(Exception):
    """Refus ou panne de la source ; `status` : 401 (jeton refusé), 403, 404, 409 (existe déjà),
    502 (injoignable ou réponse illisible), 503 (coupe-circuit ouvert), 504 (délai dépassé)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


@dataclass
class Entry:
    ref: str
    name: str
    folder: bool
    size: int
    modified: datetime | None
    url: str  # ouverture chez la source
    href: str  # adresse de l'élément pour la personne
    writable: bool = False


class SourceClient(Protocol):
    """Ce que le socle demande à une source. `source` est la `DocumentSource` de l'organisation."""

    TIMEOUT: float

    #: Transport des appels ; remplacé par des réponses enregistrées dans les tests
    @property
    def TRANSPORT(self) -> httpx.BaseTransport | None: ...  # noqa: N802 - nom du module

    def authorize_url(self, source: Any) -> str: ...

    def token_url(self, source: Any) -> str: ...

    #: Portées demandées à la connexion ; None : la source n'en connaît pas
    def oauth_scope(self, source: Any) -> str | None: ...

    def account_name(self, settings: Settings, source: Any, tokens: dict) -> str:
        """Nom du compte de la personne, lu dans la réponse du point d'émission ou chez la
        source ; vide si on ne sait pas le lire."""
        ...

    def resolve(
        self, settings: Settings, source: Any, account: str, token: str, pasted: str
    ) -> Entry:
        """L'élément désigné par une adresse collée, vu avec le jeton de la personne.
        ValueError : adresse refusée (autre hôte, identifiant, lien anonyme) ; SourceError :
        refus de la source."""
        ...

    def locate(self, settings: Settings, source: Any, account: str, token: str, ref: str) -> str:
        """`href` de l'élément `ref` pour la personne ; SourceError 404 si elle ne le voit pas."""
        ...

    def within(self, settings: Settings, source: Any, token: str, folder: str, inner: str) -> bool:
        """`inner` est-il dans le dossier `folder` (deux `href`) ?"""
        ...

    def listing(
        self, settings: Settings, source: Any, token: str, href: str
    ) -> tuple[Entry, list[Entry]]:
        """Le dossier et son contenu direct, dossiers d'abord, puis par nom."""
        ...

    def info(self, settings: Settings, source: Any, token: str, href: str) -> Entry: ...

    def upload(
        self, settings: Settings, source: Any, token: str, folder: str, name: str, data: bytes
    ) -> Entry:
        """Dépôt d'un fichier neuf ; un fichier du même nom n'est jamais écrasé (409)."""
        ...

    def make_folder(
        self, settings: Settings, source: Any, token: str, parent: str, name: str
    ) -> Entry: ...

    def child_folder(
        self, settings: Settings, source: Any, token: str, parent: str, name: str
    ) -> Entry:
        """Sous-dossier `name`, créé s'il manque."""
        ...


#: Sources connues : WebDAV au socle (Nextcloud, ownCloud, serveur WebDAV), Microsoft 365 et
#: Google Drive en Pro
KIND_VALUES = ("nextcloud", "owncloud", "webdav", "graph", "google")
#: Sources du socle, toujours disponibles
CORE_KINDS = ("nextcloud", "owncloud", "webdav")

#: Fonction Pro qui ouvre SharePoint et OneDrive
GRAPH_FEATURE = "documents_m365"
GRAPH_HOOK = "documents.graph"
#: Fonction Pro qui ouvre Google Drive (1.0.7)
GOOGLE_FEATURE = "documents_google"
GOOGLE_HOOK = "documents.google"
#: Sources de la version Pro : leur client au registre, la fonction que la licence doit ouvrir
PRO_SOURCES = {"graph": (GRAPH_HOOK, GRAPH_FEATURE), "google": (GOOGLE_HOOK, GOOGLE_FEATURE)}


def segment(name: str) -> str:
    """Un seul segment de chemin, non encodé : jamais de sortie du dossier relié."""
    if (
        not name
        or name in (".", "..")
        or any(c in name for c in "/\\")
        or any(ord(c) < 32 for c in name)
    ):
        raise SourceError(409, "Nom refusé")
    return name


def uses_password(client: Any) -> bool:
    """La source se relie par identifiant et mot de passe d'application (WebDAV), sans OAuth."""
    return bool(getattr(client, "PASSWORD", False))


def pro_available(kind: str, tenant: Any) -> bool:
    """La version Pro est là, avec le client de cette source, et la licence l'ouvre."""
    hook, feature = PRO_SOURCES.get(kind, ("", ""))
    return bool(hook) and hook in REGISTRY.hooks and licence_allows(feature, tenant)


def graph_available(tenant: Any) -> bool:
    """La version Pro est là, avec son client Graph, et la licence ouvre Microsoft 365."""
    return pro_available("graph", tenant)


def client_for(kind: str, tenant: Any) -> SourceClient | None:
    """Le client de la source, ou None s'il n'est pas disponible pour cette organisation."""
    if kind in CORE_KINDS:
        from app.collaboration import nextcloud

        return nextcloud.CLIENTS[kind]
    if kind in PRO_SOURCES and pro_available(kind, tenant):
        return cast(SourceClient, REGISTRY.hooks[PRO_SOURCES[kind][0]])
    return None
