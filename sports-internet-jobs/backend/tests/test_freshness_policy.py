from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.collectors.base import BaseCollector, CollectorMeta
from app.core.config import Settings, get_settings
from app.db.session import Base
from app.models.job import Job
from app.pipeline import (
    close_outdated_rows,
    close_stale_rows_from_disabled_sources,
    ingest_collector,
)
from app.schemas.job import UnifiedJob

NOW = datetime.now(timezone.utc)


class StubOfficialCollector(BaseCollector):
    meta = CollectorMeta(
        source_name="official_acme",
        source_type="company_site",
        collection_method="test",
        polling_interval_minutes=360,
    )

    def __init__(self, *jobs: UnifiedJob) -> None:
        self.jobs = list(jobs)

    def fetch_raw(self):
        return []

    def normalize(self, raw):
        raise NotImplementedError

    def collect(self):
        return self.jobs


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture()
def age_limits(monkeypatch):
    monkeypatch.setenv("JOB_MAX_AGE_DAYS", "60")
    monkeypatch.setenv("JOB_MAX_AGE_UNDATED_DAYS", "90")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _settings(**overrides) -> Settings:
    values = {"job_max_age_days": 60, "job_max_age_undated_days": 90, **overrides}
    return Settings(_env_file=None, **values)


def _row(source_job_id: str, *, source="official_acme", posted_days=None, first_seen_days=5,
         last_seen_days=0, status="active") -> Job:
    return Job(
        source=source,
        source_job_id=source_job_id,
        company=f"Company {source_job_id}",
        title=f"招商运营总监 {source_job_id}",
        location="上海",
        country="China",
        description="负责运动品牌商家招商与运营。",
        apply_url=f"https://jobs.acme.example/{source_job_id}",
        source_url=f"https://jobs.acme.example/{source_job_id}",
        posted_at=None if posted_days is None else NOW - timedelta(days=posted_days),
        updated_at=NOW,
        first_seen_at=NOW - timedelta(days=first_seen_days),
        last_seen_at=NOW - timedelta(days=last_seen_days),
        content_hash=source_job_id,
        match_score=70,
        status=status,
        location_category="confirmed_shanghai",
    )


def _incoming(source_job_id: str, posted_days) -> UnifiedJob:
    return UnifiedJob(
        source="official_acme",
        source_job_id=source_job_id,
        company=f"Company {source_job_id}",
        title=f"招商运营总监 {source_job_id}",
        location="上海",
        country="China",
        description="负责运动品牌商家招商与运营。",
        apply_url=f"https://jobs.acme.example/{source_job_id}",
        source_url=f"https://jobs.acme.example/{source_job_id}",
        posted_at=None if posted_days is None else NOW - timedelta(days=posted_days),
        updated_at=NOW,
        first_seen_at=NOW,
        last_seen_at=NOW,
        content_hash=source_job_id,
        location_category="confirmed_shanghai",
    )


def _statuses(db: Session) -> dict:
    db.expire_all()
    return {job.source_job_id: job.status for job in db.query(Job).all()}


def test_sweep_closes_rows_past_max_age_even_when_recently_seen(db):
    db.add_all(
        [
            _row("old-dated", posted_days=75, first_seen_days=75, last_seen_days=0),
            _row("fresh-dated", posted_days=20, first_seen_days=100, last_seen_days=0),
            _row("old-undated", posted_days=None, first_seen_days=95, last_seen_days=0),
            _row("young-undated", posted_days=None, first_seen_days=70, last_seen_days=0),
            _row("already-closed", posted_days=300, status="closed"),
        ]
    )
    db.commit()

    closed = close_outdated_rows(db, _settings(), now=NOW)

    assert closed == 2
    assert _statuses(db) == {
        "old-dated": "closed",
        "fresh-dated": "active",
        "old-undated": "closed",
        "young-undated": "active",
        "already-closed": "closed",
    }


def test_zero_disables_each_max_age_rule(db):
    db.add_all(
        [
            _row("old-dated", posted_days=400),
            _row("old-undated", posted_days=None, first_seen_days=400),
        ]
    )
    db.commit()

    closed = close_outdated_rows(
        db, _settings(job_max_age_days=0, job_max_age_undated_days=0), now=NOW
    )

    assert closed == 0
    assert set(_statuses(db).values()) == {"active"}


def test_ingest_does_not_reopen_or_insert_outdated_postings(db, age_limits):
    existing = _row("old-dated", posted_days=75, first_seen_days=75, last_seen_days=1)
    existing.status = "closed"
    db.add(existing)
    db.commit()

    ingest_collector(
        db,
        StubOfficialCollector(
            _incoming("old-dated", posted_days=75),
            _incoming("new-but-old", posted_days=120),
            _incoming("new-and-fresh", posted_days=3),
        ),
    )

    assert _statuses(db) == {
        "old-dated": "closed",
        "new-but-old": "closed",
        "new-and-fresh": "active",
    }


def test_reposted_job_with_a_fresh_date_comes_back(db, age_limits):
    existing = _row("reposted", posted_days=75, first_seen_days=75, last_seen_days=1)
    existing.status = "closed"
    db.add(existing)
    db.commit()

    ingest_collector(db, StubOfficialCollector(_incoming("reposted", posted_days=2)))

    assert _statuses(db) == {"reposted": "active"}


def test_undated_row_keeps_its_first_seen_age_across_sightings(db, age_limits):
    db.add(_row("evergreen", posted_days=None, first_seen_days=95, last_seen_days=0))
    db.commit()

    ingest_collector(db, StubOfficialCollector(_incoming("evergreen", posted_days=None)))

    assert _statuses(db) == {"evergreen": "closed"}


def test_sweep_closes_stale_rows_of_sources_that_are_not_enabled(db):
    db.add_all(
        [
            _row("disabled-stale", source="official_nike", posted_days=None, last_seen_days=30),
            _row("disabled-recent", source="official_nike", posted_days=None, last_seen_days=10),
            _row("removed-stale", source="official_retired", posted_days=None, last_seen_days=25),
            _row("enabled-stale", posted_days=None, last_seen_days=40),
        ]
    )
    db.commit()

    closed = close_stale_rows_from_disabled_sources(
        db, _settings(official_source_stale_after_days=21), now=NOW, enabled_sources=["official_acme"]
    )

    assert closed == 2
    assert _statuses(db) == {
        "disabled-stale": "closed",
        "disabled-recent": "active",
        "removed-stale": "closed",
        "enabled-stale": "active",
    }


def test_stale_window_follows_the_official_setting(db):
    db.add(_row("seen-8-days-ago", source="official_nike", posted_days=None, last_seen_days=8))
    db.commit()

    close_stale_rows_from_disabled_sources(
        db, _settings(official_source_stale_after_days=14), now=NOW, enabled_sources=["official_acme"]
    )
    assert _statuses(db) == {"seen-8-days-ago": "active"}

    close_stale_rows_from_disabled_sources(
        db, _settings(official_source_stale_after_days=7), now=NOW, enabled_sources=["official_acme"]
    )
    assert _statuses(db) == {"seen-8-days-ago": "closed"}


def test_turning_official_sources_off_applies_the_stale_window_to_every_source(db):
    db.add_all(
        [
            _row("official-stale", posted_days=None, last_seen_days=40),
            _row("official-recent", posted_days=None, last_seen_days=10),
        ]
    )
    db.commit()

    close_stale_rows_from_disabled_sources(
        db, _settings(official_sources_enabled=False), now=NOW, enabled_sources=["official_acme"]
    )

    assert _statuses(db) == {"official-stale": "closed", "official-recent": "active"}


def test_ingest_closes_rows_the_source_stopped_listing(db):
    db.add_all(
        [
            _row("gone", posted_days=None, last_seen_days=30),
            _row("recent", posted_days=None, last_seen_days=3),
        ]
    )
    db.commit()

    ingest_collector(db, StubOfficialCollector(_incoming("listed", posted_days=1)))

    assert _statuses(db) == {"gone": "closed", "recent": "active", "listed": "active"}


def test_ingest_skips_excluded_locations(db):
    hong_kong = _incoming("hk", posted_days=1)
    hong_kong.location = "Hong Kong"
    hong_kong.location_category = "excluded"

    stats = ingest_collector(db, StubOfficialCollector(hong_kong, _incoming("sh", posted_days=1)))

    assert stats.found == 2
    assert _statuses(db) == {"sh": "active"}
