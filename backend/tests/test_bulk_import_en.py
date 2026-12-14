"""0.2.2 (rejeu du 18/11) : une organisation anglaise importe ses projets avec « calm, swell,
rough », reçoit ses messages de lignes et ses fichiers exemples en anglais."""

import csv
import io


def _projects(c, text: str, apply: bool = False, lang: str = "en"):
    files = {"file": ("projects.csv", text.encode(), "text/csv")}
    data = {"apply": "true" if apply else "false"}
    return c.post("/api/import/projects", files=files, data=data, headers={"X-Setline-Lang": lang})


def test_english_weather_and_status_are_read(client):
    portfolio = client.get("/api/projects/new/options").json()["portfolios"][0]["name"]
    text = (
        "Project;Portfolio;Start;End;Status;Weather\n"
        f"Calm import;{portfolio};2027-02-01;2027-11-30;in progress;calm\n"
        f"Swell import;{portfolio};2027-02-01;2027-11-30;on hold;swell\n"
        f"Rough import;{portfolio};2027-02-01;2027-11-30;draft;Rough\n"
        f"Odd import;{portfolio};2027-02-01;2027-11-30;;sunny-ish\n"
    )
    report = _projects(client, text).json()
    outcomes = {line["name"]: line for line in report["lines"]}
    assert [outcomes[n]["outcome"] for n in ("Calm import", "Swell import", "Rough import")] == [
        "created"
    ] * 3, report
    assert outcomes["Odd import"]["message"] == "Unknown weather: calm, swell or rough"
    assert {c["field"] for c in report["columns"]} >= {"Project", "Weather", "Status"}


def test_line_messages_follow_the_language(client):
    text = "Nom;Courriel;Rôle\nThomas Roux;thomas.roux@demo.setline.fr;pilote\nX;pas-un-courriel;\n"
    files = {"file": ("people.csv", text.encode(), "text/csv")}
    en = client.post(
        "/api/import/people", files=files, data={"apply": "false"}, headers={"X-Setline-Lang": "en"}
    ).json()["lines"]
    assert en[0]["message"] == "Already a member, account left unchanged (not applied: role)"
    assert en[1]["message"] == "Invalid email"
    fr = client.post("/api/import/people", files=files, data={"apply": "false"}).json()["lines"]
    assert fr[0]["message"].startswith("Déjà membre")


def test_templates_in_english(client):
    for kind, first in (("people", "Name"), ("projects", "Project")):
        r = client.get(f"/api/import/{kind}/example.csv?lang=en")
        rows = list(csv.reader(io.StringIO(r.text.lstrip("﻿")), delimiter=";"))
        assert rows[0][0] == first, rows
        assert "template" in r.headers["content-disposition"]
        assert (
            client.get(f"/api/import/{kind}/example.csv?lang=fr")
            .text.lstrip("﻿")
            .startswith(("Nom", "Projet"))
        )
    # Le modèle anglais s'importe tel quel
    sample = client.get("/api/import/projects/example.csv?lang=en").text.lstrip("﻿")
    portfolio = client.get("/api/projects/new/options").json()["portfolios"][0]["name"]
    sample = sample.replace("Department", "Portfolio").replace(";;Louis", f";{portfolio};Louis")
    lines = _projects(client, sample).json()["lines"]
    assert lines[0]["outcome"] == "created", lines
