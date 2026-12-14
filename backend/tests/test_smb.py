"""Dossier réseau (1.0.8, lot 3) : garde-fous du client SMB délégué (noms, serveurs déclarés,
refus rendus). L'accès réel au partage est joué par scripts/essai-samba.sh."""

import pytest

from app.collaboration import smb
from app.collaboration.smb import SmbError

SERVERS = ("fichiers.ad.commune.fr", "archives.ad.commune.fr")


def statut(fn, *args):
    with pytest.raises(SmbError) as exc:
        fn(*args)
    return exc.value.status


@pytest.mark.parametrize("nom", ["compte-rendu.docx", "Plan v2 (final).pdf", "Été 2027"])
def test_segment_admis(nom):
    assert smb.segment(nom) == nom


@pytest.mark.parametrize(
    "nom",
    [
        "",
        " ",
        ".",
        "..",
        "a\\b",
        "a/b",
        "..\\secret",
        "c:",
        "x*",
        "nul",
        "COM1.txt",
        "fin.",
        "a" * 256,
        "tab\tulation",
    ],
)
def test_segment_refusé(nom):
    assert statut(smb.segment, nom) == 422


def test_emplacement():
    loc = smb.locate(r"\\fichiers.ad.commune.fr\projets\Voirie\2027", SERVERS)
    assert (loc.server, loc.share, loc.parts) == (
        "fichiers.ad.commune.fr",
        "projets",
        ("Voirie", "2027"),
    )
    assert loc.unc("plan.pdf") == r"\\fichiers.ad.commune.fr\projets\Voirie\2027\plan.pdf"


def test_nom_court_complété():
    assert smb.locate("\\\\FICHIERS\\projets\\", SERVERS).server == "fichiers.ad.commune.fr"


@pytest.mark.parametrize(
    "chemin",
    [r"\\autre.ad.commune.fr\projets", r"\\192.168.1.4\projets", r"\\inconnu\projets"],
)
def test_serveur_non_déclaré(chemin):
    assert statut(smb.locate, chemin, SERVERS) == 403


@pytest.mark.parametrize("chemin", ["", "C:\\projets", "//fichiers/projets", r"\\fichiers"])
def test_chemin_invalide(chemin):
    assert statut(smb.locate, chemin, SERVERS) == 422


def test_remontée_refusée_dans_le_chemin_relié():
    assert statut(smb.locate, r"\\fichiers.ad.commune.fr\projets\..\rh", SERVERS) == 422


class NtStatus(Exception):
    def __init__(self, ntstatus):
        self.ntstatus = ntstatus


class GSSError(Exception):
    pass


@pytest.mark.parametrize(
    ("exc", "attendu"),
    [
        (NtStatus(0xC0000022), 403),
        (NtStatus(0xC00000CC), 403),
        (NtStatus(0xC0000034), 404),
        (NtStatus(0xC000003A), 404),
        (NtStatus(0xC0000035), 409),
        (TimeoutError(), 504),
        (GSSError("KDC can't fulfill requested option"), 403),
        (ConnectionRefusedError(), 502),
        (ValueError("autre"), 502),
    ],
)
def test_refus_rendus(exc, attendu):
    err = smb._error(exc)
    assert err.status == attendu
    # Le détail technique ne part pas vers la personne
    assert "KDC" not in str(err) and "0xC" not in str(err)


def test_ticket_délégué_refusé_à_l_ouverture(monkeypatch):
    """Relecture sécurité 1.0.8 : une erreur de la bibliothèque en rangeant le ticket délégué
    devient un refus lisible (et non une erreur 500), et le cache déjà nommé est détruit."""
    import sys
    import types

    raw = types.SimpleNamespace()

    def store(*_a, **_k):
        raise GSSError("Credential cache is expired")

    raw.store_cred_into = store
    monkeypatch.setitem(sys.modules, "gssapi", types.SimpleNamespace(raw=raw))
    monkeypatch.setitem(sys.modules, "gssapi.raw", raw)
    monkeypatch.setitem(sys.modules, "spnego", types.SimpleNamespace())
    détruits = []
    monkeypatch.setattr(smb, "destroy_ccache", détruits.append)
    lieu = smb.locate(r"\\fichiers.ad.commune.fr\projets\École", SERVERS)
    with pytest.raises(SmbError) as exc:
        smb.DelegatedShare(lieu, object())
    assert exc.value.status == 403 and "expired" not in str(exc.value)
    assert len(détruits) == 1 and détruits[0].startswith("MEMORY:setlines-")
