"""Dossier réseau au nom de chaque personne (1.0.8, lot 1) : réglages Kerberos du serveur,
krb5.conf écrit, environnement de la bibliothèque et contrôles du démarrage."""

import os
import stat

import pytest

from app.core import kerberos
from app.core.checks import UnsafeInstallation, check
from app.core.config import Settings


def réglé(tmp_path, **extra):
    keytab = tmp_path / "setlines.keytab"
    keytab.write_bytes(b"\x05\x02")
    base = {
        "seed_demo": False,
        "demo_login": False,
        "public_url": "https://setlines.ad.commune.fr",
        "cookie_secure": True,
        "secret_key": "x" * 40,
        "smtp_host": "smtp.commune.fr",
        "env": "evaluation",
        "kerberos_realm": "ad.commune.fr",
        "kerberos_kdcs": "dc1.ad.commune.fr, DC2.ad.commune.fr:88",
        "kerberos_keytab": str(keytab),
        "smb_servers": "fichiers.ad.commune.fr",
    }
    return Settings(**{**base, **extra})


@pytest.fixture
def bibliothèques(monkeypatch):
    monkeypatch.setattr(kerberos, "available", lambda: True)


def test_désactivé_sans_royaume():
    settings = Settings(kerberos_realm="")
    assert kerberos.config(settings) is None
    assert kerberos.problems(settings) == []
    assert kerberos.start(settings) is False and kerberos.ready() is False


def test_réglages_lus(tmp_path):
    cfg = kerberos.config(réglé(tmp_path))
    assert cfg is not None
    assert cfg.realm == "AD.COMMUNE.FR"
    assert cfg.kdcs == ("dc1.ad.commune.fr", "dc2.ad.commune.fr:88")
    # Sans nom de service déclaré : celui de l'adresse publique, que le navigateur demande
    assert cfg.service_host == "setlines.ad.commune.fr"
    assert cfg.service == "HTTP@setlines.ad.commune.fr"
    assert cfg.servers == ("fichiers.ad.commune.fr",)


def test_prêt_sans_défaut(tmp_path, bibliothèques):
    assert kerberos.problems(réglé(tmp_path)) == []


@pytest.mark.parametrize(
    ("extra", "attendu"),
    [
        ({"kerberos_realm": "AD COMMUNE"}, "royaume"),
        ({"public_url": "http://setlines.ad.commune.fr"}, "https://"),
        ({"kerberos_service_host": "10.0.0.5"}, "nom du service"),
        ({"kerberos_service_host": "setlines"}, "nom du service"),
        ({"kerberos_kdcs": "dc1"}, "contrôleurs"),
        ({"smb_servers": ""}, "aucun serveur de fichiers"),
        ({"smb_servers": "fichiers, 192.168.1.4"}, "serveurs de fichiers invalides"),
        ({"kerberos_keytab": "/nulle/part/setlines.keytab"}, "table de clés absente"),
        ({"platform_admins": "ops@setlines.fr"}, "plusieurs organisations"),
    ],
)
def test_défauts_signalés(tmp_path, bibliothèques, extra, attendu):
    found = kerberos.problems(réglé(tmp_path, **extra))
    assert len(found) == 1 and attendu in found[0], found
    assert found[0].startswith("Dossier réseau")


def test_bibliothèques_absentes(tmp_path, monkeypatch):
    monkeypatch.setattr(kerberos, "available", lambda: False)
    found = kerberos.problems(réglé(tmp_path))
    assert any("bibliothèques Kerberos absentes" in p for p in found)


@pytest.mark.skipif(os.name != "posix" or os.geteuid() == 0, reason="droits POSIX, hors root")
def test_table_de_clés_illisible(tmp_path, bibliothèques):
    settings = réglé(tmp_path)
    os.chmod(settings.kerberos_keytab, 0)
    found = kerberos.problems(settings)
    assert len(found) == 1 and "illisible" in found[0]


