"""Limites d'essais des codes de partage externe (test d'intrusion 0.8.1, M1, S6 ; 1.0.8).

Redemander un code ne remet plus rien à zéro. Par heure : 5 demandes de code par partage (le
destinataire n'est pas inondé) et 20 par adresse ; 10 codes erronés par partage, tous codes
confondus, et 30 essais par adresse. Comptés dans la base (tous processus), comme les demandes
de lien de connexion ; le partage est verrouillé par la requête (`_share(..., lock=True)`).
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select

from app.core.auth import aware, now
from app.core.refusals import too_many
from app.identity.security import shared_allow
from app.models import ShareAccess, ShareLink

CODE_REQUESTS = (("share-code", 5), ("share-code-ip", 20))
SHARE_REFUSALS = 10
VERIFY_PER_IP = 30
LIMIT_WINDOW = 3600


def check_code_request(session, s: ShareLink, ip: str | None) -> None:
    """Refus 429 au-delà des demandes de code permises (par partage, puis par adresse)."""
    keys = {"share-code": f"share-code:{s.id}", "share-code-ip": f"share-code-ip:{ip}"}
    for name, limit in CODE_REQUESTS:
        if not shared_allow(session, keys[name], limit, LIMIT_WINDOW):
            session.commit()  # commit volontaire : demande comptée malgré le refus
            raise too_many("Trop de demandes de code : réessayez dans une heure", LIMIT_WINDOW)


def check_verify(session, s: ShareLink, ip: str | None) -> None:
    """Refus 429 après trop de codes erronés sur ce partage, ou d'essais depuis cette adresse."""
    since = now() - timedelta(seconds=LIMIT_WINDOW)
    refused_lately = sum(
        aware(at) >= since
        for at in session.scalars(
            # Codes erronés seulement : un dépôt refusé (antivirus) porte le nom du fichier
            select(ShareAccess.at).where(
                ShareAccess.share_id == s.id,
                ShareAccess.action == "refused",
                ShareAccess.filename.is_(None),
            )
        )
    )
    if refused_lately >= SHARE_REFUSALS or not shared_allow(
        session, f"share-verify-ip:{ip}", VERIFY_PER_IP, LIMIT_WINDOW
    ):
        session.commit()  # commit volontaire : essai compté malgré le refus
        raise too_many(
            "Trop de codes erronés pour ce partage : réessayez dans une heure", LIMIT_WINDOW
        )
