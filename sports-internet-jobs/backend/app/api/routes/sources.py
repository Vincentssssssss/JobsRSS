from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.job import Job
from app.official.collectors.catalog import OFFICIAL_COLLECTOR_FACTORIES
from app.official.registry import CATEGORY_LABELS, OFFICIAL_SOURCE_REGISTRY

router = APIRouter(prefix="/sources", tags=["sources"])


def _active_counts(db: Session):
    rows = (
        db.query(Job.source, Job.location_category, func.count(Job.id), func.max(Job.last_seen_at))
        .filter(Job.status == "active")
        .group_by(Job.source, Job.location_category)
        .all()
    )
    counts = {}
    for source, category, count, last_seen in rows:
        entry = counts.setdefault(source, {"active": 0, "by_location": {}, "last_seen_at": None})
        entry["active"] += count
        entry["by_location"][category] = count
        if last_seen and (entry["last_seen_at"] is None or last_seen > entry["last_seen_at"]):
            entry["last_seen_at"] = last_seen
    return counts


@router.get("/official")
def list_official_sources(db: Session = Depends(get_db)):
    counts = _active_counts(db)
    sources = []
    for source in OFFICIAL_SOURCE_REGISTRY:
        entry = counts.get(source.source_name, {})
        sources.append(
            {
                "source_id": source.source_id,
                "source_name": source.source_name,
                "company": source.company,
                "category": source.category,
                "category_label": CATEGORY_LABELS.get(source.category, source.category),
                "career_url": source.career_url,
                "scope": source.scope,
                "operational": source.source_id in OFFICIAL_COLLECTOR_FACTORIES,
                "notes": source.notes,
                "active_jobs": entry.get("active", 0),
                "active_by_location": entry.get("by_location", {}),
                "last_seen_at": entry.get("last_seen_at"),
            }
        )
    return {
        "total": len(OFFICIAL_SOURCE_REGISTRY),
        "operational": sum(1 for source in sources if source["operational"]),
        "categories": CATEGORY_LABELS,
        "sources": sources,
    }
