"""拼多多 PDD / Temu social recruitment (careers.pddglobalhr.com), driven in headless Chromium.

Every list and detail call needs a fresh "anti_content" token from PDD's
risk-control SDK (webpack module 81751 on the page), so plain HTTP is refused
(errorCode 400023). The collector loads the portal once per browser context,
mints a token in the page for each call and posts from the page itself.

The portal allows roughly ten calls per browser context before it demands a
captcha (errorCode 54001), so contexts are rotated proactively. With only ~700
social roles, sweeping the list at 50 per page (~15 calls) costs fewer calls
than one search per profile keyword and misses nothing, so the list is swept
and filtered by title here.

The list rows carry title, city, category and update date only. Set
PDD_DETAIL_LIMIT to fetch descriptions for up to that many matching roles
(one token-protected call each)."""

import contextlib
import json
import logging
import os
import time
from typing import Any, Dict, Iterator, List, Optional

from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

logger = logging.getLogger(__name__)

PDD_ROOT = "https://careers.pddglobalhr.com"
PDD_PORTAL_URL = f"{PDD_ROOT}/jobs"
PDD_COMPANY = "PDD / 拼多多 (Temu)"
# Larger pages (100+) are answered with the captcha demand straight away.
PDD_PAGE_SIZE = 50
PDD_CALLS_PER_CONTEXT = 8
PDD_MAX_CONTEXTS = 12
PDD_CALL_PAUSE_SECONDS = 1.0
PDD_OK = 1000000
PDD_BLOCKED = {54001, 400023}
PDD_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
)

_SIGNED_POST_JS = """
async ({path, body}) => {
  if (!window.__jobsrssRequire) {
    window.webpackChunk_N_E.push([[Symbol('jobsrss')], {}, (require) => { window.__jobsrssRequire = require; }]);
  }
  const Crawler = window.__jobsrssRequire(81751);
  const clock = await (await fetch('/api/careers/server/_stm')).json();
  const crawler = new Crawler({serverTime: Number(clock.result.server_time)});
  const anti = await crawler.messagePackSync({
    touchEventData: true, clickEventData: true, focusblurEventData: true, changeEventData: true,
    locationInfo: true, referrer: true, browserSize: true, browserInfo: true, token: true, fingerprint: true,
  });
  const response = await fetch(path, {
    method: 'POST',
    headers: {'content-type': 'application/json'},
    body: JSON.stringify({...body, anti_content: anti}),
  });
  return {status: response.status, body: await response.text()};
}
"""


class PddBlocked(RuntimeError):
    pass


class _PddBrowser:
    """One headless browser; a new context (cookies, fingerprint) every few calls."""

    def __init__(self, browser: Any, timeout_ms: int) -> None:
        self.browser = browser
        self.timeout_ms = timeout_ms
        self.context: Any = None
        self.page: Any = None
        self.calls = 0
        self.contexts = 0

    def _rotate(self) -> None:
        if self.context is not None:
            with contextlib.suppress(Exception):
                self.context.close()
        if self.contexts >= PDD_MAX_CONTEXTS:
            raise PddBlocked(f"PDD captcha persisted across {self.contexts} browser contexts")
        self.contexts += 1
        self.calls = 0
        self.context = self.browser.new_context(user_agent=PDD_USER_AGENT, locale="zh-CN")
        self.context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self.page = self.context.new_page()
        self.page.goto(PDD_PORTAL_URL, wait_until="networkidle", timeout=self.timeout_ms)

    def post(self, path: str, body: Dict[str, Any]) -> Dict[str, Any]:
        """The ``result`` of a successful call, rotating contexts past captcha demands."""
        while True:
            if self.page is None or self.calls >= PDD_CALLS_PER_CONTEXT:
                self._rotate()
            if self.calls:
                time.sleep(PDD_CALL_PAUSE_SECONDS)
            self.calls += 1
            raw = self.page.evaluate(_SIGNED_POST_JS, {"path": path, "body": body})
            try:
                payload = json.loads(raw.get("body") or "{}")
            except ValueError:
                payload = {}
            code = payload.get("errorCode")
            if code == PDD_OK and isinstance(payload.get("result"), dict):
                return payload["result"]
            if code in PDD_BLOCKED:
                logger.info("PDD demanded a captcha (%s); rotating browser context", code)
                self.calls = PDD_CALLS_PER_CONTEXT
                continue
            raise RuntimeError(f"PDD {path} failed: HTTP {raw.get('status')} {str(raw.get('body'))[:200]}")


