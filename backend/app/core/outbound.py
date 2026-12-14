"""Appels sortants vers une adresse saisie par une organisation (audit du 27 octobre, T-07).

Fournisseur de connexion unique (découverte, clés, jetons, userinfo), fournisseur d'IA
compatible OpenAI et dépôts de code (0.3.1, E26) : leur adresse est choisie par l'administration
d'une organisation. Sans contrôle, le serveur pourrait être conduit à interroger ce qu'il est seul
à joindre (SSRF).

- Toujours refusés : adresses locales au lien (169.254.0.0/16, fe80::/10), où vivent les
  métadonnées des hébergeurs cloud, et adresses non routables (0.0.0.0, multicast…).
- Réseau privé et boucle locale (10/8, 192.168/16, 127/8…) : permis en auto-hébergement, où un
  annuaire interne ou un modèle d'IA local sont l'usage normal ; interdits quand le serveur
  héberge plusieurs organisations (SETLINE_OUTBOUND_ALLOW_PRIVATE=false). Un appelant peut
  encore le restreindre (`allow_private=False`), jamais l'élargir.
- Hors réseau privé, HTTPS seulement.

`check` contrôle l'adresse puis laisse le client HTTP la résoudre à nouveau : un nom dont la
résolution change entre les deux (« DNS rebinding ») n'est pas couvert. `fetch` ferme ce trou :
il résout une seule fois, contrôle toutes les adresses obtenues, puis se connecte à l'adresse
contrôlée (le nom reste dans l'en-tête Host et dans le SNI, le certificat est vérifié sur le
nom). Il borne aussi la durée et la taille de la réponse, et ne suit aucune redirection.
`post` fait de même pour un envoi (webhooks, 0.6.1), `request` pour toute méthode (WebDAV du
stockage de l'entreprise : PROPFIND, SEARCH, PUT, MKCOL, 1.0.2).

Autorité de certification interne (1.0.2) : un annuaire ADFS ou un Nextcloud du réseau interne
présente souvent un certificat émis par l'autorité de l'organisation. Les fichiers `.pem` ou
`.crt` déposés dans `SETLINE_OUTBOUND_CA_DIR` (kit : `autorites/`) s'ajoutent aux autorités
publiques, pour chaque appel sortant ; rien n'est lu de l'environnement (`trust_env=False`).

Tenue des appels (1.0.4, `docs/etudes/appels-sortants-1.0.4.md`) :

- **Délai total** : `timeout` borne l'appel entier, réponse lue comprise, et non plus chaque
  étape seulement : connexion en `CONNECT` s au plus, attente de la réponse au plus le délai, et
  un serveur qui répond au compte-gouttes est coupé à l'échéance entre deux lectures.
  Deux valeurs pour tous : `TIMEOUT` (8 s, lecture et appels courts) et `TRANSFER` (30 s, dépôt
  d'un fichier) ; l'assistant garde son réglage (`ai_timeout`).
- **Coupe-circuit** par hôte : après `TRIPS` échecs de réseau de suite (injoignable, délai
  dépassé), l'hôte n'est plus appelé pendant `COOL` s ; l'appel échoue aussitôt (`Unavailable`),
  sans tenir un fil d'exécution ni une place de la base. Un essai passe à l'échéance : réussi, le
  circuit se referme ; manqué, il se rouvre pour deux fois plus longtemps (`COOL_MAX` au plus).
  Seules les pannes de réseau comptent, jamais une réponse du serveur (401, 404, 429, 5xx) : une
  organisation qui se trompe de réglage ou qui est limitée par son fournisseur ne coupe rien pour
  les autres. Mémoire propre au processus, sans donnée de personne : l'hôte et un compteur.
"""

from __future__ import annotations

import ipaddress
import logging
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import ParseResult, urlparse

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

