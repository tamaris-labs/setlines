"""1.1.7 : import des absences (revue externe B du 15/12, B09, B10, B11).

B09 (propriétaire, 15/12 : « retirée ») : un événement annulé (STATUS:CANCELLED, ou un calendrier
METHOD:CANCEL) retire l'absence déjà reprise de même source et même UID ; une saisie à la main
reste ; une annulation inconnue ne crée rien ; rien ne se déduit d'une ligne qui disparaît.
B10 : au-delà de 5 000 lignes, le fichier est refusé, rien n'est appliqué. B11 : l'aperçu
annonce ce que l'import fera, deux lignes au même identifiant comprises.
"""

from __future__ import annotations

from datetime import date

import pytest
from conftest import needs_pro
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Absence, User
from app.resources.absence_import import MAX_ROWS, parse_csv, parse_ical

THOMAS = "thomas.roux@demo.setline.fr"


def event(uid, start="20261214", end="20261216", status=None, who=THOMAS):
    lines = [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTART;VALUE=DATE:{start}",
        f"DTEND;VALUE=DATE:{end}",
        f"ATTENDEE:mailto:{who}",
    ]
    if status:
        lines.append(f"STATUS:{status}")
    return "\r\n".join([*lines, "END:VEVENT"])


def calendar(*events, method=None):
    head = ["BEGIN:VCALENDAR"] + ([f"METHOD:{method}"] if method else [])
    return "\r\n".join([*head, *events, "END:VCALENDAR"]) + "\r\n"


def ical(c, text, apply=True):
    url = "/api/absences/import" if apply else "/api/absences/import/preview"
    return c.post(url, json={"format": "ical", "content": text})


def imported(db, uid):
    with db() as s:
        return s.scalars(select(Absence).where(Absence.external_id == f"ical:{uid}")).all()


# --- B09 : annulation ---


def test_parse_reads_cancellation_and_method_cancel():
    [kept, gone] = parse_ical(calendar(event("a"), event("b", status="CANCELLED")))
    assert not kept.cancelled and gone.cancelled
    [both] = parse_ical(calendar(event("c"), method="CANCEL"))
    assert both.cancelled


def test_cancelled_event_removes_the_imported_absence(as_user, db):
    sophie = as_user("Sophie Garnier")
    assert ical(sophie, calendar(event("x-1"))).json()["added"] == 1
    assert len(imported(db, "x-1")) == 1
    preview = ical(sophie, calendar(event("x-1", status="CANCELLED")), apply=False).json()
    assert [r["status"] for r in preview["rows"]] == ["removed"] and preview["removed"] == 1
    assert len(imported(db, "x-1")) == 1  # l'aperçu n'écrit rien
    done = ical(sophie, calendar(event("x-1", status="CANCELLED"))).json()
    assert done["removed"] == 1 and imported(db, "x-1") == []


def test_event_then_its_cancellation_in_the_same_file(as_user, db):
    """Un agenda qui porte l'événement puis son annulation : rien n'est créé, sans erreur."""
    sophie = as_user("Sophie Garnier")
    text = calendar(event("x-7"), event("x-7", status="CANCELLED"))
    preview = ical(sophie, text, apply=False).json()
    done = ical(sophie, text)
    assert done.status_code == 200, done.text
    assert [r["status"] for r in done.json()["rows"]] == ["new", "removed"]
    assert [r["status"] for r in preview["rows"]] == ["new", "removed"]
    assert imported(db, "x-7") == []


def test_unknown_cancellation_creates_nothing(as_user, db):
    sophie = as_user("Sophie Garnier")
    done = ical(sophie, calendar(event("x-2", status="CANCELLED"))).json()
    assert done["added"] == 0 and done["rows"][0]["status"] == "cancelled"
    assert imported(db, "x-2") == []


def test_cancellation_never_touches_a_manual_absence(as_user, db):
    sophie = as_user("Sophie Garnier")
    with db() as s:
        thomas = s.scalar(select(User).where(User.email == THOMAS))
        before = s.scalars(select(Absence).where(Absence.user_id == thomas.id)).all()
        s.add(
            Absence(
                tenant_id=thomas_tenant(s, thomas),
                user_id=thomas.id,
                start_date=date(2026, 12, 14),
                end_date=date(2026, 12, 15),
            )
        )
        s.commit()
    ical(sophie, calendar(event("x-3", status="CANCELLED")))
    with db() as s:
        after = s.scalars(select(Absence).where(Absence.user_id == thomas.id)).all()
        assert len(after) == len(before) + 1


def test_cancellation_of_another_source_is_ignored(as_user, db):
    """Même UID venu du CSV : la source diffère, rien n'est retiré."""
    sophie = as_user("Sophie Garnier")
    csv = f"courriel;début;fin;identifiant\n{THOMAS};2026-12-21;2026-12-22;x-4\n"
    assert (
        sophie.post("/api/absences/import", json={"format": "csv", "content": csv}).json()["added"]
        == 1
    )
    ical(sophie, calendar(event("x-4", "20261221", "20261223", status="CANCELLED")))
    with db() as s:
        assert s.scalar(select(Absence).where(Absence.external_id == "csv:x-4")) is not None


