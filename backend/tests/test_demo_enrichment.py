# ruff: noqa: E501
"""Démonstration publique enrichie sans changer ses chiffres (0.2.6, option 2 du 19/11).

Le contrôle : sur les cinq organisations de la démonstration publique, l'enrichissement ne change
aucune ligne de la base à part le texte des descriptions (objectif des projets, besoin des
demandes) et n'ajoute que des pièces jointes. Nombres d'objets, montants, dates, avancements,
météos, statuts et noms sont comparés avant et après ; la remise à zéro de la nuit (base et fichiers
supprimés, API redémarrée, `seed_demo` rejoué) recharge tout le contenu.
"""

import hashlib
import re
from datetime import date

import pytest
from sqlalchemy import Numeric, create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.db import Base, enforce_sqlite_foreign_keys
from app.models import Attachment, Project, Request, Tenant
from demo.seed import seed_demo
from demo.seed_enrich import enrich_demo

TEXT_ONLY = {("project", "objective"), ("request", "need")}
#: Colonnes qui suivent toute écriture (version optimiste, horodatage de mise à jour)
TECHNICAL = {"version", "updated_at"}


@pytest.fixture(autouse=True)
def _restore_settings(monkeypatch):
    """Les réglages de la démonstration complète ne doivent pas rester en cache pour les autres tests."""
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def _fresh_demo(monkeypatch, tmp_path, enrich=True):
    """Une démonstration neuve, comme au démarrage de l'API après la remise à zéro de la nuit."""
    monkeypatch.setenv("SETLINE_DEMO_TEAM", "true")
    monkeypatch.setenv("SETLINE_DEMO_COMPANY", "true")
    monkeypatch.setenv("SETLINE_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    if not enrich:
        monkeypatch.setattr("demo.seed_enrich.enrich_demo", lambda session: 0)
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enforce_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        seed_demo(session, date(2026, 11, 19))
    return engine, factory


def fingerprint(session):
    """Par organisation de la démonstration : nombre de lignes de chaque table, somme de ses
    colonnes numériques, et empreinte de toutes ses valeurs (hors texte enrichi et pièces jointes)."""
    out = {}
    demo = session.scalars(select(Tenant).where(Tenant.is_demo).order_by(Tenant.name)).all()
    for tenant in demo:
        counts, sums, rows = {}, {}, []
        for mapper in Base.registry.mappers:
            table = mapper.local_table
            if mapper.class_ is Attachment or "tenant_id" not in table.c:
                continue
            columns = [
                c
                for c in table.c
                if c.name not in TECHNICAL and (table.name, c.name) not in TEXT_ONLY
            ]
            data = session.execute(select(*columns).where(table.c.tenant_id == tenant.id)).all()
            counts[table.name] = len(data)
            for index, column in enumerate(columns):
                if isinstance(column.type, Numeric):
                    sums[f"{table.name}.{column.name}"] = sum(float(r[index] or 0) for r in data)
            # Les identifiants changent d'une base à l'autre, pas d'un avant à un après
            rows += sorted(repr(tuple(r)) for r in data)
        out[tenant.name] = (
            counts,
            sums,
            hashlib.sha256("\n".join(rows).encode()).hexdigest(),
        )
    return out


#: Organisation de démonstration de la mutualisation (Pro, 0.6.4) : quelques projets sobres,
#: groupés avec la commune, hors de l'enrichissement (textes et documents) des cinq jeux publics
CCAS = "CCAS de la commune de démonstration"


def _enriched(session):
    return session.scalars(select(Tenant).where(Tenant.is_demo, Tenant.name != CCAS))


def test_five_public_demo_organisations_exist(monkeypatch, tmp_path):
    from app.core.extensions import pro_present

    engine, factory = _fresh_demo(monkeypatch, tmp_path)
    with factory() as s:
        names = {t.name for t in s.scalars(select(Tenant).where(Tenant.is_demo))}
    engine.dispose()
    assert names == {
        "Commune de démonstration",
        "Orvane Ingénierie (démonstration)",
        "Orvane Engineering (demo)",
        "Atelier Morel (démonstration)",
        "Service numérique (démonstration)",
    } | ({CCAS} if pro_present() else set())


def test_enrichment_changes_no_figure_only_text_and_attachments(monkeypatch, tmp_path):
    engine, factory = _fresh_demo(monkeypatch, tmp_path / "avant", enrich=False)
    with factory() as s:
        before = fingerprint(s)
        attachments_before = s.scalar(select(func.count()).select_from(Attachment))
        objectives_before = {p.id: p.objective for p in s.scalars(select(Project))}
    # Le même enrichissement, appliqué à la base de « avant »
    with factory() as s:
        assert enrich_demo(s) > 0
        s.commit()
        after = fingerprint(s)
        attachments_after = s.scalar(select(func.count()).select_from(Attachment))
        # Le texte d'origine reste en tête de la description
        for p in s.scalars(select(Project)):
            if objectives_before[p.id]:
                assert p.objective.startswith(objectives_before[p.id]), p.name
    engine.dispose()
    assert set(before) == set(after) and len(set(before) - {CCAS}) == 5
    for name in before:
        assert after[name][0] == before[name][0], f"{name} : nombre d'objets"
        assert after[name][1] == before[name][1], f"{name} : sommes (montants, avancements…)"
        assert after[name][2] == before[name][2], f"{name} : valeurs (dates, statuts, noms, météo)"
    assert attachments_after > attachments_before


def test_enrichment_is_idempotent(monkeypatch, tmp_path):
    engine, factory = _fresh_demo(monkeypatch, tmp_path)
    with factory() as s:
        first = s.scalar(select(func.count()).select_from(Attachment))
        assert enrich_demo(s) == 0
        assert s.scalar(select(func.count()).select_from(Attachment)) == first
    engine.dispose()


@pytest.mark.parametrize("night", [1, 2])
def test_the_nightly_reset_reloads_every_enriched_content(monkeypatch, tmp_path, night):
    """La remise à zéro supprime base et fichiers puis redémarre l'API, qui rejoue `seed_demo` :
    chaque nuit, la démonstration neuve porte descriptions, documents et sources."""
    engine, factory = _fresh_demo(monkeypatch, tmp_path / f"nuit{night}")
    with factory() as s:
        for tenant in _enriched(s):
            projects = s.scalars(select(Project).where(Project.tenant_id == tenant.id)).all()
            requests = s.scalars(select(Request).where(Request.tenant_id == tenant.id)).all()
            en = tenant.name.startswith("Orvane Engineering")
            marker = "Context: " if en else "Contexte : "  # typographie anglaise (1.0.6)
            # Tous les projets prévus ont leur texte, y compris ceux en préparation
            assert all(marker in (p.objective or "") for p in projects), tenant.name
            assert all(marker in r.need for r in requests), tenant.name
            assert all(len(p.objective) <= 2000 for p in projects)
            assert all(len(r.need) <= 10000 for r in requests)
            files = s.scalars(
                select(Attachment).where(
                    Attachment.tenant_id == tenant.id, Attachment.storage_key.like("%/enrich-%")
                )
            ).all()
            assert len(files) >= len(projects) + len(requests), tenant.name
            for f in files:
                assert (tmp_path / f"nuit{night}" / "storage" / f.storage_key).is_file()
        # Une description en anglais n'a pas de mot français de structure
        english = s.scalars(select(Tenant).where(Tenant.name == "Orvane Engineering (demo)")).one()
        for p in s.scalars(select(Project).where(Project.tenant_id == english.id)):
            assert "Enjeux" not in p.objective and "Contexte" not in p.objective
    engine.dispose()


def test_every_source_is_a_public_https_page_and_no_trace_of_the_tooling(monkeypatch, tmp_path):
    engine, factory = _fresh_demo(monkeypatch, tmp_path)
    urls = set()
    with factory() as s:
        texts = [p.objective or "" for p in s.scalars(select(Project))] + [
            r.need or "" for r in s.scalars(select(Request))
        ]
    engine.dispose()
    for text in texts:
        urls |= set(re.findall(r"https://\S+", text))
        prose = re.sub(r"https://\S+", "", text)  # l'adresse d'une source n'est pas du texte écrit
        assert not re.search(r"claude|anthropic|\bIA\b", prose, re.I)
    assert urls
    assert all(re.match(r"https://[a-z0-9.-]+\.[a-z]{2,}/\S*$", u) for u in urls)
