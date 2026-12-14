"""Export signé des données de plateforme de l'essai vers la Console Setlines (rc.22, lot CF de
#177, étude § 4.5) : contacts (tant que la table `demo_contact` existe, c'est-à-dire sur une
installation pas encore migrée en CF‑2), état des liens (assistant, révocations), liens d'audit,
bandeaux.

    docker compose exec -T api python -m app.platform.platform_export > export-plateforme.json

Le fichier est signé (HMAC-SHA256) avec `SETLINE_DEMO_LINK_SECRET`, que la console connaît :
elle refuse un fichier altéré. La bascule (lot CF‑2) : exporter AVANT la migration qui supprime
`demo_contact`, importer dans la console, vérifier, puis migrer.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sys
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.identity.demo_access import read_audits, read_state
from app.models import MaintenanceNotice

VERSION = 1


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _contacts(session: Session) -> list[dict]:
    """Les lignes de `demo_contact` si la table existe encore (installation d'avant CF‑2)."""
    bind = session.get_bind()
    if not sa.inspect(bind).has_table("demo_contact"):
        return []
    table = sa.Table("demo_contact", sa.MetaData(), autoload_with=bind)
    rows = session.execute(select(table).order_by(table.c.created_at)).mappings().all()
    return [
        {
            "id": str(c["id"]),
            "created_at": _iso(c["created_at"]),
            "purpose": c["purpose"],
            "source": c["source"],
            "name": c["name"],
            "organisation": c["organisation"],
            "role": c["role"],
            "email": c["email"],
            "message": c["message"],
            "status": c["status"],
            "note": c["note"],
            "link_id": c["link_id"],
            "link_expires_at": _iso(c["link_expires_at"]),
            "link_mailed": bool(c["link_mailed"]),
            "revoked_at": _iso(c["revoked_at"]),
            "last_contact_at": _iso(c["last_contact_at"]),
        }
        for c in rows
    ]


def payload(session: Session, settings: Settings) -> dict:
    notices = session.scalars(
        select(MaintenanceNotice).where(MaintenanceNotice.ends_at > datetime.now(UTC))
    ).all()
    state = read_state(settings)
    return {
        "version": VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "source": settings.site_url or "essai",
        "state": {"ai": state.ai, "revoked": sorted(state.revoked)},
        "contacts": _contacts(session),
        "audits": read_audits(settings),
        "notices": [
            {
                "id": str(n.id),
                "message": n.message,
                "message_en": n.message_en,
                "starts_at": _iso(n.starts_at),
                "ends_at": _iso(n.ends_at),
                "author": n.author,
            }
            for n in notices
        ],
    }


def canonical(data: dict) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sign(secret: str, data: dict) -> str:
    return hmac.new(secret.encode(), canonical(data), hashlib.sha256).hexdigest()


def verify(secret: str, document: dict) -> dict | None:
    """Le contenu si la signature est juste, sinon None (module pur, partagé avec la console)."""
    if not isinstance(document, dict) or not secret:
        return None
    data, signature = document.get("data"), document.get("signature")
    if not isinstance(data, dict) or not isinstance(signature, str):
        return None
    return data if hmac.compare_digest(sign(secret, data), signature) else None


def export(session: Session, settings: Settings) -> dict:
    if not settings.demo_link_secret:
        raise SystemExit("SETLINE_DEMO_LINK_SECRET est vide : rien ne peut être signé")
    data = payload(session, settings)
    return {"data": data, "signature": sign(settings.demo_link_secret, data)}


def main() -> int:  # pragma: no cover - ligne de commande
    from app.core.db import SessionLocal

    settings = get_settings()
    with SessionLocal() as session:
        document = export(session, settings)
    json.dump(document, sys.stdout, ensure_ascii=False, indent=1)
    sys.stdout.write("\n")
    print(
        f"{len(document['data']['contacts'])} contact(s), "
        f"{len(document['data']['audits'])} lien(s) d'audit, "
        f"{len(document['data']['notices'])} bandeau(x)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
