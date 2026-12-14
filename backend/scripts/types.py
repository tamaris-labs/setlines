"""Vérification des types Python, progressive (étude méthode et dette, A3.1).

mypy relit tout `app/` et `demo/` (jeux de démonstration, A3.3) ; la dette relevée le jour de
la mise en place (693 erreurs dans 80 fichiers sur 143) est gelée, fichier par fichier, dans
`mypy-dette.json`. Un fichier qui gagne une erreur, ou un fichier propre qui en prend une, fait
échouer (code 1). Un fichier qui en perd est signalé : `--mettre-a-jour` acquiert le progrès.
Objectif : la dette décroît, elle ne grossit jamais.

    cd backend && python scripts/types.py               # contrôle (CI)
    cd backend && python scripts/types.py --mettre-a-jour
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ICI = Path(__file__).resolve().parents[1]
DETTE = ICI / "mypy-dette.json"


def releve() -> tuple[Counter[str], str]:
    sortie = subprocess.run(
        [sys.executable, "-m", "mypy", "--no-error-summary", "--hide-error-context"],
        cwd=ICI,
        capture_output=True,
        text=True,
    ).stdout
    erreurs = [
        ligne for ligne in sortie.splitlines() if re.match(r"^(app|demo)/\S+:\d+: error:", ligne)
    ]
    return Counter(ligne.split(":", 1)[0] for ligne in erreurs), "\n".join(erreurs)


def main() -> int:
    compte, detail = releve()
    if "--mettre-a-jour" in sys.argv:
        texte = json.dumps(dict(sorted(compte.items())), indent=1)
        DETTE.write_text(texte + "\n", encoding="utf-8")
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
