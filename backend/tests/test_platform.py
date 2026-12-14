"""Console de la plateforme : créer, suspendre, réactiver et supprimer une organisation."""

from datetime import UTC, datetime

from conftest import link_login  # noqa: E402
from fastapi.testclient import TestClient

from app.main import app


def sophie_email(client):
    return next(
        p["user"]["email"]
        for p in client.get("/api/auth/personas").json()
        if p["user"]["name"] == "Sophie Garnier"
    )


def new_org(c, **extra):
    body = {
        "name": "Commune de Saint-Exemple",
        "admin_email": "dsi@saint-exemple.fr",
        "admin_name": "Claire Martin",
        "admin_title": "Directrice des systèmes d'information",
        **extra,
    }
    return c.post("/api/platform/tenants", json=body)


def test_console_is_invisible_without_operators(client, settings):
    settings.platform_admins = ""
    assert client.get("/api/platform/tenants").status_code == 404
    assert client.get("/api/auth/me").json()["platform_admin"] is False


def test_only_operators_see_the_console(operator, as_user, settings, client):
    assert operator.get("/api/auth/me").json()["platform_admin"] is True
    orgs = {o["name"]: o for o in operator.get("/api/platform/tenants").json()}
    demo = orgs["Commune de démonstration"]
    assert demo["is_demo"] and demo["members"] > 5 and demo["projects"] > 15
    assert "sophie.garnier@demo.setline.fr" in demo["admins"]
    # Sophie est inscrite comme opératrice, mais depuis la démonstration la console n'existe pas
    assert sophie_email(client).lower() == "sophie.garnier@demo.setline.fr"
    assert client.get("/api/auth/me").json()["platform_admin"] is False
    assert client.get("/api/platform/tenants").status_code == 404
    for name in ("Julie Bernard", "Karim Benali"):
        c = as_user(name)
        assert c.get("/api/platform/tenants").status_code == 404
        assert new_org(c).status_code == 404


