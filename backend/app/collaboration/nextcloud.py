"""Clients WebDAV du stockage de l'entreprise, au nom de la personne (socle) : Nextcloud (1.0.2),
ownCloud et tout serveur WebDAV (1.0.7). Un seul moteur, trois variantes (`Flavour`).

Chaque appel porte le jeton de la personne (délégation OAuth, `docauth`) ou, pour un serveur
WebDAV sans OAuth, son identifiant et son mot de passe d'application, et passe par le client
sortant contrôlé (`outbound.request` : une résolution, pas de redirection, délai et taille bornés).
Les adresses sont toujours construites sur l'hôte de la source déclarée par l'administration,
jamais sur une adresse collée ni sur une adresse renvoyée par le serveur.

- Nextcloud : un dossier se retrouve par son `fileid` (recherche WebDAV dans l'arbre de la
  personne) : un dossier partagé peut porter un autre nom, ou être rangé ailleurs, chez chacun.
- ownCloud Server 10 : même `fileid`, retrouvé par `meta-path-for-user` (pas de recherche WebDAV).
- WebDAV générique : pas d'identifiant stable ; un dossier se désigne par son chemin sous
  l'adresse déclarée. Déplacé ou renommé chez la source, il est à relier.
- Seuls la recherche, la lecture des propriétés, le dépôt (`PUT`) et la création d'un dossier
  (`MKCOL`) sont appelés, et seulement dans le dossier relié : Nextcloud ne connaît pas de portée,
  le jeton ouvre tout le compte de la personne.
- Aucune réponse n'est gardée : chaque liste est lue chez la source à l'ouverture.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx

from app.collaboration.sources import Entry, SourceError
from app.collaboration.sources import segment as _plain
from app.core.config import Settings
from app.core.outbound import TIMEOUT, TRANSFER, Fetched, Forbidden, Unavailable, request

#: Transport des appels ; remplacé par des réponses enregistrées dans les tests
TRANSPORT: httpx.BaseTransport | None = None
#: Réponse lue au plus (liste d'un dossier)
MAX_BYTES = 4_000_000

DAV = "{DAV:}"
OC = "{http://owncloud.org/ns}"

PROPS = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
 <d:prop><d:displayname/><d:getcontentlength/><d:getlastmodified/><d:resourcetype/>
 <oc:fileid/><oc:size/><oc:permissions/></d:prop>
</d:propfind>"""

META = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
 <d:prop><oc:meta-path-for-user/><d:resourcetype/></d:prop>
</d:propfind>"""

SEARCH = """<?xml version="1.0" encoding="utf-8"?>
<d:searchrequest xmlns:d="DAV:" xmlns:oc="http://owncloud.org/ns">
 <d:basicsearch>
  <d:select><d:prop><oc:fileid/><d:resourcetype/></d:prop></d:select>
  <d:from><d:scope><d:href>/files/{user}</d:href><d:depth>infinity</d:depth></d:scope></d:from>
  <d:where><d:eq><d:prop><oc:fileid/></d:prop><d:literal>{fileid}</d:literal></d:eq></d:where>
 </d:basicsearch>
