"""Accès système déclaré (audit du 27 octobre, T-04).

La base filtre chaque requête par organisation ; l'accès sans filtre se demande explicitement
(`system()`, `SystemSession`) et seulement là où db.SYSTEM_USES le justifie. Un nouvel usage
fait échouer ce test : il se discute et s'inscrit dans la liste, avec sa raison.
"""

import re
from pathlib import Path

from app.core.db import SYSTEM_USES

APP = Path(__file__).resolve().parents[1] / "app"
PATTERN = re.compile(r"\bSystemSession\b|\bsystem\(|get_system_session|system_scope")
DEFINITIONS = {"db.py"}


def test_system_access_only_where_declared():
    users = {
        path.name
        for path in APP.rglob("*.py")
        if path.name not in DEFINITIONS and PATTERN.search(path.read_text(encoding="utf-8"))
    }
    assert users <= set(SYSTEM_USES), f"Accès système non déclaré : {users - set(SYSTEM_USES)}"
    # Image du socle : les fichiers de la version Pro n'y sont pas (0.6.0)
    present = {path.name for path in APP.rglob("*.py")}
    declared = set(SYSTEM_USES) & present
    assert users == declared, f"Usages déclarés sans emploi : {declared - users}"


#: Fichiers qui recloisonnent une session sur une organisation (`scope(`) : après avoir retrouvé
#: un jeton, une session ou un fil, ou (0.6.4) pour lire un membre consentant d'un groupe dans
#: une session à part. Un nouvel usage se discute (relecture sécurité de la 0.6.4, exigence 3).
SCOPE_USERS = {
    "auth.py",
    "files.py",
    "inbound.py",
    "mailbox.py",
    "account.py",
    "controle_demo.py",
    "scim.py",
    "groups_read.py",
    # 1.0.4 (appels sortants) : un envoi différé (Slack, Teams) relit le projet dans sa propre
    # session, cloisonnée sur l'organisation de la requête qui l'a demandé, jamais plus large
    "background.py",
}
SCOPE = re.compile(r"(?<![\w.])scope\(")


def test_rescoping_only_where_declared():
    users = {
        path.name
        for path in APP.rglob("*.py")
        if path.name not in DEFINITIONS and SCOPE.search(path.read_text(encoding="utf-8"))
    }
    assert users <= SCOPE_USERS, f"Recloisonnement non déclaré : {users - SCOPE_USERS}"
