import logging
from typing import Any, Dict, List

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase, interleave_capped
from app.official.location import (
    LocationCategory,
    classify_official_location,
    country_for_category,
)
from app.official.registry import get_official_source
from app.profile import search_keywords

logger = logging.getLogger(__name__)

ALIBABA_ROOT = "https://talent.alibaba.com"
ALIBABA_CAMPUS_ROOT = "https://campus-talent.alibaba.com"
ALIBABA_COMPANY = "Alibaba Group / 阿里巴巴集团"
ALIBABA_PAGE_SIZE = 100
# The Chinese social-recruitment channel; the English channel lists overseas roles.
ALIBABA_CHANNEL = "group_official_site"
ALIBABA_PORTAL_URL = f"{ALIBABA_ROOT}/off-campus/position-list?lang=zh"


class AlibabaOfficialCollector(OfficialCollectorBase):
    """talent.alibaba.com social recruitment, filtered by title and location.

    With search_all the whole social list (~4,300 roles, ~45 calls) is swept;
    one "key" search per profile keyword found under half as many profile roles
    (869 against 1,872 in Dec 2026). Location is filtered client-side because
    many roles list several cities."""

    naive_timezone = CHINA_TIMEZONE
    retired_source_url_prefixes = (ALIBABA_CAMPUS_ROOT,)
    search_all = True

    def __init__(self) -> None:
        super().__init__(
            get_official_source("alibaba"),
            method="json_xsrf",
            parser_name="alibaba-social-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        groups: List[List[Dict[str, Any]]] = []
        keywords = [""] if self.search_all else search_keywords()
        failures: List[Exception] = []
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            follow_redirects=False,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
                ),
                "Accept": "application/json",
            },
        ) as client:
            for keyword in keywords:
                try:
                    groups.append(
                        self._search(
                            client,
                            keyword,
                            limit=settings.official_source_max_jobs_per_source,
                            max_pages=settings.official_source_max_pages_per_source,
                        )
                    )
                except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                    failures.append(exc)
                    logger.warning("Alibaba search %r failed: %s", keyword, exc)
        if keywords and len(failures) == len(keywords):
            raise failures[-1]
        return interleave_capped(
            groups,
            settings.official_source_max_jobs_per_source,
            key=lambda job: job["source_job_id"],
        )

    def _search(
        self, client: httpx.Client, keyword: str, *, limit: int, max_pages: int
    ) -> List[Dict[str, Any]]:
        jobs: List[Dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            if len(jobs) >= limit:
                break
            try:
                payload = self._post_search(
                    client,
                    {
                        "channel": ALIBABA_CHANNEL,
                        "language": "zh",
                        "key": keyword,
                        "pageIndex": page,
                        "pageSize": ALIBABA_PAGE_SIZE,
                    },
                )
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                if page == 1:
                    raise
                logger.warning("Alibaba search %r page %s failed: %s", keyword, page, exc)
                break
            items = (payload.get("content") or {}).get("datas") or []
            for item in items:
                job = parse_alibaba_position(item)
                if job is not None and self.accepts(job["title"], job["location"]):
                    jobs.append(job)
            if len(items) < ALIBABA_PAGE_SIZE:
                break
        return jobs

    def _bootstrap_xsrf(self, client: httpx.Client) -> None:
        # The portal answers with a 302 that still sets the XSRF cookie.
        response = client.get(ALIBABA_PORTAL_URL)
        token = client.cookies.get("XSRF-TOKEN")
        if response.status_code >= 400 or not token:
            raise RuntimeError(f"{ALIBABA_ROOT} did not issue XSRF-TOKEN")
        client.headers["X-XSRF-TOKEN"] = token

    def _post_search(self, client: httpx.Client, payload: Dict[str, Any]) -> Dict[str, Any]:
        if "X-XSRF-TOKEN" not in client.headers:
            self._bootstrap_xsrf(client)
        headers = {"Referer": ALIBABA_PORTAL_URL}
        url = f"{ALIBABA_ROOT}/position/search"
        response = client.post(url, json=payload, headers=headers)
        if response.status_code == 403:
            self._bootstrap_xsrf(client)
            response = client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        body = response.json()
        if body.get("success") is False:
            raise RuntimeError(
                f"Alibaba position search failed: {body.get('errorMsg') or body.get('errorCode')}"
            )
        return body


AlibabaPlatformCollector = AlibabaOfficialCollector


def alibaba_position_url(position_id: str) -> str:
    return f"{ALIBABA_ROOT}/off-campus/position-detail?positionId={position_id}"


def parse_alibaba_position(item: Dict[str, Any]) -> Dict[str, Any] | None:
    source_job_id = str(item.get("id") or "").strip()
    title = str(item.get("name") or "").strip()
    if not source_job_id or not title:
        return None
    locations = item.get("workLocations") or []
    location = " / ".join(
        str(value.get("name") or value.get("label") or "")
        if isinstance(value, dict)
        else str(value)
        for value in locations
        if value
    ) or "Unknown"
    category = classify_official_location(location)
    if category == LocationCategory.EXCLUDED:
        return None
    body_sections = [
        _clean_html(str(value))
        for value in (item.get("description"), item.get("requirement"))
        if value
    ]
    metadata_lines = _build_alibaba_metadata_lines(item)
    if metadata_lines:
        body_sections.append("\n".join(metadata_lines))
    description = "\n\n".join(section for section in body_sections if section)
    source_url = alibaba_position_url(source_job_id)
    return {
        "source_job_id": source_job_id,
        "company": ALIBABA_COMPANY,
        "title": title,
        "location": location,
        "country": country_for_category(category),
        "description": description,
        "apply_url": source_url,
        "source_url": source_url,
        "posted_at": item.get("publishTime") or item.get("modifyTime"),
        "content_hash": OfficialCollectorBase.build_hash(
            source_job_id,
            title,
            ALIBABA_COMPANY,
            location,
            description,
            source_url,
        ),
        "location_category": category.value,
    }


def _clean_html(value: str) -> str:
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True)


def _build_alibaba_metadata_lines(item: Dict[str, Any]) -> List[str]:
    lines: List[str] = []
    experience = _format_experience(item.get("experience"))
    if experience:
        lines.append(f"Experience: {experience}")
    for label, raw_value in (
        ("Category", item.get("categoryName")),
        ("Department", item.get("department")),
    ):
        value = raw_value.strip() if isinstance(raw_value, str) else ""
        if value:
            lines.append(f"{label}: {value}")
    return lines


def _format_experience(value: Any) -> str:
    if not isinstance(value, dict):
        return ""
    low, high = value.get("from"), value.get("to")
    if low and high:
        return f"{low}-{high} years"
    if low:
        return f"{low}+ years"
    if high:
        return f"up to {high} years"
    return ""