#: Délai total d'un appel (lecture, appel court) et taille maximale d'une réponse de `fetch`
TIMEOUT = 8.0
#: Délai total d'un dépôt de fichier (corps jusqu'à quelques Mo)
TRANSFER = 30.0
#: Établissement de la connexion (TCP et TLS) : un hôte qui ne répond pas est vite écarté
CONNECT = 3.0
MAX_BYTES = 2_000_000

#: Coupe-circuit : échecs de réseau de suite avant d'ouvrir, durée d'ouverture et plafond (s)
TRIPS = 3
COOL = 30.0
COOL_MAX = 300.0


class Forbidden(ValueError):
    """Adresse refusée ; le message dit pourquoi, en français."""


class Unavailable(httpx.TransportError):
    """Hôte coupé par le coupe-circuit : l'appel n'est pas tenté. Classée parmi les erreurs de
    réseau de httpx, elle suit le traitement déjà en place chez chaque appelant."""

    def __init__(self, host: str, wait: float) -> None:
        self.host = host
        self.wait = max(1, round(wait))
        super().__init__(f"{host} injoignable : nouvel essai possible dans {self.wait} s")


@dataclass
class _Circuit:
    failures: int = 0
    opened_until: float = 0.0
    cool: float = COOL
    probing: bool = False


#: Circuits gardés en mémoire avant d'oublier ceux qui n'ont pas coupé (relecture 1.0.4)
MAX_CIRCUITS = 2000


class Breaker:
    """Coupe-circuit par hôte (voir l'en-tête du module)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._circuits: dict[str, _Circuit] = {}

    def before(self, key: str) -> None:
        """Lève Unavailable si le circuit est ouvert ; laisse passer un seul essai à l'échéance."""
        now = time.monotonic()
        with self._lock:
            c = self._circuits.get(key)
            if c is None or c.failures < TRIPS:
                return
            if now < c.opened_until or c.probing:
                raise Unavailable(key, max(c.opened_until - now, 1))
            c.probing = True

    def success(self, key: str) -> None:
        with self._lock:
            self._circuits.pop(key, None)

    def failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            if key not in self._circuits and len(self._circuits) >= MAX_CIRCUITS:
                # Beaucoup d'hôtes distincts en échec : on oublie ceux qui n'ont pas coupé
                for k in [k for k, v in self._circuits.items() if v.failures < TRIPS]:
                    del self._circuits[k]
            c = self._circuits.setdefault(key, _Circuit())
            if c.probing:
                c.cool = min(c.cool * 2, COOL_MAX)
            c.probing = False
            c.failures += 1
            if c.failures >= TRIPS:
                c.opened_until = now + c.cool
                logger.warning("Coupe-circuit ouvert pour %s (%d s)", key, c.cool)

    def state(self) -> dict[str, float]:
        """Hôtes coupés et secondes restantes (supervision, tests)."""
        now = time.monotonic()
        with self._lock:
            return {
                k: round(c.opened_until - now, 1)
                for k, c in self._circuits.items()
                if c.failures >= TRIPS and c.opened_until > now
            }

    def reset(self) -> None:
        with self._lock:
            self._circuits.clear()


BREAKER = Breaker()


def _addresses(host: str) -> list[ipaddress._BaseAddress]:
    try:
        return [ipaddress.ip_address(host)]
    except ValueError:
        pass
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as error:
        raise Forbidden(f"Nom introuvable : {host}") from error
    return [ipaddress.ip_address(info[4][0].split("%", 1)[0]) for info in infos]


def _private(address: ipaddress._BaseAddress) -> bool:
    return address.is_private or address.is_loopback


