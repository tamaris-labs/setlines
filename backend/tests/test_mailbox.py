"""Réponses par courriel relevées dans une boîte existante (lot DN), sans réseau."""

import uuid
from email.message import EmailMessage

import pytest
from sqlalchemy import select
from test_rights import named

from app.collaboration import mailbox
from app.collaboration.inbound import parse_plus, parse_subject, reference, strip_quote
from app.models import (
    AccountType,
    Comment,
    MailboxSetting,
    Membership,
    Role,
    RoleAssignment,
    Scope,
    Tenant,
    User,
)

BOX = "setlines@exemple.fr"


@pytest.fixture()
def keyed(settings):
    settings.secret_key = "cle-de-test-pour-chiffrer"
    return settings


def raw(to: str, sender: str, text: str, subject="Re: mention", html=None, **headers) -> bytes:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, to, subject
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content(text)
    if html:
        m.add_alternative(html, subtype="html")
    m.add_attachment(b"MZ\x90", maintype="application", subtype="octet-stream", filename="x.exe")
    return m.as_bytes()


class FakeBox:
    """Faux client IMAP : des messages en mémoire, des dossiers, aucune connexion."""

    def __init__(self, messages: dict[bytes, bytes], can_create=True):
        self.messages = messages
        self.seen: set[bytes] = set()
        self.folders: dict[str, list[bytes]] = {}
        self.can_create = can_create
        self.closed = False

    def unseen(self):
        return [u for u in self.messages if u not in self.seen]

    def size(self, uid):
        return len(self.messages[uid])

    def fetch(self, uid):
        return self.messages[uid]

    def mark_read(self, uid):
        self.seen.add(uid)

    def ensure_folder(self, name):
        return f"Setlines/{name}" if self.can_create else None

    def move(self, uid, folder):
        self.folders.setdefault(folder, []).append(uid)
        return True

    def close(self):
        self.closed = True


def put_box(db, keyed, tenant_id=None, enabled=True):
    from app.core.crypto import encrypt

    with db() as s:
        tid = tenant_id or s.scalar(select(Tenant.id).where(Tenant.is_demo))
        s.add(
            MailboxSetting(
                tenant_id=tid,
                address=BOX,
                host="imap.exemple.fr",
                port=993,
                username=BOX,
                password_enc=encrypt(keyed, "mot-de-passe"),
                folder="INBOX",
                enabled=enabled,
                updated_by="test",
            )
        )
        s.commit()
        return tid


def thomas_and_project(as_user):
    julie = as_user("Julie Bernard")
    pid = uuid.UUID(named(julie, "Messagerie et agendas")["id"])
    me = as_user("Thomas Roux").get("/api/auth/me").json()["user"]
    return pid, uuid.UUID(me["id"]), me["email"]


# --- Lecture pure ---


def test_reference_by_plus_address_and_subject(keyed):
    pid, uid = uuid.uuid4(), uuid.uuid4()
    ref = reference(keyed, "project", pid, uid)
    assert parse_plus(keyed, f"setlines+{ref}@exemple.fr") == ("project", pid, uid)
    assert parse_subject(keyed, f"Re: [Setlines] Julie vous mentionne [ref:{ref}]") == (
        "project",
        pid,
        uid,
    )
    # Signature fausse, objet changé ou référence absente : rien
    forged = ref[:-1] + ("0" if ref[-1] != "0" else "1")
    assert parse_plus(keyed, f"setlines+{forged}@exemple.fr") is None
    assert parse_plus(keyed, f"setlines+{ref.replace('p.', 't.', 1)}@exemple.fr") is None
    assert parse_subject(keyed, "Re: sans référence") is None
    # Sans clé de signature, aucune référence
    keyed.secret_key = None
    assert reference(keyed, "project", pid, uid) is None