</d:searchrequest>"""


@dataclass(frozen=True)
class Flavour:
    """Variante d'un serveur WebDAV : comment s'y connecter et retrouver un dossier."""

    kind: str
    #: Nom dans les messages qui citent un chiffre (les autres sont communs et traduits)
    name: str
    #: False : identifiant et mot de passe d'application (en-tête Basic), sans OAuth
    oauth: bool = True
    #: Retrouver un dossier : `search` (Nextcloud), `meta` (ownCloud), `path` (WebDAV générique)
    locate: str = "search"


NEXTCLOUD = Flavour("nextcloud", "Nextcloud")
OWNCLOUD = Flavour("owncloud", "ownCloud", locate="meta")
WEBDAV = Flavour("webdav", "Le serveur WebDAV", oauth=False, locate="path")
#: Messages communs aux trois variantes, traduits une fois
UNREADABLE = "Réponse du stockage de l'entreprise illisible"
NOT_FOUND = "Dossier introuvable dans le stockage de l'entreprise"


def origin(base_url: str) -> str:
    parsed = urlparse(base_url.strip())
    return f"{parsed.scheme}://{parsed.netloc}"


def root(base_url: str) -> str:
    """Adresse du serveur sans barre finale (Nextcloud peut vivre dans un sous-chemin)."""
    return base_url.strip().rstrip("/")


def authorize_url(base_url: str) -> str:
    return f"{root(base_url)}/index.php/apps/oauth2/authorize"


def token_url(base_url: str) -> str:
    return f"{root(base_url)}/index.php/apps/oauth2/api/v1/token"


def web_url(base_url: str, fileid: str) -> str:
    return f"{root(base_url)}/f/{quote(fileid, safe='')}"


FILEID = re.compile(r"^\d{1,20}$")


def parse_link(base_url: str, pasted: str, flavour: Flavour = NEXTCLOUD) -> str:
    """Référence d'une adresse collée : `fileid` (Nextcloud, ownCloud) ou chemin sous l'adresse
    déclarée (WebDAV). L'hôte doit être celui de la source ; un lien public (`/s/<jeton>`) est
    refusé : c'est un secret, pas une référence. Lève ValueError."""
    link = urlparse(pasted.strip())
    source = urlparse(root(base_url))
    if link.scheme not in ("https", "http") or not link.hostname:
        raise ValueError("Adresse invalide : collez l'adresse du dossier ouvert dans le stockage")
    if link.username or link.password:
        raise ValueError("Adresse refusée : elle contient un identifiant")
    if (link.hostname or "").lower() != (source.hostname or "").lower() or (
        link.port != source.port
    ):
        raise ValueError("Ce dossier n'est pas sur le stockage de l'organisation")
    path = unquote(link.path)
    if flavour.locate == "path":
        return path_ref(base_url, path)
    if re.search(r"/s/[^/]+", path):
        raise ValueError("Lien public refusé : ouvrez le dossier et collez l'adresse de la page")
    query = parse_qs(link.query)
    candidates = list(query.get("fileid", []))
    found = re.search(r"/f/(\d+)", path) or re.search(r"/apps/files/[^/]+/(\d+)", path)
    if found:
        candidates.insert(0, found.group(1))
    for value in candidates:
        if FILEID.match(value):
            return value
    raise ValueError(
        "Adresse sans identifiant de dossier : ouvrez le dossier, puis copiez l'adresse"
    )


#: Un chemin WebDAV gardé comme référence : segments sans `.`, `..` ni caractère de contrôle
MAX_REF = 300


def path_ref(base_url: str, path: str) -> str:
    """Chemin (décodé) d'un élément sous l'adresse déclarée, tel qu'on le garde : `/a/b/`.
    ValueError s'il sort de l'adresse déclarée ou contient un segment douteux."""
    base = unquote(urlparse(root(base_url)).path).rstrip("/")
    if path != base and not path.startswith(base + "/"):
        raise ValueError("Ce dossier n'est pas sous l'adresse WebDAV de l'organisation")
    parts = [p for p in path[len(base) :].split("/") if p]
    if any(p in (".", "..") or any(ord(c) < 32 for c in p) or "\\" in p for p in parts):
        raise ValueError("Adresse refusée")
    # Un dossier garde sa barre finale, un fichier non
    ref = "/" + "/".join(parts) + ("/" if parts and path.endswith("/") else "")
    if len(ref) > MAX_REF:
        raise ValueError("Adresse trop longue")
    return ref


def path_href(base_url: str, ref: str) -> str:
    """Adresse WebDAV (chemin encodé) d'une référence gardée ; 404 si elle est douteuse."""
    parts = [p for p in ref.split("/") if p]
    if (
        not ref.startswith("/")
        or len(ref) > MAX_REF
        or any(p in (".", "..") or "\\" in p or any(ord(c) < 32 for c in p) for p in parts)
    ):
        raise SourceError(404, NOT_FOUND)
    base = urlparse(root(base_url)).path.rstrip("/")
    href = base + "/" + "/".join(quote(p, safe="") for p in parts)
    return href + "/" if parts and ref.endswith("/") else href


