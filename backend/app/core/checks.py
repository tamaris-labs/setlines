"""Contrôles d'une installation au démarrage : ce qui manque ou serait dangereux en production.

Les avertissements sont écrits au journal de l'API ; un réglage dangereux en production (connexion
de démonstration ouverte à côté de vraies organisations) bloque le démarrage. Avec
SETLINE_ENV=production (B-08, rc.25), tout avertissement bloque le démarrage.

0.2.3 (livraison du kit) : les valeurs d'exemple de .env.example bloquent le démarrage avant
que le premier administrateur soit créé ; le nom servi en HTTPS (SETLINE_DOMAIN), la source du
certificat (SETLINE_TLS) et SETLINE_PUBLIC_URL doivent concorder.
"""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from urllib.parse import urlsplit

from app.core import kerberos
from app.core.config import Settings
from app.core.produit import PRODUIT

logger = logging.getLogger("setline.installation")

#: Domaine des exemples de .env.example et des guides : jamais celui d'une vraie installation
EXAMPLE_DOMAIN = "ma-commune"
#: Valeurs d'exemple montrées par l'installation guidée (G1)
EXAMPLE_NAMES = {"prénom nom", "prenom nom", "commune de ma-commune"}
#: Sources de certificat (contrat de la 0.2.3) ; « local » : HTTP sur la machine, dépannage
TLS_MODES = {"letsencrypt", "client", "interne", "local"}
#: Alerte sur le certificat de l'organisation, en jours avant l'expiration
CERTIFICATE_NOTICE_DAYS = 30


class UnsafeInstallation(RuntimeError):
    pass


def check_example_values(
    settings: Settings, first_start: bool | Callable[[], bool] = True
) -> list[str]:
    """Valeurs d'exemple de .env.example (A2, B1, G1). L'adresse publique d'exemple rend toute
    connexion impossible : refusée toujours. Les autres (administrateur, organisation, expéditeur)
    sont refusées au premier démarrage, avant que l'organisation soit créée ; sur une instance
    déjà en service (mise à jour d'une 0.2.2), elles deviennent des avertissements, bloquants en
    production seulement, pour qu'une mise à jour ne soit pas refusée pour un nom."""
    if settings.env == "development":
        return []
    if EXAMPLE_DOMAIN in settings.public_url.lower():
        raise UnsafeInstallation(
            f"Valeur d'exemple dans .env : SETLINE_PUBLIC_URL ({settings.public_url}). Renseignez "
            "l'adresse de votre serveur (installation guidée : sudo sh installer.sh)"
        )
    found = []
    if settings.admin_email and EXAMPLE_DOMAIN in settings.admin_email.lower():
        found.append(f"SETLINE_ADMIN_EMAIL ({settings.admin_email})")
    if settings.admin_name.strip().lower() in EXAMPLE_NAMES:
        found.append(f"SETLINE_ADMIN_NAME ({settings.admin_name})")
    if settings.organisation.strip().lower() in EXAMPLE_NAMES:
        found.append(f"SETLINE_ORGANISATION ({settings.organisation})")
    if settings.smtp_host and EXAMPLE_DOMAIN in settings.smtp_from.lower():
        found.append(f"SETLINE_SMTP_FROM ({settings.smtp_from})")
    if not found:
        return []
    message = (
        "Valeurs d'exemple dans .env : "
        + ", ".join(found)
        + ". Renseignez les vôtres (installation guidée : sudo sh installer.sh)"
    )
    if first_start() if callable(first_start) else first_start:
        raise UnsafeInstallation(message)
    return [message]


def first_start(session) -> bool:
    """Aucune organisation encore : premier démarrage de l'instance."""
    from sqlalchemy import func, select
    from sqlalchemy.exc import SQLAlchemyError

    from app.models import Tenant

    try:
        return not session.scalar(select(func.count()).select_from(Tenant))
    except SQLAlchemyError:  # base pas encore migrée (tests)
        session.rollback()
        return True


def check_tls(settings: Settings, environ: Mapping[str, str] | None = None) -> list[str]:
    """Concordance du nom servi, du certificat et de l'adresse publique (A4). Lève
    UnsafeInstallation quand la connexion ne pourrait pas marcher ; rend les avertissements."""
    environ = os.environ if environ is None else environ
    mode = environ.get("SETLINE_TLS", "").strip().lower()
    domain = environ.get("SETLINE_DOMAIN", "").strip().lower()
    if not mode:
        return []  # installation antérieure à la 0.2.3, ou derrière le frontal du VPS
    if mode not in TLS_MODES:
        raise UnsafeInstallation(
            f"SETLINE_TLS={mode} inconnu : letsencrypt, client, interne ou local"
        )
    url = urlsplit(settings.public_url)
    host = (url.hostname or "").lower()
    if mode == "local":
        if url.scheme != "http" or host not in {"localhost", "127.0.0.1"}:
            raise UnsafeInstallation(
                "SETLINE_TLS=local sert Setlines en HTTP sur cette machine seulement : "
                "SETLINE_PUBLIC_URL doit valoir http://localhost:PORT "
                f"(et non {settings.public_url})"
            )
        return ["SETLINE_TLS=local : HTTP sur cette machine seulement, pour un dépannage"]
    if url.scheme != "https":
        raise UnsafeInstallation(
            f"SETLINE_TLS={mode} : SETLINE_PUBLIC_URL doit commencer par https:// "
            f"(et non {settings.public_url})"
        )
    if not domain:
        raise UnsafeInstallation(f"SETLINE_TLS={mode} : SETLINE_DOMAIN est vide")
    if host != domain or url.port not in (None, 443):
        raise UnsafeInstallation(
            f"SETLINE_PUBLIC_URL ({settings.public_url}) ne correspond pas au nom servi en HTTPS "
            f"(SETLINE_DOMAIN={domain}) : les personnes doivent ouvrir https://{domain}"
        )
    return []


