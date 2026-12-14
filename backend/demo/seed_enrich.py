# ruff: noqa: E501
"""Démonstration publique enrichie sans changer ses chiffres (0.2.6, option 2 du 19/11).

Les cinq organisations de la démonstration publique (la commune, Orvane Ingénierie, Orvane
Engineering, l'Atelier Morel, le Service numérique) reçoivent des descriptions développées de leurs
projets et de leurs demandes (contexte, enjeux, bénéfices attendus), des documents joints (une note
de cadrage et les références publiques de chaque projet, une note de besoin par demande) et des
liens vers des sources publiques.

Règle : du texte, des pièces jointes et des liens, rien d'autre. Aucun projet, aucune demande,
aucune tâche, aucun jalon, aucun risque, aucune personne n'est ajouté ou retiré ; aucun montant,
aucune date, aucun avancement, aucune météo, aucun statut, aucun nom ne change (voir
`tests/test_demo_enrichment.py`, qui le fige). Le texte d'origine reste en tête de la description :
les écrans et les tests qui l'attendent le retrouvent.

Appelé en fin de `seed.seed_demo`, donc à chaque démarrage de l'API : la remise à zéro de la nuit
(`deploy/ovh/remise-a-zero-demo.sh` supprime base et fichiers, redémarre l'API) les recharge. Sans
effet si le contenu est déjà là.
"""

from __future__ import annotations

import hashlib
import textwrap
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Attachment, Project, Request, Tenant

#: Sources publiques citées, toutes ouvertes et vérifiées le 19 novembre 2026 : (libellé, adresse)
REEN = (
    "Loi du 15 novembre 2021 sur l'empreinte environnementale du numérique",
    "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000044327272",
)
ECORESP = (
    "Mission interministérielle numérique écoresponsable",
    "https://ecoresponsable.numerique.gouv.fr/",
)
RGAA = (
    "Référentiel général d'amélioration de l'accessibilité (RGAA)",
    "https://accessibilite.numerique.gouv.fr/",
)
SUITE_TERR = ("La Suite territoriale (ANCT)", "https://suiteterritoriale.anct.gouv.fr/")
CONSEILLER = ("Conseiller numérique", "https://www.conseiller-numerique.gouv.fr/")
FRANCE_SERVICES = ("France services", "https://www.france-services.gouv.fr/")
ANSSI = (
    "ANSSI, agence nationale de la sécurité des systèmes d'information",
    "https://cyber.gouv.fr/",
)
SAUVEGARDES = (
    "Cybermalveillance.gouv.fr : bien gérer ses sauvegardes",
    "https://www.cybermalveillance.gouv.fr/tous-nos-contenus/bonnes-pratiques/sauvegardes",
)
MOTS_DE_PASSE = (
    "Cybermalveillance.gouv.fr : bien gérer ses mots de passe",
    "https://www.cybermalveillance.gouv.fr/tous-nos-contenus/bonnes-pratiques/mots-de-passe",
)
CYBERMAL = ("Cybermalveillance.gouv.fr", "https://www.cybermalveillance.gouv.fr/")
CEREMA = ("Cerema, expertise publique pour les territoires", "https://www.cerema.fr/fr")
COLLEC = (
    "Portail de l'État pour les collectivités locales",
    "https://www.collectivites-locales.gouv.fr/",
)
DINUM = ("Numérique de l'État (DINUM)", "https://www.numerique.gouv.fr/")
OPERAT = (
    "OPERAT, plateforme de l'ADEME pour le suivi énergétique du tertiaire",
    "https://operat.ademe.fr/",
)
BDT = ("Banque des Territoires", "https://www.banquedesterritoires.fr/")
ADVENIR = ("Programme Advenir de financement des bornes de recharge", "https://www.advenir.mobi/")
SERVICE_PUBLIC = ("Service-public.gouv.fr", "https://www.service-public.gouv.fr/")
DSI13_NOV = (
    "Réseau DSI13&+ : cybersécurité, NIS2 et accessibilité (novembre 2025)",
    "https://dsi13.org/The-camp-THEMES-CYBERSECURITE-NIS2-Accessibilite-et-IA-Novembre-2025",
)
DSI13 = (
    "Réseau DSI13&+ : journées des DSI de collectivités",
    "https://www.dsi13.org/Journees-2021-2024",
)
AI_ACT = (
    "Règlement européen sur l'intelligence artificielle",
    "https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
)
NIS2_EU = ("Directive européenne NIS 2", "https://eur-lex.europa.eu/eli/dir/2022/2555/oj")
GDPR = (
    "Règlement général sur la protection des données",
    "https://eur-lex.europa.eu/eli/reg/2016/679/oj",
)
DATA_ACT = (
    "Règlement européen sur les données (Data Act)",
    "https://eur-lex.europa.eu/eli/reg/2023/2854/oj",
)
EED = (
    "Directive européenne sur l'efficacité énergétique",
    "https://energy.ec.europa.eu/topics/energy-efficiency/energy-efficiency-targets-directive-and-rules/energy-efficiency-directive_en",
)
QUALIBAT = ("Qualibat, qualifications du bâtiment", "https://www.qualibat.com/")
ARTISANAT = ("Chambres de métiers et de l'artisanat", "https://artisanat.fr/")
NIS2_COM = (
    "European Commission: NIS2 Directive",
    "https://digital-strategy.ec.europa.eu/en/policies/nis2-directive",
)