def test_message_reading(keyed):
    pid, uid = uuid.uuid4(), uuid.uuid4()
    ref = reference(keyed, "task", pid, uid)
    # Le « + » perdu : la référence vient de l'objet
    m = mailbox.read_message(
        keyed, raw(BOX, "Thomas <t@exemple.fr>", "Ok.", subject=f"Re: x [ref:{ref}]")
    )
    assert m.ref == ("task", pid, uid) and not m.automatic
    # Delivered-To garde le « + » quand To ne l'a plus
    m = mailbox.read_message(
        keyed, raw(BOX, "t@exemple.fr", "Ok.", Delivered_To=f"setlines+{ref}@exemple.fr")
    )
    assert m.ref == ("task", pid, uid)
    # HTML seul : converti en texte, script ignoré, citation reconnue
    html_only = EmailMessage()
    html_only["From"], html_only["To"] = "t@exemple.fr", f"setlines+{ref}@exemple.fr"
    html_only.set_content(
        "<p>Bien re&ccedil;u</p><script>alert(1)</script><blockquote>ancien</blockquote>",
        subtype="html",
    )
    m = mailbox.read_message(keyed, html_only.as_bytes())
    assert strip_quote(m.text) == "Bien reçu"
    # La pièce jointe n'est jamais lue
    m = mailbox.read_message(keyed, raw(BOX, "t@exemple.fr", "Texte"))
    assert m.text.strip() == "Texte"
    # Réponse automatique
    m = mailbox.read_message(
        keyed, raw(BOX, "t@exemple.fr", "Absent", Auto_Submitted="auto-replied")
    )
    assert m.automatic


def test_quote_removed_in_two_line_header():
    text = "Parfait, merci.\n\nLe ven. 31 oct. 2026, Julie Bernard <j@exemple.fr>\na écrit :\n> x"
    assert strip_quote(text) == "Parfait, merci."


def test_plus_address():
    assert mailbox.plus_address("setlines@exemple.fr", "p.ab") == "setlines+p.ab@exemple.fr"


# --- Relevé avec un faux client ---


def test_poll_adds_reply_and_rejects_the_rest(as_user, db, keyed, monkeypatch):
    pid, thomas, email = thomas_and_project(as_user)
    tid = put_box(db, keyed)
    ref = reference(keyed, "project", pid, thomas)
    forged = ref[:-4] + "0000"
    fake = FakeBox(
        {
            b"1": raw(f"setlines+{ref}@exemple.fr", f"Thomas <{email}>", "Vu.\n\n> citation"),
            b"2": raw(f"setlines+{ref}@exemple.fr", "pirate@exemple.fr", "Usurpé"),
            b"3": raw(f"setlines+{forged}@exemple.fr", email, "Fausse signature"),
            b"4": raw(BOX, email, "Gros", subject=f"[ref:{ref}]") + b"x" * mailbox.MAX_BYTES,
        }
    )
    monkeypatch.setattr(mailbox, "connect", lambda settings, box: fake)
    with db() as s:
        result = mailbox.poll_all(s, keyed)
    assert result[str(tid)] == {"added": 1, "rejected": 3}
    assert fake.seen == {b"1", b"2", b"3", b"4"} and fake.closed
    assert fake.folders == {"Setlines/traités": [b"1"], "Setlines/rejetés": [b"2", b"3", b"4"]}
    with db() as s:
        bodies = [c.body for c in s.scalars(select(Comment).where(Comment.target_id == pid))]
        box = s.scalar(select(MailboxSetting))
        assert bodies.count("Vu.") == 1 and "Usurpé" not in bodies
        assert box.last_error is None and box.last_polled_at is not None
        assert box.last_summary == "1 réponse(s) ajoutée(s), 3 rejetée(s)"


def test_no_folder_means_only_marked_read(as_user, db, keyed, monkeypatch):
    pid, thomas, email = thomas_and_project(as_user)
    put_box(db, keyed)
    ref = reference(keyed, "project", pid, thomas)
    fake = FakeBox({b"9": raw(f"setlines+{ref}@exemple.fr", email, "Ok")}, can_create=False)
    monkeypatch.setattr(mailbox, "connect", lambda settings, box: fake)
    with db() as s:
        mailbox.poll_all(s, keyed)
    assert fake.seen == {b"9"} and fake.folders == {}


