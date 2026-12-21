"""美团 Meituan social recruitment (zhaopin.meituan.com).

The portal's keyword search is fuzzy (most profile keywords match most of the
~2,900 social roles), so searching each keyword costs ~160 requests and still
misses relevant titles. One sweep of the social list (~30 requests) is a
superset, filtered by title here."""

import logging
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

logger = logging.getLogger(__name__)

MEITUAN_ROOT = "https://zhaopin.meituan.com"
MEITUAN_LIST_URL = f"{MEITUAN_ROOT}/api/official/job/getJobList"
MEITUAN_COMPANY = "Meituan / 美团"
MEITUAN_PAGE_SIZE = 100
# typeCode 3 / jobType 3-3 is 社会招聘; 1 and 2 are campus and intern hiring.
MEITUAN_SOCIAL_TYPE = "3"


class MeituanOfficialCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("meituan"), method="json", parser_name="meituan-official-json"
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: Dict[str, Dict[str, Any]] = {}
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
                ),
                "Referer": f"{MEITUAN_ROOT}/web/position",
                "X-Requested-With": "XMLHttpRequest",
                "Accept": "application/json",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                try:
                    data = self._fetch_page(client, page)
                except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                    if page == 1:
                        raise
                    logger.warning("Meituan list page %s failed: %s", page, exc)
                    break
                for job in parse_meituan_jobs(data):
                    if self.accepts(job["title"], job["location"]):
                        jobs.setdefault(job["source_job_id"], job)
                total_pages = int((data.get("page") or {}).get("totalPage") or 0)
                if page >= total_pages or len(data.get("list") or []) < MEITUAN_PAGE_SIZE:
                    break
        return list(jobs.values())[: settings.official_source_max_jobs_per_source]

    def _fetch_page(self, client: httpx.Client, page: int) -> Dict[str, Any]:
        response = client.post(
            MEITUAN_LIST_URL,
            json={
                "page": {"pageNo": page, "pageSize": MEITUAN_PAGE_SIZE},
                "jobShareType": "1",
                "keywords": "",
                "cityList": [],
                "department": [],
                "jfJgList": [],
                "jobType": [{"code": MEITUAN_SOCIAL_TYPE, "subCode": [MEITUAN_SOCIAL_TYPE]}],
                "typeCode": [MEITUAN_SOCIAL_TYPE],
                "specialCode": [],
            },
        )
        response.raise_for_status()
        body = response.json()
        if body.get("status") != 1 or not isinstance(body.get("data"), dict):
            raise RuntimeError(f"Meituan job list failed: {body.get('message')}")
        return body["data"]


def meituan_job_url(job_union_id: str) -> str:
    return f"{MEITUAN_ROOT}/web/position/detail?jobUnionId={job_union_id}&highlightType=social"


def parse_meituan_jobs(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in data.get("list") or []:
        source_job_id = str(item.get("jobUnionId") or "").strip()
        title = str(item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        cities = [
            str(city.get("name") or "").strip()
            for city in item.get("cityList") or []
            if isinstance(city, dict)
        ]
        location = " / ".join(dict.fromkeys(city for city in cities if city)) or "Unknown"
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        departments = " / ".join(
            str(dept.get("name") or "").strip()
            for dept in item.get("department") or []
            if isinstance(dept, dict) and dept.get("name")
        )
        sections = [
            ("部门", departments),
            ("职位描述", item.get("jobDuty")),
            ("任职要求", item.get("jobRequirement")),
            ("加分项", item.get("precedence")),
        ]
        description = "\n\n".join(
            f"{label}：\n{str(text).strip()}" for label, text in sections if text and str(text).strip()
        )
        source_url = meituan_job_url(source_job_id)
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": MEITUAN_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("firstPostTime") or item.get("refreshTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs
