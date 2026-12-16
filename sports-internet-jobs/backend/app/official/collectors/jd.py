"""京东 JD.com social recruitment (zhaopin.jd.com).

The portal lists every JD unit's experienced roles (about 1,200) through one
form-encoded list endpoint. Its "jobSearch" box matches the internal position
name rather than the published title (品牌 finds nothing even though published
titles use it), so the whole list is swept and filtered by title here instead
of searching each profile keyword."""

import json
import logging
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

logger = logging.getLogger(__name__)

JD_ROOT = "https://zhaopin.jd.com"
JD_LIST_PAGE = f"{JD_ROOT}/web/job/job_info_list/3"
JD_LIST_URL = f"{JD_ROOT}/web/job/job_list"
JD_COMPANY = "JD.com / 京东"
# The endpoint silently caps pageSize at 100.
JD_PAGE_SIZE = 100


class JDOfficialCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(get_official_source("jd"), method="json", parser_name="jd-zhaopin-json")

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
                "Referer": JD_LIST_PAGE,
                "X-Requested-With": "XMLHttpRequest",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                try:
                    items = self._fetch_page(client, page)
                except (httpx.HTTPError, ValueError) as exc:
                    if page == 1:
                        raise
                    logger.warning("JD list page %s failed: %s", page, exc)
                    break
                for job in parse_jd_jobs(items):
                    if self.accepts(job["title"], job["location"]):
                        jobs.setdefault(job["source_job_id"], job)
                if len(items) < JD_PAGE_SIZE:
                    break
        return list(jobs.values())[: settings.official_source_max_jobs_per_source]

    def _fetch_page(self, client: httpx.Client, page: int) -> List[Dict[str, Any]]:
        response = client.post(
            JD_LIST_URL,
            data={
                "pageIndex": page,
                "pageSize": JD_PAGE_SIZE,
                "workCityJson": "[]",
                "jobTypeJson": "[]",
                "jobSearch": "",
                "depTypeJson": "[]",
            },
        )
        response.raise_for_status()
        # Served as text/plain.
        items = json.loads(response.text or "[]")
        if not isinstance(items, list):
            raise ValueError(f"unexpected JD list payload: {type(items).__name__}")
        return items


def jd_job_url(requirement_id: str) -> str:
    # The portal has no public per-job page; the fragment keeps each row distinct.
    return f"{JD_LIST_PAGE}#requirementId={requirement_id}"


def parse_jd_jobs(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in items:
        source_job_id = str(item.get("requirementId") or item.get("id") or "").strip()
        title = str(item.get("positionNameOpen") or item.get("positionName") or "").strip()
        if not source_job_id or not title:
            continue
        location = str(item.get("workCity") or "").strip() or "Unknown"
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        sections = [
            ("岗位描述", item.get("workContent")),
            ("任职要求", item.get("qualification")),
        ]
        description = "\n\n".join(
            f"{label}：\n{str(text).strip()}" for label, text in sections if text and str(text).strip()
        )
        meta = " | ".join(
            str(value).strip()
            for value in (item.get("positionDeptName"), item.get("jobType"))
            if value and str(value).strip()
        )
        if meta:
            description = f"{meta}\n\n{description}" if description else meta
        source_url = jd_job_url(source_job_id)
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": JD_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("publishTime") or item.get("formatPublishTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs
