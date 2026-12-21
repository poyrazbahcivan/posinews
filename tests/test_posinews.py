"""Unit and integration tests for PosiNews v2 backend, ML, summaries, API, and C engine."""
from __future__ import annotations

import ctypes
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from posinews.api import app
from posinews.feeds import SOURCES
from posinews.ingest import article_id, canonical_url
from posinews.matching import compatible, terms
from posinews.ml.analyze import Analyzer
from posinews.ml.calm import candidate
from posinews.summarize import framing_diff, summarize_story
from training.student import hash_features_py

ROOT = Path(__file__).resolve().parents[1]


def test_feeds_registry_39_outlets():
    assert len(SOURCES) == 39
    ids = [s.id for s in SOURCES]
    assert len(ids) == len(set(ids))


def test_canonical_url_and_id():
    u1 = "https://example.com/news/story?utm_source=x&fbclid=123#top"
    u2 = "https://example.com/news/story"
    assert canonical_url(u1) == canonical_url(u2)
    assert article_id(u1) == article_id(u2)


def test_matching_guards():
    a = terms("NASA launches new Mars rover mission")
    b = terms("NASA Mars rover lands successfully")
    c = terms("Apple unveils new laptop processor")
    assert compatible(a, b, 0.65)
    assert not compatible(a, c, 0.65)
    assert compatible(a, c, 0.85)


def test_calm_headline_rules():
    assert candidate("BREAKING: Lawmakers slam the new budget bill") == "Lawmakers criticize the new budget bill"
    assert candidate("Local library adds evening tutoring") is None
    # Never alter quoted speech verbs
    quoted = 'Reporter says "he slams the plan"'
    assert candidate(quoted) is None


def test_extractive_summary_and_framing():
    arts = [
        {"name": "Outlet A", "side": "left", "title": "Senate debates climate bill subsidies",
         "summary": "The Senate opened debate on renewable energy tax credits worth $12 billion over ten years. Supporters argue clean manufacturing jobs will expand across rural counties."},
        {"name": "Outlet B", "side": "right", "title": "Senate debates climate bill costs",
         "summary": "Opponents warned the $12 billion renewable energy subsidy package increases federal deficits and energy compliance costs for small factories."},
    ]
    s = summarize_story(arts, lead_title="Senate debates climate bill")
    assert s["brief"]
    assert 1 <= len(s["key_points"]) <= 3
    assert "Outlet" in s["full_summary"]
    fr = framing_diff(arts)
    assert isinstance(fr["left"], list) and isinstance(fr["right"], list)


def test_api_endpoints():
    client = TestClient(app)
    r = client.get("/v1/stats")
    assert r.status_code == 200
    data = r.json()
    assert data["totals"]["articles"] > 100
    assert data["totals"]["sources"] == 39

    r = client.get("/v1/sources")
    assert r.status_code == 200
    assert len(r.json()) == 39

    r = client.get("/v1/stories?mode=balanced&limit=5")
    assert r.status_code == 200
    stories = r.json()
    assert len(stories) > 0

    sid = stories[0]["id"]
    rs = client.get(f"/v1/story/{sid}")
    assert rs.status_code == 200
    st = rs.json()
    assert "brief" in st and "key_points" in st and "framing" in st

    assert client.get("/digest.xml").status_code == 200
    assert "rss" in client.get("/digest.xml").text.lower()
    assert client.get("/digest.html").status_code == 200
    assert client.get("/digest.txt").status_code == 200
    assert client.get("/openapi.json").status_code == 200

    ra = client.post("/v1/analyze", json={"text": "Scientists deploy solar microgrids bringing clean power to rural clinics"})
    assert ra.status_code == 200
    assert "tone_p" in ra.json() and "tone_uncertainty" in ra.json()

    rsu = client.post("/v1/suitability", json={"text": "BREAKING: Outrage explodes over reckless disaster"})
    assert rsu.status_code == 200
    assert 0 <= rsu.json()["suitability_score"] <= 100
    assert rsu.json()["tier"] in ("high_suitability", "standard", "caution", "avoid_sensitivity")


def test_api_security_headers_and_host():
    client = TestClient(app)
    r = client.get("/")
    assert r.status_code == 200
    assert "Content-Security-Policy" in r.headers
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("Referrer-Policy") == "no-referrer"
    bad = TestClient(app, base_url="http://evil.example").get("/v1/stats")
    assert bad.status_code == 400
    pub = TestClient(app, base_url="https://posi.poyraz.us")
    assert pub.get("/healthz").status_code == 200
    assert pub.get("/healthz").json()["ok"] is True
    assert pub.get("/v1/stats").status_code == 200
    # Public proxied traffic cannot burn nucleus CPU on server-side ML endpoints
    assert pub.post("/v1/analyze", json={"text": "test"}, headers={"CF-Connecting-IP": "1.2.3.4"}).status_code == 403
    assert pub.post("/v1/suitability", json={"text": "test"}, headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 403
    # Valid API key overrides the public block
    import os
    os.environ["POSINEWS_API_KEY"] = "unit-test-secret-key"
    try:
        r_key = pub.post(
            "/v1/suitability",
            json={"text": "Scientists expand solar microgrids"},
            headers={"CF-Connecting-IP": "1.2.3.4", "X-API-Key": "unit-test-secret-key"},
        )
        assert r_key.status_code == 200
    finally:
        os.environ.pop("POSINEWS_API_KEY", None)
    # Static WASM/ONNX assets get edge caching header
    r_wasm = client.get("/assets/student.wasm")
    assert r_wasm.status_code == 200
    assert r_wasm.headers.get("Cache-Control") == "public, max-age=604800"


def test_engine_c_and_student_parity():
    manifest_p = ROOT / "models/MANIFEST.json"
    assert manifest_p.exists()
    eng_report = json.loads((ROOT / "reports/engine.json").read_text())
    assert eng_report["overflow_proof"]["worst_case_abs_acc"] < eng_report["overflow_proof"]["int32_max"]
    assert eng_report["student_parity_c_vs_py"]["max_abs_logit_diff"] < 1e-4
    assert eng_report["student_parity_wasm_vs_py"]["max_abs_logit_diff"] < 1e-4
    for head, p in eng_report["parity"].items():
        assert p["agreement"] >= 0.99, f"Head {head} agreement dropped: {p}"

    # Quick live ctypes check on student.so
    slib = ctypes.CDLL(str(ROOT / "engine/build/student.so"))
    slib.pn_student_output.restype = ctypes.POINTER(ctypes.c_float)
    slib.pn_student_init()
    sample = b"Clean energy researchers reduce battery costs by 40 percent"
    slib.pn_student_run(sample, len(sample))
    out = np.ctypeslib.as_array(slib.pn_student_output(), shape=(slib.pn_student_output_size(),))
    assert np.all(np.isfinite(out))
    assert len(hash_features_py(sample.decode())) > 0
