"""Conservative headline reframing: never generates facts or alters quoted speech.

Strips sensationalist prefixes/punctuation and replaces unquoted hyperbole verbs
with neutral reporting verbs. Every rewrite is strictly guarded by:
  1. Embedding cosine similarity >= 0.80 to the original headline.
  2. Strictly lower (loaded + clickbait) score than the original.
If either check fails, the original headline is preserved unchanged.
"""
from __future__ import annotations

import re

PREFIX = re.compile(
    r"^(?:BREAKING(?: NEWS)?|WATCH|MUST WATCH|JUST IN|EXCLUSIVE|ICYMI|WOW|SHOCKING|VIDEO|PHOTOS?|ALERT|URGENT)\s*[:|!\-]+\s*",
    re.I,
)
VERB_MAP = {
    "slam": "criticize",
    "slams": "criticizes",
    "slammed": "criticized",
    "blast": "criticize",
    "blasts": "criticizes",
    "blasted": "criticized",
    "destroy": "challenge",
    "destroys": "challenges",
    "destroyed": "challenged",
    "eviscerate": "criticize",
    "eviscerates": "criticizes",
    "eviscerated": "criticized",
    "rip": "criticize",
    "rips": "criticizes",
    "ripped": "criticized",
    "lash": "criticize",
    "lashes": "criticizes",
    "lashed": "criticized",
    "torch": "criticize",
    "torches": "criticizes",
    "torched": "criticized",
    "obliterate": "reject",
    "obliterates": "rejects",
    "obliterated": "rejected",
}
VERB_RE = re.compile(
    r"\b(" + "|".join(VERB_MAP.keys()) + r")\b(?= (?:[A-Z]|the |a |an |his |her |their ))",
    re.I,
)
QUOTE_RE = re.compile(r'["“”‘’\'«»]')


def candidate(title: str) -> str | None:
    text = PREFIX.sub("", title.strip()).rstrip("!").strip()
    text = re.sub(r"!{2,}", ".", text)
    if not QUOTE_RE.search(text):
        def _repl(m: re.Match) -> str:
            w = m.group(1)
            rep = VERB_MAP[w.lower()]
            return rep.capitalize() if w[0].isupper() else rep
        text = VERB_RE.sub(_repl, text)
    if len(text) < 12 or text == title.strip():
        return None
    return text


class Calm:
    def __init__(self, analyzer, min_cosine: float = 0.80):
        self.analyzer = analyzer
        self.min_cosine = min_cosine

    def rewrite(self, title: str, summary: str = "") -> str | None:
        alt = candidate(title)
        if not alt:
            return None
        x, (orig, rewr) = self.analyzer.analyze([title, alt])
        cos = float(x[0] @ x[1])
        if cos < self.min_cosine:
            return None
        if (rewr.loaded + rewr.clickbait) >= (orig.loaded + orig.clickbait):
            return None
        return alt
