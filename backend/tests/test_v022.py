"""Version corrective 0.2.2 : anomalies du rejeu des points d'audit (18/11) et de la
contre-vérification 0.2.1, chacune reproduite par un test."""

BODY = {
    "name": "Projet sans portefeuille choisi",
    "template_id": "simple",
    "start_date": "2027-02-01",
}


def test_project_without_portfolio_says_why_or_takes_the_only_one(as_user):
    """Rejeu du 18/11 : une cheffe de projet sans portefeuille autorisé recevait 422 « Choisissez
    un portefeuille » ; le refus dit maintenant quoi faire, et un seul portefeuille va de soi."""
    julie = as_user("Julie Bernard")
    assert julie.get("/api/projects/new/options").json()["portfolios"] == []
    refused = julie.post("/api/projects", json=BODY)
    assert refused.status_code == 403
    assert "aucun portefeuille" in refused.json()["detail"]
    for name in ("Marc Lefèvre", "Sophie Garnier"):
        c = as_user(name)
        allowed = c.get("/api/projects/new/options").json()["portfolios"]
        r = c.post("/api/projects", json=BODY)
        if len(allowed) == 1:
            assert r.status_code in (200, 201), r.text
            assert (
                c.get(f"/api/projects/{r.json()['id']}").json()["portfolio_id"] == allowed[0]["id"]
            )
        else:
            assert r.status_code == 422 and r.json()["detail"] == "Choisissez un portefeuille"


def test_assignment_lists_leave_out_plain_readers(as_user):
    """Rejeu du 18/11 : Hélène Vidal, lectrice, était proposée dans les listes d'affectation."""
    from test_rights import named

    for name in ("Sophie Garnier", "Aurélie Martin"):
        c = as_user(name)
        for project in ("Renouvellement des postes", "Groupe scolaire Sud"):
            try:
                pid = named(c, project)["id"]
            except StopIteration:
                continue
            plan = c.get(f"/api/projects/{pid}/plan").json()
            proposed = {p["name"] for people in plan["assignable"].values() for p in people}
            assert "Hélène Vidal" not in proposed, (name, project, proposed)


def test_simple_template_is_not_called_by_phases(as_user):
    """Rejeu du 18/11 : un projet créé avec « Projet simple » se disait « Par phases »."""
    marc = as_user("Marc Lefèvre")
    pf = marc.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    simple = marc.post(
        "/api/projects", json={**BODY, "name": "Kiosque simple", "portfolio_id": pf}
    ).json()["id"]
    assert marc.get(f"/api/projects/{simple}").json()["simple"] is True
    phased = marc.post(
        "/api/projects",
        json={**BODY, "name": "Halle en phases", "template_id": "cycle-v", "portfolio_id": pf},
    )
    assert phased.status_code in (200, 201), phased.text
    assert marc.get(f"/api/projects/{phased.json()['id']}").json()["simple"] is False


def test_sprint_started_early_starts_today(as_user):
    """Rejeu du 18/11 : Sprint 1 prévu du 7 au 22 déc., démarré le 18/11, affichait « jour 0 / 16 »
    et « 35 jours restants ». Il commence le jour où on le démarre, pour la même durée."""
    from datetime import date

    claire = as_user("Sophie Garnier")
    pf = claire.get("/api/projects/new/options").json()["portfolios"][0]["id"]
    body = {"name": "Produit en sprints", "template_id": "scrum", "portfolio_id": pf}
    start = date.fromordinal(date.today().toordinal() + 20)
    pid = claire.post("/api/projects", json={**body, "start_date": str(start)}).json()["id"]
    sprints = claire.get(f"/api/projects/{pid}/agile").json()["sprints"]
    first = min((s for s in sprints if s["kind"] == "sprint"), key=lambda s: s["start_date"])
    assert date.fromisoformat(first["start_date"]) > date.today()
    length = date.fromisoformat(first["end_date"]) - date.fromisoformat(first["start_date"])
    started = claire.patch(f"/api/sprints/{first['id']}", json={"status": "active"})
    assert started.status_code == 200, started.text
    now = next(s for s in started.json()["sprints"] if s["id"] == first["id"])
    begin = date.fromisoformat(now["start_date"])
    assert abs((begin - date.today()).days) <= 1
    assert date.fromisoformat(now["end_date"]) - begin == length


def test_projection_amounts_follow_the_project_sheet(as_user):
    """Rejeu du 18/11 : Paul Mercier recevait `budget_planned` dans la projection de la Cuisine
    centrale. Il y est invité Responsable (AMO) : il lit les montants de la fiche, la projection
    dit la même chose. Un prestataire (Karim Benali) ne reçoit aucun montant."""
    from test_rights import named

    for name, project in (
        ("Paul Mercier", "Cuisine centrale"),
        ("Karim Benali", "Messagerie et agendas"),
    ):
        c = as_user(name)
        pid = named(c, project)["id"]
        sheet = c.get(f"/api/projects/{pid}").json()
        projection = c.get(f"/api/projects/{pid}/projection").json()
        sees = sheet["budget_planned"] is not None
        assert (projection["budget_planned"] is not None) == sees, (name, sheet["budget_planned"])
        if name == "Karim Benali":
            assert not sees and projection["estimate_at_completion"] is None


def test_projection_never_says_slower_with_an_early_end():
    """Rejeu du 18/11 (Création de l'intranet) : SPI sous 0,9 mais fin projetée 76 jours en
    avance ; le verdict disait « avance moins vite que prévu »."""
    from datetime import date, timedelta

    from app.projects.projection import Work, forecast

    today = date(2026, 11, 18)
    start = today - timedelta(days=100)
    works = [Work(start, today, 50), Work(today, today + timedelta(days=60), 0)]
    p = forecast(
        works,
        today,
        project_start=start,
        project_end=today + timedelta(days=300),
        project_progress=0,
        budget_planned=None,
        budget_committed=None,
    )
    assert p.spi is not None and p.spi < 0.9
    assert p.slip_days is not None and p.slip_days < 0
    assert p.verdict == "En retard sur le prévu à ce jour, mais à ce rythme la fin est tenue."


def test_demo_shows_a_business_referent(as_user):
    """N41 (rejeu du 18/11) : aucun référent métier dans la démo. Romain Garcia a demandé le Wi-Fi
    des bâtiments pour ses écoles et y contribue : la fiche le montre référent métier. Nadia
    Haddad reste la lectrice de l'intranet (profil lecteur de la démo)."""
    from test_rights import named

    sophie = as_user("Sophie Garnier")
    wifi = named(sophie, "Wi-Fi des bâtiments communaux")["id"]
    crew = sophie.get(f"/api/projects/{wifi}/crew").json()["members"]
    referents = [m["user"]["name"] for m in crew if m.get("business_referent")]
    assert referents == ["Romain Garcia"]
    intranet = named(sophie, "Création de l'intranet")["id"]
    nadia = next(
        m
        for m in sophie.get(f"/api/projects/{intranet}/crew").json()["members"]
        if m["user"] and m["user"]["name"] == "Nadia Haddad"
    )
    assert nadia["role"] == "reader" and not nadia.get("business_referent")