def _verdict(
    settings: Settings, url: str, allow_private: bool, operator: bool = False
) -> tuple[ParseResult, list[ipaddress._BaseAddress]]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("https", "http") or not parsed.hostname:
        raise Forbidden("Adresse invalide : http(s)://… attendu")
    try:
        _ = parsed.port
    except ValueError:
        raise Forbidden("Adresse invalide : port incorrect") from None
    addresses = _addresses(parsed.hostname)
    for address in addresses:
        if address.is_link_local or address.is_unspecified or address.is_multicast:
            raise Forbidden(f"Adresse réservée refusée : {parsed.hostname}")
        if address.is_reserved and not _private(address):
            raise Forbidden(f"Adresse réservée refusée : {parsed.hostname}")
        # Ni publique ni du réseau interne déclaré (CGNAT 100.64/10, NAT64…) : refusée (revue 0.3.1)
        if not getattr(address, "is_global", False) and not _private(address):
            raise Forbidden(f"Adresse réservée refusée : {parsed.hostname}")
    internal = any(_private(a) for a in addresses)
    # Adresse réglée par l'opérateur (modèle d'IA local) : le réseau interne reste permis
    if internal and not operator and not (settings.outbound_allow_private and allow_private):
        raise Forbidden(
            f"Adresse du réseau interne refusée sur ce serveur : {parsed.hostname} "
            "(SETLINE_OUTBOUND_ALLOW_PRIVATE)"
        )
    if parsed.scheme == "http" and not internal:
        raise Forbidden("HTTPS obligatoire hors du réseau interne")
    return parsed, addresses


def check(settings: Settings, url: str, allow_private: bool = True) -> str:
    """Rend l'adresse si elle peut être appelée ; lève Forbidden sinon."""
    _verdict(settings, url, allow_private)
    return url


@lru_cache(maxsize=4)
def _context(folder: str, stamp: tuple) -> ssl.SSLContext:
    import certifi

    context = ssl.create_default_context(cafile=certifi.where())
    for name, _ in stamp:
        try:
            context.load_verify_locations(cafile=str(Path(folder) / name))
        except (ssl.SSLError, OSError, ValueError):
            # Un fichier illisible ne coupe pas les autres appels : il est ignoré et signalé
            logger.warning("Autorité de certification illisible ignorée : %s", name)
    return context


def verify(settings: Settings) -> ssl.SSLContext | bool:
    """Contexte TLS des appels sortants : autorités publiques, plus celles de l'organisation
    déposées dans `outbound_ca_dir` (relu quand un fichier change)."""
    folder = Path(settings.outbound_ca_dir or "")
    if not settings.outbound_ca_dir or not folder.is_dir():
        return True
    stamp = tuple(
        sorted(
            (f.name, f.stat().st_mtime_ns)
            for f in folder.iterdir()
            if f.is_file() and f.suffix.lower() in (".pem", ".crt")
        )
    )
    return _context(str(folder), stamp) if stamp else True


@dataclass
class Fetched:
    status: int
    body: bytes
    headers: dict[str, str]


def fetch(
    settings: Settings,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    allow_private: bool = False,
    timeout: float = TIMEOUT,
    max_bytes: int = MAX_BYTES,
    transport: httpx.BaseTransport | None = None,
) -> Fetched:
    """GET contrôlé : une seule résolution, connexion à l'adresse contrôlée, délai et taille
    bornés, pas de redirection. Lève Forbidden (adresse, taille) ou httpx.HTTPError (réseau).

    `transport` ne sert qu'aux tests (aucun appel réseau)."""
    return _send(settings, "GET", url, None, headers, allow_private, timeout, max_bytes, transport)


#: Réponse lue au plus par `post` : seul le statut compte (webhooks)
POST_MAX_BYTES = 65_536


def post(
    settings: Settings,
    url: str,
    content: bytes,
    *,
    headers: dict[str, str] | None = None,
    allow_private: bool = False,
    timeout: float = TIMEOUT,
    max_bytes: int = POST_MAX_BYTES,
    transport: httpx.BaseTransport | None = None,
    operator: bool = False,
    scope: str | None = None,
    idle: float | None = None,
) -> Fetched:
    """POST contrôlé (webhooks, 0.6.1 ; assistant, 1.0.4) : mêmes gardes que `fetch` (une
    résolution, adresse contrôlée, pas de redirection, délai et taille de la réponse bornés).
    `operator` : adresse réglée par l'opérateur, réseau interne permis (modèle d'IA local).
    `scope` : coupe-circuit propre à une organisation, pour une adresse qu'elle saisit sur un
    hôte partagé (canal Teams sur `logic.azure.com`, webhook) : l'une ne coupe pas les autres.
    `idle` : silence toléré avant la première réponse et entre deux morceaux (assistant en flux,
    1.0.6) ; `timeout` reste le délai total."""
    return _send(
        settings,
        "POST",
        url,
        content,
        headers,
        allow_private,
        timeout,
        max_bytes,
        transport,
        operator,
        scope,
        idle,
    )