def test_create_an_organisation_and_its_admin(operator):
    out = new_org(operator)
    assert out.status_code == 201, out.text
    created = out.json()
    assert created["tenant"]["admins"] == ["dsi@saint-exemple.fr"]
    assert created["tenant"]["preset"] == "portefeuille"  # par défaut : tout
    assert not created["mailed"] and created["link"]  # pas de SMTP : le lien est rendu
    # La nouvelle administratrice se connecte et ne voit que son organisation, vide
    claire = link_login(created["link"])
    me = claire.get("/api/auth/me").json()
    assert me["tenant"] == "Commune de Saint-Exemple" and me["is_admin"]
    # 0.6.0, P9 : l'import des absences est coupé pour toute nouvelle organisation
    assert "absence_import" in me["hidden_modules"]
    assert claire.get("/api/projects").json() == []
    # D3 (0.1.20) : un portefeuille l'attend, pour créer un premier projet sans paramétrage
    portfolios = claire.get("/api/projects/new/options").json()["portfolios"]
    assert len(portfolios) == 1 and portfolios[0]["name"].startswith("Portefeuille ")
    # D17 : elle renomme son organisation depuis Réglages
    renamed = claire.put("/api/admin/setup/organisation", json={"name": "Ville de Saint-Exemple"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Ville de Saint-Exemple"
    assert claire.get("/api/auth/me").json()["tenant"] == "Ville de Saint-Exemple"
    assert [p["user"]["name"] for p in claire.get("/api/admin/people").json()] == ["Claire Martin"]
    # Doublons refusés
    assert new_org(operator).status_code == 409
    again = new_org(operator, name="Autre commune")
    assert again.status_code == 409 and "autre organisation" in again.json()["detail"]


def test_suspend_resume_and_delete(operator, settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    created = new_org(operator).json()
    tid = created["tenant"]["id"]
    claire = link_login(created["link"])
    pf = claire.post("/api/admin/setup/portfolios", json={"name": "Numérique", "fiscal_year": 2027})
    assert pf.status_code == 201, pf.text
    opts = claire.get("/api/projects/new/options").json()
    project = claire.post(
        "/api/projects",
        json={
            "name": "Déploiement de la fibre",
            "template_id": "kanban",
            "start_date": "2027-03-01",
            "end_date": "2027-09-30",
            "portfolio_id": opts["portfolios"][0]["id"],
        },
    )
    assert project.status_code == 201, project.text
    (tmp_path / "attachments" / tid).mkdir(parents=True)
    (tmp_path / "attachments" / tid / "piece.pdf").write_bytes(b"%PDF")
    # Suppression refusée tant que l'organisation est active
    assert (
        operator.post(
            f"/api/platform/tenants/{tid}/delete", json={"confirm_name": created["tenant"]["name"]}
        ).status_code
        == 409
    )
    out = operator.post(f"/api/platform/tenants/{tid}/suspend", json={"reason": "Fin du pilote"})
    assert out.json()["suspended_at"] and out.json()["suspended_reason"] == "Fin du pilote"
    assert claire.get("/api/projects").status_code == 401  # sessions fermées
    asked = TestClient(app).post("/api/auth/login", json={"email": "dsi@saint-exemple.fr"})
    assert asked.status_code == 200 and asked.json()["link"] is None  # aucun lien envoyé
    assert operator.post(f"/api/platform/tenants/{tid}/resume").json()["suspended_at"] is None
    operator.post(f"/api/platform/tenants/{tid}/suspend", json={"reason": "Fin du pilote"})
    wrong = operator.post(f"/api/platform/tenants/{tid}/delete", json={"confirm_name": "Commune"})
    assert wrong.status_code == 422
    gone = operator.post(
        f"/api/platform/tenants/{tid}/delete", json={"confirm_name": "Commune de Saint-Exemple"}
    )
    assert gone.status_code == 204
    names = [o["name"] for o in operator.get("/api/platform/tenants").json()]
    assert "Commune de Saint-Exemple" not in names and "Commune de démonstration" in names
    assert not (tmp_path / "attachments" / tid).exists()
    # Le compte n'existait que là : il a disparu, l'adresse est libre
    assert new_org(operator, name="Commune recréée").status_code == 201
    # La démonstration est intacte
    sophie = TestClient(app)
    demo_id = next(
        p["user"]["id"]
        for p in sophie.get("/api/auth/personas").json()
        if p["user"]["name"] == "Sophie Garnier"
    )
    sophie.post("/api/auth/demo", json={"user_id": demo_id})
    # dont l'intranet (lot DD) et un projet en préparation
    assert len(sophie.get("/api/projects").json()) == 22


def test_the_demo_organisation_journals_platform_actions(operator, client):
    created = new_org(operator).json()
    tid = created["tenant"]["id"]
    operator.post(f"/api/platform/tenants/{tid}/suspend", json={"reason": "Essai"})
    claire_events = client.get("/api/admin/security").json()["events"]
    # Le journal de la démonstration ne voit rien de l'autre organisation
    assert not any("Saint-Exemple" in (e["detail"] or "") for e in claire_events)


def test_demo_login_never_opens_a_real_account(operator):
    created = new_org(operator).json()
    claire = link_login(created["link"])
    claire_id = claire.get("/api/auth/me").json()["user"]["id"]
    personas = TestClient(app).get("/api/auth/personas").json()
    assert claire_id not in {p["user"]["id"] for p in personas}
    stranger = TestClient(app)
    assert stranger.post("/api/auth/demo", json={"user_id": claire_id}).status_code == 404


def test_platform_routes_by_profile(as_user, operator):
    created = new_org(operator).json()
    tid = created["tenant"]["id"]
    for name in ("Julie Bernard", "Marc Lefèvre", "Nadia Haddad", "Karim Benali"):
        c = as_user(name)
        url = f"/api/platform/tenants/{tid}"
        assert c.post(f"{url}/suspend", json={"reason": "Essai"}).status_code == 404
        assert c.post(f"{url}/resume").status_code == 404
        assert c.post(f"{url}/delete", json={"confirm_name": "x"}).status_code == 404
    assert TestClient(app).get("/api/platform/tenants").status_code == 404


def test_an_organisation_starts_in_the_chosen_mode(operator):
    """Préréglage choisi à la création : la nouvelle organisation s'ouvre en mode Équipe."""
    out = new_org(operator, preset="equipe")
    assert out.status_code == 201, out.text
    assert out.json()["tenant"]["preset"] == "equipe"
    claire = link_login(out.json()["link"])
    assert "peak" in claire.get("/api/auth/me").json()["hidden_modules"]
    assert claire.get("/api/admin/modules").json()["preset"] == "equipe"


def test_commune_dataset_is_isolated_per_organisation(operator, client, db):
    """Jeu « commune » à la création : deux essais et la démonstration ne se mélangent pas."""
    before = {p["user"]["email"] for p in client.get("/api/auth/personas").json()}
    logins = {}
    for name, email in (("Essai Un", "un@exemple.fr"), ("Essai Deux", "deux@exemple.fr")):
        out = new_org(operator, name=name, admin_email=email, dataset="commune", days=30)
        assert out.status_code == 201, out.text
        t = out.json()["tenant"]
        assert t["projects"] > 15 and t["members"] > 5 and t["expires_at"] and not t["is_demo"]
        logins[name] = link_login(out.json()["link"])
    people = {
        name: {p["user"]["email"] for p in c.get("/api/admin/people").json()}
        for name, c in logins.items()
    }
    assert not people["Essai Un"] & people["Essai Deux"]
    assert not (people["Essai Un"] | people["Essai Deux"]) & before
    assert not any(e.endswith(("azur-conseil.fr", "hexa-reseaux.fr")) for e in people["Essai Un"])
    # Chaque essai ne référence que ses propres personnes
    from sqlalchemy import select

    from app.models import Comment, Membership, Tenant

    with db() as s:
        for name in logins:
            t = s.scalar(select(Tenant.id).where(Tenant.name == name))
            members = set(s.scalars(select(Membership.user_id).where(Membership.tenant_id == t)))
            authors = set(s.scalars(select(Comment.user_id).where(Comment.tenant_id == t))) - {None}
            assert authors and authors <= members
    assert {p["user"]["email"] for p in client.get("/api/auth/personas").json()} == before
    # Un nom de jeu inconnu est refusé
    assert new_org(operator, name="Essai Trois", dataset="autre").status_code == 422


def test_console_counts_assistant_questions_without_testers(operator, db):
    from datetime import date

    from sqlalchemy import select

    from app.models import AiUsage, Membership, Tenant

    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name == "Commune de démonstration"))
        user_id = s.scalar(select(Membership.user_id).where(Membership.tenant_id == tenant.id))
        for expert, questions, tokens in (("general", 3, 100), ("@Camille", 3, 0)):
            s.add(
                AiUsage(
                    tenant_id=tenant.id,
                    user_id=user_id,
                    day=date.today(),
                    expert=expert,
                    questions=questions,
                    input_tokens=tokens,
                    output_tokens=tokens,
                    cached_tokens=0,
                    web_searches=0,
                )
            )
        s.commit()
    orgs = {o["name"]: o for o in operator.get("/api/platform/tenants").json()}
    assert orgs["Commune de démonstration"]["ai_questions"] == 3
    assert orgs["Commune de démonstration"]["ai_tokens"] == 200


def test_demo_usage_reads_the_nightly_file(operator, settings, tmp_path):
    assert operator.get("/api/platform/demo-usage").json() == []  # rien de configuré
    path = tmp_path / "demo.jsonl"
    path.write_text(
        '{"day":"2026-11-01","sessions":4,"questions":2,"tokens":900,"web_searches":0,'
        '"testers":{"Camille":2}}\npas du json\n{"day":"2026-11-02","sessions":1}\n',
        encoding="utf-8",
    )
    settings.demo_usage_file = str(path)
    rows = operator.get("/api/platform/demo-usage").json()
    assert [r["day"] for r in rows] == ["2026-11-02", "2026-11-01"]
    assert rows[1]["testers"] == {"Camille": 2} and rows[0]["questions"] == 0


def test_backups_state_is_read_and_late_is_flagged(operator, settings, tmp_path):
    assert operator.get("/api/platform/backups").json()["tracked"] is False  # rien de configuré
    settings.backup_state_dir = str(tmp_path)
    empty = operator.get("/api/platform/backups").json()
    assert empty["tracked"] is True and empty["late"] is True and empty["last_at"] is None

    fresh = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    (tmp_path / "sauvegarde.json").write_text(
        f'{{"date": "{fresh}", "size_bytes": 2048, "encrypted": true, "archives": 3, '
        '"keep_days": 30}',
        encoding="utf-8",
    )
    state = operator.get("/api/platform/backups").json()
    assert state["late"] is False and state["encrypted"] is True and state["archives"] == 3
    assert state["remote_at"] is None  # aucune copie hors du serveur relevée

    (tmp_path / "copie.json").write_text(f'{{"date": "{fresh}", "archives": 9}}', encoding="utf-8")
    assert operator.get("/api/platform/backups").json()["remote_archives"] == 9

    (tmp_path / "sauvegarde.json").write_text(
        '{"date": "2026-01-01T00:00:00Z", "archives": 1}', encoding="utf-8"
    )
    assert operator.get("/api/platform/backups").json()["late"] is True

    for broken in ("pas du json", '{"date": "pas une date"}', "[]"):
        (tmp_path / "sauvegarde.json").write_text(broken, encoding="utf-8")
        assert operator.get("/api/platform/backups").json()["late"] is True


def test_suivi_reads_only_the_copied_documents(operator, settings, tmp_path):
    assert operator.get("/api/platform/suivi").json()["commit"] is None  # rien de copié
    (tmp_path / "versions").mkdir()
    (tmp_path / "etudes").mkdir()
    (tmp_path / "reste-a-faire.md").write_text("# Suivi\n\n- [ ] DKIM\n", encoding="utf-8")
    (tmp_path / "secret.md").write_text("# Hors liste\n", encoding="utf-8")
    for name in ("v0.1.0-rc.9", "v0.1.0-rc.15"):
        (tmp_path / "versions" / f"{name}.md").write_text(f"# {name}\n", encoding="utf-8")
    (tmp_path / "copie.txt").write_text("fbda94e 2026-11-02T15:00:00+00:00\n", encoding="utf-8")
    (tmp_path / "attente.txt").write_text("Correctif de l'assistant\n\n", encoding="utf-8")
    settings.suivi_dir = str(tmp_path)
    out = operator.get("/api/platform/suivi").json()
    assert out["commit"] == "fbda94e" and out["pending"] == ["Correctif de l'assistant"]
    ids = [d["id"] for d in out["documents"]]
    assert ids == ["reste-a-faire", "versions/v0.1.0-rc.15", "versions/v0.1.0-rc.9"]
    doc = operator.get("/api/platform/suivi/document", params={"id": "reste-a-faire"})
    assert doc.status_code == 200 and "DKIM" in doc.json()["text"]
    for wrong in ("secret", "../secret", "versions/../secret", str(tmp_path / "secret.md")):
        assert operator.get("/api/platform/suivi/document", params={"id": wrong}).status_code == 404


def test_suivi_synthese_reads_the_short_table(operator, as_user, settings, tmp_path):
    url = "/api/platform/suivi/synthese"
    settings.suivi_dir = ""
    assert operator.get(url).json() == []  # aucun dossier de suivi
    settings.suivi_dir = str(tmp_path)
    assert operator.get(url).json() == []  # fichier absent
    (tmp_path / "synthese.md").write_text(
        "# Synthèse\n\nTexte d'introduction | sans table\n\n"
        "| Type | Élément | État | Version | Réf |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| Version | Première version candidate | Livré | rc.1 | versions/v0.1.0-rc.1.md |\n"
        "| Correction | Jalons qui se chevauchent | En cours | rc.18 | #149 |\n"
        "| Inconnu | Type hors liste | Livré | rc.1 | #1 |\n"
        "| Idée | Colonnes en trop | Prévu | V2 | # | x |\n"
        "| Demande |  | Livré | rc.1 | #2 |\n"
        "| Idée | Chat interne | Écarté | — | reste-a-faire.md |\n",
        encoding="utf-8",
    )
    rows = operator.get(url).json()
    assert [r["element"] for r in rows] == [
        "Première version candidate",
        "Jalons qui se chevauchent",
        "Chat interne",
    ]
    assert rows[1] == {
        "type": "Correction",
        "element": "Jalons qui se chevauchent",
        "state": "En cours",
        "version": "rc.18",
        "ref": "#149",
    }
    # Réservé aux opérateurs : introuvable pour tout autre compte
    assert as_user("Karim Benali").get(url).status_code == 404


def test_quotas_prospect_demo_journal_and_feedback(operator):
    """Lot CK : quotas appliqués, démonstration de prospect à durée limitée avec jeu d'exemple,
    journal de sécurité publié à toutes les organisations, retours de toutes les organisations."""
    out = new_org(operator, name="Prospect Exemple", sample=True, days=15)
    assert out.status_code == 201, out.text
    t = out.json()["tenant"]
    assert t["expires_at"] and t["projects"] > 3 and not t["is_demo"]
    claire = link_login(out.json()["link"])
    assert claire.get("/api/projects").json()  # le jeu d'exemple est là
    # Quota de personnes
    q = operator.put(f"/api/platform/tenants/{t['id']}/quotas", json={"max_members": t["members"]})
    assert q.status_code == 200 and q.json()["max_members"] == t["members"]
    added = claire.post(
        "/api/admin/people", json={"email": "en.trop@exemple.fr", "name": "En Trop"}
    )
    assert added.status_code == 409 and "Quota" in added.json()["detail"]
    # Fin de la démonstration : l'accès se ferme
    past = operator.put(
        f"/api/platform/tenants/{t['id']}/quotas", json={"expires_at": "2020-01-01T00:00:00Z"}
    )
    assert past.status_code == 200
    assert claire.get("/api/projects").status_code == 401
    # Journal de sécurité : tiré du dépôt (lot SB, rc.21.1), lu par toute organisation ; la
    # console ne le saisit plus
    assert (
        operator.post(
            "/api/platform/security-notes",
            json={"title": "Correctif de sécurité", "detail": "Bibliothèque X mise à jour."},
        ).status_code
        == 405
    )
    other = link_login(
        new_org(operator, name="Commune B", admin_email="b@exemple.fr").json()["link"]
    )
    journal = other.get("/api/auth/security-journal").json()
    assert journal and all(n["source"] == "depot" for n in journal)
    assert journal[0]["kind"] in ("securite", "conformite", "mise-a-jour")
    over = operator.get("/api/platform/overview").json()
    assert over["organisations"] >= 3 and over["version"]
    assert isinstance(operator.get("/api/platform/feedback").json(), list)


def test_console_routes_by_profile(as_user, operator, client):
    for c in (client, as_user("Julie Bernard"), as_user("Karim Benali"), TestClient(app)):
        assert c.get("/api/platform/overview").status_code == 404
        assert c.get("/api/platform/feedback").status_code == 404
        assert c.get("/api/platform/security-notes").status_code == 404
        assert c.post(
            "/api/platform/security-notes", json={"title": "xxx", "detail": "yyy"}
        ).status_code in (404, 405)


def _empty_org(operator, name="Essai Vide", email="vide@exemple.fr"):
    out = new_org(operator, name=name, admin_email=email)
    assert out.status_code == 201, out.text
    return out.json()["tenant"], link_login(out.json()["link"])


def test_load_and_clear_a_dataset_on_an_existing_organisation(operator, db):
    import uuid

    from sqlalchemy import select

    from app.models import AiSettings, Membership, Project, Tenant, User

    t, claire = _empty_org(operator)
    url = f"/api/platform/tenants/{t['id']}/dataset"
    assert t["can_load"] and not t["sample_dataset"]
    # Rien à retirer tant qu'aucun jeu n'est chargé : pas un moyen de vider une vraie organisation
    assert operator.post(f"{url}/clear", json={"confirm_name": "Essai Vide"}).status_code == 409
    with db() as s:
        s.add(AiSettings(tenant_id=uuid.UUID(t["id"]), provider="openai", enabled=True))
        s.commit()
    loaded = operator.post(url, json={"dataset": "commune"})
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["sample_dataset"] == "commune" and loaded.json()["projects"] > 15
    assert not loaded.json()["can_load"]
    assert claire.get("/api/projects").json()
    # Pas deux jeux à la fois, ni par-dessus des données
    assert operator.post(url, json={"dataset": "service"}).status_code == 409
    wrong = operator.post(f"{url}/clear", json={"confirm_name": "autre"})
    assert wrong.status_code == 422
    cleared = operator.post(f"{url}/clear", json={"confirm_name": "Essai Vide"})
    assert cleared.status_code == 200, cleared.text
    out = cleared.json()
    assert out["projects"] == 0 and out["members"] == 1 and out["can_load"]
    assert out["sample_dataset"] is None and out["admins"] == ["vide@exemple.fr"]
    # L'administratrice reste, connectée ; le paramétrage de l'IA aussi ; les personnes du jeu non
    assert claire.get("/api/projects").json() == []
    assert claire.get("/api/auth/me").json()["is_admin"]
    with db() as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name == "Essai Vide"))
        assert s.scalar(select(AiSettings).where(AiSettings.tenant_id == tenant.id))
        assert not s.scalars(select(Project).where(Project.tenant_id == tenant.id)).all()
        assert (
            len(s.scalars(select(Membership).where(Membership.tenant_id == tenant.id)).all()) == 1
        )
        assert not s.scalars(
            select(User).where(User.email.like("%essaivide.exemple.invalid"))
        ).all()
    # Et on peut en recharger un autre
    assert operator.post(url, json={"dataset": "service"}).status_code == 200


def test_dataset_refused_beside_real_data_and_on_the_public_demo(operator, db):
    import uuid

    from app.models import OrgUnit

    t, _ = _empty_org(operator, "Essai Reel", "reel@exemple.fr")
    url = f"/api/platform/tenants/{t['id']}/dataset"
    with db() as s:
        s.add(OrgUnit(tenant_id=uuid.UUID(t["id"]), name="Direction réelle"))
        s.commit()
    assert operator.post(url, json={"dataset": "service"}).status_code == 409
    demo = next(
        o for o in operator.get("/api/platform/tenants").json() if o["is_demo"] and o["projects"]
    )
    assert not demo["can_load"]
    target = f"/api/platform/tenants/{demo['id']}/dataset"
    assert operator.post(target, json={"dataset": "service"}).status_code == 409
    assert operator.post(f"{target}/clear", json={"confirm_name": demo["name"]}).status_code == 409


def test_company_dataset_in_a_trial_organisation(operator, db):
    """Jeu « entreprise » (rc.20, D13 de #157) : l'ETI fictive dans un essai vide, en privé,
    avec ses projets clients ; retirable comme les autres."""
    t, claire = _empty_org(operator)
    url = f"/api/platform/tenants/{t['id']}/dataset"
    loaded = operator.post(url, json={"dataset": "entreprise"})
    assert loaded.status_code == 200, loaded.text
    assert loaded.json()["sample_dataset"] == "entreprise" and loaded.json()["projects"] == 23
    assert loaded.json()["sector"] == "private" and not loaded.json()["is_demo"]
    projects = claire.get("/api/projects").json()
    assert sum(1 for p in projects if p["client_name"]) == 4
    people = {p["user"]["email"] for p in claire.get("/api/admin/people").json()}
    assert not any(e.endswith("entreprise.demo.setline.fr") for e in people)
    cleared = operator.post(f"{url}/clear", json={"confirm_name": "Essai Vide"})
    assert cleared.status_code == 200 and cleared.json()["projects"] == 0


