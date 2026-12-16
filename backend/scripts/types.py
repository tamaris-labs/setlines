"""Vérification des types Python, progressive (étude méthode et dette, A3.1).

mypy relit tout `app/` et `demo/` (jeux de démonstration, A3.3) ; la dette relevée le jour de
la mise en place (693 erreurs dans 80 fichiers sur 143) est gelée, fichier par fichier, dans
`mypy-dette.json`. Un fichier qui gagne une erreur, ou un fichier propre qui en prend une, fait
échouer (code 1). Un fichier qui en perd est signalé : `--mettre-a-jour` acquiert le progrès.
Objectif : la dette décroît, elle ne grossit jamais.

1.1.6 (revue externe du 15/12, A2) : une panne de mypy (absent, code autre que 0 ou 1, code 1
sans aucune erreur reconnue) fait échouer avec le code 2, sans jamais écrire le registre ; une
mise à jour l'écrit d'un coup (fichier temporaire, puis remplacement).

    cd backend && python scripts/types.py               # contrôle (CI)
    cd backend && python scripts/types.py --mettre-a-jour
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ICI = Path(__file__).resolve().parents[1]
DETTE = ICI / "mypy-dette.json"
COMMANDE = [sys.executable, "-m", "mypy", "--no-error-summary", "--hide-error-context"]


class PanneMypy(Exception):
    """mypy n'a pas rendu d'analyse exploitable."""


def releve() -> tuple[Counter[str], str]:
    """Erreurs par fichier. mypy rend 0 (aucune erreur) ou 1 (erreurs) ; tout autre code, ou 1
    sans aucune erreur reconnue, est une panne (`PanneMypy`), jamais « aucune erreur »."""
    try:
        fini = subprocess.run(COMMANDE, cwd=ICI, capture_output=True, text=True)
    except OSError as e:
        raise PanneMypy(f"lancement impossible ({e})") from e
    erreurs = [
        ligne
        for ligne in fini.stdout.splitlines()
        if re.match(r"^(app|demo)/\S+:\d+: error:", ligne)
    ]
    if fini.returncode not in (0, 1) or (fini.returncode == 1 and not erreurs):
        fin = (fini.stderr.strip() or fini.stdout.strip())[-2000:] or "(aucune sortie)"
        raise PanneMypy(f"code {fini.returncode}, aucune erreur reconnue :\n{fin}")
    return Counter(ligne.split(":", 1)[0] for ligne in erreurs), "\n".join(erreurs)


def ecrit_registre(compte: Counter[str]) -> None:
    """Écrit le registre d'un coup : fichier temporaire à côté, puis remplacement."""
    texte = json.dumps(dict(sorted(compte.items())), indent=1) + "\n"
    temporaire = DETTE.with_name(DETTE.name + ".tmp")
    try:
        temporaire.write_text(texte, encoding="utf-8")
        os.replace(temporaire, DETTE)
    finally:
        temporaire.unlink(missing_ok=True)


def main() -> int:
    try:
        compte, detail = releve()
    except PanneMypy as e:
        print(f"Échec : mypy n'a pas pu analyser le code, registre inchangé. {e}", file=sys.stderr)
        return 2
    if "--mettre-a-jour" in sys.argv:
        ecrit_registre(compte)
        print(f"Dette remise à jour : {sum(compte.values())} erreurs dans {len(compte)} fichiers.")
        return 0
    dette = json.loads(DETTE.read_text(encoding="utf-8"))
    pire = {f: n for f, n in compte.items() if n > dette.get(f, 0)}
    mieux = {f: n for f, n in dette.items() if compte.get(f, 0) < n}
    total, gele = sum(compte.values()), sum(dette.values())
    print(f"mypy : {total} erreurs dans {len(compte)} fichiers (gelées : {gele}).")
    for f, n in sorted(mieux.items()):
        print(f"MIEUX  {f} : {n} → {compte.get(f, 0)}")
    if mieux:
        print("Progrès à acquérir : python scripts/types.py --mettre-a-jour")
    if pire:
        for f, n in sorted(pire.items()):
            print(f"ÉCART  {f} : {dette.get(f, 0)} → {n}")
            print("\n".join(ligne for ligne in detail.splitlines() if ligne.startswith(f + ":")))
        print("Erreurs de types nouvelles : à corriger avant la fusion.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