def test_krb5_conf(tmp_path):
    text = kerberos.krb5_conf(kerberos.config(réglé(tmp_path)))
    assert "default_realm = AD.COMMUNE.FR" in text
    assert "kdc = dc1.ad.commune.fr" in text and "kdc = dc2.ad.commune.fr:88" in text
    # Contrôleurs déclarés : pas de recherche DNS ; jamais de canonisation ni de DNS inverse
    assert "dns_lookup_kdc = false" in text
    assert "rdns = false" in text and "dns_canonicalize_hostname = false" in text
    assert "forwardable = true" in text and "udp_preference_limit = 1" in text
    # AES seulement : ni RC4 ni DES
    assert "allow_weak_crypto = false" in text
    assert "rc4" not in text and "des-" not in text and "des3" not in text
    assert ".ad.commune.fr = AD.COMMUNE.FR" in text


def test_krb5_conf_sans_contrôleurs(tmp_path):
    text = kerberos.krb5_conf(kerberos.config(réglé(tmp_path, kerberos_kdcs="")))
    assert "dns_lookup_kdc = true" in text and "\n    kdc =" not in text


def test_préparer(tmp_path):
    cfg = kerberos.config(réglé(tmp_path))
    environ = {"KRB5_TRACE": "/dev/stderr", "KRB5CCNAME": "FILE:/tmp/krb5cc_0"}
    dossier = kerberos.prepare(cfg, tmp_path / "krb", environ)
    conf = dossier / "krb5.conf"
    assert conf.read_text(encoding="utf-8") == kerberos.krb5_conf(cfg)
    assert environ["KRB5_CONFIG"] == str(conf)
    assert environ["KRB5_KTNAME"] == environ["KRB5_CLIENT_KTNAME"] == f"FILE:{cfg.keytab}"
    assert environ["KRB5RCACHEDIR"] == str(dossier / "rcache")
    # Aucun ticket écrit sur le disque, aucune trace de la bibliothèque au journal
    assert environ["KRB5CCNAME"].startswith("MEMORY:")
    assert "KRB5_TRACE" not in environ
    assert not list(dossier.glob(".krb5.conf.*"))
    if os.name == "posix":
        assert stat.S_IMODE(conf.stat().st_mode) == 0o600
        assert stat.S_IMODE(dossier.stat().st_mode) == 0o700


def test_démarrage(tmp_path, bibliothèques, monkeypatch):
    préparés = []
    monkeypatch.setattr(kerberos, "prepare", lambda cfg: préparés.append(cfg))
    assert kerberos.start(réglé(tmp_path)) is True and kerberos.ready() is True
    assert len(préparés) == 1
    # Un défaut : rien de préparé, la fonction reste fermée
    assert kerberos.start(réglé(tmp_path, smb_servers="")) is False
    assert kerberos.ready() is False and len(préparés) == 1


def test_défaut_bloquant_en_production(tmp_path, bibliothèques):
    settings = réglé(tmp_path, smb_servers="")
    assert any("Dossier réseau" in w for w in check(settings, real_organisations=1, environ={}))
    production = réglé(tmp_path, smb_servers="", env="production")
    with pytest.raises(UnsafeInstallation, match="SETLINE_SMB_SERVERS"):
        check(production, real_organisations=1, environ={})


@pytest.mark.parametrize(
    ("claims", "attendu"),
    [
        ({"upn": "jbernard@ad.commune.fr"}, "jbernard@AD.COMMUNE.FR"),
        (
            {"http://schemas.xmlsoap.org/ws/2005/05/identity/claims/upn": "JBernard@AD.Commune.FR"},
            "JBernard@AD.COMMUNE.FR",
        ),
        # Suffixe d'UPN autre que le royaume (souvent l'adresse) : pas le nom du ticket
        ({"upn": "julie.bernard@commune.fr"}, None),
        # Compte DOMAINE\nom : ambigu dans une forêt, jamais repris
        ({"windowsaccountname": "AD\\jbernard"}, None),
        ({"upn": "AD\\jbernard@ad.commune.fr"}, None),
        ({"upn": ["jbernard@ad.commune.fr"]}, None),
        ({}, None),
    ],
)
def test_nom_windows_de_la_connexion_unique(tmp_path, claims, attendu):
    assert kerberos.windows_name(réglé(tmp_path), claims) == attendu


def test_nom_windows_sans_dossier_réseau():
    assert kerberos.windows_name(Settings(kerberos_realm=""), {"upn": "a@ad.commune.fr"}) is None
