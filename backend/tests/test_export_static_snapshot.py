import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

import export_static_snapshot as exporter


def test_sanitize_public_url_allows_external_https():
    assert exporter._sanitize_public_url("https://careers.google.com/jobs/123") == (
        "https://careers.google.com/jobs/123"
    )
    assert exporter._sanitize_public_url("http://example.com/apply") == (
        "http://example.com/apply"
    )


def test_sanitize_public_url_blocks_internal_and_non_http():
    assert exporter._sanitize_public_url("http://localhost:8000/jobs/1") == ""
    assert exporter._sanitize_public_url("http://127.0.0.1:8000/jobs/1") == ""
    assert exporter._sanitize_public_url("http://postgres:5432/jobsrss") == ""
    assert exporter._sanitize_public_url("http://api:8000/jobs") == ""
    assert exporter._sanitize_public_url("http://198.18.128.27/jobs") == ""
    assert exporter._sanitize_public_url("javascript:alert(1)") == ""
    assert exporter._sanitize_public_url("") == ""


def test_scorer_label_does_not_leak_raw_model_secret():
    assert exporter._scorer_label(None) is None
    assert exporter._scorer_label("") is None
    assert (
        exporter._scorer_label("heuristic-early-career-guard")
        == "heuristic-early-career-guard"
    )
    assert exporter._scorer_label("MiniMax-M2.5-secret-model") == "MiniMax"


def test_location_catalog_contains_expected_aliases():
    catalog = exporter._build_location_catalog()
    assert "China" in catalog["countries"]
    assert "中国" in catalog["countries"]["China"]["aliases"]
    assert "Shanghai" in catalog["cities"]
    assert "上海" in catalog["cities"]["Shanghai"]["aliases"]
    assert "sh" in catalog["cities"]["Shanghai"]["aliases"]
    assert catalog["cities"]["Shanghai"]["country"] == "China"


def test_write_json_gz_roundtrip(tmp_path):
    import gzip
    import json

    path = tmp_path / "sample.json.gz"
    payload = {"ok": 1, "items": [{"id": 1}]}
    exporter._write_json_gz(path, payload)
    assert path.exists()
    restored = json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
    assert restored == payload
