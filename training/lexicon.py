"""Build the loaded-language lexicon from BABE's word-level expert annotations.

For every word, precision = (times annotators marked it biased) / (times it
appears in any BABE sentence). Words that are marked often and precisely are
kept. Only train-split sentences are used, so the BABE test set stays clean.

  python -m training.lexicon
"""
from __future__ import annotations

import ast
import json
import re
from collections import Counter

import pandas as pd

from .prepare import ROOT, TABLES

WORD = re.compile(r"[A-Za-z][A-Za-z'\-]+")
STOP = set("""a an the of to in on for and or but with by at from as is are was were be been it its this that
these those he she they we you i his her their our your not no any what who whom which when where why how all
more most some such than then so very just also only over under about into after before up down out""".split())


def main(min_marks: int = 3, min_precision: float = 0.35) -> None:
    df = pd.read_parquet(TABLES / "loaded.parquet")
    df = df[df.split == "train"]
    seen, marked = Counter(), Counter()
    for text, bw in zip(df.text, df.biased_words):
        for w in set(t.lower() for t in WORD.findall(text)):
            seen[w] += 1
        try:
            words = ast.literal_eval(bw) if isinstance(bw, str) else (list(bw) if hasattr(bw, "__iter__") else [])
        except (ValueError, SyntaxError, TypeError):
            words = []
        for w in set(x.lower().strip() for x in words):
            if w and w not in STOP and WORD.fullmatch(w):
                marked[w] += 1
    lex = {}
    for w, m in marked.items():
        if m >= min_marks and seen[w]:
            p = m / seen[w]
            if p >= min_precision:
                lex[w] = round(min(p, 1.0), 3)
    out = ROOT / "models" / "heads" / "loaded_lexicon.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"source": "BABE train split word annotations", "min_marks": min_marks,
                               "min_precision": min_precision, "terms": dict(sorted(lex.items(), key=lambda t: -t[1]))}, indent=0))
    print(len(lex), "terms; top:", list(sorted(lex.items(), key=lambda t: -t[1]))[:25])


if __name__ == "__main__":
    main()
