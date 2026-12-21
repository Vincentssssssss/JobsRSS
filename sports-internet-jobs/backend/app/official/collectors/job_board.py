"""Shared loop for keyword-scoped job boards (猎聘, 智联, 51job, BOSS, LinkedIn).

Each board searches every profile ``job_board_keywords`` entry in every
``job_board_cities`` entry (cities outer, so Shanghai is covered before any cap
or time budget runs out), pages a few times, keeps titles the profile accepts and
de-duplicates by the board's job id.
"""

import logging
import os
import time
from typing import Any, ContextManager, Dict, List, Mapping, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source
from app.profile import get_profile

logger = logging.getLogger(__name__)

REQUEST_DELAY_SECONDS = 1.5
PAGES_PER_QUERY = 3
# Boards throttle bursts ("flag=0", HTTP 5xx); a failed page is retried after
# these pauses, and a board that keeps failing is stopped.
RETRY_DELAYS_SECONDS = (15.0, 45.0)
MAX_CONSECUTIVE_FAILED_QUERIES = 3
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)


class BoardBlocked(Exception):
    """The board refused further requests (rate limit, captcha, expired cookie)."""


def board_queries(city_codes: Mapping[str, str]) -> List[Tuple[str, str, str]]:
    """(keyword, city name, board city code) for every profile keyword and city
    the board has a code for."""
    profile = get_profile()
    queries = []
    for city in profile.job_board_cities:
        code = city_codes.get(city)
        if not code:
            logger.warning("No board city code for %s; skipping it", city)
            continue
        queries.extend((keyword, city, code) for keyword in profile.job_board_keywords)
    return queries


def env_cookie(name: str) -> Optional[str]:
    value = (os.environ.get(name) or "").strip()
    return value or None


def join_parts(*parts: Any, sep: str = " | ") -> str:
    return sep.join(str(part).strip() for part in parts if part and str(part).strip())


def board_row(
    source_job_id: str,
    company: str,
    title: str,
    location: str,
    description: str,
    url: str,
    posted_at: Any,
) -> Dict[str, Any]:
    return {
        "source_job_id": source_job_id,
        "company": company,
        "title": title,
        "location": location,
        "description": description,
        "source_url": url,
        "apply_url": url,
        "posted_at": posted_at,
        "content_hash": OfficialCollectorBase.build_hash(
            source_job_id, title, company, location, description
        ),
        "location_category": classify_official_location(location).value,
    }


class JobBoardCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE
    city_codes: Dict[str, str] = {}
    request_delay_seconds: float = REQUEST_DELAY_SECONDS
    retry_delays_seconds: Tuple[float, ...] = RETRY_DELAYS_SECONDS

    def __init__(self, source_id: str, parser_name: str, method: str = "json") -> None:
        super().__init__(get_official_source(source_id), method=method, parser_name=parser_name)

    def ready(self) -> bool:
        """False when a required cookie or dependency is missing (already logged)."""
        return True

    def queries(self) -> List[Tuple[str, str, str]]:
        return board_queries(self.city_codes)

    def open_session(self) -> ContextManager[Any]:
        settings = get_settings()
        return httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={"User-Agent": BROWSER_USER_AGENT},
            follow_redirects=True,
        )

    def search_page(
        self, session: Any, keyword: str, city_code: str, page: int
    ) -> Tuple[List[Dict[str, Any]], bool]:
        """Rows of one result page (``page`` counts from 0) and whether another
        page exists."""
        raise NotImplementedError

    def fetch_raw(self) -> List[Dict[str, Any]]:
        if not self.ready():
            return []
        settings = get_settings()
        limit = settings.job_board_max_jobs_per_source
        pages = max(1, min(PAGES_PER_QUERY, settings.official_source_max_pages_per_source))
        # One board run must not hold the worker for hours; whatever is
        # collected by then is kept.
        deadline = time.monotonic() + settings.job_board_run_budget_seconds
        rows: List[Dict[str, Any]] = []
        seen: set = set()
        requests_sent = 0
        failed_queries = 0
        with self.open_session() as session:
            for keyword, city, code in self.queries():
                for page in range(pages):
                    if len(rows) >= limit or time.monotonic() > deadline:
                        return rows[:limit]
                    if requests_sent:
                        time.sleep(self.request_delay_seconds)
                    requests_sent += 1
                    try:
                        parsed, has_more = self._search_with_retry(session, keyword, code, page)
                    except BoardBlocked as exc:
                        logger.warning("%s stopped: %s", self.spec.source_id, exc)
                        return rows[:limit]
                    except (httpx.HTTPError, ValueError, KeyError) as exc:
                        logger.warning(
                            "%s search %s/%s page %s failed: %s",
                            self.spec.source_id, keyword, city, page, exc,
                        )
                        if page == 0:
                            failed_queries += 1
                            if failed_queries >= MAX_CONSECUTIVE_FAILED_QUERIES:
                                logger.warning(
                                    "%s stopped after %d failed searches in a row",
                                    self.spec.source_id, failed_queries,
                                )
                                return rows[:limit]
                        break
                    failed_queries = 0
                    relevant = 0
                    for row in parsed:
                        if not self.accepts(row["title"], row["location"]):
                            continue
                        relevant += 1
                        if row["source_job_id"] in seen:
                            continue
                        seen.add(row["source_job_id"])
                        rows.append(row)
                    # Results are ranked by relevance: a page with nothing in
                    # profile means the next one will not have more.
                    if not has_more or not relevant:
                        break
        return rows[:limit]

    def _search_with_retry(
        self, session: Any, keyword: str, city_code: str, page: int
    ) -> Tuple[List[Dict[str, Any]], bool]:
        for delay in self.retry_delays_seconds:
            try:
                return self.search_page(session, keyword, city_code, page)
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                logger.info("%s retrying in %.0fs after: %s", self.spec.source_id, delay, exc)
                time.sleep(delay)
        return self.search_page(session, keyword, city_code, page)
