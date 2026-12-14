"""0.1.14 : la mise en page du texte enrichi ne passe ni dans les courriels ni dans les exports."""

from app.core.richtext import plain

ID = "0b6c2c3e-1f0a-4c55-9a39-3d2a5c1e7f10"


def test_plain_removes_layout():
    text = f"## Contexte\n**Lot 2** *urgent* : [plan](https://a.fr/p)\n![Façade](piece:{ID})\n- un"
    assert plain(text) == "Contexte\nLot 2 urgent : plan (https://a.fr/p)\n\n- un"
    assert plain("3 * 4 = 12") == "3 * 4 = 12"
    assert plain(None) == "" and plain("") == ""


def test_plain_from_editor_html():
    html = (
        '<h2 style="text-align: center">Bilan</h2><p><strong>Lot 2</strong> &amp; '
        '<span style="color: var(--sl-rough)">urgent</span> : '
        '<a href="https://a.fr/p" target="_blank">plan</a></p>'
        f'<img src="/api/attachments/{ID}" alt="x">'
        "<ul><li><p>un</p></li><li><p>deux</p></li></ul>"
        '<ul data-type="taskList"><li data-checked="true"><label><input type="checkbox">'
        "</label><div><p>fait</p></div></li></ul>"
    )
    assert plain(html) == "Bilan\nLot 2 & urgent : plan (https://a.fr/p)\n- un\n- deux\n☑ fait"


def test_plain_keeps_code_text():
    """D5 : code en ligne et bloc de code sortent en texte, lignes gardées."""
    html = "<p>Lancer <code>make test</code></p><pre><code>git push\nexit 0</code></pre><p>fin</p>"
    assert plain(html) == "Lancer make test\ngit push\nexit 0\nfin"


# --- 0.2.2 : le serveur nettoie le HTML riche à l'enregistrement (rejeu du 18/11) ---

from app.core.richtext import sanitize_html  # noqa: E402


def test_sanitize_removes_scripts_and_events():
    dirty = (
        '<p>Bonjour<script>alert(1)</script> <b onclick="x()">gras</b></p>'
        '<img src="x" onerror="alert(2)"><iframe src="https://a.fr"><p>caché</p></iframe>'
        '<p><a href="javascript:alert(3)">lien</a> '
        '<a href="https://a.fr/p" target="_top">ok</a></p>'
        '<p style="color: red; text-align: center">centré</p><svg><script>x</script></svg>'
    )
    clean = sanitize_html(dirty)
    assert "script" not in clean and "onerror" not in clean and "onclick" not in clean
    assert "iframe" not in clean and "caché" not in clean and "javascript" not in clean
    assert "<b>gras</b>" in clean and '<a href="https://a.fr/p">ok</a>' in clean
    assert '<p style="text-align: center">centré</p>' in clean
    assert "<img" not in clean  # une image venue d'ailleurs ne reste pas


def test_sanitize_keeps_editor_html():
    html = (
        '<h2 style="text-align: center">Bilan</h2><p><strong>Lot 2</strong> &amp; '
        '<span style="color: var(--sl-rough)">urgent</span> : '
        '<a href="https://a.fr/p">plan</a></p>'
        f'<img src="/api/attachments/{ID}" alt="x">'
        '<ul data-type="taskList"><li data-checked="true"><label><input type="checkbox" checked>'
        "</label><div><p>fait</p></div></li></ul><pre><code>a &lt; b</code></pre>"
    )
    once = sanitize_html(html)
    assert once == sanitize_html(once)  # idempotent
    for kept in ("<h2", "--sl-rough", f"/api/attachments/{ID}", 'data-checked="true"', "a &lt; b"):
        assert kept in once
    assert 'type="checkbox"' in once


def test_sanitize_leaves_plain_text():
    assert sanitize_html("3 < 4 et <script> écrit en clair") == "3 < 4 et <script> écrit en clair"
    assert sanitize_html(None) is None and sanitize_html("") == ""


def test_story_description_never_keeps_a_script(as_user):
    """Rejeu du 18/11 : `PATCH /api/stories/{id}` gardait un `<script>` tel quel en base."""
    from test_rights import named

    julie = as_user("Julie Bernard")
    pid = named(julie, "Portail citoyen")["id"]
    story = julie.get(f"/api/projects/{pid}/agile").json()["stories"][0]
    dirty = '<p>Accès<script>alert(1)</script> <img src="x" onerror="alert(2)"></p>'
    assert (
        julie.patch(f"/api/stories/{story['id']}", json={"description": dirty}).status_code == 200
    )
    saved = next(
        s
        for s in julie.get(f"/api/projects/{pid}/agile").json()["stories"]
        if s["id"] == story["id"]
    )
    assert "script" not in saved["description"] and "onerror" not in saved["description"]
    assert saved["description"].startswith("<p>Accès")
