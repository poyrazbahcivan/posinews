"""Local extractive multi-source summarization and opposite-sides framing diff.

Zero LLM calls. Uses TF-IDF sentence scoring with Maximal Marginal Relevance
(MMR) for non-redundant factual synthesis across outlets in a story cluster,
and informative Dirichlet log-odds (Monroe et al., 2008) for comparing
framing vocabulary between left-leaning and right-leaning coverage.
"""
from __future__ import annotations

import math
import re
from collections import Counter

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
TOKEN_RE = re.compile(r"[a-z][a-z'\-]{2,}")

STOPWORDS = frozenset({
    "the", "and", "for", "that", "this", "with", "from", "have", "has", "had",
    "was", "were", "are", "been", "being", "will", "would", "could", "should",
    "not", "but", "about", "after", "before", "into", "over", "under", "between",
    "more", "most", "other", "than", "then", "them", "they", "their", "there",
    "these", "those", "what", "when", "where", "which", "while", "who", "whom",
    "whose", "why", "how", "all", "any", "both", "each", "few", "many", "some",
    "such", "only", "own", "same", "also", "just", "said", "says", "new", "one",
    "two", "three", "first", "last", "year", "years", "day", "days", "week",
    "month", "time", "people", "can", "may", "might", "out", "its", "his", "her",
    "she", "him", "our", "your", "you", "now", "here", "back", "like", "make",
    "made", "according", "report", "reports", "news", "read", "click", "watch",
    "live", "updates", "breaking", "video", "photo", "photos",
})


def _tokenize(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS and len(t) >= 3]


def _clean_sentence(s: str) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    s = re.sub(r"^(?:READ MORE|WATCH|RELATED|SIGN UP)[:\s].*$", "", s, flags=re.I).strip()
    return s


# Newsletters, live blogs, polls and roundups join a story through one item but
# their leads describe a whole day of news, so they never feed the summary.
DIGEST_TITLE = re.compile(
    r"\b(?:news brief|morning brief|evening brief|newsletter|poll of the day|live chat|live updates|"
    r"live blog|what to know today|the latest:|podcast|roundup|week in review|today's top|daily briefing)\b", re.I)
DIGEST_SENT = re.compile(
    r"(?:in today's (?:issue|edition|newsletter)|programming note|sign up|subscribe|newsletter|"
    r"^(?:we're|we are|i'm|welcome to)\b|filling in for|click here|follow along)", re.I)


def _story_terms(articles: list[dict], k: int = 12) -> set[str]:
    """Terms shared by several member headlines: what the story is about."""
    c: Counter[str] = Counter()
    for a in articles:
        c.update(set(_tokenize(a.get("title") or "")))
    return {t for t, n in c.most_common(k) if n >= 2}


