#!/usr/bin/env python3
"""Export active JobsRSS jobs (including LLM scores/verdicts/reasons) into a
static JSON snapshot for the GitHub Pages portal under `docs/data/`.

Only public job metadata and sanitized external URLs are exported. No secrets,
environment variables, API keys, or internal service URLs are ever written.
"""
from __future__ import annotations

import argparse
import gzip
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from sqlalchemy import func

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.api.ordering import job_order
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.job import Job
from app.normalization.location_standard import (
    CITIES,
    COUNTRIES,
    city_country,
    city_label,
    country_label,
)
from app.presentation.description_sections import split_description_sections

EARLY_CAREER_GUARD_MODEL = "heuristic-early-career-guard"
BLOCKED_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "postgres", "api", "worker", "frontend"}
BLOCKED_PREFIXES = ("10.", "127.", "192.168.", "198.18.", "172.16.")


def _sanitize_public_url(url: Optional[str]) -> str:
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
    except ValueError:
        return ""
    if parsed.scheme not in {"http", "https"}:
        return ""
    host = (parsed.hostname or "").lower()
    if not host or host in BLOCKED_HOSTS or host.startswith(BLOCKED_PREFIXES):
        return ""
    if "." not in host:
        return ""
    return raw


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _scorer_label(llm_model: Optional[str]) -> Optional[str]:
    if not llm_model:
        return None
    if llm_model == EARLY_CAREER_GUARD_MODEL:
        return EARLY_CAREER_GUARD_MODEL
    return "MiniMax"


def _read_dashboard_version() -> str:
    pkg_path = REPO_ROOT / "frontend" / "package.json"
    if pkg_path.exists():
        try:
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            version = str(data.get("version") or "").strip()
            if version:
                return version
        except (OSError, json.JSONDecodeError):
            pass
    return get_settings().app_version


def _build_location_catalog() -> Dict[str, Any]:
    countries: Dict[str, Dict[str, Any]] = {}
    for c in COUNTRIES:
        aliases = sorted(
            {
                c.name.lower(),
                c.name_zh.lower(),
                *(a.lower() for a in c.aliases),
                *(a.lower() for a in c.iso3),
                *(a.lower() for a in c.iso2),
            }
        )
        countries[c.name] = {
            "label": country_label(c.name),
            "aliases": aliases,
        }

    cities: Dict[str, Dict[str, Any]] = {}
    for c in CITIES:
        aliases = sorted(
            {
                c.name.lower(),
                c.name_zh.lower(),
                *(a.lower() for a in c.aliases),
                *(a.lower() for a in c.codes),
            }
        )
        cities[c.name] = {
            "label": city_label(c.name),
            "country": c.country,
            "aliases": aliases,
        }

    return {"countries": countries, "cities": cities}


def _write_json_gz(path: Path, payload: Any) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    path.write_bytes(gzip.compress(raw, mtime=0, compresslevel=9))


