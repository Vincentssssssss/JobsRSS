"""Run one collector live without a database and summarise what it returns.

    python scripts/probe_source.py anta
    python scripts/probe_source.py --class app.official.collectors.workday:NikeCollector
    python scripts/probe_source.py --all --json-out /tmp/coverage.json
"""

import argparse
import importlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.matching.scorer import score_job  # noqa: E402
from app.official.collectors.catalog import OFFICIAL_COLLECTOR_FACTORIES  # noqa: E402
from app.official.location import classify_official_location  # noqa: E402


def _load(class_path: str):
    module_name, _, class_name = class_path.partition(":")
    return getattr(importlib.import_module(module_name), class_name)()


def probe(collector, samples: int) -> dict:
    started = time.monotonic()
    try:
        jobs = collector.collect()
        error = None
    except Exception as exc:  # report and move on
        jobs, error = [], f"{type(exc).__name__}: {exc}"
    categories = Counter(classify_official_location(job.location).value for job in jobs)
    companies = Counter(job.company for job in jobs)
    scored = sorted(
        jobs,
        key=lambda job: -score_job(job.title, job.description, job.location),
    )
    return {
        "source": collector.meta.source_name,
        "jobs": len(jobs),
        "unique_ids": len({job.source_job_id for job in jobs}),
        "seconds": round(time.monotonic() - started, 1),
        "error": error,
        "location_categories": dict(categories),
        "dated": sum(1 for job in jobs if job.posted_at),
        "top_companies": companies.most_common(8),
        "samples": [f"{job.title} | {job.company} | {job.location}" for job in scored[:samples]],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_ids", nargs="*")
    parser.add_argument("--class", dest="class_path")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--json-out")
    args = parser.parse_args()

    collectors = []
    if args.class_path:
        collectors.append(_load(args.class_path))
    source_ids = list(OFFICIAL_COLLECTOR_FACTORIES) if args.all else args.source_ids
    collectors.extend(OFFICIAL_COLLECTOR_FACTORIES[source_id]() for source_id in source_ids)

    results = []
    for collector in collectors:
        result = probe(collector, args.samples)
        results.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if all(result["error"] is None for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
