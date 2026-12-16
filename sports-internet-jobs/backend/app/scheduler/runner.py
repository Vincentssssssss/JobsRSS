import logging
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Set, Type

import httpx
from apscheduler.schedulers.base import BaseScheduler
from apscheduler.schedulers.blocking import BlockingScheduler

from app.collectors.base import BaseCollector
from app.core.config import get_settings
from app.db.init_db import init_db
from app.db.session import SessionLocal
from app.matching.llm_reranker import run_llm_rerank
from app.notifications.daily_digest import send_daily_digest
from app.official.collectors.catalog import (
    OFFICIAL_COLLECTOR_FACTORIES,
    create_official_collector,
)
from app.pipeline import (
    close_outdated_rows,
    close_rows_from_removed_sources,
    close_stale_rows_from_disabled_sources,
    ingest_collector,
)

logger = logging.getLogger(__name__)

# A dropped connection or TLS handshake timeout otherwise loses a source until
# its next interval. Retrying here rather than in each collector's httpx client
# keeps env proxy support, which a custom retrying transport disables.
COLLECTOR_RUN_ATTEMPTS = 2
COLLECTOR_RETRY_DELAY_SECONDS = 15.0


def _is_network_error(exc: BaseException) -> bool:
    seen = set()
    current: Optional[BaseException] = exc
    while current is not None and id(current) not in seen:
        if isinstance(current, httpx.TransportError):
            return True
        seen.add(id(current))
        current = current.__cause__ or current.__context__
    return False


def _run_collector(collector: BaseCollector) -> None:
    source = collector.meta.source_name
    db = SessionLocal()
    try:
        for attempt in range(1, COLLECTOR_RUN_ATTEMPTS + 1):
            start = datetime.now(timezone.utc)
            try:
                stats = ingest_collector(db, collector)
            except Exception as exc:
                db.rollback()
                if attempt < COLLECTOR_RUN_ATTEMPTS and _is_network_error(exc):
                    logger.warning(
                        "collector_run_retry source=%s attempt=%d/%d error=%s: %s",
                        source,
                        attempt,
                        COLLECTOR_RUN_ATTEMPTS,
                        type(exc).__name__,
                        exc,
                    )
                    time.sleep(COLLECTOR_RETRY_DELAY_SECONDS)
                    continue
                logger.exception("collector_run_failed source=%s", source)
                return
            end = datetime.now(timezone.utc)
            logger.info(
                "collector_run source=%s start=%s end=%s found=%d new=%d duplicates=%d errors=%d",
                source,
                start.isoformat(),
                end.isoformat(),
                stats.found,
                stats.new,
                stats.duplicates,
                stats.errors,
            )
            return
    finally:
        db.close()


def enabled_source_ids() -> List[str]:
    """Operational sources minus DISABLED_SOURCES (or only ENABLED_SOURCES when set)."""
    settings = get_settings()
    only = set(settings.csv_items(settings.enabled_sources))
    disabled = set(settings.csv_items(settings.disabled_sources))
    return [
        source_id
        for source_id in OFFICIAL_COLLECTOR_FACTORIES
        if (not only or source_id in only) and source_id not in disabled
    ]


def run_registered_official_collector(source_id: str) -> None:
    settings = get_settings()
    collector = create_official_collector(source_id)
    if not settings.official_sources_enabled:
        logger.info(
            "collector_skipped source=%s reason=official_sources_disabled",
            collector.meta.source_name,
        )
        return
    _run_collector(collector)


def run_daily_digest_job() -> None:
    settings = get_settings()
    if not settings.digest_email_enabled:
        logger.info("digest_skipped reason=disabled")
        return
    db = SessionLocal()
    try:
        sent = send_daily_digest(db)
        logger.info("digest_run sent=%s", sent)
    except Exception:
        logger.exception("digest_run_failed")
    finally:
        db.close()


def run_llm_rerank_job() -> None:
    settings = get_settings()
    if not settings.llm_rerank_enabled:
        logger.info("llm_rerank_skipped reason=disabled")
        return
    db = SessionLocal()
    try:
        stats = run_llm_rerank(db, settings=settings)
        logger.info(
            "llm_rerank_run scanned=%d updated=%d failed=%d provider=%s model=%s",
            stats.scanned,
            stats.updated,
            stats.failed,
            settings.llm_provider,
            settings.llm_model,
        )
    except Exception:
        logger.exception("llm_rerank_failed")
    finally:
        db.close()


def run_freshness_sweep_job() -> None:
    settings = get_settings()
    db = SessionLocal()
    try:
        outdated = close_outdated_rows(db, settings)
        disabled_source_stale = close_stale_rows_from_disabled_sources(
            db, settings, enabled_sources=[f"official_{source_id}" for source_id in enabled_source_ids()]
        )
        logger.info(
            "freshness_sweep outdated_closed=%d disabled_source_stale_closed=%d",
            outdated,
            disabled_source_stale,
        )
    except Exception:
        logger.exception("freshness_sweep_failed")
    finally:
        db.close()


def current_source_names() -> Set[str]:
    return {f"official_{source_id}" for source_id in OFFICIAL_COLLECTOR_FACTORIES}


def close_rows_from_removed_sources_job() -> None:
    db = SessionLocal()
    try:
        closed = close_rows_from_removed_sources(db, current_source_names())
        logger.info("removed_source_rows_closed count=%d", closed)
    except Exception:
        logger.exception("removed_source_rows_close_failed")
    finally:
        db.close()


# A slow boot or a laptop waking from sleep starts jobs after their scheduled
# time. APScheduler's default 1-second grace would skip those runs and wait a
# full interval; coalesce runs them once instead.
SCHEDULER_JOB_DEFAULTS = {"misfire_grace_time": None, "coalesce": True, "max_instances": 1}
FRESHNESS_SWEEP_INTERVAL_MINUTES = 60


def build_scheduler(scheduler_class: Type[BaseScheduler] = BlockingScheduler) -> BaseScheduler:
    settings = get_settings()
    scheduler = scheduler_class(timezone="UTC", job_defaults=SCHEDULER_JOB_DEFAULTS)
    now = datetime.now(timezone.utc)
    for job, minutes in (
        (run_llm_rerank_job, settings.llm_rerank_interval_minutes),
        (run_freshness_sweep_job, FRESHNESS_SWEEP_INTERVAL_MINUTES),
    ):
        scheduler.add_job(job, trigger="interval", minutes=minutes, next_run_time=now)
    scheduler.add_job(
        run_daily_digest_job,
        trigger="cron",
        hour=settings.scheduler_digest_hour_utc,
        minute=settings.scheduler_digest_minute_utc,
    )
    for index, source_id in enumerate(enabled_source_ids()):
        scheduler.add_job(
            run_registered_official_collector,
            trigger="interval",
            args=[source_id],
            id=f"official_{source_id}",
            minutes=settings.official_source_interval_minutes,
            next_run_time=now + timedelta(seconds=index * settings.official_source_stagger_seconds),
        )
    return scheduler


def init_db_with_retry(attempts: int = 10, delay_seconds: float = 3.0) -> None:
    for attempt in range(1, attempts + 1):
        try:
            init_db()
            return
        except Exception:
            if attempt >= attempts:
                raise
            logger.warning("init_db_retry attempt=%d/%d", attempt, attempts, exc_info=True)
            time.sleep(delay_seconds)


def start_scheduler() -> None:
    # The worker is usually recreated without the api, and every job selects
    # columns that only init_db adds, so it must apply schema changes itself.
    init_db_with_retry()
    close_rows_from_removed_sources_job()
    build_scheduler().start()
