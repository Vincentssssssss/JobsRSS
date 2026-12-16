from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db import init_db as init_db_module
from app.matching.scorer import score_job
from app.models.job import Job


def _job(source: str, source_job_id: str, company: str, location: str = "上海", **fields) -> Job:
    now = datetime.now(timezone.utc)
    values = dict(
        source=source,
        source_job_id=source_job_id,
        company=company,
        title="招商运营总监",
        location=location,
        country="China",
        description="负责运动品牌商家招商。",
        apply_url=f"https://jobs.example/{source_job_id}",
        source_url=f"https://jobs.example/{source_job_id}",
        first_seen_at=now,
        last_seen_at=now,
        content_hash="hash",
        status="active",
    )
    values.update(fields)
    return Job(**values)


@pytest.fixture
def engine(monkeypatch):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(init_db_module, "engine", engine)
    init_db_module.init_db()
    return engine


def test_init_db_repairs_fixed_company_names_on_existing_rows(engine, monkeypatch):
    monkeypatch.setattr(
        init_db_module, "official_fixed_companies", lambda: {"official_anta": "ANTA Group / 安踏集团"}
    )
    with Session(engine) as db:
        db.add_all(
            [
                _job("official_anta", "an-1", "中国大陆"),
                _job("official_anta", "an-2", "FILA"),
                _job("official_tencent", "tc-1", "Tencent / 腾讯"),
            ]
        )
        db.commit()

    init_db_module.init_db()

    with Session(engine) as db:
        companies = {job.source_job_id: job.company for job in db.query(Job).all()}
    assert companies == {
        "an-1": "ANTA Group / 安踏集团",
        "an-2": "ANTA Group / 安踏集团",
        "tc-1": "Tencent / 腾讯",
    }


def test_init_db_reclassifies_locations_and_rescores_stored_rows(engine):
    with Session(engine) as db:
        db.add_all(
            [
                _job("official_anta", "an-1", "ANTA", location="杭州市余杭区", country="Unknown",
                     location_category="unclassified", match_score=0),
                _job("official_tencent", "tc-1", "Tencent", location="晋江", match_score=99),
            ]
        )
        db.commit()

    init_db_module.init_db()

    with Session(engine) as db:
        rows = {job.source_job_id: job for job in db.query(Job).all()}
        anta, tencent = rows["an-1"], rows["tc-1"]
        assert anta.location_category == "confirmed_yangtze_delta"
        assert anta.location_cities == "|Hangzhou|"
        assert anta.country == "China"
        assert anta.match_score == score_job("招商运营总监", "负责运动品牌商家招商。", "杭州市余杭区", "sports_brand")
        assert tencent.location_category == "confirmed_mainland"
        assert tencent.match_score == score_job("招商运营总监", "负责运动品牌商家招商。", "晋江")
