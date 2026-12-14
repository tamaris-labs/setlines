"""Dossier réseau au nom de chaque personne (1.0.8) : configuration Kerberos du serveur.

Sur les seules routes du dossier réseau, le serveur accepte le jeton SPNEGO que présente le
navigateur (l'identité de la personne), puis s'en sert pour ouvrir le partage en son nom, par
délégation contrainte « Kerberos uniquement » (S4U2Proxy) vers `cifs/<serveur>`. Ce module écrit
seulement la configuration de la bibliothèque Kerberos (krb5.conf, table de clés, cache
anti-rejeu) et contrôle les réglages. Il n'importe pas `gssapi`, absent des postes de
développement et de la CI : `available()` le cherche à la demande.

Jamais : transition de protocole (S4U2Self), délégation sans contrainte, compte de service qui
lit les partages, ticket gardé après la requête (docs/plan-1.0.8.md).
"""

from __future__ import annotations

import importlib.util
import os
import re
import tempfile
from collections.abc import MutableMapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from app.core.config import Settings

#: Royaume Kerberos : celui de l'Active Directory, en majuscules (AD.EXEMPLE.FR)
REALM = re.compile(r"^[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?(?:\.[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?)+$")
#: Nom complet d'une machine (contrôleur, serveur de fichiers), port facultatif pour un
#: contrôleur : Kerberos exige le nom complet, jamais une adresse IP ni un nom court
_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_NAME = rf"{_LABEL}(?:\.{_LABEL})*\.[a-z](?:[a-z0-9-]*[a-z0-9])?"
HOST = re.compile(rf"^{_NAME}$")
KDC = re.compile(rf"^{_NAME}(?::\d{{1,5}})?$")
#: Chiffrements admis : AES seulement (RC4 et DES refusés), comme le demande la procédure
#: (`ktpass /crypto AES256-SHA1`)
ENCTYPES = (
    "aes256-cts-hmac-sha1-96 aes128-cts-hmac-sha1-96 "
    "aes256-cts-hmac-sha384-192 aes128-cts-hmac-sha256-128"
)


@dataclass(frozen=True)
class KerberosConfig:
    realm: str
    kdcs: tuple[str, ...]
    #: Nom sous lequel les personnes ouvrent Setlines : le compte de service porte
    #: `HTTP/<ce nom>` (setspn), et le navigateur demande un ticket pour lui
    service_host: str
    keytab: Path
    #: Serveurs de fichiers vers lesquels la délégation est déclarée : aucun autre n'est joint
    servers: tuple[str, ...]

    @property
    def service(self) -> str:
        """Nom du service au format GSSAPI (`HTTP@hôte`)."""
        return f"HTTP@{self.service_host}"

    @property
    def principal(self) -> str:
        """Nom Kerberos complet du compte de service (`HTTP/hôte@ROYAUME`), celui de la table de
        clés : l'acceptation le prend tel quel, sans résolution DNS."""
        return f"HTTP/{self.service_host}@{self.realm}"


def _names(value: str) -> tuple[str, ...]:
    return tuple(n.strip().lower() for n in value.split(",") if n.strip())


def enabled(settings: Settings) -> bool:
    """Le dossier réseau au nom de chaque personne est réglé sur ce serveur (royaume renseigné)."""
    return bool(settings.kerberos_realm.strip())


def config(settings: Settings) -> KerberosConfig | None:
    """Réglages lus tels quels (sans contrôle : voir `problems`) ; None si la fonction est
    désactivée."""
    if not enabled(settings):
        return None
    host = settings.kerberos_service_host.strip().lower() or (
        urlsplit(settings.public_url).hostname or ""
    )
    return KerberosConfig(
        realm=settings.kerberos_realm.strip().upper(),
        kdcs=_names(settings.kerberos_kdcs),
        service_host=host,
        keytab=Path(settings.kerberos_keytab),
        servers=_names(settings.smb_servers),
    )


def available() -> bool:
    """Bibliothèques Kerberos et SMB présentes (image du serveur). Absentes des postes de
    développement et de la CI, où les tests passent par des clients simulés."""
    return all(importlib.util.find_spec(m) is not None for m in ("gssapi", "krb5", "smbclient"))