def export_snapshot(output_dir: Path, *, include_closed: bool = False) -> Dict[str, Any]:
    settings = get_settings()
    output_dir.mkdir(parents=1, exist_ok=1)
    db = SessionLocal()
    try:
        query = db.query(Job)
        if not include_closed:
            query = query.filter(Job.status == "active")
        jobs: List[Job] = query.order_by(*job_order("ai_score")).all()

        now = datetime.now(timezone.utc)
        cutoff_24h = now - timedelta(hours=24)

        total_active = len(jobs)
        eligible_for_llm = 0
        eligible_covered = 0
        eligible_guard_rejected = 0
        high_priority_total = 0
        high_priority_covered = 0
        llm_evaluated = 0
        guard_rejected = 0
        strong_fit = 0
        possible_fit = 0
        not_fit_llm = 0
        high_match_rule = 0
        last_24h_new = 0
        last_24h_high = 0
        source_counts_all: Counter = Counter()
        source_counts_24h: Counter = Counter()

        exported_jobs: List[Dict[str, Any]] = []
        descriptions: Dict[str, Dict[str, Any]] = {}

        for job in jobs:
            scorer = _scorer_label(job.llm_model)
            is_eligible = job.match_score >= settings.llm_min_rule_score
            if is_eligible:
                eligible_for_llm += 1
                if job.llm_verdict is not None:
                    eligible_covered += 1
                    if scorer == EARLY_CAREER_GUARD_MODEL:
                        eligible_guard_rejected += 1
            if job.match_score >= 50:
                high_priority_total += 1
                if job.llm_verdict is not None:
                    high_priority_covered += 1

            if job.llm_verdict is not None:
                if scorer == EARLY_CAREER_GUARD_MODEL:
                    guard_rejected += 1
                else:
                    llm_evaluated += 1
                    if job.llm_verdict == "strong_fit":
                        strong_fit += 1
                    elif job.llm_verdict == "possible_fit":
                        possible_fit += 1
                    elif job.llm_verdict == "not_fit":
                        not_fit_llm += 1

            if job.match_score >= 80:
                high_match_rule += 1

            source_counts_all[job.source] += 1
            first_seen = job.first_seen_at
            if first_seen is not None:
                if first_seen.tzinfo is None:
                    first_seen = first_seen.replace(tzinfo=timezone.utc)
                if first_seen >= cutoff_24h:
                    last_24h_new += 1
                    source_counts_24h[job.source] += 1
                    if job.match_score >= 80:
                        last_24h_high += 1

            cities = job.cities
            countries_set = {city_country(c) for c in cities}
            if job.country:
                countries_set.add(job.country)
            countries_set.discard(None)

            exported_jobs.append(
                {
                    "id": job.id,
                    "company": job.company,
                    "title": job.title,
                    "location": job.location,
                    "location_label": job.location_label,
                    "location_category": job.location_category,
                    "country": job.country,
                    "countries": sorted(countries_set),
                    "cities": cities,
                    "source": job.source,
                    "apply_url": _sanitize_public_url(job.apply_url),
                    "source_url": _sanitize_public_url(job.source_url),
                    "posted_at": _iso(job.posted_at),
                    "first_seen_at": _iso(job.first_seen_at),
                    "status": job.status,
                    "match_score": round(float(job.match_score or 0.0), 1),
                    "llm_fit_score": (
                        round(float(job.llm_fit_score), 1)
                        if job.llm_fit_score is not None
                        else None
                    ),
                    "llm_verdict": job.llm_verdict,
                    "llm_role_family": job.llm_role_family,
                    "llm_match_reasons": job.llm_match_reasons or None,
                    "llm_reject_reasons": job.llm_reject_reasons or None,
                    "llm_missing_skills": job.llm_missing_skills or None,
                    "llm_scorer": scorer,
                    "llm_last_evaluated_at": _iso(job.llm_last_evaluated_at),
                }
            )

            raw_desc = (job.description or "").strip()
            if len(raw_desc) > 6000:
                raw_desc = raw_desc[:6000].rstrip() + "\n..."
            sections = [
                {"title": block.title, "lines": block.lines}
                for block in split_description_sections(raw_desc)
                if block.lines
            ]
            if sections:
                descriptions[str(job.id)] = {"sections": sections}
            elif raw_desc:
                descriptions[str(job.id)] = {"description": raw_desc}

        coverage_pct = (
            round(100.0 * eligible_covered / eligible_for_llm, 1)
            if eligible_for_llm > 0
            else 0.0
        )
        high_priority_pct = (
            round(100.0 * high_priority_covered / high_priority_total, 1)
            if high_priority_total > 0
            else 0.0
        )

        meta = {
            "generated_at": now.isoformat(),
            "app_version": _read_dashboard_version(),
            "llm_scorer": "MiniMax",
            "llm_min_rule_score": settings.llm_min_rule_score,
            "counts": {
                "total_active": total_active,
                "eligible_for_llm": eligible_for_llm,
                "eligible_covered": eligible_covered,
                "eligible_guard_rejected": eligible_guard_rejected,
                "eligible_remaining": max(0, eligible_for_llm - eligible_covered),
                "eligible_coverage_pct": coverage_pct,
                "high_priority_total": high_priority_total,
                "high_priority_covered": high_priority_covered,
                "high_priority_coverage_pct": high_priority_pct,
                "llm_evaluated": llm_evaluated,
                "guard_rejected": guard_rejected,
                "total_scored": llm_evaluated + guard_rejected,
                "strong_fit": strong_fit,
                "possible_fit": possible_fit,
                "not_fit_llm": not_fit_llm,
                "high_match_rule": high_match_rule,
                "last_24h_new": last_24h_new,
                "last_24h_high_match": last_24h_high,
            },
            "by_source": [
                {"source": src, "count": cnt}
                for src, cnt in source_counts_all.most_common()
            ],
            "by_source_24h": [
                {"source": src, "count": cnt}
                for src, cnt in source_counts_24h.most_common()
            ],
            "location_catalog": _build_location_catalog(),
        }

        jobs_path = output_dir / "jobs.json.gz"
        desc_path = output_dir / "descriptions.json.gz"
        _write_json_gz(jobs_path, {"meta": meta, "jobs": exported_jobs})
        _write_json_gz(desc_path, descriptions)
        return meta
    finally:
        db.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=REPO_ROOT / "docs" / "data",
        help="Destination directory for jobs.json.gz and descriptions.json.gz.",
    )
    parser.add_argument(
        "--include-closed",
        action="store_const",
        const=1,
        default=0,
        help="Include closed jobs in the exported snapshot.",
    )
    args = parser.parse_args(argv)
    meta = export_snapshot(args.output_dir, include_closed=args.include_closed)
    print(json.dumps(meta["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
