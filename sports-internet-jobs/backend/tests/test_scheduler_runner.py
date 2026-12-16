from datetime import datetime, timedelta, timezone

import pytest
from apscheduler.schedulers.background import BackgroundScheduler

from app.core.config import get_settings
from app.official.collectors.catalog import OFFICIAL_COLLECTOR_FACTORIES
from app.scheduler import runner
from app.scheduler.runner import (
    build_scheduler,
    current_source_names,
    enabled_source_ids,
    run_daily_digest_job,
    run_registered_official_collector,
)


def test_scheduler_runs_late_jobs_once_instead_of_skipping_them():
    scheduler = build_scheduler(BackgroundScheduler)
    scheduler.start(paused=True)
    try:
        jobs = scheduler.get_jobs()
        assert jobs
        for job in jobs:
            assert job.misfire_grace_time is None, job.name
            assert job.coalesce is True, job.name
            assert job.max_instances == 1, job.name
    finally:
        scheduler.shutdown(wait=False)


@pytest.fixture
def source_settings(monkeypatch):
    def apply(**env):
        for name in ("ENABLED_SOURCES", "DISABLED_SOURCES", "OFFICIAL_SOURCE_STAGGER_SECONDS"):
            monkeypatch.delenv(name, raising=False)
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()

    apply()
    yield apply
    get_settings.cache_clear()


def _collector_job_ids(scheduler):
    return {job.id for job in scheduler.get_jobs() if job.func is run_registered_official_collector}


def test_every_interval_job_first_runs_at_boot(source_settings):
    source_settings(OFFICIAL_SOURCE_STAGGER_SECONDS="20")
    scheduler = build_scheduler(BackgroundScheduler)
    scheduler.start(paused=True)
    try:
        latest_first_run = datetime.now(timezone.utc) + timedelta(
            seconds=20 * len(OFFICIAL_COLLECTOR_FACTORIES) + 5
        )
        interval_jobs = [
            job for job in scheduler.get_jobs() if job.func is not run_daily_digest_job
        ]
        # LLM rerank and the freshness sweep, plus one job per collector.
        assert len(interval_jobs) == 2 + len(OFFICIAL_COLLECTOR_FACTORIES)
        for job in interval_jobs:
            assert job.next_run_time <= latest_first_run, job.name
        assert _collector_job_ids(scheduler) == {
            f"official_{source_id}" for source_id in OFFICIAL_COLLECTOR_FACTORIES
        }
    finally:
        scheduler.shutdown(wait=False)


def test_collectors_are_staggered(source_settings):
    source_settings(OFFICIAL_SOURCE_STAGGER_SECONDS="60")
    scheduler = build_scheduler(BackgroundScheduler)
    scheduler.start(paused=True)
    try:
        runs = sorted(
            job.next_run_time for job in scheduler.get_jobs()
            if job.func is run_registered_official_collector
        )
        gaps = {round((later - earlier).total_seconds()) for earlier, later in zip(runs, runs[1:])}
        assert gaps == {60}
    finally:
        scheduler.shutdown(wait=False)


def test_disabled_sources_are_not_scheduled(source_settings):
    source_settings(DISABLED_SOURCES="anta, alibaba")
    assert "anta" not in enabled_source_ids()
    assert "alibaba" not in enabled_source_ids()
    assert "tencent" in enabled_source_ids()
    scheduler = build_scheduler(BackgroundScheduler)
    scheduler.start(paused=True)
    try:
        ids = _collector_job_ids(scheduler)
        assert "official_anta" not in ids
        assert "official_alibaba" not in ids
        assert "official_tencent" in ids
    finally:
        scheduler.shutdown(wait=False)


def test_enabled_sources_is_an_allow_list_and_disabled_wins(source_settings):
    source_settings(ENABLED_SOURCES="anta,tencent,unknown")
    assert enabled_source_ids() == [s for s in OFFICIAL_COLLECTOR_FACTORIES if s in {"anta", "tencent"}]

    source_settings(ENABLED_SOURCES="anta,tencent", DISABLED_SOURCES="tencent")
    assert enabled_source_ids() == ["anta"]


