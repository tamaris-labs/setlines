"""File des envois (1.0.6, audit 1.0.5) : voie réservée au lien de connexion (E2), deux nouveaux
essais pour un courriel en échec (E3), vidange à l'arrêt de l'API (E9)."""

import threading
from smtplib import SMTPServerDisconnected

import pytest

from app.core import background


@pytest.fixture()
def threaded(monkeypatch):
    """Vrais fils, comme en production (les autres tests envoient dans le fil appelant)."""
    monkeypatch.setattr(background, "INLINE", False)
    monkeypatch.setattr(background, "_closing", False)
    yield
    assert background.drain(timeout=5) == 0


def test_a_slow_batch_does_not_delay_the_login_link(threaded):
    release = threading.Event()
    started = threading.Semaphore(0)

    def slow() -> None:
        started.release()
        release.wait(timeout=5)

    # Les deux fils communs occupés par des envois lents, d'autres en attente derrière eux
    for _ in range(background.WORKERS + 3):
        assert background.submit(slow)
    for _ in range(background.WORKERS):
        assert started.acquire(timeout=5)
    sent = threading.Event()
    assert background.submit(sent.set, lane="login")
    try:
        assert sent.wait(timeout=2), "le lien de connexion a attendu les envois lents"
    finally:
        release.set()


def test_a_failed_mail_is_tried_twice_more(monkeypatch):
    monkeypatch.setattr(background, "RETRY_DELAYS", (0.0, 0.0))
    calls = []

    def flaky() -> None:
        calls.append(1)
        if len(calls) < 3:
            raise SMTPServerDisconnected("relais indisponible")

    assert background.submit(flaky, retry=True)
    assert len(calls) == 3


def test_retries_stop_after_two(monkeypatch, caplog):
    monkeypatch.setattr(background, "RETRY_DELAYS", (0.0, 0.0))
    calls = []

    def broken() -> None:
        calls.append(1)
        raise SMTPServerDisconnected("relais en panne")

    background.submit(broken, retry=True)
    assert len(calls) == 3
    assert "Envoi en arrière-plan en échec" in caplog.text


def test_without_retry_a_failure_is_logged_once(monkeypatch):
    calls = []

    def broken() -> None:
        calls.append(1)
        raise RuntimeError("canal")

    background.submit(broken)
    assert len(calls) == 1


def test_a_batch_mail_in_failure_gets_its_retries(monkeypatch):
    from app.core.batch import _send_all

    monkeypatch.setattr(background, "RETRY_DELAYS", (0.0, 0.0))
    calls = []

    def flaky() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise SMTPServerDisconnected("relais")

    _send_all([flaky])
    assert len(calls) == 2


def test_drain_waits_for_sends_in_progress(threaded):
    done = threading.Event()
    gate = threading.Event()

    def send() -> None:
        gate.wait(timeout=5)
        done.set()

    background.submit(send)
    threading.Timer(0.3, gate.set).start()
    assert background.drain(timeout=5) == 0
    assert done.is_set()


def test_drain_gives_up_after_its_delay_and_drops_scheduled_retries(threaded, monkeypatch):
    monkeypatch.setattr(background, "RETRY_DELAYS", (60.0, 60.0))
    gate = threading.Event()
    failed = threading.Event()

    def stuck() -> None:
        gate.wait(timeout=5)

    def broken() -> None:
        failed.set()
        raise SMTPServerDisconnected("relais")

    background.submit(broken, retry=True)
    assert failed.wait(timeout=2)
    for _ in range(50):  # le nouvel essai se programme à la sortie de l'envoi en échec
        if background._timers:
            break
        threading.Event().wait(0.05)
    assert len(background._timers) == 1
    background.submit(stuck)
    try:
        assert background.drain(timeout=0.3) == 1  # l'envoi bloqué ; le nouvel essai, abandonné
        assert background.pending() == 1
    finally:
        gate.set()