def request(
    settings: Settings,
    method: str,
    url: str,
    *,
    content: bytes | None = None,
    headers: dict[str, str] | None = None,
    allow_private: bool = False,
    timeout: float = TIMEOUT,
    max_bytes: int = MAX_BYTES,
    transport: httpx.BaseTransport | None = None,
) -> Fetched:
    """Appel contrôlé de toute méthode (PROPFIND, SEARCH, PUT, MKCOL…) : mêmes gardes que
    `fetch` (une résolution, adresse contrôlée, pas de redirection, délai et taille bornés)."""
    return _send(
        settings, method, url, content, headers, allow_private, timeout, max_bytes, transport
    )


def _send(
    settings: Settings,
    method: str,
    url: str,
    content: bytes | None,
    headers: dict[str, str] | None,
    allow_private: bool,
    timeout: float,
    max_bytes: int,
    transport: httpx.BaseTransport | None,
    operator: bool = False,
    scope: str | None = None,
    idle: float | None = None,
) -> Fetched:
    parsed, addresses = _verdict(settings, url, allow_private, operator)
    host = parsed.hostname or ""
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    key = f"{scope}|{host}:{port}" if scope else f"{host}:{port}"
    BREAKER.before(key)
    try:
        fetched = _exchange(
            settings,
            method,
            parsed,
            addresses,
            port,
            content,
            headers,
            timeout,
            max_bytes,
            transport,
            idle,
        )
    except (httpx.TimeoutException, httpx.NetworkError, httpx.ProxyError):
        BREAKER.failure(key)
        raise
    except BaseException:
        BREAKER.success(key)  # l'hôte a répondu (réponse trop grande, illisible…)
        raise
    BREAKER.success(key)
    return fetched


def _exchange(
    settings: Settings,
    method: str,
    parsed: ParseResult,
    addresses: list[ipaddress._BaseAddress],
    port: int,
    content: bytes | None,
    headers: dict[str, str] | None,
    timeout: float,
    max_bytes: int,
    transport: httpx.BaseTransport | None,
    idle: float | None = None,
) -> Fetched:
    host = parsed.hostname or ""
    deadline = time.monotonic() + timeout
    wait = min(idle, timeout) if idle else timeout
    ip = str(addresses[0])
    literal = f"[{ip}]" if ":" in ip else ip
    target = parsed._replace(netloc=f"{literal}:{port}").geturl()
    sent = dict(headers or {})
    named = f"[{host}]" if ":" in host else host
    sent["Host"] = named if parsed.port is None else f"{named}:{parsed.port}"
    sent.setdefault("Accept", "application/json")
    extensions = {"sni_hostname": host} if parsed.scheme == "https" else {}
    with httpx.Client(
        # Connexion au plus CONNECT s, chaque attente au plus le délai ; l'appel entier est
        # coupé à l'échéance entre deux lectures
        timeout=httpx.Timeout(wait, connect=min(CONNECT, wait)),
        follow_redirects=False,
        transport=transport,
        trust_env=False,
        verify=verify(settings),
    ) as client:
        with client.stream(
            method, target, headers=sent, content=content, extensions=extensions
        ) as response:
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > max_bytes:
                    raise Forbidden("Réponse trop volumineuse")
                if time.monotonic() > deadline:
                    # Délai total : un serveur qui répond au compte-gouttes est coupé (1.0.4)
                    raise httpx.ReadTimeout("Délai total dépassé")
            return Fetched(response.status_code, bytes(body), dict(response.headers))