def pdd_detail_limit() -> int:
    try:
        return max(0, int(os.environ.get("PDD_DETAIL_LIMIT") or 0))
    except ValueError:
        return 0


class PddOfficialCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(get_official_source("pdd"), method="browser_json", parser_name="pdd-careers-json")

    @contextlib.contextmanager
    def _browser(self) -> Iterator[_PddBrowser]:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "PDD needs Playwright (pip install playwright && playwright install chromium)"
            ) from exc
        timeout_ms = get_settings().official_source_timeout_seconds * 1000
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=True, args=["--disable-blink-features=AutomationControlled"]
            )
            try:
                yield _PddBrowser(browser, timeout_ms)
            finally:
                browser.close()

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: Dict[str, Dict[str, Any]] = {}
        with self._browser() as session:
            total: Optional[int] = None
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                if total is not None and (page - 1) * PDD_PAGE_SIZE >= total:
                    break
                try:
                    result = session.post(
                        "/api/recruit/position/list",
                        {"job": "", "page": page, "pageSize": PDD_PAGE_SIZE, "name": "", "workLocationList": []},
                    )
                except Exception as exc:  # browser or portal failure: keep what was read
                    if page == 1:
                        raise
                    logger.warning("PDD list page %s failed: %s", page, exc)
                    break
                total = int(result.get("total") or 0)
                items = result.get("list") or []
                for job in parse_pdd_jobs(items):
                    if self.accepts(job["title"], job["location"]):
                        jobs.setdefault(job["source_job_id"], job)
                if len(items) < PDD_PAGE_SIZE:
                    break
            rows = list(jobs.values())[: settings.official_source_max_jobs_per_source]
            for row in rows[: pdd_detail_limit()]:
                try:
                    detail = session.post("/api/recruit/position/detail", {"code": row["source_job_id"]})
                except Exception as exc:
                    logger.warning("PDD detail %s failed: %s", row["source_job_id"], exc)
                    break
                apply_pdd_detail(row, detail)
        return rows


def pdd_job_url(code: str) -> str:
    return f"{PDD_ROOT}/jobs/detail?code={code}"


def parse_pdd_jobs(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in items:
        source_job_id = str(item.get("code") or "").strip()
        title = str(item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        location = str(item.get("workLocation") or "").strip() or "Unknown"
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        description = str(item.get("job") or "").strip()
        source_url = pdd_job_url(source_job_id)
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": PDD_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("updateDate") or item.get("updateTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs


def apply_pdd_detail(row: Dict[str, Any], detail: Dict[str, Any]) -> Dict[str, Any]:
    sections = [
        ("职位类别", detail.get("recruitType")),
        ("岗位职责", _clean_html(detail.get("jobDuty"))),
        ("任职要求", _clean_html(detail.get("serveRequirement"))),
        ("加分项", _clean_html(detail.get("bonus"))),
    ]
    description = "\n\n".join(
        f"{label}：\n{str(text).strip()}" for label, text in sections if text and str(text).strip()
    )
    if description:
        row["description"] = description
        row["content_hash"] = OfficialCollectorBase.build_hash(
            row["source_job_id"], row["title"], row["location"], description
        )
    return row


def _clean_html(value: Any) -> str:
    if not value:
        return ""
    return BeautifulSoup(str(value), "html.parser").get_text("\n", strip=True)
