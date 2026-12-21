from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

NETEASE_ROOT = "https://hr.163.com"
NETEASE_COMPANY = "NetEase / 网易"
NETEASE_PAGE_SIZE = 100
NETEASE_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)


class NetEaseOfficialCollector(OfficialCollectorBase):
    """hr.163.com (social hiring for every NetEase business: 严选, 云音乐, 有道,
    games...). The API has a title keyword search, but reading all ~2,500 roles
    takes ~25 pages of 100 and also catches titles the keyword list misses,
    so every page is read and the profile filter applies."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("netease"),
            method="json",
            parser_name="netease-hr163-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": NETEASE_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Referer": f"{NETEASE_ROOT}/job-list.html",
                "language": "zh",
                "authtype": "ursAuth",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                response = client.post(
                    f"{NETEASE_ROOT}/api/hr163/position/queryPage",
                    json={"currentPage": page, "pageSize": NETEASE_PAGE_SIZE},
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("code") != 200:
                    raise RuntimeError(
                        f"NetEase API returned {payload.get('code')}: {payload.get('msg')}"
                    )
                data = payload.get("data") or {}
                for job in parse_netease_positions(payload):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    if not self.accepts(job["title"], job["location"]):
                        continue
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                if page >= int(data.get("pages") or 0) or not data.get("list"):
                    break
        return jobs


def parse_netease_positions(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in (payload.get("data") or {}).get("list") or []:
        source_job_id = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        location = " / ".join(
            str(value) for value in (item.get("workPlaceNameList") or []) if value
        ) or "Unknown"
        category = classify_official_location(location)
        sections = [
            str(value).strip()
            for value in (item.get("description"), item.get("requirement"))
            if value and str(value).strip()
        ]
        metadata = [
            f"{label}: {item[key]}"
            for label, key in (
                ("Business", "productName"),
                ("Department", "firstDepName"),
                ("Category", "firstPostTypeName"),
                ("Experience", "reqWorkYearsName"),
            )
            if item.get(key)
        ]
        if metadata:
            sections.append("\n".join(metadata))
        description = "\n\n".join(sections)
        source_url = f"{NETEASE_ROOT}/job-detail.html?id={source_job_id}&lang=zh"
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": NETEASE_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("updateTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs
