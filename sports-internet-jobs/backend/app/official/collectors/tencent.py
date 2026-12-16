import logging
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase, interleave_capped
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source
from app.profile import search_keywords

logger = logging.getLogger(__name__)

TENCENT_SEARCH_URL = "https://careers.tencent.com/tencentcareer/api/post/Query"
TENCENT_DETAIL_URL = "https://careers.tencent.com/tencentcareer/api/post/ByPostId"
TENCENT_COMPANY = "Tencent / 腾讯"
TENCENT_PAGE_SIZE = 100
# attrId 1 is social (experienced) recruitment; countryId 1 is China.
TENCENT_SOCIAL_ATTR_ID = "1"
TENCENT_CHINA_COUNTRY_ID = "1"


class TencentOfficialCollector(OfficialCollectorBase):
    """careers.tencent.com social recruitment in China, filtered by title.

    With search_all the whole list (~1,700 roles, ~18 calls) is swept; one
    keyword search per profile keyword found 334 profile roles against 553."""

    naive_timezone = CHINA_TIMEZONE
    search_all = True

    def __init__(self) -> None:
        super().__init__(
            get_official_source("tencent"),
            method="json",
            parser_name="tencent-careers-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        groups: List[List[Dict[str, Any]]] = []
        keywords = [""] if self.search_all else search_keywords()
        failures: List[Exception] = []
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={"User-Agent": "JobsRSS/2.0 (+personal job monitor)"},
        ) as client:
            for keyword in keywords:
                try:
                    groups.append(self._search(client, keyword))
                except (httpx.HTTPError, ValueError) as exc:
                    failures.append(exc)
                    logger.warning("Tencent search %r failed: %s", keyword, exc)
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
        for page_index in range(1, settings.official_source_max_pages_per_source + 1):
            if len(jobs) >= settings.official_source_max_jobs_per_source:
                break
            try:
                response = client.get(
                    TENCENT_SEARCH_URL,
                    params={
                        "keyword": keyword,
                        "attrId": TENCENT_SOCIAL_ATTR_ID,
                        "countryId": TENCENT_CHINA_COUNTRY_ID,
                        "pageIndex": page_index,
                        "pageSize": TENCENT_PAGE_SIZE,
                        "language": "zh-cn",
                        "area": "cn",
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                if page_index == 1:
                    raise
                logger.warning("Tencent search %r page %s failed: %s", keyword, page_index, exc)
                break
            jobs.extend(
                job
                for job in parse_tencent_jobs(payload)
                if self.accepts(job["title"], job["location"])
            )
            posts = (payload.get("Data") or {}).get("Posts") or []
            if len(posts) < TENCENT_PAGE_SIZE:
                break
        return jobs


def parse_tencent_jobs(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    data = payload.get("Data") or payload.get("data") or {}
    posts = data.get("Posts") or data.get("posts") or data.get("items") or []
    jobs: List[Dict[str, Any]] = []
    for item in posts:
        source_job_id = str(
            item.get("PostId") or item.get("postId") or item.get("id") or ""
        ).strip()
        title = str(
            item.get("RecruitPostName")
            or item.get("PostName")
            or item.get("title")
            or ""
        ).strip()
        if not source_job_id or not title:
            continue
        location = str(
            item.get("LocationName")
            or item.get("Location")
            or item.get("location")
            or "Unknown"
        )
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        description = "\n\n".join(
            str(value).strip()
            for value in (
                item.get("Responsibility") or item.get("responsibility"),
                item.get("Requirement") or item.get("requirement"),
            )
            if value
        )
        source_url = (
            f"https://careers.tencent.com/jobdesc.html?postId={source_job_id}"
        )
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": TENCENT_COMPANY,
                "title": title,
                "location": location,
                "country": "China",
                "description": description,
                "apply_url": source_url,
                "source_url": source_url,
                "posted_at": item.get("LastUpdateTime")
                or item.get("lastUpdateTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id,
                    title,
                    TENCENT_COMPANY,
                    location,
                    description,
                    source_url,
                ),
                "location_category": category.value,
            }
        )
    return jobs