Link = tuple[str, str]
#: Un texte développé : (objectif si le projet n'en a pas, contexte, enjeux, bénéfices, sources)
Entry = tuple[str | None, str, str, str, list[Link]]


def described(text: str | None) -> bool:
    """Déjà enrichi, avant ou après la typographie anglaise de la 1.0.6 : rien à rajouter."""
    return any(m in (text or "") for m in ("Contexte : ", "Context : ", "Context: "))


def describe(original: str | None, entry: Entry, en: bool = False) -> str:
    """Le texte d'origine en tête, puis contexte, enjeux, bénéfices et sources (2000 au plus)."""
    objective, context, stakes, benefits, links = entry
    head = original or objective or ""
    labels = (
        ("Context", "Stakes", "Expected benefits", "Public source")
        if en
        else ("Contexte", "Enjeux", "Bénéfices attendus", "Source publique")
    )
    colon = ":" if en else " :"  # typographie anglaise (1.0.6, balayage)
    lines = [head] if head else []
    lines += [
        f"{labels[0]}{colon} {context}",
        f"{labels[1]}{colon} {stakes}",
        f"{labels[2]}{colon} {benefits}",
    ]
    lines += [f"{labels[3]}{colon} {label} {url}" for label, url in links]
    text = "\n".join(lines)
    if len(text) > 2000:
        raise ValueError(f"Description trop longue ({len(text)} signes) : {head[:40]}")
    return text


def _page(title: str, intro: str, entry: Entry, en: bool, original: str | None) -> bytes:
    from demo.files import pdf

    objective, context, stakes, benefits, _ = entry
    head = original or objective or ""
    labels = (
        ("Context", "Stakes", "Expected benefits")
        if en
        else ("Contexte", "Enjeux", "Bénéfices attendus")
    )
    lines = [intro, ""]
    for label, body in (
        ("Objectif" if not en else "Objective", head),
        (labels[0], context),
        (labels[1], stakes),
        (labels[2], benefits),
    ):
        if body:
            wrapped = textwrap.wrap(f"{label}{':' if en else ' :'} {body}", 92)
            lines += wrapped + [""]
    return pdf(title, lines[:38])


def _sources(title: str, entry: Entry, en: bool) -> bytes:
    from demo.files import pdf_links

    intro = (
        ["Public sources read on 19 November 2026. Figures in the project are the demo's own."]
        if en
        else [
            "Sources publiques relues le 19 novembre 2026. Les chiffres du projet sont ceux de la démonstration."
        ]
    )
    return pdf_links(title, intro, [(None, [(label, url, "") for label, url in entry[4]])])


def _author(people: dict, *names: str | None) -> tuple[str, object]:
    for name in names:
        if name and name in people:
            return name, people[name]
    name = sorted(people)[0] if people else "Équipe"
    return name, people.get(name)


def _store(
    session: Session, tenant: Tenant, *, project_id, kind, target_id, filename, data, who, n, now
):
    from app.collaboration.discussion import TYPES
    from app.core.config import get_settings

    ext = Path(filename).suffix.lower()
    key = f"attachments/{tenant.id}/enrich-{n}{ext}"
    path = Path(get_settings().storage_dir) / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    name, user = who
    session.add(
        Attachment(
            tenant_id=tenant.id,
            project_id=project_id,
            target_type=kind,
            target_id=target_id,
            filename=filename,
            content_type=TYPES.get(ext, "application/pdf"),
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            storage_key=key,
            user_id=getattr(user, "id", None),
            author=name,
            created_at=now - timedelta(days=2 + n % 20),
        )
    )


