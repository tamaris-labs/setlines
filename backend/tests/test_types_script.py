"""Contrôle des types `scripts/types.py` (1.1.6, revue externe du 15/12, A2).

Une panne de mypy ne passe jamais pour « aucune erreur », et le registre n'est jamais écrit dans
ce cas. mypy est remplacé par un petit programme qui imprime une sortie et rend un code donné.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "types.py"
REGISTRE = {"app/a.py": 2, "app/b.py": 1}


@pytest.fixture
def verif(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("verif_types", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    dette = tmp_path / "mypy-dette.json"
    dette.write_text(json.dumps(REGISTRE, indent=1) + "\n", encoding="utf-8")
    monkeypatch.setattr(module, "DETTE", dette)

    def mypy(stdout: str = "", code: int = 0, stderr: str = "") -> None:
        faux = tmp_path / "faux_mypy.py"
        faux.write_text(
            "import sys\n"
            f"sys.stdout.write({stdout!r})\n"
            f"sys.stderr.write({stderr!r})\n"
            f"sys.exit({code})\n",
            encoding="utf-8",
        )
        monkeypatch.setattr(module, "COMMANDE", [sys.executable, str(faux)])

    module.mypy = mypy
    module.registre = lambda: dette.read_bytes()
    return module


def _lance(verif, monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["types.py", *args])
    return verif.main()


ERREURS = "app/a.py:3: error: x\napp/a.py:9: error: y\napp/b.py:1: error: z\n"


@pytest.mark.parametrize("mise_a_jour", [False, True], ids=["controle", "mise-a-jour"])
@pytest.mark.parametrize(
    ("sortie", "code", "stderr"),
    [
        ("", 1, "/usr/bin/python: No module named mypy\n"),  # mypy absent
        ("", 2, "mypy: error: invalid configuration\n"),  # panne
        ("", -9, ""),  # tué
        ("Traceback (most recent call last):\n  ...\n", 1, ""),  # sortie illisible
        ("rien de reconnaissable\n", 1, ""),
    ],
    ids=["absent", "panne", "tue", "illisible", "inconnue"],
)
def test_a_broken_mypy_fails_and_keeps_the_registry(
    verif, monkeypatch, capsys, sortie, code, stderr, mise_a_jour
):
    avant = verif.registre()
    verif.mypy(sortie, code, stderr)
    args = ["--mettre-a-jour"] if mise_a_jour else []
    assert _lance(verif, monkeypatch, *args) == 2
    assert "mypy n'a pas pu" in capsys.readouterr().err
    assert verif.registre() == avant


def test_a_missing_executable_fails_and_keeps_the_registry(verif, monkeypatch, tmp_path):
    avant = verif.registre()
    monkeypatch.setattr(verif, "COMMANDE", [str(tmp_path / "absent")])
    assert _lance(verif, monkeypatch, "--mettre-a-jour") == 2
    assert verif.registre() == avant


def test_known_errors_pass(verif, monkeypatch, capsys):
    avant = verif.registre()
    verif.mypy(ERREURS, 1)
    assert _lance(verif, monkeypatch) == 0
    assert "3 erreurs dans 2 fichiers" in capsys.readouterr().out
    assert verif.registre() == avant


def test_a_new_error_fails(verif, monkeypatch, capsys):
    verif.mypy(ERREURS + "app/c.py:1: error: neuve\n", 1)
    assert _lance(verif, monkeypatch) == 1
    assert "ÉCART  app/c.py : 0 → 1" in capsys.readouterr().out


def test_a_clean_run_is_progress_to_record(verif, monkeypatch, capsys):
    verif.mypy("Success: no issues found\n", 0)
    assert _lance(verif, monkeypatch) == 0
    assert "Progrès à acquérir" in capsys.readouterr().out
    assert _lance(verif, monkeypatch, "--mettre-a-jour") == 0
    assert json.loads(verif.registre()) == {}


def test_progress_is_recorded_atomically(verif, monkeypatch):
    verif.mypy("app/a.py:3: error: x\n", 1)
    assert _lance(verif, monkeypatch, "--mettre-a-jour") == 0
    assert json.loads(verif.registre()) == {"app/a.py": 1}
    # Rien ne reste à côté du registre (fichier temporaire remplacé)
    assert [p.name for p in verif.DETTE.parent.glob("mypy-dette*")] == ["mypy-dette.json"]
