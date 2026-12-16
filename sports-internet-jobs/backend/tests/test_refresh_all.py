from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import Base
from app.models.job import Job
import scripts.refresh_all as refresh_all
from scripts.refresh_all import (
    EARLY_CAREER_GUARD_MODEL,
    count_unscored,
    reset_llm_scores,
)


def _make_job(
    *,
    source_job_id: str,
    llm_fit_score=None,
    llm_verdict=None,
    llm_model=None,
    status: str = "active",
) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        source="official_alibaba",
        source_job_id=source_job_id,
        company="Alibaba",
        title="品类运营总监",
        location="上海",
        country="China",
        description="负责运动鞋服品类规划与商家运营。",
        apply_url=f"https://example.com/{source_job_id}",
        source_url=f"https://example.com/{source_job_id}",
        posted_at=now,
        updated_at=now,
        first_seen_at=now,
        last_seen_at=now,
        content_hash=f"hash-{source_job_id}",
        match_score=60,
        llm_fit_score=llm_fit_score,
        llm_verdict=llm_verdict,
        llm_model=llm_model,
        llm_last_evaluated_at=now if llm_fit_score is not None else None,
        status=status,
        location_category="confirmed_shanghai",
    )


def _session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_reset_llm_scores_clears_active_llm_verdicts_but_keeps_guard_rows():
    db = _session()
    db.add_all(
        [
            _make_job(source_job_id="a", llm_fit_score=88, llm_verdict="strong_fit", llm_model="gpt"),
            _make_job(
                source_job_id="b",
                llm_fit_score=0,
                llm_verdict="not_fit",
                llm_model=EARLY_CAREER_GUARD_MODEL,
            ),
            _make_job(source_job_id="c"),
        ]
    )
    db.commit()

    cleared = reset_llm_scores(db, active_only=True, include_guard=False)

    assert cleared == 1
    scored = db.query(Job).filter(Job.source_job_id == "a").one()
    assert scored.llm_fit_score is None
    assert scored.llm_verdict is None
    assert scored.llm_last_evaluated_at is None
    guarded = db.query(Job).filter(Job.source_job_id == "b").one()
    assert guarded.llm_model == EARLY_CAREER_GUARD_MODEL
    db.close()


def test_reset_llm_scores_can_include_guard_rows_and_closed_jobs():
    db = _session()
    db.add_all(
        [
            _make_job(
                source_job_id="a",
                llm_fit_score=0,
                llm_verdict="not_fit",
                llm_model=EARLY_CAREER_GUARD_MODEL,
            ),
            _make_job(
                source_job_id="b",
                llm_fit_score=71,
                llm_verdict="possible_fit",
                llm_model="gpt",
                status="closed",
            ),
        ]
    )
    db.commit()

    cleared = reset_llm_scores(db, active_only=False, include_guard=True)

    assert cleared == 2
    assert db.query(Job).filter(Job.llm_verdict.is_not(None)).count() == 0
    db.close()


def test_count_unscored_respects_rule_score_floor_and_status():
    db = _session()
    low_score = _make_job(source_job_id="low")
    low_score.match_score = 5
    closed = _make_job(source_job_id="closed", status="closed")
    scored = _make_job(source_job_id="scored", llm_fit_score=70, llm_verdict="possible_fit")
    orphaned = _make_job(source_job_id="orphaned", llm_fit_score=24)
    db.add_all([_make_job(source_job_id="open"), low_score, closed, scored, orphaned])
    db.commit()

    class _Settings:
        llm_min_rule_score = 20

    assert count_unscored(db, _Settings()) == 2
    db.close()


def _record_main(monkeypatch, calls):
    monkeypatch.setattr(refresh_all, "init_db_with_retry", lambda: calls.append("init_db"))
    monkeypatch.setattr(
        refresh_all,
        "collect_everything",
        lambda source_ids, workers: calls.append(f"collect:{','.join(source_ids)}:{workers}"),
    )
    monkeypatch.setattr(refresh_all, "close_dead_postings", lambda: calls.append("cleanup"))
    monkeypatch.setattr(refresh_all, "create_llm_client", lambda settings: object())
    monkeypatch.setattr(
        refresh_all,
        "rescore_everything",
        lambda settings, max_passes: calls.append("rescore") or refresh_all.RescoreTotals(),
    )


def test_main_closes_dead_postings_after_collecting_and_before_rescoring(monkeypatch):
    calls = []
    _record_main(monkeypatch, calls)

    assert refresh_all.main([]) == 0
    assert calls == ["init_db", "collect::4", "cleanup", "rescore"]


def test_main_passes_sources_and_workers_to_the_collectors(monkeypatch):
    calls = []
    _record_main(monkeypatch, calls)

    assert refresh_all.main(["--sources", " anta, tencent ,", "--workers", "2", "--skip-rescore"]) == 0
    assert calls == ["init_db", "collect:anta,tencent:2", "cleanup"]


def test_skip_collect_still_closes_dead_postings(monkeypatch):
    calls = []
    _record_main(monkeypatch, calls)

    assert refresh_all.main(["--skip-collect", "--skip-rescore"]) == 0
    assert calls == ["init_db", "cleanup"]


def test_main_fails_without_an_llm_client(monkeypatch):
    calls = []
    _record_main(monkeypatch, calls)
    monkeypatch.setattr(refresh_all, "create_llm_client", lambda settings: None)

    assert refresh_all.main(["--skip-collect"]) == 1
    assert "rescore" not in calls


def test_linkedin_flag_is_gone():
    with pytest.raises(SystemExit):
        refresh_all.parse_args(["--linkedin-verify-max", "200"])


@pytest.fixture
def collected(monkeypatch):
    ran = []
    monkeypatch.setattr(refresh_all, "run_registered_official_collector", ran.append)
    for name in ("ENABLED_SOURCES", "DISABLED_SOURCES", "OFFICIAL_SOURCES_ENABLED"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    yield ran
    get_settings.cache_clear()


def test_collect_everything_runs_only_the_requested_sources(collected):
    refresh_all.collect_everything(["anta", "tencent"], workers=2)
    assert sorted(collected) == ["anta", "tencent"]


def test_collect_everything_defaults_to_the_enabled_sources(collected, monkeypatch):
    monkeypatch.setenv("DISABLED_SOURCES", "anta")
    get_settings.cache_clear()

    refresh_all.collect_everything(None, workers=0)

    assert "anta" not in collected
    assert sorted(collected) == sorted(refresh_all.enabled_source_ids())
    assert "tencent" in collected


def test_collect_everything_respects_the_official_sources_switch(collected, monkeypatch):
    monkeypatch.setenv("OFFICIAL_SOURCES_ENABLED", "false")
    get_settings.cache_clear()

    refresh_all.collect_everything(["anta"], workers=1)

    assert collected == []


def test_close_dead_postings_closes_removed_sources_then_sweeps(monkeypatch):
    calls = []
    monkeypatch.setattr(refresh_all, "close_rows_from_removed_sources_job", lambda: calls.append("removed"))
    monkeypatch.setattr(refresh_all, "run_freshness_sweep_job", lambda: calls.append("sweep"))

    refresh_all.close_dead_postings()

    assert calls == ["removed", "sweep"]