def _call(
    settings: Settings,
    base_url: str,
    token: str,
    method: str,
    href: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = TIMEOUT,
    flavour: Flavour = NEXTCLOUD,
) -> Fetched:
    f = flavour
    if not href.startswith("/"):
        raise SourceError(502, UNREADABLE)
    scheme = "Bearer" if f.oauth else "Basic"
    sent = {"authorization": f"{scheme} {token}", "accept": "application/xml", **(headers or {})}
    try:
        fetched = request(
            settings,
            method,
            origin(base_url) + href,
            content=body,
            headers=sent,
            allow_private=True,
            timeout=timeout,
            max_bytes=MAX_BYTES,
            transport=TRANSPORT,
        )
    except Forbidden as error:
        raise SourceError(502, str(error)) from error
    except Unavailable as error:
        raise SourceError(503, f"{f.name} injoignable : réessayez dans {error.wait} s") from error
    except httpx.TimeoutException as error:
        raise SourceError(
            504, "Stockage de l'entreprise trop lent à répondre : réessayez"
        ) from error
    except httpx.HTTPError as error:
        raise SourceError(502, "Stockage de l'entreprise injoignable") from error
    if fetched.status == 401:
        raise SourceError(401, "Connexion au stockage de l'entreprise expirée ou retirée")
    if fetched.status == 403:
        raise SourceError(403, "Vous n'avez pas accès à ce dossier dans le stockage")
    if fetched.status == 404:
        raise SourceError(404, NOT_FOUND)
    if fetched.status in (405, 409, 412):
        raise SourceError(409, "Un élément porte déjà ce nom à cet endroit")
    if fetched.status == 413 or fetched.status == 507:
        raise SourceError(
            409, "Le stockage refuse le fichier : place insuffisante ou trop volumineux"
        )
    if fetched.status >= 400:
        raise SourceError(502, f"{f.name} a répondu {fetched.status}")
    return fetched


def dav_root(base_url: str) -> str:
    return urlparse(root(base_url)).path + "/remote.php/dav"


def _entries(base_url: str, body: bytes, flavour: Flavour = NEXTCLOUD) -> list[Entry]:
    try:
        tree = ET.fromstring(body)
    except ET.ParseError as error:
        raise SourceError(502, UNREADABLE) from error
    out = []
    for response in tree.findall(f"{DAV}response"):
        href = response.findtext(f"{DAV}href") or ""
        prop = None
        for stat in response.findall(f"{DAV}propstat"):
            if " 200 " in (stat.findtext(f"{DAV}status") or ""):
                prop = stat.find(f"{DAV}prop")
        if prop is None or not href:
            continue
        href = urlparse(href).path  # certains serveurs rendent une adresse complète
        fileid = (prop.findtext(f"{OC}fileid") or "").strip()
        folder = prop.find(f"{DAV}resourcetype/{DAV}collection") is not None
        size_text = prop.findtext(f"{OC}size") or prop.findtext(f"{DAV}getcontentlength") or "0"
        modified = None
        if prop.findtext(f"{DAV}getlastmodified"):
            try:
                modified = parsedate_to_datetime(prop.findtext(f"{DAV}getlastmodified") or "")
            except (TypeError, ValueError):
                modified = None
        permissions = prop.findtext(f"{OC}permissions")
        name = prop.findtext(f"{DAV}displayname") or unquote(href.rstrip("/").rsplit("/", 1)[-1])
        href = href if not folder or href.endswith("/") else href + "/"
        if flavour.locate == "path":
            # Ni identifiant ni droits annoncés : la référence est le chemin, et le serveur
            # refusera lui-même un dépôt interdit
            try:
                ref = path_ref(base_url, unquote(href))
            except ValueError:
                continue
            url, writable = origin(base_url) + href, True
        else:
            perms = permissions or ""
            ref, url = fileid, web_url(base_url, fileid) if fileid else ""
            writable = ("C" in perms or "K" in perms) if folder else "W" in perms
        out.append(
            Entry(
                ref=ref,
                name=name,
                folder=folder,
                size=int(size_text) if size_text.isdigit() else 0,
                modified=modified,
                url=url,
                href=href,
                writable=writable,
            )
        )
    return out


