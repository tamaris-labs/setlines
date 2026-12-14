"""N41 (0.2.4) : la personne qui a une demande en cours le sait par /api/auth/me, pour le bouton
« Demandes » de la barre du bas au téléphone."""

from app.models import Request, RequestStatus


def test_open_requests_flag_follows_the_requester(as_user, db):
    thomas = as_user("Thomas Roux")
    made = thomas.post(
        "/api/requests", json={"title": "Bornes de recharge", "need": "Parking des agents " * 2}
    )
    assert made.status_code in (200, 201)
    assert thomas.get("/api/auth/me").json()["has_open_requests"] is True
    with db() as s:
        for row in s.query(Request).filter(Request.requester_name == "Thomas Roux"):
            row.status = RequestStatus.accepted
        s.commit()
    assert thomas.get("/api/auth/me").json()["has_open_requests"] is False
