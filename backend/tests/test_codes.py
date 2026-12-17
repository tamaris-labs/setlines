"""Codes lisibles des objets (0.8.4, `docs/plan-0.8.4.md`) : numéro par organisation et par type,
donné à l'écriture, jamais réutilisé ; code calculé à la lecture."""

from datetime import date

from sqlalchemy import delete, func, select

from app.core.codes import format_code, parse_code
from app.models import (
    Action,
    ArbitrationRequest,
    Benefit,
    Committee,
    Contract,
    CrossRisk,
    Decision,
    Epic,
    Feature,
    Invoice,
    Meeting,
    Portfolio,
    ProgramIncrement,
    Project,
    PurchaseOrder,
    Request,
    Risk,
    Sprint,
    Story,
    Task,
    TaskKind,
    TenantCounter,
    TrashItem,
)
from app.projects import trash

NUMBERED = (Project, Task, Story, Epic, Feature, Risk, CrossRisk, Decision, Action, Request)
#: Tous les objets cités (1.2.1) ; commande et facture ont leur numéro dans `code_number`
NUMBERED += (Portfolio, Benefit, Committee, Meeting, ArbitrationRequest, Sprint, ProgramIncrement)
NUMBERED += (Contract, PurchaseOrder, Invoice)


def _num(model):
    return getattr(model, getattr(model, "__code_attr__", "number"))


def test_format_and_parse():
    assert format_code("project", 12) == "P-12"
    assert format_code("decision", 3) == "DC-3"
    assert format_code("task", None) is None
    assert parse_code("p-12") == ("project", 12)
    assert parse_code(" DC 7 ") == ("decision", 7)
    assert parse_code("D-4") == ("request", 4)
    assert parse_code("dc-4") == ("decision", 4)
    assert parse_code("T12") == ("task", 12)
    for text in ("", "P-", "X-12", "P-0", "P-12a", "Portail", "12"):
        assert parse_code(text) is None, text
    # Préfixes de la 1.2.1 : deux lettres reconnues avant une (PF avant P, DA avant D…)
    assert format_code("arbitration", 7) == "DA-7"
    assert parse_code("pf-3") == ("portfolio", 3)
    assert parse_code("PI 2") == ("increment", 2)
    assert parse_code("da-7") == ("arbitration", 7)
    assert parse_code("bc-31") == ("purchase_order", 31)
    assert parse_code("B-12") == ("benefit", 12)
    assert parse_code("fa58") == ("invoice", 58)
    assert parse_code("SE-14") == ("meeting", 14)
    assert parse_code("CO-2") == ("committee", 2)
    assert parse_code("sp-5") == ("sprint", 5)
    assert parse_code("M-4") == ("contract", 4)


def test_demo_objects_are_numbered_per_tenant(db):
    with db() as session:
        for model in NUMBERED:
            rows = session.execute(select(model.tenant_id, _num(model))).all()
            assert all(n is not None and n > 0 for _, n in rows), model.__name__
            assert len(set(rows)) == len(rows), model.__name__
        assert session.scalar(select(func.count()).select_from(Project))
        # Risques de projet et transverses : une seule suite par organisation (« A », 06/12)
        risks = session.execute(select(Risk.tenant_id, Risk.number)).all()
        cross = session.execute(select(CrossRisk.tenant_id, CrossRisk.number)).all()
        assert not set(risks) & set(cross)
        # Le compteur n'est jamais en dessous du plus grand numéro donné
        for counter in session.scalars(select(TenantCounter)):
            models = [m for m in NUMBERED if m.__code_kind__ == counter.kind]
            top = max(
                session.scalar(select(func.max(_num(m))).where(m.tenant_id == counter.tenant_id))
                or 0
                for m in models
            )
            assert counter.last >= top, counter.kind


def _project(session) -> Project:
    return session.scalars(select(Project).order_by(Project.number)).first()


def test_new_objects_follow_and_numbers_are_never_reused(db):
    with db() as session:
        project = _project(session)
        tenant = project.tenant_id
        last = session.get(TenantCounter, (tenant, "task")).last
        made = [
            Task(
                tenant_id=tenant,
                project_id=project.id,
                kind=TaskKind.task,
                name=f"Tâche {n}",
                start_date=date(2026, 12, 7),
                end_date=date(2026, 12, 8),
            )
            for n in range(3)
        ]
        session.add_all(made)
        session.flush()
        # Une seule écriture, trois numéros qui se suivent, dans l'ordre d'ajout
        assert [t.number for t in made] == [last + 1, last + 2, last + 3]
        assert made[0].code == f"T-{last + 1}"
        session.execute(delete(Task).where(Task.id == made[2].id))
        session.flush()
        again = Task(
            tenant_id=tenant,
            project_id=project.id,
            kind=TaskKind.task,
            name="Après suppression",
            start_date=date(2026, 12, 7),
            end_date=date(2026, 12, 8),
        )
        session.add(again)
        session.flush()
        assert again.number == last + 4  # le numéro de la tâche supprimée n'est pas repris


def test_a_number_given_by_hand_raises_the_counter(db):
    with db() as session:
        project = _project(session)
        tenant = project.tenant_id
        last = session.get(TenantCounter, (tenant, "risk")).last
        manual = Risk(
            tenant_id=tenant, project_id=project.id, label="Donné", probability=2, impact=2
        )
        manual.number = last + 10
        session.add(manual)
        session.flush()
        after = Risk(
            tenant_id=tenant, project_id=project.id, label="Suivant", probability=2, impact=2
        )
        session.add(after)
        session.flush()
        assert after.number == last + 11


def test_old_trash_rows_get_a_number_on_restore(db):
    """Une ligne mise à la corbeille avant les codes lisibles n'a pas de numéro : sa
    restauration lui en donne un neuf au lieu de casser sur la colonne non nulle."""
    with db() as session:
        project = _project(session)
        risk = Risk(
            tenant_id=project.tenant_id,
            project_id=project.id,
            label="À la corbeille",
            probability=2,
            impact=2,
        )
        session.add(risk)
        session.flush()
        payload = trash.snapshot(session, "risk", [risk.id])
        for row in payload["rows"]["risk"]:
            row.pop("number", None)
        item = TrashItem(
            tenant_id=project.tenant_id,
            project_id=project.id,
            kind="risk",
            label="À la corbeille",
            payload=payload,
            deleted_by="Test",
        )
        session.add(item)
        session.execute(delete(Risk).where(Risk.id == risk.id))
        session.flush()
        last = session.get(TenantCounter, (project.tenant_id, "risk")).last
        trash.restore(session, item)
        session.flush()
        restored = session.scalar(
            select(Risk.number).where(Risk.label == "À la corbeille", Risk.project_id == project.id)
        )
        assert restored == last + 1


def test_a_reservation_lost_by_a_rollback_goes_back_to_the_counter(db):
    """Panel 0.8.4 : un objet qui garde le numéro d'un bloc réservé dans une transaction annulée
    (marque d'une autre transaction) repasse par le compteur, comme un numéro donné à la main."""
    with db() as session:
        project = _project(session)
        tenant = project.tenant_id
        last = session.get(TenantCounter, (tenant, "task")).last
        kept = Task(
            tenant_id=tenant,
            project_id=project.id,
            kind=TaskKind.task,
            name="Réservée puis annulée",
            start_date=date(2026, 12, 7),
            end_date=date(2026, 12, 8),
            number=last + 7,
        )
        kept.__dict__["_code_reserved"] = (object(), None)  # réservation d'une transaction finie
        session.add(kept)
        session.flush()
        session.expire_all()
        assert session.get(TenantCounter, (tenant, "task")).last >= last + 7