def locate(
    settings: Settings,
    base_url: str,
    account: str,
    token: str,
    fileid: str,
    flavour: Flavour = NEXTCLOUD,
) -> str:
    """Chemin WebDAV, dans l'arbre de la personne, de l'élément `fileid` (ou de la référence
    `path` d'un serveur WebDAV) ; 404 si elle ne le voit pas."""
    if flavour.locate == "path":
        return path_href(base_url, fileid)
    if not FILEID.match(fileid):
        raise SourceError(404, NOT_FOUND)
    if flavour.locate == "meta":
        return _meta(settings, base_url, account, token, fileid, flavour)
    body = SEARCH.format(user=_xml(account), fileid=fileid).encode()
    fetched = _call(
        settings,
        base_url,
        token,
        "SEARCH",
        dav_root(base_url) + "/",
        body=body,
        headers={"content-type": "text/xml; charset=utf-8"},
    )
    prefix = f"{dav_root(base_url)}/files/{quote(account)}/"
    for entry in _entries(base_url, fetched.body):
        if entry.ref == fileid and (entry.href.startswith(prefix) or entry.href == prefix):
            return entry.href
    raise SourceError(404, NOT_FOUND)


def _meta(
    settings: Settings, base_url: str, account: str, token: str, fileid: str, flavour: Flavour
) -> str:
    """ownCloud Server 10 : chemin de l'élément chez la personne, par `meta-path-for-user`."""
    fetched = _call(
        settings,
        base_url,
        token,
        "PROPFIND",
        f"{dav_root(base_url)}/meta/{fileid}",
        body=META.encode(),
        headers={"depth": "0", "content-type": "text/xml; charset=utf-8"},
        flavour=flavour,
    )
    try:
        tree = ET.fromstring(fetched.body)
    except ET.ParseError as error:
        raise SourceError(502, UNREADABLE) from error
    path = (tree.findtext(f".//{OC}meta-path-for-user") or "").strip()
    folder = tree.find(f".//{DAV}resourcetype/{DAV}collection") is not None
    parts = [p for p in path.split("/") if p]
    if not path or any(p in (".", "..") or any(ord(c) < 32 for c in p) for p in parts):
        raise SourceError(404, NOT_FOUND)
    href = f"{dav_root(base_url)}/files/{quote(account)}/" + "/".join(quote(p) for p in parts)
    return href + "/" if folder and parts else href


