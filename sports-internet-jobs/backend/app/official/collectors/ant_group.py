import time
from typing import Any, Dict, List

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

ANT_API_ROOT = "https://hrcareersweb.antgroup.com"
ANT_PORTAL_ROOT = "https://talent.antgroup.com"
ANT_COMPANY = "Ant Group / 蚂蚁集团"
# The search API answers "系统繁忙" (invalid_parameter) to pageSize >= 50.
ANT_PAGE_SIZE = 40
ANT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)


class AntGroupOfficialCollector(OfficialCollectorBase):
    """talent.antgroup.com runs its own API (not talent.alibaba.com's). It lists
    ~1,200 social roles in total, so every page is read and the profile filter
    keeps the relevant ones; a keyword search would miss titles such as
    "行业运营" that the portal's search does not match."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("ant_group"),
            method="json",
            parser_name="antgroup-social-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": ANT_USER_AGENT,
                "Accept": "application/json",
                "Origin": ANT_PORTAL_ROOT,
                "Referer": f"{ANT_PORTAL_ROOT}/",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                payload = self._search(client, page)
                items = payload.get("content") or []
                for job in parse_ant_positions(items):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    if not self.accepts(job["title"], job["location"]):
                        continue
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                total = int(payload.get("totalCount") or 0)
                if len(items) < ANT_PAGE_SIZE or page * ANT_PAGE_SIZE >= total:
                    break
        return jobs

    def _search(self, client: httpx.Client, page: int) -> Dict[str, Any]:
        body = {
            "channel": "group_official_site",
            "language": "zh",
            "pageIndex": page,
            "pageSize": ANT_PAGE_SIZE,
        }
        for attempt in range(3):
            response = client.post(f"{ANT_API_ROOT}/api/social/position/search", json=body)
            response.raise_for_status()
            payload = response.json()
            if payload.get("success") and payload.get("errorCode") in (None, "success"):
                return payload
            time.sleep(1 + attempt)
        raise RuntimeError(
            f"Ant Group position search failed: {payload.get('errorMsg') or payload.get('errorCode')}"
        )


def ant_position_url(position_id: str) -> str:
    return f"{ANT_PORTAL_ROOT}/off-campus-position?positionId={position_id}"


def parse_ant_positions(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in items:
        source_job_id = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        location = " / ".join(
            str(value) for value in (item.get("workLocations") or []) if value
        ) or "Unknown"
        category = classify_official_location(location)
        sections = [
            _clean_html(str(value))
            for value in (item.get("description"), item.get("requirement"))
            if value
        ]
        metadata = []
        categories = [str(value) for value in (item.get("categories") or []) if value]
        if categories:
            metadata.append(f"Category: {' / '.join(categories)}")
        if item.get("department"):
            metadata.append(f"Department: {item['department']}")
        experience = item.get("experience") or {}
        if isinstance(experience, dict) and experience.get("from"):
            metadata.append(f"Experience: {experience['from']}+ years")
        if metadata:
            sections.append("\n".join(metadata))
        description = "\n\n".join(section for section in sections if section)
        source_url = ant_position_url(source_job_id)
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": ANT_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("publishTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs


def _clean_html(value: str) -> str:
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True)
