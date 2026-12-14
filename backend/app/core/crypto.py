"""Chiffrement des secrets enregistrés en base (clés d'IA, secrets SSO, adresses de webhook).

Clé dérivée de SETLINE_SECRET_KEY ; sans elle, aucun secret ne peut être enregistré.
Un secret enregistré devenu illisible (clé changée, `.env` d'une autre installation) est traité
comme absent, mais journalisé une fois par secret et par processus, sans sa valeur (#280) ; l'agent
de la console compte ces lignes (« Secret enregistré illisible ») dans l'état de santé.

Rotation de la clé (0.6.1, #280, #299) : la nouvelle clé dans SETLINE_SECRET_KEY, l'ancienne dans
SETLINE_SECRET_KEY_OLD. La nouvelle chiffre, les deux déchiffrent (`MultiFernet`). Puis
`python -m app.core.crypto rechiffrer` réécrit toutes les colonnes `…_enc` sous la nouvelle clé ;
`python -m app.core.crypto verifier` dit ce qui reste sous l'ancienne. Ensuite seulement,
l'ancienne clé se retire (docs/exploitation-reprise.md).
"""

from __future__ import annotations

import base64
import hashlib
import logging
import sys

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from sqlalchemy import Table, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings

logger = logging.getLogger("setline.crypto")

#: Texte compté par l'agent de la console (deploy/agent/setline-agent.py, UNREADABLE_SECRET)
UNREADABLE = "Secret enregistré illisible"

#: Empreintes courtes des secrets illisibles déjà signalés : un message par secret, pas un par appel
_signales: set[str] = set()


class SecretMissing(Exception):
    pass


def _one(secret: str) -> Fernet:
    digest = hashlib.sha256(secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _fernet(settings: Settings) -> MultiFernet:
    """La clé courante en tête (elle seule chiffre), la précédente ensuite si elle est réglée."""
    if not settings.secret_key:
        raise SecretMissing(
            "Définissez SETLINE_SECRET_KEY sur le serveur pour enregistrer un secret "
            "(clé d'API, secret de connexion, adresse de webhook)"
        )
    keys = [_one(settings.secret_key)]
    if settings.secret_key_old and settings.secret_key_old != settings.secret_key:
        keys.append(_one(settings.secret_key_old))
    return MultiFernet(keys)


def encrypt(settings: Settings, value: str) -> str:
    return _fernet(settings).encrypt(value.encode()).decode()


def decrypt(settings: Settings, value: str | None) -> str | None:
    if not value:
        return None
    try:
        return _fernet(settings).decrypt(value.encode()).decode()
    except (InvalidToken, SecretMissing) as error:
        empreinte = hashlib.sha256(value.encode()).hexdigest()[:12]
        if empreinte not in _signales:
            _signales.add(empreinte)
            cause = (
                "SETLINE_SECRET_KEY absente"
                if isinstance(error, SecretMissing)
                else "clé différente de celle qui l'a chiffré"
            )
            logger.warning(
                "%s (%s), traité comme absent : empreinte %s. Le ressaisir dans les réglages, "
                "ou remettre la SETLINE_SECRET_KEY d'origine (en SETLINE_SECRET_KEY_OLD pendant "
                "une rotation).",
                UNREADABLE,
                cause,
                empreinte,
            )
        return None


def unreadable_count() -> int:
    """Secrets illisibles signalés par ce processus depuis son démarrage."""
    return len(_signales)


def current_only(settings: Settings, value: str) -> bool:
    """Vrai si la clé courante seule lit ce secret (il ne dépend plus de l'ancienne)."""
    if not settings.secret_key:
        return False
    try:
        _one(settings.secret_key).decrypt(value.encode())
    except InvalidToken:
        return False
    return True


# --- Rechiffrement de toutes les colonnes `…_enc` ---


def encrypted_columns() -> list[tuple[Table, list[str]]]:
    """Chaque table qui a des colonnes `…_enc`, avec elles (socle, et Pro si présente)."""
    import app.models  # noqa: F401 - toutes les tables du socle dans les métadonnées
    from app.core.db import Base
    from app.core.extensions import load_pro

    load_pro()
    out = []
    for table in Base.metadata.sorted_tables:
        columns = [c.name for c in table.columns if c.name.endswith("_enc")]
        if columns:
            out.append((table, columns))
    return out


def reencrypt(session: Session, settings: Settings, write: bool = True) -> dict[str, dict]:
    """Réécrit sous la clé courante chaque secret encore lu par l'ancienne. Par table :
    `rewritten` (réécrits, ou à réécrire si `write` est faux), `current` (déjà sous la clé
    courante), `unreadable` (illisibles par les deux clés, laissés tels quels)."""
    fernet = _fernet(settings)
    report: dict[str, dict] = {}
    for table, columns in encrypted_columns():
        keys = list(table.primary_key.columns)
        counts = {"rewritten": 0, "current": 0, "unreadable": 0}
        for row in session.execute(select(*keys, *(table.c[c] for c in columns))).all():
            changes = {}
            for name in columns:
                value = row._mapping[table.c[name]]
                if not value:
                    continue
                if current_only(settings, value):
                    counts["current"] += 1
                    continue
                try:
                    changes[name] = fernet.rotate(value.encode()).decode()
                except InvalidToken:
                    counts["unreadable"] += 1
                    continue
                counts["rewritten"] += 1
            if changes and write:
                where = [k == row._mapping[k] for k in keys]
                session.execute(update(table).where(*where).values(**changes))
        if any(counts.values()):
            report[table.name] = counts
    return report


def main(argv: list[str]) -> int:
    """`rechiffrer` : réécrit sous la nouvelle clé ; `verifier` : compte sans rien écrire.
    Code de retour 1 s'il reste un secret sous l'ancienne clé ou illisible."""
    from app.core.config import get_settings
    from app.core.db import SessionLocal, system

    command = argv[0] if argv else ""
    if command not in ("rechiffrer", "verifier"):
        print("Usage : python -m app.core.crypto rechiffrer|verifier")
        return 2
    settings = get_settings()
    write = command == "rechiffrer"
    with system(SessionLocal()) as session:  # toutes les organisations (db.SYSTEM_USES)
        report = reencrypt(session, settings, write=write)
        if write:
            session.commit()  # commit volontaire : commande d'exploitation, hors requête
    left = 0
    for name, counts in report.items():
        verb = "réécrits" if write else "sous l'ancienne clé"
        print(
            f"{name} : {counts['rewritten']} {verb}, {counts['current']} déjà sous la clé "
            f"courante, {counts['unreadable']} illisibles"
        )
        left += counts["unreadable"] + (0 if write else counts["rewritten"])
    if not report:
        print("Aucun secret enregistré")
    print(
        "Rien ne dépend plus de l'ancienne clé : SETLINE_SECRET_KEY_OLD peut être retirée"
        if not left
        else f"{left} secret(s) encore sous l'ancienne clé ou illisibles"
    )
    return 1 if left else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
