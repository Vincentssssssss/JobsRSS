from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes.jobs import jobs_count, jobs_source_counts, list_jobs
from app.db.session import Base
from app.models.job import Job


def _make_job(
    *,
    source: str,
    source_job_id: str,
    title: str,
    match_score: float,
    llm_fit_score: float | None,
    llm_verdict: str | None,
    status: str = "active",
    location_category: str = "confirmed_shanghai",
) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        source=source,
        source_job_id=source_job_id,
        company="Acme",
        title=title,
        location="上海",
        country="China",
        description="负责电商平台商家运营。",
        apply_url=f"https://example.com/{source_job_id}",
        source_url=f"https://example.com/{source_job_id}",
        posted_at=now,
        updated_at=now,
        first_seen_at=now,
        last_seen_at=now,
        content_hash=f"hash-{source_job_id}",
        match_score=match_score,
        llm_fit_score=llm_fit_score,
        llm_verdict=llm_verdict,
        status=status,
        location_category=location_category,
    )


def test_jobs_source_counts_respects_ai_filters_and_groups_by_source():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                _make_job(
                    source="official_alibaba",
                    source_job_id="a1",
                    title="高级电商运营经理",
                    match_score=90,
                    llm_fit_score=82,
                    llm_verdict="strong_fit",
                ),
                _make_job(
                    source="official_tencent",
                    source_job_id="t1",
                    title="电商运营专家",
                    match_score=88,
                    llm_fit_score=65,
                    llm_verdict="possible_fit",
                ),
                _make_job(
                    source="official_liepin",
                    source_job_id="l1",
                    title="电商客服",
                    match_score=75,
                    llm_fit_score=30,
                    llm_verdict="not_fit",
                ),
                _make_job(
                    source="official_tencent",
                    source_job_id="t-closed",
                    title="电商运营负责人",
                    match_score=92,
                    llm_fit_score=91,
                    llm_verdict="strong_fit",
                    status="closed",
                ),
            ]
        )
        db.commit()

        result = jobs_source_counts(
            db=db,
            min_score=0,
            source=None,
            q="电商",
            location_category=None,
            min_llm_score=60,
            llm_verdict="strong_fit,possible_fit",
            status="active",
            mark=None,
        )

        assert result == {
            "counts": [
                {"source": "official_alibaba", "count": 1},
                {"source": "official_tencent", "count": 1},
            ]
        }


def test_jobs_source_counts_returns_empty_when_llm_verdict_filter_is_invalid():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(
            _make_job(
                source="official_alibaba",
                source_job_id="a2",
                title="招商总监",
                match_score=90,
                llm_fit_score=82,
                llm_verdict="strong_fit",
            )
        )
        db.commit()

        result = jobs_source_counts(
            db=db,
            min_score=0,
            source=None,
            q=None,
            location_category=None,
            min_llm_score=None,
            llm_verdict="foo,bar",
            status="active",
            mark=None,
        )

        assert result == {"counts": []}


def test_category_filter_selects_sources_by_company_category():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for source, job_id in [
            ("official_anta", "an"), ("official_nike", "nk"), ("official_keep", "kp"),
            ("official_alibaba", "al"), ("official_ant_group", "ag"), ("legacy_source", "lg"),
        ]:
            db.add(_make_job(source=source, source_job_id=job_id, title="招商总监", match_score=80,
                             llm_fit_score=None, llm_verdict=None))
        db.commit()

        common = dict(min_score=0, source=None, q=None, location_category=None, min_llm_score=None,
                      llm_verdict=None, status="active", mark=None)

        def ids(category):
            jobs = list_jobs(db=db, limit=100, offset=0, category=category, **common)
            return {job.source_job_id for job in jobs}

        assert ids("sports_brand") == {"an", "nk"}
        assert ids("sports_brand,sports_internet") == {"an", "nk", "kp"}
        assert ids("internet_platform, fintech") == {"al", "ag"}
        assert ids("unknown_category") == set()
        assert ids(None) == {"an", "nk", "kp", "al", "ag", "lg"}
        assert jobs_count(db=db, category="sports_brand", **common) == {"total": 2}
        counts = jobs_source_counts(db=db, category="fintech", **common)
        assert counts == {"counts": [{"source": "official_ant_group", "count": 1}]}


def test_job_output_carries_the_company_category():
    from app.schemas.job import JobOut

    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(_make_job(source="official_anta", source_job_id="an", title="招商总监", match_score=80,
                         llm_fit_score=None, llm_verdict=None))
        db.add(_make_job(source="legacy_source", source_job_id="lg", title="招商经理", match_score=80,
                         llm_fit_score=None, llm_verdict=None))
        db.commit()
        out = {job.source_job_id: JobOut.model_validate(job) for job in db.query(Job).all()}
        assert out["an"].category == "sports_brand"
        assert out["lg"].category in ("", None)
