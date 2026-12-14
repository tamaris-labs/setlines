"""Faux relais de courriel au certificat invalide (autosigné), pour #299 : il annonce STARTTLS,
puis présente un certificat qu'aucune autorité ne reconnaît. Même fichier dans `console/tests/`."""

from __future__ import annotations

import datetime
import socket
import ssl
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def _self_signed(folder: Path) -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    start = datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=1)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(start)
        .not_valid_after(start + datetime.timedelta(days=30))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
        .sign(key, hashes.SHA256())
    )
    cert_file, key_file = folder / "relais.pem", folder / "relais.key"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(cert_file), str(key_file)


def start(folder: Path) -> tuple[int, dict]:
    """Démarre le relais ; rend (port, état). `état["mail"]` : vrai si un MAIL FROM est arrivé."""
    cert, key = _self_signed(folder)
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(cert, key)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    state = {"mail": False}

    def serve() -> None:
        conn, _ = listener.accept()
        conn.settimeout(5)
        stream = conn
        try:
            stream.sendall(b"220 relais ESMTP\r\n")
            buffer = b""
            while True:
                data = stream.recv(4096)
                if not data:
                    return
                buffer += data
                while b"\r\n" in buffer:
                    line, buffer = buffer.split(b"\r\n", 1)
                    verb = line[:8].upper()
                    if verb.startswith((b"EHLO", b"HELO")):
                        stream.sendall(b"250-relais\r\n250 STARTTLS\r\n")
                    elif verb.startswith(b"STARTTLS"):
                        stream.sendall(b"220 go\r\n")
                        stream = server_ctx.wrap_socket(conn, server_side=True)
                    elif verb.startswith(b"MAIL"):
                        state["mail"] = True
                        stream.sendall(b"250 ok\r\n")
                    elif verb.startswith(b"QUIT"):
                        stream.sendall(b"221 bye\r\n")
                        return
                    else:
                        stream.sendall(b"250 ok\r\n")
        except (OSError, ssl.SSLError):
            return
        finally:
            conn.close()
            listener.close()

    threading.Thread(target=serve, daemon=True).start()
    return listener.getsockname()[1], state
