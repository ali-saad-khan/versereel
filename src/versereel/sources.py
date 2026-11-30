"""Fetch poem text from Wikisource (any language edition).

Check the licence yourself before publishing a film: a poem is usually public domain once its author has been dead long
enough in your country, but Wikisource's own transcription and layout are CC BY-SA. `Fetched.credit` gives you a
ready attribution line to show in the video or description.
"""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from html import unescape

from .render import text_to_stanzas

UA = "versereel/0.1 (https://github.com/ali-saad-khan/versereel)"


@dataclass
class Fetched:
    title: str
    stanzas: list[list[str]]
    url: str
    lang: str
    credit: str

    def as_poem_dict(self, author: str = "") -> dict:
        return {"title": self.title, "author": author, "lang": self.lang, "stanzas": self.stanzas, "credit": [self.credit]}


def clean_wikitext(raw: str) -> str:
    m = re.search(r"<poem[^>]*>(.*?)</poem>", raw, re.S)
    body = m.group(1) if m else raw
    body = re.sub(r"\{\{[^{}]*\}\}", "", body)                         # templates
    body = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", body)      # [[link|text]] -> text
    body = re.sub(r"<[^>]+>", "", body)                                # html tags
    body = re.sub(r"'{2,}", "", body)                                  # bold / italic marks
    return body.strip()


def html_to_poem_text(html: str) -> str:
    """Pull poem text out of rendered Wikisource HTML (handles transcluded pages that raw wikitext cannot)."""
    blocks = re.findall(r'<div class="poem">(.*?)</div>\s*(?=<|$)', html, re.S) or re.findall(r"<poem[^>]*>(.*?)</poem>", html, re.S)
    if not blocks:
        return ""
    out = []
    for b in blocks:
        b = re.sub(r"<style.*?</style>", "", b, flags=re.S)
        b = re.sub(r"<sup[^>]*class=\"reference\".*?</sup>", "", b, flags=re.S)
        b = re.sub(r"[ \t]*<br\s*/?>[ \t]*\n?", "\n", b)
        b = re.sub(r"</p>\s*<p[^>]*>", "\n\n", b)
        b = re.sub(r"<[^>]+>", "", b)
        b = re.sub(r"\n{3,}", "\n\n", unescape(b)).strip()
        first, _, rest = b.partition(" ")           # drop-cap openings often arrive as "HOPE is the thing..."
        if len(first) > 1 and first.isupper() and rest and not rest.split(" ")[0].isupper():
            b = first.capitalize() + " " + rest
        out.append(b)
    return "\n\n".join(x for x in out if x)


def fetch_wikisource(title: str, lang: str = "en", timeout: float = 30) -> Fetched:
    """Download one Wikisource page and split it into stanzas (blank line = stanza break)."""
    api = f"https://{lang}.wikisource.org/w/api.php"
    q = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "text|displaytitle", "format": "json",
                                "redirects": 1, "formatversion": 2, "disableeditsection": 1})
    with urllib.request.urlopen(urllib.request.Request(f"{api}?{q}", headers={"User-Agent": UA}), timeout=timeout) as r:
        data = json.load(r)
    if "error" in data:
        raise LookupError(f"no Wikisource page {title!r} on {lang}.wikisource.org")
    page_title, html = data["parse"]["title"], data["parse"]["text"]
    stanzas = text_to_stanzas(html_to_poem_text(html))
    if not stanzas:
        links = list(dict.fromkeys(re.findall(r'<a href="/wiki/([^"#?]+)"[^>]*title="([^"]+)"', html)))
        hint = "; ".join(t for _, t in links[:6])
        raise LookupError(f"{page_title!r} has no poem text (it may be a list of versions or an index)." + (f" Try: {hint}" if hint else ""))
    url = f"https://{lang}.wikisource.org/wiki/{urllib.parse.quote(page_title.replace(' ', '_'))}"
    return Fetched(page_title, stanzas, url, lang, f"Text: Wikisource (CC BY-SA), {url}")