def _xml(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def listing(
    settings: Settings, base_url: str, token: str, href: str, flavour: Flavour = NEXTCLOUD
) -> tuple[Entry, list[Entry]]:
    """Le dossier et son contenu direct (dossiers d'abord, puis par nom)."""
    fetched = _call(
        settings,
        base_url,
        token,
        "PROPFIND",
        href,
        body=PROPS.encode(),
        headers={"depth": "1", "content-type": "text/xml; charset=utf-8"},
        flavour=flavour,
    )
    entries = _entries(base_url, fetched.body, flavour)
    here = next((e for e in entries if e.href.rstrip("/") == href.rstrip("/")), None)
    if here is None:
        raise SourceError(502, UNREADABLE)
    inside = [e for e in entries if e is not here and e.href.startswith(here.href)]
    inside.sort(key=lambda e: (not e.folder, e.name.lower()))
    return here, inside


def info(
    settings: Settings, base_url: str, token: str, href: str, flavour: Flavour = NEXTCLOUD
) -> Entry:
    fetched = _call(
        settings,
        base_url,
        token,
        "PROPFIND",
        href,
        body=PROPS.encode(),
        headers={"depth": "0", "content-type": "text/xml; charset=utf-8"},
        flavour=flavour,
    )
    entries = _entries(base_url, fetched.body, flavour)
    if not entries:
        raise SourceError(502, UNREADABLE)
    return entries[0]


def check_login(settings: Settings, base_url: str, token: str, flavour: Flavour) -> None:
    """L'identifiant et le mot de passe ouvrent l'adresse déclarée (serveur WebDAV) ;
    SourceError 401 sinon."""
    info(settings, base_url, token, urlparse(root(base_url)).path.rstrip("/") + "/", flavour)


def segment(name: str) -> str:
    """Un seul segment de chemin, encodé : jamais de sortie du dossier relié."""
    return quote(_plain(name), safe="")


def upload(
    settings: Settings,
    base_url: str,
    token: str,
    folder_href: str,
    name: str,
    data: bytes,
    flavour: Flavour = NEXTCLOUD,
) -> Entry:
    """Dépôt d'un fichier neuf : un fichier du même nom n'est jamais écrasé (409)."""
    href = folder_href.rstrip("/") + "/" + segment(name)
    _call(
        settings,
        base_url,
        token,
        "PUT",
        href,
        body=data,
        headers={"if-none-match": "*", "content-type": "application/octet-stream"},
        timeout=TRANSFER,
        flavour=flavour,
    )
    return info(settings, base_url, token, href, flavour)


def make_folder(
    settings: Settings,
    base_url: str,
    token: str,
    parent_href: str,
    name: str,
    flavour: Flavour = NEXTCLOUD,
) -> Entry:
    href = parent_href.rstrip("/") + "/" + segment(name) + "/"
    _call(settings, base_url, token, "MKCOL", href, flavour=flavour)
    return info(settings, base_url, token, href, flavour)


def child_folder(
    settings: Settings,
    base_url: str,
    token: str,
    parent_href: str,
    name: str,
    flavour: Flavour = NEXTCLOUD,
) -> Entry:
    """Sous-dossier `name` du dossier, créé s'il manque (« Tâches », « Demande »)."""
    href = parent_href.rstrip("/") + "/" + segment(name) + "/"
    try:
        return info(settings, base_url, token, href, flavour)
    except SourceError as error:
        if error.status != 404:
            raise
    return make_folder(settings, base_url, token, parent_href, name, flavour)


class Dav:
    """Le contrat des sources (`sources.SourceClient`) pour un serveur WebDAV de la variante
    `flavour` : Nextcloud, ownCloud ou WebDAV générique."""

    TIMEOUT = TIMEOUT

    def __init__(self, flavour: Flavour):
        self.flavour = flavour
        #: Connexion par identifiant et mot de passe d'application, sans OAuth
        self.PASSWORD = not flavour.oauth

    @property
    def TRANSPORT(self) -> httpx.BaseTransport | None:  # noqa: N802 - même nom que le module
        return TRANSPORT

    def authorize_url(self, source: Any) -> str:
        return authorize_url(source.base_url or "")

    def token_url(self, source: Any) -> str:
        return token_url(source.base_url or "")

    def oauth_scope(self, source: Any) -> str | None:
        return None

    def account_name(self, settings: Settings, source: Any, tokens: dict) -> str:
        return str(tokens.get("user_id") or "").strip()

    def resolve(
        self, settings: Settings, source: Any, account: str, token: str, pasted: str
    ) -> Entry:
        base, f = source.base_url or "", self.flavour
        ref = parse_link(base, pasted, f)
        return info(settings, base, token, locate(settings, base, account, token, ref, f), f)

    def locate(self, settings: Settings, source: Any, account: str, token: str, ref: str) -> str:
        return locate(settings, source.base_url or "", account, token, ref, self.flavour)

    def within(self, settings: Settings, source: Any, token: str, folder: str, inner: str) -> bool:
        return inner.startswith(folder.rstrip("/") + "/")

    def listing(
        self, settings: Settings, source: Any, token: str, href: str
    ) -> tuple[Entry, list[Entry]]:
        return listing(settings, source.base_url or "", token, href, self.flavour)

    def info(self, settings: Settings, source: Any, token: str, href: str) -> Entry:
        return info(settings, source.base_url or "", token, href, self.flavour)

    def upload(
        self, settings: Settings, source: Any, token: str, folder: str, name: str, data: bytes
    ) -> Entry:
        return upload(settings, source.base_url or "", token, folder, name, data, self.flavour)

    def make_folder(
        self, settings: Settings, source: Any, token: str, parent: str, name: str
    ) -> Entry:
        return make_folder(settings, source.base_url or "", token, parent, name, self.flavour)

    def child_folder(
        self, settings: Settings, source: Any, token: str, parent: str, name: str
    ) -> Entry:
        return child_folder(settings, source.base_url or "", token, parent, name, self.flavour)


CLIENT = Dav(NEXTCLOUD)
CLIENTS = {f.kind: Dav(f) for f in (NEXTCLOUD, OWNCLOUD, WEBDAV)}
