"""前程无忧 51job: the we.51job.com search page, driven in headless Chromium.

The ``/api/job/search-pc`` JSON API sits behind an Aliyun WAF JavaScript
challenge. Plain HTTP clients (even with the browser's cookies) only ever get
the challenge page, so the collector loads the search page in Playwright, lets
the page pass the challenge and reads the page's own API response. The
``pageNum`` URL parameter is ignored, so later pages come from the "next"
button. A browser context stops getting answers after a few dozen searches,
so the collector then starts a fresh one. Playwright is an optional dependency: without it (or without its
Chromium) the collector logs a warning and returns nothing.
"""

import contextlib
import importlib.util
import logging
from typing import Any, Dict, Iterator, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse

from app.official.collectors.job_board import (
    BROWSER_USER_AGENT,
    BoardBlocked,
    JobBoardCollector,
    board_row,
    join_parts,
)

logger = logging.getLogger(__name__)

JOB51_SEARCH_PAGE = "https://we.51job.com/pc/search"
JOB51_API_PATH = "/api/job/search-pc"
JOB51_PAGE_SIZE = 20
JOB51_RESPONSE_TIMEOUT_SECONDS = 20
JOB51_MAX_FAILED_RESETS = 3
JOB51_CITY_CODES = {
    "上海": "020000",
    "杭州": "080200",
    "苏州": "070300",
    "南京": "070200",
    "宁波": "080300",
    "北京": "010000",
    "广州": "030200",
    "深圳": "040000",
}


def job51_search_url(keyword: str, city_code: str) -> str:
    return f"{JOB51_SEARCH_PAGE}?" + urlencode(
        {"keyword": keyword, "searchType": 2, "jobArea": city_code, "sortType": 0}
    )


def parse_job51_jobs(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], int]:
    """Rows from one search-pc response and the reported total."""
    job = (payload.get("resultbody") or {}).get("job") or {}
    items = job.get("items") or []
    rows = []
    for item in items:
        job_id = str(item.get("jobId") or "").strip()
        title = str(item.get("jobName") or "").strip()
        company = str(item.get("fullCompanyName") or item.get("companyName") or "").strip()
        if not job_id or not title or not company:
            continue
        area = item.get("jobAreaLevelDetail") or {}
        location = str(item.get("jobAreaString") or "").strip() or join_parts(
            area.get("cityString") or area.get("provinceString"), area.get("districtString"), sep="·"
        )
        description = join_parts(
            join_parts(
                item.get("provideSalaryString") and f"薪资 {item['provideSalaryString']}",
                item.get("workYearString") and f"经验 {item['workYearString']}",
                item.get("degreeString") and f"学历 {item['degreeString']}",
                item.get("companyIndustryType1Str") or item.get("industryType1Str"),
                item.get("companyTypeString"),
                item.get("companySizeString"),
            ),
            str(item.get("jobDescribe") or "").strip(),
            sep="\n\n",
        )
        url = str(item.get("jobHref") or "").split("?")[0] or f"https://jobs.51job.com/all/{job_id}.html"
        rows.append(
            board_row(
                source_job_id=job_id,
                company=company,
                title=title,
                location=location,
                description=description,
                url=url,
                posted_at=item.get("issueDateString") or item.get("confirmDateString") or None,
            )
        )
    total = int(job.get("totalCount") or job.get("totalcount") or 0)
    return rows, total


def _api_query(url: str) -> Dict[str, str]:
    return {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}


class _BrowserSession:
    """One Chromium page; ``reset`` swaps in a fresh context (new WAF cookies)
    when the current one stops getting results."""

    def __init__(self, browser) -> None:
        self.browser = browser
        self.context = None
        self.page = None
        self.reset()

    def reset(self) -> None:
        if self.context is not None:
            self.context.close()
        self.context = self.browser.new_context(user_agent=BROWSER_USER_AGENT, locale="zh-CN")
        self.page = self.context.new_page()


class Job51Collector(JobBoardCollector):
    city_codes = JOB51_CITY_CODES

    def __init__(self) -> None:
        super().__init__("job51", parser_name="51job-search-pc-browser", method="browser")
        self._failed_resets = 0

    def ready(self) -> bool:
        if importlib.util.find_spec("playwright") is None:
            logger.warning("51job needs Playwright (pip install playwright && playwright install chromium)")
            return False
        return True

    @contextlib.contextmanager
    def open_session(self) -> Iterator[Optional[_BrowserSession]]:
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        self._failed_resets = 0
        with sync_playwright() as playwright:
            try:
                browser = playwright.chromium.launch(headless=True)
            except PlaywrightError as exc:
                logger.warning("51job: cannot start Chromium: %s", exc)
                yield None
                return
            try:
                yield _BrowserSession(browser)
            finally:
                browser.close()

    def search_page(self, session, keyword: str, city_code: str, page: int):
        if session is None:
            raise BoardBlocked("no browser")
        payload = self._load(session, keyword, city_code, page)
        if payload is None and page == 0:
            # After a few dozen searches a context stops getting answers; a fresh
            # one usually works at once. Later pages cannot be resumed this way.
            session.reset()
            payload = self._load(session, keyword, city_code, page)
            if payload is None:
                self._failed_resets += 1
                if self._failed_resets >= JOB51_MAX_FAILED_RESETS:
                    raise BoardBlocked("51job stopped answering searches")
            else:
                self._failed_resets = 0
        if payload is None:
            return [], False
        rows, total = parse_job51_jobs(payload)
        return rows, len(rows) >= JOB51_PAGE_SIZE and (page + 1) * JOB51_PAGE_SIZE < total

    @staticmethod
    def _load(session: _BrowserSession, keyword: str, city_code: str, page: int) -> Optional[Dict[str, Any]]:
        from playwright.sync_api import Error as PlaywrightError

        def is_result(response) -> bool:
            if JOB51_API_PATH not in response.url:
                return False
            query = _api_query(response.url)
            if (query.get("keyword"), query.get("jobArea"), query.get("pageNum")) != (
                keyword, city_code, str(page + 1),
            ):
                return False
            try:
                response.json()  # the WAF challenge comes back as HTML first
            except Exception:
                return False
            return True

        timeout_ms = JOB51_RESPONSE_TIMEOUT_SECONDS * 1000
        try:
            with session.page.expect_response(is_result, timeout=timeout_ms) as info:
                if page == 0:
                    session.page.goto(
                        job51_search_url(keyword, city_code), wait_until="commit", timeout=timeout_ms
                    )
                else:
                    session.page.locator("button.btn-next").first.click(timeout=timeout_ms)
            return info.value.json()
        except PlaywrightError as exc:
            logger.info("51job %s/%s page %s: no result (%s)", keyword, city_code, page, exc)
            return None