def test_reply_from_another_organisation_box_is_rejected(as_user, db, keyed, monkeypatch):
    """La référence vaut pour l'organisation du fil ; la boîte d'une autre la rejette."""
    pid, thomas, email = thomas_and_project(as_user)
    with db() as s:
        other = Tenant(name="Agglomération témoin")
        s.add(other)
        s.flush()
        s.add(Membership(tenant_id=other.id, user_id=thomas, account_type=AccountType.member))
        s.commit()
        other_id = other.id
    put_box(db, keyed, tenant_id=other_id)
    ref = reference(keyed, "project", pid, thomas)
    fake = FakeBox({b"1": raw(f"setlines+{ref}@exemple.fr", email, "Ailleurs")})
    monkeypatch.setattr(mailbox, "connect", lambda settings, box: fake)
    with db() as s:
        assert mailbox.poll_all(s, keyed)[str(other_id)] == {"added": 0, "rejected": 1}
        assert s.scalar(select(Comment).where(Comment.body == "Ailleurs")) is None


def test_one_broken_box_does_not_stop_the_others(as_user, db, keyed, monkeypatch):
    pid, thomas, email = thomas_and_project(as_user)
    demo = put_box(db, keyed)
    with db() as s:
        other = Tenant(name="Ville témoin")
        s.add(other)
        s.commit()
        other_id = other.id
    put_box(db, keyed, tenant_id=other_id)
    ref = reference(keyed, "project", pid, thomas)
    good = FakeBox({b"1": raw(f"setlines+{ref}@exemple.fr", email, "Toujours là")})

    def connect(settings, box):
        if box.tenant_id == other_id:
            raise mailbox.ImapError("Identifiants refusés par le serveur")
        return good

    monkeypatch.setattr(mailbox, "connect", connect)
    with db() as s:
        out = mailbox.poll_all(s, keyed)
    assert out[str(other_id)] == "Identifiants refusés par le serveur"
    assert out[str(demo)] == {"added": 1, "rejected": 0}
    with db() as s:
        broken = s.scalar(select(MailboxSetting).where(MailboxSetting.tenant_id == other_id))
        assert broken.last_error == "Identifiants refusés par le serveur"
        assert "mot-de-passe" not in broken.last_error


def test_disabled_box_is_not_polled(db, keyed, monkeypatch):
    put_box(db, keyed, enabled=False)
    monkeypatch.setattr(mailbox, "connect", lambda *a: pytest.fail("relevé inattendu"))
    with db() as s:
        assert mailbox.poll_all(s, keyed) == {}


# --- Adresse de réponse des mentions ---


def test_mention_mail_uses_the_box(as_user, db, keyed, monkeypatch):
    sent = []
    monkeypatch.setattr(
        "app.collaboration.notify.send_mail",
        lambda settings, to, subject, body, reply_to=None: sent.append((subject, reply_to)),
    )
    julie = as_user("Julie Bernard")
    pid = named(julie, "Messagerie et agendas")["id"]
    thomas_id = as_user("Thomas Roux").get("/api/auth/me").json()["user"]["id"]
    julie = as_user("Julie Bernard")
    # Sans boîte ni relais : aucune adresse de réponse
    r = julie.post(
        f"/api/threads/project/{pid}/comments", json={"body": "a", "mentions": [thomas_id]}
    )
    assert r.status_code == 201, r.text
    assert all(reply is None for _, reply in sent)
    put_box(db, keyed)
    sent.clear()
    julie.post(f"/api/threads/project/{pid}/comments", json={"body": "b", "mentions": [thomas_id]})
    subject, reply = sent[-1]
    ref = reference(keyed, "project", uuid.UUID(pid), uuid.UUID(thomas_id))
    assert reply == f"setlines+{ref}@exemple.fr"
    assert subject.endswith(f"[ref:{ref}]")


# --- Réglage : droits et secret ---