def test_a_missing_line_removes_nothing(as_user, db):
    sophie = as_user("Sophie Garnier")
    ical(sophie, calendar(event("x-5"), event("x-6", "20261221", "20261223")))
    ical(sophie, calendar(event("x-5")))  # x-6 a disparu du fichier
    assert len(imported(db, "x-6")) == 1


@needs_pro
def test_feed_applies_the_cancellation(as_user, db, settings, monkeypatch):
    from app.core.outbound import Fetched
    from app.pro import absence_feed

    settings.secret_key = "cle-de-test"
    body = {"text": calendar(event("f-1"))}
    monkeypatch.setattr(
        absence_feed, "fetch", lambda *a, **kw: Fetched(200, body["text"].encode(), {})
    )
    sophie = as_user("Sophie Garnier")
    sophie.put("/api/absences/feed", json={"url": "https://93.184.216.34/absences.ics"})
    assert sophie.post("/api/absences/feed/read").json()["added"] == 1
    body["text"] = calendar(event("f-1", status="CANCELLED"))
    assert sophie.post("/api/absences/feed/read").json()["removed"] == 1
    with db() as s:
        assert s.scalar(select(Absence).where(Absence.external_id == "feed:f-1")) is None


def thomas_tenant(session, thomas):
    from app.models import Membership

    return session.scalar(select(Membership.tenant_id).where(Membership.user_id == thomas.id))


# --- B10 : fichier trop long ---


def _csv(n, blanks=0):
    rows = [f"{THOMAS};2026-12-14;2026-12-14;r{i}" for i in range(n)]
    return "courriel;début;fin;identifiant\n" + "\n".join(rows) + "\n;;;\n" * blanks


@pytest.mark.parametrize("n", [MAX_ROWS - 1, MAX_ROWS])
def test_up_to_the_limit_is_read(n):
    assert len(parse_csv(_csv(n, blanks=3))) == n
    ics = calendar(*(event(f"u{i}") for i in range(n)))
    assert len(parse_ical(ics)) == n


def test_beyond_the_limit_the_file_is_refused():
    with pytest.raises(HTTPException) as csv_error:
        parse_csv(_csv(MAX_ROWS + 1))
    with pytest.raises(HTTPException) as ics_error:
        parse_ical(calendar(*(event(f"u{i}") for i in range(MAX_ROWS + 1))))
    for error in (csv_error, ics_error):
        assert error.value.status_code == 422 and "5 000" in str(error.value.detail)


def test_blank_lines_do_not_count_against_the_limit():
    assert len(parse_csv(_csv(MAX_ROWS, blanks=10))) == MAX_ROWS


def test_refused_file_applies_nothing(as_user, db):
    sophie = as_user("Sophie Garnier")
    got = sophie.post("/api/absences/import", json={"format": "csv", "content": _csv(MAX_ROWS + 1)})
    assert got.status_code == 422
    with db() as s:
        assert s.scalar(select(Absence).where(Absence.source == "csv")) is None


# --- B11 : l'aperçu annonce ce que l'import fera ---


def test_preview_and_apply_agree_on_duplicate_identifiers(as_user):
    sophie = as_user("Sophie Garnier")
    csv = (
        "courriel;début;fin;identifiant\n"
        f"{THOMAS};2026-12-14;2026-12-15;d-1\n"
        f"{THOMAS};2026-12-14;2026-12-15;d-1\n"
        f"{THOMAS};2026-12-21;2026-12-22;d-2\n"
        f"{THOMAS};2026-12-21;2026-12-23;d-2\n"
    )
    body = {"format": "csv", "content": csv}
    preview = sophie.post("/api/absences/import/preview", json=body).json()
    done = sophie.post("/api/absences/import", json=body).json()
    statuses = [r["status"] for r in preview["rows"]]
    assert statuses == ["new", "same", "new", "update"]
    assert statuses == [r["status"] for r in done["rows"]]
    assert (preview["added"], preview["updated"]) == (done["added"], done["updated"]) == (2, 1)


def test_an_identifier_taken_by_someone_else_is_skipped(as_user, db):
    """Tri du 16/12 (1.2.0) : un identifiant déjà porté par l'absence d'une autre personne écarte
    la ligne, à l'aperçu comme à l'import ; ni doublon, ni absence d'autrui écrasée."""
    sophie = as_user("Sophie Garnier")
    other = "nadia.haddad@demo.setline.fr"
    first = f"courriel;début;fin;identifiant\n{THOMAS};2026-12-14;2026-12-15;x-9\n"
    done = sophie.post("/api/absences/import", json={"format": "csv", "content": first}).json()
    assert done["added"] == 1
    clash = f"courriel;début;fin;identifiant\n{other};2026-12-21;2026-12-22;x-9\n"
    body = {"format": "csv", "content": clash}
    preview = sophie.post("/api/absences/import/preview", json=body).json()
    done = sophie.post("/api/absences/import", json=body).json()
    for out in (preview, done):
        assert [r["status"] for r in out["rows"]] == ["taken"]
        assert (out["added"], out["updated"], out["skipped"]) == (0, 0, 1)
    with db() as s:
        rows = s.scalars(select(Absence).where(Absence.external_id == "csv:x-9")).all()
        assert len(rows) == 1 and rows[0].start_date == date(2026, 12, 14)
        assert s.get(User, rows[0].user_id).email == THOMAS
