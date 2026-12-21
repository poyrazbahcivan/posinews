"""Conservative headline reframing: never generates facts or alters quoted speech.

Strips sensationalist prefixes/punctuation and replaces unquoted hyperbole verbs
with neutral reporting verbs. Every rewrite is strictly guarded by:
  1. Embedding cosine similarity >= 0.80 to the original headline.
  2. Strictly lower (loaded + clickbait) score than the original.
If either check fails, the original headline is preserved unchanged.
"""
from __future__ import annotations

import re

import numpy as np

PREFIX = re.compile(
    r"^(?:BREAKING(?: NEWS)?|WATCH|MUST WATCH|JUST IN|EXCLUSIVE|ICYMI|WOW|SHOCKING|VIDEO|PHOTOS?|ALERT|URGENT)\s*[:|!\-]+\s*",
    re.I,
)
# Constrain reporting verbs to explicit speakers and policy objects.
# Physical uses such as “Hurricane slams Florida” must remain verbatim.
VERB_MAP = {"slam":"criticize","slams":"criticizes","slammed":"criticized"}
VERB_RE = re.compile(r"(?i)\b(slam|slams|slammed)\b(?= (?:the |a |an )?(?:new |proposed )?(?:budget|bill|policy|proposal|decision|plan)\b)")
SPEAKER = re.compile(r"(?i)\b(?:lawmakers?|senators?|officials?|critics?|advocates?|legislators?|leaders?|minister|governor|mayor|president)\s+$")
QUOTE_RE = re.compile(r'["“”‘’\'«»]')


def candidate(title: str) -> str | None:
    text = PREFIX.sub("", title.strip()).rstrip("!").strip()
    if QUOTE_RE.search(title): return None
    if not QUOTE_RE.search(text):
        def _repl(m: re.Match) -> str:
            if not SPEAKER.search(text[:m.start()]): return m.group(0)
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
        from ..pipeline import match_embed  # meaning check in the general similarity space
        xm = match_embed([title, alt], self.analyzer)
        if xm is not None:
            x = xm
        cos = float(x[0] @ x[1]) / (float(np.linalg.norm(x[0]) * np.linalg.norm(x[1])) or 1.0)
        if cos < self.min_cosine:
            return None
        if (rewr.loaded + rewr.clickbait) >= (orig.loaded + orig.clickbait):
            return None
        return alt