PAYLOAD = {
    "address": BOX,
    "host": "imap.exemple.fr",
    "port": 993,
    "username": BOX,
    "password": "mot-de-passe-secret",
    "folder": "INBOX",
    "enabled": True,
}


def test_settings_reserved_to_admin_and_password_never_returned(
    client, as_user, keyed, monkeypatch
):
    saved = client.put("/api/admin/mailbox", json=PAYLOAD)
    assert saved.status_code == 200, saved.text
    assert "mot-de-passe-secret" not in saved.text and saved.json()["password_set"]
    got = client.get("/api/admin/mailbox")
    assert "mot-de-passe-secret" not in got.text and "password_enc" not in got.text
    # Mot de passe vide : on garde l'ancien
    kept = client.put("/api/admin/mailbox", json={**PAYLOAD, "password": "", "folder": "Setl"})
    assert kept.json()["password_set"] and kept.json()["folder"] == "Setl"

    def refused(settings, box):
        raise mailbox.ImapError("Identifiants refusés par le serveur")

    monkeypatch.setattr(mailbox, "connect", refused)
    tested = client.post("/api/admin/mailbox/test").json()
    assert tested == {"ok": False, "message": "Identifiants refusés par le serveur"}
    monkeypatch.setattr(mailbox, "connect", lambda s, b: FakeBox({b"1": b"x"}))
    assert client.post("/api/admin/mailbox/test").json()["ok"]
    for name in ("Julie Bernard", "Nadia Haddad", "Karim Benali", "Paul Mercier", "Thomas Roux"):
        person = as_user(name)
        assert person.get("/api/admin/mailbox").status_code == 403
        assert person.put("/api/admin/mailbox", json=PAYLOAD).status_code == 403
        assert person.post("/api/admin/mailbox/test").status_code == 403
        assert person.delete("/api/admin/mailbox").status_code == 403


def test_settings_are_per_organisation(client, as_user, db, keyed):
    assert client.put("/api/admin/mailbox", json=PAYLOAD).status_code == 200
    with db() as s:
        other = Tenant(name="Agglomération témoin")
        s.add(other)
        s.flush()
        julie = s.scalar(select(User).where(User.name == "Julie Bernard"))
        s.add(Membership(tenant_id=other.id, user_id=julie.id, account_type=AccountType.member))
        s.add(
            RoleAssignment(
                tenant_id=other.id, user_id=julie.id, scope=Scope.tenant, role=Role.admin
            )
        )
        s.commit()
        other_id = str(other.id)
    julie = as_user("Julie Bernard")
    assert julie.post("/api/auth/organisation", json={"tenant_id": other_id}).status_code == 200
    seen = julie.get("/api/admin/mailbox")
    assert seen.status_code == 200 and seen.json()["configured"] is False
    assert julie.delete("/api/admin/mailbox").status_code == 204
    sophie = as_user("Sophie Garnier")  # même client : on revient dans la commune
    assert sophie.get("/api/admin/mailbox").json()["configured"] is True


@pytest.fixture()
def storage(settings, tmp_path):
    settings.storage_dir = str(tmp_path)
    return tmp_path


def test_password_never_exported(client, keyed, storage):
    client.put("/api/admin/mailbox", json=PAYLOAD)
    import io
    import zipfile

    archive = client.get("/api/admin/export")
    assert archive.status_code == 200, archive.text
    with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
        data = z.read("donnees.json").decode()
    assert "mailbox_setting" in data and "password_enc" not in data
    assert "mot-de-passe-secret" not in data


def test_enabling_without_password_refused(client, keyed):
    r = client.put("/api/admin/mailbox", json={**PAYLOAD, "password": ""})
    assert r.status_code == 422


def test_invalid_host_refused(client, keyed):
    r = client.put("/api/admin/mailbox", json={**PAYLOAD, "host": "imap exemple;fr"})
    assert r.status_code == 422


def test_folder_names_in_modified_utf7():
    assert mailbox.utf7("Setlines/traités") == "Setlines/trait&AOk-s"
    assert mailbox.utf7("A&B") == "A&-B"