def _sentence_pool(articles: list[dict]) -> list[tuple[str, str, str]]:
    """Return list of (sentence, publisher_name, side) tuples from article summaries."""
    pool: list[tuple[str, str, str]] = []
    seen_norm: set[str] = set()
    for a in articles:
        if DIGEST_TITLE.search(a.get("title") or ""):
            continue
        pub = a.get("name") or a.get("publisher") or a.get("source_id") or "Outlet"
        side = a.get("side") or "unknown"
        text = (a.get("summary") or "").strip()
        if not text:
            continue
        for raw in SENT_SPLIT.split(text):
            sent = _clean_sentence(raw)
            if len(sent) < 35 or len(sent) > 360 or DIGEST_SENT.search(sent):
                continue
            norm = re.sub(r"\W+", "", sent.lower())[:80]
            if norm in seen_norm:
                continue
            seen_norm.add(norm)
            pool.append((sent, pub, side))
    return pool


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def summarize_story(articles: list[dict], lead_title: str = "") -> dict:
    """Produce brief, key_points (<=3), and full summary locally with MMR."""
    pool = _sentence_pool(articles)
    if not pool:
        fallback = lead_title.strip() or (articles[0].get("title", "") if articles else "")
        return {
            "brief": fallback,
            "key_points": [],
            "full_summary": fallback,
        }

    # Document frequencies over sentence pool + titles
    tok_sets: list[set[str]] = [set(_tokenize(s)) for s, _, _ in pool]
    df: Counter[str] = Counter()
    for ts in tok_sets:
        for t in ts:
            df[t] += 1
    n_docs = max(len(pool), 1)
    title_toks = set(_tokenize(lead_title))
    story_toks = _story_terms(articles) | title_toks

    # Relevance to the story dominates; rarity (TF-IDF) only breaks ties, since
    # on its own it rewards off-topic sentences full of unusual words.
    relevance = [len(ts & story_toks) / max(len(story_toks), 1) for ts in tok_sets]
    if any(r > 0 for r in relevance):
        keep = [i for i, r in enumerate(relevance) if r > 0]
        pool = [pool[i] for i in keep]
        tok_sets = [tok_sets[i] for i in keep]
        relevance = [relevance[i] for i in keep]

    scores: list[float] = []
    for (sent, _, _), ts, rel in zip(pool, tok_sets, relevance):
        if not ts:
            scores.append(0.0)
            continue
        tfidf = sum(math.log((n_docs + 1) / (df[t] + 1)) + 1.0 for t in ts) / math.sqrt(len(ts))
        title_overlap = len(ts & title_toks) / max(len(title_toks), 1) if title_toks else 0.0
        num_bonus = 0.1 if re.search(r"\b\d+\b", sent) else 0.0
        scores.append(3.0 * rel + 1.0 * title_overlap + 0.1 * min(tfidf, 4.0) / 4.0 + num_bonus)

    # MMR greedy selection (lambda = 0.7)
    chosen: list[int] = []
    max_k = min(4, len(pool))
    candidates = list(range(len(pool)))
    for _ in range(max_k):
        best_idx, best_val = None, -1e9
        for idx in candidates:
            if idx in chosen:
                continue
            sim = max((_jaccard(tok_sets[idx], tok_sets[c]) for c in chosen), default=0.0)
            val = 0.7 * scores[idx] - 0.3 * sim * (max(scores) if scores else 1.0)
            if val > best_val:
                best_val, best_idx = val, idx
        if best_idx is None:
            break
        chosen.append(best_idx)

    picked = [pool[i] for i in chosen]
    brief = picked[0][0]
    key_points = [f"{sent} ({pub})" for sent, pub, _ in picked[:3]]
    full_parts = []
    for sent, pub, _ in picked:
        if sent.endswith((".", "!", "?")):
            full_parts.append(f"{sent} [{pub}]")
        else:
            full_parts.append(f"{sent}. [{pub}]")
    full_summary = " ".join(full_parts)
    return {
        "brief": brief,
        "key_points": key_points,
        "full_summary": full_summary,
    }


def framing_diff(articles: list[dict], top_k: int = 6) -> dict[str, list[str]]:
    """Compare distinctive terms used by left-side vs right-side outlets in a cluster.

    Uses smoothed log-odds ratio with an informative uniform-plus-corpus prior
    (Monroe, Colaresi, Quinn 2008). Returns empty lists if either side is absent.
    """
    left_counts: Counter[str] = Counter()
    right_counts: Counter[str] = Counter()
    for a in articles:
        side = a.get("side")
        text = f"{a.get('title', '')} {a.get('summary', '')}"
        toks = _tokenize(text)
        if side == "left":
            left_counts.update(toks)
        elif side == "right":
            right_counts.update(toks)

    if not left_counts or not right_counts:
        return {"left": [], "right": []}

    vocab = set(left_counts) | set(right_counts)
    n_l = sum(left_counts.values())
    n_r = sum(right_counts.values())
    alpha = 1.0
    a0 = alpha * len(vocab)

    z_scores: list[tuple[float, str]] = []
    for w in vocab:
        c_l = left_counts[w]
        c_r = right_counts[w]
        if c_l + c_r < 2:
            continue
        p_l = (c_l + alpha) / (n_l + a0 - (c_l + alpha))
        p_r = (c_r + alpha) / (n_r + a0 - (c_r + alpha))
        delta = math.log(max(p_l, 1e-9)) - math.log(max(p_r, 1e-9))
        var = 1.0 / (c_l + alpha) + 1.0 / (c_r + alpha)
        z = delta / math.sqrt(var)
        z_scores.append((z, w))

    left_terms = [w for z, w in sorted(z_scores, key=lambda x: -x[0]) if z > 0.35][:top_k]
    right_terms = [w for z, w in sorted(z_scores, key=lambda x: x[0]) if z < -0.35][:top_k]
    return {"left": left_terms, "right": right_terms}
