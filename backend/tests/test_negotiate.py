"""Dossier réseau (1.0.8, lot 2) : lecture du jeton SPNEGO, refus de NTLM, rapprochement du
ticket et de la personne connectée. L'acceptation réelle (gssapi) est jouée par
scripts/essai-samba.sh sur l'annuaire du portable ; ici, un accepteur simulé."""

import base64

import pytest

from app.collaboration import negotiate
from app.collaboration.negotiate import Accepted, NegotiateRefused

REALM = "AD.COMMUNE.FR"
KRB5 = negotiate.KERBEROS_OIDS[0]


def neg(token: bytes) -> str:
    return "Negotiate " + base64.b64encode(token).decode()


def raison(header):
    with pytest.raises(NegotiateRefused) as exc:
        negotiate.read_token(header)
    return exc.value.reason


@pytest.mark.parametrize("header", [None, "", "  ", "Negotiate", "Negotiate   ", "Bearer abc"])
def test_sans_ticket_défi(header):
    assert raison(header) == "negotiate"


def test_ntlm_refusé():
    assert raison("NTLM " + base64.b64encode(b"NTLMSSP\x00\x01").decode()) == "ntlm"
    assert raison(neg(b"NTLMSSP\x00\x01\x00\x00\x00")) == "ntlm"
    # SPNEGO qui ne propose que NTLM (poste hors domaine, site hors zone intranet)
    assert raison(neg(b"\x60\x28\x06\x06\x2b\x06\x01\x05\x05\x02" + negotiate.NTLM_OID)) == "ntlm"


def test_spnego_kerberos_lu():
    jeton = b"\x60\x82\x01\x00\x06\x06\x2b\x06\x01\x05\x05\x02" + KRB5 + negotiate.NTLM_OID
    assert negotiate.read_token(neg(jeton)) == jeton


@pytest.mark.parametrize("valeur", ["Negotiate pas*du*base64", "Negotiate " + "A" * 90000])
def test_jeton_invalide(valeur):
    assert raison(valeur) == "invalid"


def test_refus_rendus():
    défi = NegotiateRefused("negotiate").refusal()
    assert défi.status_code == 401 and défi.headers == {"WWW-Authenticate": "Negotiate"}
    assert défi.code == "network_folder.negotiate"
    # Après un ticket refusé ou NTLM : jamais de nouveau défi (le navigateur tournerait en boucle)
    for reason in ("ntlm", "invalid", "other_person", "no_delegation"):
        refus = NegotiateRefused(reason).refusal()
        assert refus.status_code == 403 and not refus.headers
        assert refus.code.startswith("network_folder.")


@pytest.mark.parametrize(
    ("principal", "known", "email", "attendu"),
    [
        # Nom Kerberos connu : lui seul compte, casse ignorée
        ("jdupont@AD.COMMUNE.FR", "JDupont@ad.commune.fr", "j.dupont@commune.fr", True),
        ("mmartin@AD.COMMUNE.FR", "jdupont@AD.COMMUNE.FR", "mmartin@ad.commune.fr", False),
        # Sans nom connu : l'adresse, quand elle est le nom Windows (UPN)
        ("j.dupont@AD.COMMUNE.FR", None, "J.Dupont@ad.commune.fr", True),
        # Même identifiant, autre domaine : jamais rapproché par la partie locale
        ("jdupont@AD.COMMUNE.FR", None, "jdupont@commune.fr", False),
        # Autre royaume (approbation entre forêts) : refusé
        ("jdupont@AUTRE.FR", "jdupont@AUTRE.FR", None, False),
        ("@AD.COMMUNE.FR", None, "@ad.commune.fr", False),
        ("jdupont", None, None, False),
    ],
)
def test_même_personne(principal, known, email, attendu):
    assert negotiate.same_person(principal, REALM, known, email) is attendu


DÉLÉGUÉ = object()


class Simulé:
    def __init__(self, principal, delegated=DÉLÉGUÉ):
        self.principal, self.delegated, self.vus = principal, delegated, []

    def accept(self, token):
        self.vus.append(token)
        return Accepted(self.principal, self.delegated)


def test_accepter():
    acceptor = Simulé("jdupont@AD.COMMUNE.FR")
    jeton = b"\x60\x10\x06\x06\x2b\x06\x01\x05\x05\x02" + KRB5
    accepted = negotiate.accept(acceptor, neg(jeton), REALM, "jdupont@AD.COMMUNE.FR", None)
    assert accepted.principal == "jdupont@AD.COMMUNE.FR" and acceptor.vus == [jeton]


def test_ticket_d_une_autre_personne():
    """Un ticket valable, mais d'une autre personne que celle connectée : refusé, sans rien
    rendre de son identité déléguée."""
    acceptor = Simulé("mmartin@AD.COMMUNE.FR")
    jeton = b"\x60\x10\x06\x06\x2b\x06\x01\x05\x05\x02" + KRB5
    with pytest.raises(NegotiateRefused) as exc:
        negotiate.accept(acceptor, neg(jeton), REALM, "jdupont@AD.COMMUNE.FR", None)
    assert exc.value.reason == "other_person"


def test_ntlm_jamais_présenté_à_la_bibliothèque():
    acceptor = Simulé("jdupont@AD.COMMUNE.FR")
    with pytest.raises(NegotiateRefused):
        negotiate.accept(acceptor, neg(b"NTLMSSP\x00\x01"), REALM, None, "jdupont@AD.COMMUNE.FR")
    assert acceptor.vus == []


def test_erreur_de_la_bibliothèque_à_la_lecture_du_contexte(monkeypatch):
    """Essai réel du 12/12 : la bibliothèque lève son erreur en lisant `complete` (ticket en RC4,
    refusé), pas à `step`. C'est un ticket invalide (403 codé), jamais une erreur 500."""
    import sys
    import types

    from app.collaboration.negotiate import GssAcceptor
    from app.core.kerberos import KerberosConfig

    class GSSError(Exception):
        pass

    class Contexte:
        def __init__(self, **kw):
            pass

        def step(self, token):
            return None

        @property
        def complete(self):
            raise GSSError("Encryption type not permitted")

    faux = types.ModuleType("gssapi")
    faux.Name = lambda *a, **kw: None
    faux.NameType = types.SimpleNamespace(kerberos_principal=None)
    faux.Credentials = lambda **kw: None
    faux.SecurityContext = Contexte
    faux.exceptions = types.SimpleNamespace(GSSError=GSSError)
    monkeypatch.setitem(sys.modules, "gssapi", faux)
    cfg = KerberosConfig(
        "AD.COMMUNE.FR", (), "setlines.ad.commune.fr", "/k", ("srv.ad.commune.fr",)
    )
    with pytest.raises(NegotiateRefused) as refus:
        GssAcceptor(cfg).accept(b"jeton")
    assert refus.value.reason == "invalid"
