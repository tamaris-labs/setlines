"""Texte enrichi des objets (0.1.14) : HTML de l'éditeur TipTap, ou mise en page légère d'un texte
saisi avant (`frontend/src/lib/richText.ts`), retirés pour un courriel, une notification, un
export ou un extrait de recherche. Module pur, testé."""

from __future__ import annotations

import re
from html.parser import HTMLParser

_IMAGE = re.compile(r"!\[[^\]\n]*\]\(piece:[0-9a-fA-F-]{36}\)")
_LINK = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)")
_BOLD = re.compile(r"\*\*([^*\n]+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*([^*\s][^*\n]*?)\*(?![\w*])")
_HEADING = re.compile(r"^#{1,3}\s+", re.MULTILINE)
_HTML = re.compile(r"^\s*<(p|h[1-3]|ul|ol|blockquote|div|img|pre)[\s>/]", re.IGNORECASE)
_BLOCKS = {"p", "h1", "h2", "h3", "li", "ul", "ol", "div", "blockquote", "pre"}


def is_html(text: str | None) -> bool:
    return bool(text and _HTML.match(text))


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.href: list[str | None] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            checked = dict(attrs).get("data-checked")
            mark = {"true": "☑ ", "false": "☐ "}.get(checked or "", "- ")
            self.parts.append("\n" + mark)
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "a":
            self.href.append(dict(attrs).get("href"))

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCKS:
            self.parts.append("\n")
        elif tag == "a" and self.href:
            href = self.href.pop()
            if href and href.startswith(("http://", "https://")):
                self.parts.append(f" ({href})")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _from_html(text: str) -> str:
    parser = _Text()
    parser.feed(text)
    parser.close()
    out = "".join(parser.parts)
    out = re.sub(r"\n(- |☑ |☐ )\n", r"\n\1", out)
    out = re.sub(r"[ \t]+\n", "\n", out)
    return re.sub(r"\n{2,}", "\n", out).strip()


def plain(text: str | None) -> str:
    """Le texte sans sa mise en page : images retirées, liens « libellé (adresse) »."""
    if not text:
        return text or ""
    if is_html(text):
        return _from_html(text)
    out = _IMAGE.sub("", text)
    out = _LINK.sub(r"\1 (\2)", out)
    out = _BOLD.sub(r"\1", out)
    out = _ITALIC.sub(r"\1", out)
    out = _HEADING.sub("", out)
    return re.sub(r"[ \t]+\n", "\n", out).strip()


# --- Nettoyage à l'enregistrement (0.2.2) ---
#
# Défense en profondeur : l'affichage filtre déjà le HTML (`frontend/src/lib/richHtml.ts`,
# DOMPurify), mais le serveur ne garde plus un `<script>` ni un attribut d'événement. Mêmes
# balises, attributs, styles, liens et images que l'affichage ; le reste est retiré, son texte
# gardé (sauf scripts, styles et cadres, retirés avec leur contenu).

_ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s", "a", "h1", "h2", "h3", "ul", "ol", "li",
    "img", "span", "label", "input", "div", "blockquote", "mark", "code", "pre",
}  # fmt: skip
_ALLOWED_ATTRS = {"href", "src", "alt", "style", "data-type", "data-checked", "type", "checked"}
_VOID = {"br", "img", "input"}
_DROP_WITH_CONTENT = {
    "script", "style", "iframe", "object", "embed", "template", "noscript", "textarea",
    "title", "svg", "math", "frame", "frameset", "noembed", "noframes", "xmp", "select",
}  # fmt: skip
_COLORS = ("accent", "calm", "swell", "rough", "muted")
_STYLE = re.compile(
    r"^(text-align:\s*(left|center|right|justify)|color:\s*var\(--sl-("
    + "|".join(_COLORS)
    + r")\))$",
    re.IGNORECASE,
)
_HREF = re.compile(r"^https?://[^/]", re.IGNORECASE)
_IMAGE_SRC = re.compile(
    r"^/api/attachments/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _escape(text: str, quote: bool = False) -> str:
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return out.replace('"', "&quot;") if quote else out


class _Clean(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.dropping: list[str] = []

    def _attrs(self, tag: str, attrs: list[tuple[str, str | None]]) -> list[str] | None:
        kept: list[str] = []
        values = {k.lower(): v for k, v in attrs}
        if tag == "img" and not _IMAGE_SRC.match((values.get("src") or "").strip()):
            return None  # seule une image rangée en pièce jointe
        if tag == "input" and (values.get("type") or "").lower() != "checkbox":
            return None
        for key, value in attrs:
            key = key.lower()
            if key not in _ALLOWED_ATTRS:
                continue
            value = (value or "").strip()
            if key == "href" and not _HREF.match(value):
                continue
            if key == "src" and tag != "img":
                continue
            if key == "style":
                parts = [p.strip() for p in value.split(";")]
                value = "; ".join(p for p in parts if p and _STYLE.match(p))
                if not value:
                    continue
            kept.append(f'{key}="{_escape(value, quote=True)}"')
        return kept

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.dropping:
            if tag in _DROP_WITH_CONTENT:
                self.dropping.append(tag)
            return
        if tag in _DROP_WITH_CONTENT:
            self.dropping.append(tag)
            return
        if tag not in _ALLOWED_TAGS:
            return
        kept = self._attrs(tag, attrs)
        if kept is None:
            return
        self.out.append(f"<{tag}{''.join(' ' + a for a in kept)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in _VOID and tag not in _DROP_WITH_CONTENT:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if self.dropping:
            if tag == self.dropping[-1]:
                self.dropping.pop()
            return
        if tag in _ALLOWED_TAGS and tag not in _VOID:
            self.out.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.dropping:
            self.out.append(_escape(data))


def sanitize_html(text: str | None) -> str | None:
    """Le HTML de l'éditeur, nettoyé comme à l'affichage ; un texte qui n'est pas du HTML
    (texte simple, mise en page légère) reste tel quel : l'affichage l'échappe en entier."""
    if not text or not is_html(text):
        return text
    parser = _Clean()
    parser.feed(text)
    parser.close()
    return "".join(parser.out)


def text_to_html(text: str) -> str:
    """Un texte brut en paragraphes du fil (0.5.3) : tout est échappé, une ligne vide sépare deux
    paragraphes, un retour à la ligne devient `<br>`. « <b>x</b> » reste du texte."""
    blocks = [b.strip("\n") for b in text.replace("\r\n", "\n").strip().split("\n\n")]
    return "".join(
        "<p>" + "<br>".join(_escape(line) for line in b.split("\n")) + "</p>" for b in blocks if b
    )
