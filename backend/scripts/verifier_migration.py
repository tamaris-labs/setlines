"""Contrôle des données après la migration des codes lisibles (0.8.4, migration transformante).

Joué par `scripts/tests-locaux.sh migration-donnees` sur une démonstration installée par la
version précédente, après la montée et après une descente suivie d'une remontée :

- chaque objet numéroté a un numéro, unique dans son organisation ;
- risques de projet et transverses partagent une seule suite, sans doublon ;
- chaque compteur vaut au moins le plus grand numéro de son type (demandes comprises) ;
- les tâches suivent l'ordre de leur projet ; projets et tâches ont une date de création.

    SETLINE_DATABASE_URL=… python scripts/verifier_migration.py
"""

from __future__ import annotations

import os
import sys

from sqlalchemy import create_engine, text

TABLES = {
    "project": "project",
    "task": "task",
    "story": "story",
    "epic": "epic",
    "feature": "feature",
    "risk": "risk",
    "cross_risk": "risk",
    "decision": "decision",
    "action": "action",
    "request": "request",
}


def verifier(url: str) -> list[str]:
    erreurs: list[str] = []
    with create_engine(url).connect() as c:
        q = lambda sql: c.execute(text(sql)).all()  # noqa: E731
        projets = q("SELECT count(*) FROM project")[0][0]
        if not projets:
            erreurs.append("aucun projet : la démonstration n'a pas été installée")
        for table in TABLES:
            vides = q(f'SELECT count(*) FROM "{table}" WHERE number IS NULL')[0][0]
            if vides:
                erreurs.append(f"{table} : {vides} ligne(s) sans numéro")
            doubles = q(
                f'SELECT count(*) FROM (SELECT tenant_id, number FROM "{table}" '
                "GROUP BY tenant_id, number HAVING count(*) > 1) d"
            )[0][0]
            if doubles:
                erreurs.append(f"{table} : {doubles} numéro(s) en double")
        communs = q(
            "SELECT count(*) FROM risk r JOIN cross_risk x "
            "ON x.tenant_id = r.tenant_id AND x.number = r.number"
        )[0][0]
        if communs:
            erreurs.append(f"risques : {communs} numéro(s) pris à la fois par un risque de projet")
        kinds: dict[str, list[str]] = {}
        for table, kind in TABLES.items():
            kinds.setdefault(kind, []).append(table)
        for kind, tables in kinds.items():
            union = " UNION ALL ".join(f'SELECT tenant_id, number FROM "{t}"' for t in tables)
            bas = q(
                f"SELECT n.tenant_id, max(n.number), c.last FROM ({union}) n "
                "LEFT JOIN tenant_counter c ON c.tenant_id = n.tenant_id AND c.kind = "
                f"'{kind}' GROUP BY n.tenant_id, c.last HAVING c.last IS NULL "
                "OR c.last < max(n.number)"
            )
            for tenant, top, last in bas:
                erreurs.append(f"compteur {kind} de {tenant} : {last} sous le numéro {top}")
        desordre = q(
            "SELECT count(*) FROM task a JOIN project pa ON pa.id = a.project_id "
            "JOIN task b ON b.tenant_id = a.tenant_id JOIN project pb ON pb.id = b.project_id "
            "WHERE pa.number < pb.number AND a.number > b.number"
        )[0][0]
        if desordre:
            erreurs.append(f"tâches : {desordre} paire(s) hors de l'ordre de leurs projets")
        for table in ("project", "task"):
            sans = q(f'SELECT count(*) FROM "{table}" WHERE created_at IS NULL')[0][0]
            if sans:
                erreurs.append(f"{table} : {sans} ligne(s) sans date de création")
        resume = ", ".join(f"{t} {q(f'SELECT count(*) FROM "{t}"')[0][0]}" for t in TABLES)
    print(f"Données migrées : {resume}")
    return erreurs


if __name__ == "__main__":
    erreurs = verifier(os.environ["SETLINE_DATABASE_URL"])
    for e in erreurs:
        print(f"ÉCHEC {e}")
    if erreurs:
        sys.exit(1)
    print("Codes lisibles : données cohérentes")