def certificate_notice(settings: Settings) -> str | None:
    """Échéance du certificat de l'organisation, relevée chaque jour par le service de sauvegarde
    (etat/certificat.json) : écrite au journal un mois avant, sans bloquer le démarrage (un
    certificat qui expire ne doit pas empêcher de redémarrer pour le remplacer)."""
    if not settings.backup_state_dir:
        return None
    try:
        data = json.loads(
            (Path(settings.backup_state_dir) / "certificat.json").read_text(encoding="utf-8")
        )
        days = int(data["jours"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if days >= CERTIFICATE_NOTICE_DAYS:
        return None
    name = data.get("nom") or PRODUIT
    if days < 0:
        message = f"le certificat de {name} a expiré"
    else:
        message = f"le certificat de {name} expire dans {days} jour(s)"
    message += " : remplacez certs/cert.pem et certs/key.pem, puis docker compose restart caddy"
    logger.warning("Installation : %s", message)
    return message


def check_database_account(session, settings: Settings) -> None:
    """Premier contrôle du démarrage, avant toute écriture : valeurs d'exemple (0.2.3), puis
    compte de la base. Refuse de démarrer si l'API se connecte à PostgreSQL avec un compte qui
    passe outre le cloisonnement (superutilisateur ou BYPASSRLS), hors développement (B-19)."""
    from sqlalchemy import text

    check_example_values(settings, lambda: first_start(session))
    if session.get_bind().dialect.name != "postgresql":
        return
    login, superuser, bypass = session.execute(
        text("select rolname, rolsuper, rolbypassrls from pg_roles where rolname = session_user")
    ).one()
    if not (superuser or bypass):
        return
    message = (
        f"L'API se connecte à PostgreSQL avec le compte « {login} », qui passe outre le "
        "cloisonnement des organisations : connectez-la avec le login setline_api "
        "(POSTGRES_APP_PASSWORD, docs/installation.md)"
    )
    if settings.env != "development":
        raise UnsafeInstallation(message + " ; SETLINE_ENV=development seul l'accepte")
    logger.warning("Installation : %s", message)


def check(
    settings: Settings, real_organisations: int, environ: Mapping[str, str] | None = None
) -> list[str]:
    """Avertissements sur la configuration. Lève UnsafeInstallation si le démarrage est risqué."""
    warnings: list[str] = check_example_values(settings, first_start=False)
    warnings += check_tls(settings, environ)
    https = settings.public_url.startswith("https://")
    production = settings.env == "production"
    if settings.demo_login and real_organisations and not settings.allow_demo_with_real_data:
        raise UnsafeInstallation(
            "SETLINE_DEMO_LOGIN est actif alors que de vraies organisations existent : mettez-le à "
            "false (ou SETLINE_ALLOW_DEMO_WITH_REAL_DATA=true en connaissance de cause)"
        )
    if not settings.secret_key:
        warnings.append(
            "SETLINE_SECRET_KEY absent : ni le double facteur des administrateurs, ni les clés "
            "d'IA, ni les secrets SSO ne peuvent être enregistrés"
        )
    elif len(settings.secret_key) < 32 and (https or production):
        warnings.append("SETLINE_SECRET_KEY trop courte : 32 caractères au moins")
    if https and not settings.cookie_secure:
        warnings.append("Adresse en HTTPS mais SETLINE_COOKIE_SECURE=false : à passer à true")
    if not settings.smtp_host and not settings.demo_login and not settings.links_in_log:
        # Audit du 28 octobre (T-02) : un lien de connexion au journal ouvre le compte à qui lit
        # le journal ; on ne l'accepte que déclaré
        raise UnsafeInstallation(
            "Aucun serveur SMTP : renseignez SETLINE_SMTP_HOST, ou acceptez que les liens de "
            "connexion soient écrits dans ce journal avec SETLINE_LINKS_IN_LOG=true (évaluation)"
        )
    if not settings.smtp_host:
        warnings.append(
            "Aucun serveur SMTP : les liens de connexion sont écrits dans ce journal, pas envoyés"
        )
    if settings.sso_bypass and real_organisations:
        warnings.append(
            "SETLINE_SSO_BYPASS=true : la connexion unique obligatoire ne bloque plus les liens "
            "par courriel (réservé à la recette)"
        )
    if settings.platform_admins.strip() and settings.outbound_allow_private:
        warnings.append(
            "Plusieurs organisations hébergées et SETLINE_OUTBOUND_ALLOW_PRIVATE=true : une "
            "organisation peut faire appeler le réseau interne du serveur (connexion unique, IA) ; "
            "passez-le à false"
        )
    # Dossier réseau au nom de chaque personne (1.0.8) : réglages, table de clés, bibliothèques
    warnings += kerberos.problems(settings)
    if settings.seed_demo and real_organisations:
        warnings.append("SETLINE_SEED_DEMO=true : une commune de démonstration côtoie vos données")
    certificate_notice(settings)
    if production and warnings:
        raise UnsafeInstallation(
            "SETLINE_ENV=production : corrigez avant de démarrer : " + " ; ".join(warnings)
        )
    for w in warnings:
        logger.warning("Installation : %s", w)
    return warnings
