from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes.sources import list_official_sources
from app.db.session import Base
from app.models.job import Job
from app.official.collectors.catalog import OFFICIAL_COLLECTOR_FACTORIES
from app.official.registry import CATEGORY_LABELS, OFFICIAL_SOURCE_REGISTRY

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def _job(source: str, job_id: str, category: str, *, status="active", seen_days=0) -> Job:
    return Job(
        source=source, source_job_id=job_id, company="ANTA", title="招商总监", location="上海",
        description="d", apply_url="https://e.x", source_url="https://e.x", content_hash=job_id,
        first_seen_at=NOW, last_seen_at=NOW - timedelta(days=seen_days), status=status,
        location_category=category,
    )


def test_official_sources_list_the_registry_with_active_counts():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            _job("official_anta", "1", "confirmed_shanghai"),
            _job("official_anta", "2", "confirmed_shanghai", seen_days=2),
            _job("official_anta", "3", "confirmed_mainland", seen_days=1),
            _job("official_anta", "4", "confirmed_shanghai", status="closed"),
        ])
        db.commit()

        result = list_official_sources(db=db)

    assert result["total"] == len(OFFICIAL_SOURCE_REGISTRY)
    assert result["operational"] == len(OFFICIAL_COLLECTOR_FACTORIES)
    assert result["categories"] == CATEGORY_LABELS
    by_id = {source["source_id"]: source for source in result["sources"]}
    anta = by_id["anta"]
    assert anta["operational"] is True
    assert anta["category"] == "sports_brand"
    assert anta["category_label"] == CATEGORY_LABELS["sports_brand"]
    assert anta["active_jobs"] == 3
    assert anta["active_by_location"] == {"confirmed_shanghai": 2, "confirmed_mainland": 1}
    assert anta["last_seen_at"].replace(tzinfo=timezone.utc) == NOW
    nike = by_id["nike"]
    assert nike["operational"] is ("nike" in OFFICIAL_COLLECTOR_FACTORIES)
    assert nike["active_jobs"] == 0
    assert nike["active_by_location"] == {}
    assert nike["last_seen_at"] is None
