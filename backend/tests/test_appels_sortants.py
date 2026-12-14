"""Tenue des appels sortants (1.0.4, `docs/etudes/appels-sortants-1.0.4.md`) : essai de panne
simulée. Coupe-circuit, délai total contre un serveur au compte-gouttes, plafonds de
l'assistant, stockage et courriel de connexion qui tiennent quand le service tombe."""

import ipaddress
import socket
import threading
import time

import httpx
import pytest

from app.ai import limits
from app.collaboration import nextcloud
from app.collaboration.sources import SourceError
from app.core import outbound
from app.core.config import Settings
from app.core.refusals import Refusal


@pytest.fixture()
def public(monkeypatch):
    address = ipaddress.ip_address("93.184.215.14")
    monkeypatch.setattr(outbound, "_addresses", lambda host: [address])


def _down(calls):
    def handle(request):
        calls.append(request.url)
        raise httpx.ConnectTimeout("panne simulée")

    return httpx.MockTransport(handle)


def test_breaker_opens_after_three_network_failures_then_probes(public, monkeypatch):
    settings = Settings()
    calls: list = []
    down = _down(calls)
    for _ in range(outbound.TRIPS):
        with pytest.raises(httpx.ConnectTimeout):
            outbound.fetch(settings, "https://panne.exemple.fr/a", transport=down)
    # Circuit ouvert : l'hôte n'est plus appelé, l'échec est immédiat et lisible
    started = time.monotonic()
    with pytest.raises(outbound.Unavailable) as error:
        outbound.fetch(settings, "https://panne.exemple.fr/a", transport=down)
    assert time.monotonic() - started < 0.5
    assert len(calls) == outbound.TRIPS
    assert "nouvel essai possible" in str(error.value)
    assert "panne.exemple.fr:443" in outbound.BREAKER.state()
    # Un autre hôte n'est pas touché
    ok = httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    assert outbound.fetch(settings, "https://autre.exemple.fr/", transport=ok).status == 200
    # À l'échéance, un essai passe : réussi, le circuit se referme
    later = time.monotonic() + outbound.COOL + 1
    monkeypatch.setattr(outbound.time, "monotonic", lambda: later)
    assert outbound.fetch(settings, "https://panne.exemple.fr/a", transport=ok).status == 200
    assert outbound.BREAKER.state() == {}


def test_a_server_answer_never_opens_the_breaker(public):
    """401, 404, 429, 503 : le serveur répond ; une organisation mal réglée ou limitée ne coupe
    rien pour les autres."""
    settings = Settings()
    refused = httpx.MockTransport(lambda r: httpx.Response(503, text="occupé"))
    for _ in range(outbound.TRIPS + 2):
        answer = outbound.fetch(settings, "https://graph.exemple.fr/", transport=refused)
        assert answer.status == 503
    assert outbound.BREAKER.state() == {}


def test_failed_probe_reopens_for_twice_as_long(public, monkeypatch):
    settings = Settings()
    down = _down([])
    for _ in range(outbound.TRIPS):
        with pytest.raises(httpx.ConnectTimeout):
            outbound.fetch(settings, "https://panne.exemple.fr/", transport=down)
    later = time.monotonic() + outbound.COOL + 1
    monkeypatch.setattr(outbound.time, "monotonic", lambda: later)
    with pytest.raises(httpx.ConnectTimeout):
        outbound.fetch(settings, "https://panne.exemple.fr/", transport=down)
    assert outbound.BREAKER.state()["panne.exemple.fr:443"] == pytest.approx(2 * outbound.COOL, 1)


def _trickle_server() -> tuple[int, threading.Event]:
    """Serveur local qui répond un octet toutes les 0,2 s pendant 20 s."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    stop = threading.Event()

    def serve():
        conn, _ = listener.accept()
        conn.recv(4096)
        conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n")
        for _ in range(100):
            if stop.is_set():
                break
            try:
                conn.sendall(b"x")
            except OSError:
                break
            time.sleep(0.2)
        conn.close()
        listener.close()

    threading.Thread(target=serve, daemon=True).start()
    return listener.getsockname()[1], stop


def test_total_deadline_cuts_a_trickling_server():
    """Avant la 1.0.4, le délai valait par lecture : un octet toutes les 0,2 s tenait l'appel
    20 s. Le délai total le coupe à l'échéance."""
    port, stop = _trickle_server()
    started = time.monotonic()
    try:
        with pytest.raises(httpx.ReadTimeout):
            outbound.fetch(Settings(), f"http://127.0.0.1:{port}/", allow_private=True, timeout=1.0)
    finally:
        stop.set()
    assert time.monotonic() - started < 2.5


def test_storage_reports_the_breaker_as_a_pause(public, monkeypatch):
    monkeypatch.setattr(nextcloud, "TRANSPORT", _down([]))
    settings = Settings()
    for _ in range(outbound.TRIPS):
        with pytest.raises(SourceError) as error:
            nextcloud.listing(settings, "https://cloud.exemple.fr", "jeton", "/remote.php/dav/x/")
        assert error.value.status == 504
    with pytest.raises(SourceError) as error:
        nextcloud.listing(settings, "https://cloud.exemple.fr", "jeton", "/remote.php/dav/x/")
    assert error.value.status == 503


def test_assistant_calls_are_capped():
    with limits.call_slot(1):
        with pytest.raises(limits.Busy):
            with limits.call_slot(1, wait=0.1):
                pass
    with limits.call_slot(1, wait=0.1):  # place rendue
        pass


def test_one_question_at_a_time_per_person():
    import uuid

    julie, thomas = uuid.uuid4(), uuid.uuid4()
    with limits.one_question(julie):
        with pytest.raises(Refusal) as error:
            with limits.one_question(julie):
                pass
        assert error.value.status_code == 429
        with limits.one_question(thomas):  # les autres ne sont pas gênés
            pass
    with limits.one_question(julie):  # la question finie libère la place
        pass


def test_login_answers_while_the_mail_server_is_down(anonymous, monkeypatch):
    """Courriel de connexion en arrière-plan : un relais en panne ne rend ni 500 ni délai."""
    from app.identity import account

    called = []

    def down(*args, **kwargs):
        called.append(args[1])
        raise OSError("relais en panne")

    monkeypatch.setattr(account, "send_mail", down)
    answer = anonymous.post("/api/auth/login", json={"email": "julie.bernard@demo.setline.fr"})
    assert answer.status_code == 200, answer.text
    assert answer.json()["sent"] is True
    assert called, "le courriel est bien demandé, en arrière-plan"