def test_trial_welcome_mail_links_the_video(operator, monkeypatch):
    """Courriel d'ouverture d'un essai : la présentation filmée ; pas pour une organisation
    sans échéance."""
    from app.platform.platform import VIDEO

    sent = []

    def send(settings, to, subject, body):
        sent.append(body)
        return True

    monkeypatch.setattr("app.platform.platform.send_mail", send)
    trial = new_org(operator, name="Essai Vidéo", admin_email="video@exemple.fr", days=30)
    assert trial.status_code == 201
    client_org = new_org(operator, name="Client Vidéo", admin_email="client@exemple.fr")
    assert client_org.status_code == 201
    assert VIDEO in sent[0] and VIDEO not in sent[1]


def test_a_new_organisation_starts_with_a_portfolio(operator):
    """#290, PEM-01, puis D3 (0.1.20) : une organisation neuve a son portefeuille ; les premiers pas
    commencent par créer un projet, le paramétrage vient ensuite."""
    _, claire = _empty_org(operator, name="Essai Sans Portefeuille", email="sans@exemple.fr")
    steps = [s["id"] for s in claire.get("/api/onboarding").json()["steps"]]
    assert steps[:2] == ["project", "setup"]
    options = claire.get("/api/projects/new/options").json()
    # D3 (0.1.20) : un portefeuille créé d'office, pour un premier projet sans paramétrage
    assert len(options["portfolios"]) == 1 and options["parents"] == []