def test_freshness_sweep_keeps_enabled_sources_open(monkeypatch, source_settings):
    source_settings(DISABLED_SOURCES="anta")
    calls = {}

    monkeypatch.setattr(runner, "SessionLocal", lambda: type("DB", (), {"close": lambda self: None})())
    monkeypatch.setattr(runner, "close_outdated_rows", lambda db, settings: 0)

    def fake_close(db, settings, enabled_sources):
        calls["enabled"] = set(enabled_sources)
        return 0

    monkeypatch.setattr(runner, "close_stale_rows_from_disabled_sources", fake_close)
    runner.run_freshness_sweep_job()

    assert "official_anta" not in calls["enabled"]
    assert "official_tencent" in calls["enabled"]


def test_worker_applies_schema_before_scheduling_and_retries_while_db_boots(monkeypatch):
    calls = []

    def flaky_init_db():
        calls.append("init_db")
        if calls.count("init_db") < 3:
            raise ConnectionError("database is starting up")

    class FakeScheduler:
        def start(self):
            calls.append("start")

    monkeypatch.setattr(runner, "init_db", flaky_init_db)
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        runner, "close_rows_from_removed_sources_job", lambda: calls.append("close_removed")
    )
    monkeypatch.setattr(runner, "build_scheduler", lambda: FakeScheduler())

    runner.start_scheduler()

    assert calls == ["init_db", "init_db", "init_db", "close_removed", "start"]


class _FlakyCollector:
    def __init__(self, failures):
        self.meta = type("Meta", (), {"source_name": "official_flaky"})()
        self.failures = list(failures)
        self.calls = 0


def _patch_ingest(monkeypatch, collector):
    def fake_ingest(db, target):
        target.calls += 1
        if target.failures:
            raise target.failures.pop(0)
        return type("Stats", (), {"found": 3, "new": 3, "duplicates": 0, "errors": 0})()

    monkeypatch.setattr(runner, "ingest_collector", fake_ingest)
    monkeypatch.setattr(runner, "SessionLocal", lambda: type("DB", (), {"close": lambda self: None, "rollback": lambda self: None})())
    monkeypatch.setattr(runner.time, "sleep", lambda seconds: None)


def test_collector_run_is_retried_once_after_a_network_failure(monkeypatch, caplog):
    import httpx

    collector = _FlakyCollector([httpx.ConnectTimeout("_ssl.c:994: The handshake operation timed out")])
    _patch_ingest(monkeypatch, collector)

    with caplog.at_level("INFO"):
        runner._run_collector(collector)

    assert collector.calls == 2
    assert "collector_run_retry source=official_flaky" in caplog.text
    assert "collector_run source=official_flaky" in caplog.text
    assert "collector_run_failed" not in caplog.text


def test_wrapped_network_failure_is_retried_and_reported_when_it_persists(monkeypatch, caplog):
    import httpx

    def wrapped():
        try:
            raise httpx.ConnectError("Connection reset by peer")
        except httpx.ConnectError as exc:
            try:
                raise RuntimeError("listing request failed") from exc
            except RuntimeError as wrapped_exc:
                return wrapped_exc

    collector = _FlakyCollector([wrapped(), wrapped()])
    _patch_ingest(monkeypatch, collector)

    with caplog.at_level("INFO"):
        runner._run_collector(collector)

    assert collector.calls == 2
    assert "collector_run_failed source=official_flaky" in caplog.text


def test_non_network_collector_errors_are_not_retried(monkeypatch, caplog):
    collector = _FlakyCollector([ValueError("unexpected payload")])
    _patch_ingest(monkeypatch, collector)

    with caplog.at_level("INFO"):
        runner._run_collector(collector)

    assert collector.calls == 1
    assert "collector_run_failed source=official_flaky" in caplog.text


def test_current_source_names_cover_every_collector():
    names = current_source_names()

    assert names == {f"official_{source_id}" for source_id in OFFICIAL_COLLECTOR_FACTORIES}
    assert "official_alibaba" in names
    assert "alibaba" not in names
    assert not any(name.startswith("linkedin") for name in names)