def enrich_tenant(
    session: Session,
    tenant: Tenant,
    projects: dict[str, Entry],
    requests: dict[str, Entry],
    en: bool = False,
) -> int:
    """Enrichit une organisation ; renvoie le nombre de textes écrits (0 si déjà fait)."""
    from demo.seed import _users_by_name

    people = _users_by_name(session, tenant)
    now = datetime.now(UTC)
    done = 0
    already = session.scalars(
        select(Attachment.id).where(
            Attachment.tenant_id == tenant.id, Attachment.storage_key.like("%/enrich-%")
        )
    ).first()
    n = 0
    rows = session.scalars(select(Project).where(Project.tenant_id == tenant.id)).all()
    for project in sorted(rows, key=lambda p: p.name):
        entry = projects.get(project.name)
        if entry is None:
            continue
        if not described(project.objective):
            original = project.objective
            project.objective = describe(original, entry, en)
            done += 1
        else:
            original = None
        if already is None:
            who = _author(people, project.manager)
            title = f"Project brief - {project.name}" if en else f"Note de cadrage - {project.name}"
            intro = (
                f"{tenant.name}. Demo document: fictitious organisation."
                if en
                else f"{tenant.name}. Document de démonstration : organisation fictive."
            )
            safe = project.name.replace("/", "-")
            for filename, data in (
                (
                    f"{'Project brief' if en else 'Note de cadrage'} - {safe}.pdf",
                    _page(title, intro, entry, en, original or None),
                ),
                (
                    f"{'Public sources' if en else 'Références publiques'} - {safe}.pdf",
                    _sources(
                        f"{'Public sources:' if en else 'Références publiques :'} {project.name}",
                        entry,
                        en,
                    ),
                ),
            ):
                exists = session.scalars(
                    select(Attachment.id).where(
                        Attachment.tenant_id == tenant.id,
                        Attachment.target_id == project.id,
                        Attachment.filename == filename,
                    )
                ).first()
                if exists is None:
                    _store(
                        session,
                        tenant,
                        project_id=project.id,
                        kind="project",
                        target_id=project.id,
                        filename=filename,
                        data=data,
                        who=who,
                        n=n,
                        now=now,
                    )
                    n += 1
    for request in session.scalars(select(Request).where(Request.tenant_id == tenant.id)).all():
        entry = requests.get(request.title)
        if entry is None:
            continue
        if not described(request.need):
            request.need = describe(request.need, entry, en)
            done += 1
        if already is None:
            who = _author(people, request.requester_name)
            filename = f"{'Needs note' if en else 'Note de besoin'} - {request.title.replace('/', '-')[:120]}.pdf"
            title = f"Needs note - {request.title}" if en else f"Note de besoin - {request.title}"
            data = _page(title, f"{tenant.name}.", entry, en, request.need.split("\n")[0])
            _store(
                session,
                tenant,
                project_id=request.project_id,
                kind="request",
                target_id=request.id,
                filename=filename,
                data=data,
                who=who,
                n=n,
                now=now,
            )
            n += 1
    session.flush()
    return done + n


def enrich_demo(session: Session) -> int:
    """Les cinq organisations de la démonstration publique, celles qui existent."""
    from demo import seed, seed_company, seed_company_en, seed_team, seed_workshop
    from demo.seed_enrich_commune import COMMUNE_PROJECTS, COMMUNE_REQUESTS
    from demo.seed_enrich_company import (
        EN_PROJECTS,
        EN_REQUESTS,
        FR_PROJECTS,
        FR_REQUESTS,
    )
    from demo.seed_enrich_small import (
        TEAM_PROJECTS,
        TEAM_REQUESTS,
        WORKSHOP_PROJECTS,
    )

    plan = (
        (seed.DEMO_NAME, COMMUNE_PROJECTS, COMMUNE_REQUESTS, False),
        (seed_company.NAME, FR_PROJECTS, FR_REQUESTS, False),
        (seed_company_en.NAME, EN_PROJECTS, EN_REQUESTS, True),
        (seed_workshop.NAME, WORKSHOP_PROJECTS, {}, False),
        (seed_team.NAME, TEAM_PROJECTS, TEAM_REQUESTS, False),
    )
    total = 0
    for name, projects, requests, en in plan:
        tenant = session.scalar(select(Tenant).where(Tenant.name == name, Tenant.is_demo))
        if tenant is not None:
            total += enrich_tenant(session, tenant, projects, requests, en)
    return total