def problems(settings: Settings) -> list[str]:
    """Ce qui empêche le dossier réseau de marcher ; vide quand il est désactivé ou prêt.
    Écrits au journal au démarrage, bloquants avec SETLINE_ENV=production (checks.check)."""
    cfg = config(settings)
    if cfg is None:
        return []
    found: list[str] = []
    prefix = "Dossier réseau (SETLINE_KERBEROS_REALM) : "
    if not REALM.match(cfg.realm):
        found.append(f"royaume « {cfg.realm} » invalide, attendu par exemple AD.EXEMPLE.FR")
    if not settings.public_url.startswith("https://"):
        found.append(
            "SETLINE_PUBLIC_URL doit être en https:// (les navigateurs n'envoient pas "
            "de ticket Kerberos sans)"
        )
    if not HOST.match(cfg.service_host):
        found.append(
            f"nom du service « {cfg.service_host} » invalide : le nom complet sous lequel les "
            "personnes ouvrent Setlines (SETLINE_KERBEROS_SERVICE_HOST)"
        )
    bad = [k for k in cfg.kdcs if not KDC.match(k)]
    if bad:
        found.append(
            "contrôleurs de domaine invalides (SETLINE_KERBEROS_KDCS, noms complets) : "
            + ", ".join(bad)
        )
    if not cfg.servers:
        found.append("aucun serveur de fichiers déclaré (SETLINE_SMB_SERVERS)")
    bad = [s for s in cfg.servers if not HOST.match(s)]
    if bad:
        found.append(
            "serveurs de fichiers invalides (SETLINE_SMB_SERVERS, noms complets) : "
            + ", ".join(bad)
        )
    if not cfg.keytab.is_file():
        found.append(f"table de clés absente : {cfg.keytab} (dossier kerberos/ du kit)")
    elif not os.access(cfg.keytab, os.R_OK):
        found.append(f"table de clés illisible par le serveur : {cfg.keytab} (propriétaire 10001)")
    if settings.platform_admins.strip():
        found.append(
            "réservé à une installation propre à une organisation, pas à un "
            "hébergement de plusieurs organisations"
        )
    if not available():
        found.append("bibliothèques Kerberos absentes de cette image du serveur")
    return [prefix + p for p in found]


def krb5_conf(cfg: KerberosConfig) -> str:
    """krb5.conf écrit par le serveur : aucune résolution inverse ni canonisation par le DNS (le
    nom des services reste celui déclaré), TCP seulement (tickets AD volumineux), AES seul."""
    domain = cfg.realm.lower()
    lines = [
        "[libdefaults]",
        f"  default_realm = {cfg.realm}",
        "  dns_lookup_realm = false",
        f"  dns_lookup_kdc = {'false' if cfg.kdcs else 'true'}",
        "  rdns = false",
        "  dns_canonicalize_hostname = false",
        "  forwardable = true",
        "  allow_weak_crypto = false",
        f"  permitted_enctypes = {ENCTYPES}",
        "  udp_preference_limit = 1",
        "",
        "[realms]",
        f"  {cfg.realm} = {{",
        *(f"    kdc = {k}" for k in cfg.kdcs),
        "  }",
        "",
        "[domain_realm]",
        f"  .{domain} = {cfg.realm}",
        f"  {domain} = {cfg.realm}",
        "",
    ]
    return "\n".join(lines)


def prepare(
    cfg: KerberosConfig,
    runtime_dir: Path | None = None,
    environ: MutableMapping[str, str] | None = None,
) -> Path:
    """Écrit krb5.conf et règle l'environnement de la bibliothèque Kerberos de ce processus :
    table de clés du service (acceptation et délégation), cache anti-rejeu propre au serveur, et
    un cache de tickets par défaut en mémoire, vide (aucun ticket écrit sur le disque). Rend le
    dossier écrit."""
    environ = os.environ if environ is None else environ
    runtime_dir = runtime_dir or Path(tempfile.gettempdir()) / "setlines-kerberos"
    runtime_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    rcache = runtime_dir / "rcache"
    rcache.mkdir(mode=0o700, exist_ok=True)
    conf = runtime_dir / "krb5.conf"
    # Écriture atomique : chaque processus de l'API l'écrit à son démarrage
    tmp = runtime_dir / f".krb5.conf.{os.getpid()}"
    tmp.write_text(krb5_conf(cfg), encoding="utf-8")
    tmp.chmod(0o600)
    os.replace(tmp, conf)
    keytab = f"FILE:{cfg.keytab}"
    environ["KRB5_CONFIG"] = str(conf)
    environ["KRB5_KTNAME"] = keytab
    environ["KRB5_CLIENT_KTNAME"] = keytab
    environ["KRB5RCACHEDIR"] = str(rcache)
    environ["KRB5CCNAME"] = "MEMORY:setlines-vide"
    environ.pop("KRB5_TRACE", None)
    return runtime_dir


#: Claims de l'UPN : OpenID Connect (Entra, ADFS) et SAML (ADFS)
UPN_CLAIMS = ("upn", "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn")


def windows_name(settings: Settings, claims: dict) -> str | None:
    """Nom Windows lu dans l'UPN transmis par la connexion unique, seulement quand son domaine
    est le royaume du serveur (`jbernard@ad.commune.fr` → `jbernard@AD.COMMUNE.FR`) : c'est
    alors le nom du ticket. Un UPN d'un autre suffixe (souvent l'adresse) ou un compte
    `DOMAINE\\nom` (ambigu dans une forêt de plusieurs domaines) ne sont pas repris :
    l'administration saisit alors le nom."""
    cfg = config(settings)
    if cfg is None:
        return None
    for claim in UPN_CLAIMS:
        value = claims.get(claim)
        if not isinstance(value, str):
            continue
        local, _, domain = value.strip().rpartition("@")
        if local and not re.search(r"[\s/\\@]", local) and domain.upper() == cfg.realm:
            return f"{local}@{cfg.realm}"
    return None


_READY = False


def start(settings: Settings) -> bool:
    """Au démarrage de chaque processus de l'API : prépare Kerberos si le dossier réseau est
    réglé et sans défaut. Rend l'état, que `ready()` répète ensuite."""
    global _READY
    cfg = config(settings)
    _READY = bool(cfg is not None and not problems(settings))
    if _READY and cfg is not None:
        prepare(cfg)
    return _READY


def ready() -> bool:
    return _READY
