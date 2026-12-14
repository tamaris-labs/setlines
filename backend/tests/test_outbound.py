"""Appels sortants vers une adresse choisie par une organisation (audit T-07)."""

import ipaddress

import pytest

from app.core import outbound
from app.core.config import Settings


@pytest.fixture()
def resolve(monkeypatch):
    def to(ip):
        monkeypatch.setattr(outbound, "_addresses", lambda host: [ipaddress.ip_address(ip)])

    return to


def test_cloud_metadata_is_always_refused(resolve):
    resolve("169.254.169.254")
    for allow in (True, False):
        with pytest.raises(outbound.Forbidden):
            outbound.check(Settings(outbound_allow_private=allow), "http://metadata.internal/")


def test_internal_network_depends_on_hosting(resolve):
    resolve("10.0.0.5")
    url = "http://ollama.mairie.local:11434/v1"
    assert outbound.check(Settings(outbound_allow_private=True), url) == url
    with pytest.raises(outbound.Forbidden, match="réseau interne"):
        outbound.check(Settings(outbound_allow_private=False), url)


def test_public_addresses_need_https(resolve):
    resolve("93.184.215.14")
    assert outbound.check(Settings(), "https://login.exemple.fr")
    with pytest.raises(outbound.Forbidden, match="HTTPS"):
        outbound.check(Settings(), "http://login.exemple.fr")


def test_literal_addresses_are_checked_without_dns():
    with pytest.raises(outbound.Forbidden):
        outbound.check(Settings(outbound_allow_private=False), "http://127.0.0.1:8000/")
    with pytest.raises(outbound.Forbidden):
        outbound.check(Settings(), "http://[fe80::1]/")


def _authority(path):
    """Certificat racine autosigné, comme celui d'une autorité interne."""
    from datetime import UTC, datetime, timedelta

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Autorité interne de test")])
    start = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def test_internal_authorities_are_trusted_on_top_of_public_ones(tmp_path):
    import ssl

    assert outbound.verify(Settings(outbound_ca_dir=None)) is True
    assert outbound.verify(Settings(outbound_ca_dir=str(tmp_path / "absent"))) is True
    assert outbound.verify(Settings(outbound_ca_dir=str(tmp_path))) is True  # dossier vide
    _authority(tmp_path / "interne.pem")
    context = outbound.verify(Settings(outbound_ca_dir=str(tmp_path)))
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    subjects = [dict(x[0] for x in c["subject"]) for c in context.get_ca_certs()]
    assert {"commonName": "Autorité interne de test"} in subjects
    assert len(subjects) > 1  # les autorités publiques restent
    # Un fichier illisible est ignoré, sans couper les appels sortants
    (tmp_path / "abime.crt").write_text("pas un certificat")
    context = outbound.verify(Settings(outbound_ca_dir=str(tmp_path)))
    assert isinstance(context, ssl.SSLContext)
    assert {"commonName": "Autorité interne de test"} in [
        dict(x[0] for x in c["subject"]) for c in context.get_ca_certs()
    ]
