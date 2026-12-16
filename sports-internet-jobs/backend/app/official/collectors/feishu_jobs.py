import logging
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase, interleave_capped
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source
from app.profile import search_keywords

logger = logging.getLogger(__name__)

FEISHU_PAGE_SIZE = 100


class FeishuJobsOfficialCollector(OfficialCollectorBase):
    """Feishu (Lark) Hire career portals, filtered by title and location.

    The portal keyword search is fuzzy (策略 or 数据分析 alone match about half
    of ByteDance's ~9,500 social roles), so one search per profile keyword costs
    ~3x the calls of sweeping the list and finds fewer roles. With search_all
    the list is swept once (empty keyword) instead. The location filter is left
    empty so every city is searched; mainland filtering is client-side."""

    naive_timezone = CHINA_TIMEZONE
    search_all = True

    def __init__(
        self,
        source_id: str,
        api_root: str,
        company: str,
        recruitment_id: str,
        headers: Dict[str, str],
        detail_path: str,
    ) -> None:
        super().__init__(
            get_official_source(source_id),
            method="json",
            parser_name="feishu-recruiting-json",
        )
        self.api_root = api_root
        self.company = company
        self.recruitment_id = recruitment_id
        self.portal_headers = headers
        self.detail_path = detail_path

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        groups: List[List[Dict[str, Any]]] = []
        keywords = [""] if self.search_all else search_keywords()
        failures: List[Exception] = []
        with self._client() as client:
            for keyword in keywords:
                try:
                    groups.append(self._search(client, keyword))
                except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                    failures.append(exc)
                    logger.warning("%s search %r failed: %s", self.company, keyword, exc)
        if keywords and len(failures) == len(keywords):
            raise failures[-1]
        return interleave_capped(
            groups,
            settings.official_source_max_jobs_per_source,
            key=lambda job: job["source_job_id"],
        )

    def _search(self, client: httpx.Client, keyword: str) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        total: Optional[int] = None
        for page in range(settings.official_source_max_pages_per_source):
            offset = page * FEISHU_PAGE_SIZE
            if len(jobs) >= settings.official_source_max_jobs_per_source or (
                total is not None and offset >= total
            ):
                break
            try:
                payload = self._fetch_page(client, keyword, offset)
            except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                if page == 0:
                    raise
                logger.warning("%s search %r at offset %s failed: %s", self.company, keyword, offset, exc)
                break
            data = payload.get("data") or {}
            total = data.get("count")
            items = data.get("job_post_list") or []
            jobs.extend(
                job
                for job in parse_feishu_jobs(
                    payload,
                    company=self.company,
                    source_root=self.api_root,
                    detail_path=self.detail_path,
                )
                if self.accepts(job["title"], job["location"])
            )
            if len(items) < FEISHU_PAGE_SIZE:
                break
        return jobs

    def _fetch_page(self, client: httpx.Client, keyword: str, offset: int) -> Dict[str, Any]:
        response = client.post(
            urljoin(self.api_root, "/api/v1/search/job/posts"),
            json={
                "keyword": keyword,
                "limit": FEISHU_PAGE_SIZE,
                "offset": offset,
                "portal_type": 3,
                "portal_entrance": 1,
                "language": "zh",
                "recruitment_id_list": [self.recruitment_id] if self.recruitment_id else [],
                "location_code_list": [],
            },
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") not in (None, 0):
            raise RuntimeError(f"Feishu search error {payload.get('code')}: {payload.get('message')}")
        return payload

    def _client(self) -> httpx.Client:
        settings = get_settings()
        return httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
                ),
                "Origin": self.api_root,
                "Referer": f"{self.api_root}/",
                "portal-platform": "pc",
                **self.portal_headers,
            },
        )


XIAOMI_ROOT = "https://xiaomi.jobs.f.mioffice.cn"


class XiaomiOfficialCollector(FeishuJobsOfficialCollector):
    # The "index" site holds social (experienced) recruitment; "campus" and
    # "internship" are the graduate sites this source used to read.
    retired_source_url_prefixes = (f"{XIAOMI_ROOT}/campus/",)

    def __init__(self) -> None:
        super().__init__(
            source_id="xiaomi",
            api_root=XIAOMI_ROOT,
            company="Xiaomi / 小米",
            recruitment_id="",
            headers={
                "portal-channel": "office",
                "website-path": "index",
            },
            detail_path="/index/position/{id}/detail",
        )


class ByteDanceOfficialCollector(FeishuJobsOfficialCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="bytedance",
            api_root="https://jobs.bytedance.com",
            company="ByteDance / 字节跳动",
            recruitment_id="101",
            headers={
                "portal-channel": "society",
                "website-path": "society",
            },
            detail_path="/experienced/position/{id}/detail",
        )


def parse_feishu_jobs(
    payload: Dict[str, Any],
    company: str,
    source_root: str,
    detail_path: str,
) -> List[Dict[str, Any]]:
    data = payload.get("data") or payload.get("Data") or {}
    items = (
        data.get("job_post_list")
        or data.get("jobPostList")
        or data.get("posts")
        or []
    )
    jobs: List[Dict[str, Any]] = []
    for item in items:
        source_job_id = str(
            item.get("id") or item.get("post_id") or item.get("job_post_id") or ""
        ).strip()
        title = str(item.get("title") or item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        location = _render_locations(
            item.get("location_list")
            or item.get("locationList")
            or item.get("city_list")
            or item.get("city_info")
            or item.get("city")
        )
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        description = "\n\n".join(
            str(value).strip()
            for value in (
                item.get("description") or item.get("job_description"),
                item.get("requirement") or item.get("job_requirement"),
            )
            if value
        )
        source_url = urljoin(
            source_root,
            detail_path.format(id=source_job_id),
        )
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": company,
                "title": title,
                "location": location,
                "country": "China",
                "description": description,
                "apply_url": source_url,
                "source_url": source_url,
                "posted_at": item.get("publish_time")
                or item.get("publishTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id,
                    title,
                    company,
                    location,
                    description,
                    source_url,
                ),
                "location_category": category.value,
            }
        )
    return jobs


def _render_locations(value: Any) -> str:
    if value is None:
        return "Unknown"
    values = value if isinstance(value, list) else [value]
    rendered: List[str] = []
    for item in values:
        if isinstance(item, dict):
            text = str(
                item.get("name")
                or item.get("city_name")
                or item.get("location_name")
                or ""
            )
        else:
            text = str(item)
        if text:
            rendered.append(text)
    return " / ".join(dict.fromkeys(rendered)) or "Unknown"
