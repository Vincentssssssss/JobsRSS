#!/usr/bin/env python3
"""Export collected jobs to CSV (UTF-8 with BOM, so Excel shows Chinese).

    docker compose run --rm --no-deps -T worker python scripts/export_csv.py > jobs.csv
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal  # noqa: E402
from app.export import export_rows, write_csv  # noqa: E402
from app.models.job import Job  # noqa: E402


def parse_args(argv=None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="-", help="Output file (default: stdout).")
    parser.add_argument("--include-closed", action="store_true", help="Also export closed jobs.")
    parser.add_argument("--min-score", type=float, default=0, help="Only jobs with this relevance or more.")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    with SessionLocal() as db:
        query = db.query(Job)
        if not args.include_closed:
            query = query.filter(Job.status == "active")
        if args.min_score:
            query = query.filter(Job.match_score >= args.min_score)
        rows = export_rows(query.yield_per(2000))
    if args.out == "-":
        sys.stdout.write("\ufeff")
        count = write_csv(rows, sys.stdout)
    else:
        with open(args.out, "w", encoding="utf-8-sig", newline="") as handle:
            count = write_csv(rows, handle)
    by_industry = Counter(row["industry"] for row in rows)
    by_region = Counter(row["region"] for row in rows)
    print(f"exported {count} jobs", file=sys.stderr)
    for label, counter in (("region", by_region), ("industry", by_industry)):
        for key, value in counter.most_common():
            print(f"  {label}: {key}: {value}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
