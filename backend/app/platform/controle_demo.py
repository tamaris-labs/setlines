"""Contrôle de la démo réelle après un déploiement (0.6.3, lot 0 ; retex de la 0.6.1).

Deux des trois incidents de la publication de la 0.6.1 se voyaient en ouvrant la démo : profils en
erreur 500, licence illisible. `publier.sh` lance donc, dans le conteneur de l'API de la démo et de
l'essai :

    python -m app.platform.controle_demo

et lit une ligne JSON : pour chaque organisation de démonstration, les profils ouvrables, ceux qui
échouent (page d'accueil et portefeuille lus **avec les droits du profil**, par les fonctions des
routes), et les modules Pro que la licence ouvre. Rien n'est écrit : la transaction est annulée.
Code de sortie : 0 si tout va, 1 sinon (le JSON dit quoi).
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import Context, load_actor
from app.core.config import Settings
from app.core.db import scope, system
from app.core.extensions import FEATURES, REGISTRY, licence_allows, load_pro
from app.models import Membership, Tenant

log = logging.getLogger("setline.controle_demo")

#: Profils lus par organisation au plus (la démo en compte une vingtaine : tous, en pratique)
MAX_PROFILES = 60


def _profile(session: Session, settings: Settings, tenant: Tenant, m: Membership) -> str | None:
    """None si le profil s'ouvre ; sinon le nom de l'erreur (jamais de donnée de la démo)."""
    from app.identity.account import me_out
    from app.portfolio.api import portfolio_summary

    actor = load_actor(session, m)
    if not actor.valid(date.today()):
        return None  # accès échu : le profil n'est pas proposé, rien à vérifier
    ctx = Context(session=session, tenant=tenant, user=m.user, membership=m, actor=actor)
    try:
        with session.begin_nested():
            me_out(ctx, settings)
            if m.account_type.value == "member":
                portfolio_summary(ctx)
    except Exception as error:  # le contrôle dit l'échec, il ne s'arrête pas au premier
        log.error("Profil de démonstration en échec : %s", type(error).__name__)
        return type(error).__name__
    return None


def check(session: Session, settings: Settings, demo: bool = True) -> dict:
    """État de chaque organisation de démonstration ; `ok` faux au moindre échec.

    `demo` faux (instance d'essai, sans jeu de démonstration) : faute d'organisation de
    démonstration, la licence se lit sur la première organisation de l'instance, sans profil."""
    from demo.seed import reference_emails

    reference = reference_emails()
    system(session)
    demos = session.scalars(select(Tenant).where(Tenant.is_demo).order_by(Tenant.created_at)).all()
    if not demos and not demo:
        first = session.scalars(select(Tenant).order_by(Tenant.created_at).limit(1)).all()
        demos = list(first)
    out: dict = {"pro": REGISTRY.present, "organisations": [], "ok": bool(demos)}
    for tenant in demos:
        system(session)
        memberships = session.scalars(
            select(Membership).where(Membership.tenant_id == tenant.id, Membership.active)
        ).all()
        seeded = [m for m in memberships if m.user.email.lower() in reference][:MAX_PROFILES]
        scope(session, tenant.id)
        failures: dict[str, int] = {}
        for m in seeded:
            error = _profile(session, settings, tenant, m)
            if error:
                failures[error] = failures.get(error, 0) + 1
        modules = sorted(f for f in FEATURES if licence_allows(f, tenant))
        out["organisations"].append(
            {
                "nom": tenant.name,
                "profils": len(seeded),
                "echecs": sum(failures.values()),
                "erreurs": failures,
                "modules": modules,
            }
        )
        if failures or (demo and not seeded):
            out["ok"] = False
    return out


def missing(result: dict, expected: set[str]) -> list[str]:
    """Modules attendus que la licence d'une organisation de démonstration n'ouvre pas."""
    return sorted(
        {f"{o['nom']} : {f}" for o in result["organisations"] for f in expected - set(o["modules"])}
    )


def main(argv: list[str]) -> int:  # pragma: no cover - ligne de commande
    from app.core.config import get_settings
    from app.core.db import SessionLocal

    logging.basicConfig(level=logging.ERROR, stream=sys.stderr)
    load_pro()
    # `--essai` : instance sans jeu de démonstration (profils facultatifs) ; `--modules` : modules
    # que la licence doit ouvrir (défaut : tous ceux de cette image Pro)
    expected = set(FEATURES) if REGISTRY.present else set()
    if "--modules" in argv:
        given = argv[argv.index("--modules") + 1]
        expected = {f for f in given.split(",") if f}
    with SessionLocal() as session:
        result = check(session, get_settings(), demo="--essai" not in argv)
        session.rollback()
    result["modules_manquants"] = missing(result, expected)
    if result["modules_manquants"]:
        result["ok"] = False
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main(sys.argv[1:]))
