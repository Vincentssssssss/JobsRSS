import re
from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

XHS_ROOT = "https://job.xiaohongshu.com"
XHS_COMPANY = "Xiaohongshu / 小红书"
XHS_PAGE_SIZE = 100
XHS_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
_PLACE_SEPARATORS = re.compile(r"\s*[，,、/]\s*")


class XiaohongshuOfficialCollector(OfficialCollectorBase):
    """job.xiaohongshu.com lists ~900 social roles with duty and qualification
    in the list response, so every page is read and the profile filter keeps
    the relevant ones."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("xiaohongshu"),
            method="json",
            parser_name="xiaohongshu-social-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": XHS_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Origin": XHS_ROOT,
                "Referer": f"{XHS_ROOT}/social/position",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                response = client.post(
                    f"{XHS_ROOT}/websiterecruit/position/pageQueryPosition",
                    json={
                        "positionName": "",
                        "pageNum": page,
                        "pageSize": XHS_PAGE_SIZE,
                        "recruitType": "social",
                    },
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("statusCode") not in (None, 200):
                    raise RuntimeError(
                        f"Xiaohongshu API returned {payload.get('statusCode')}: {payload.get('alertMsg')}"
                    )
                data = payload.get("data") or {}
                for job in parse_xiaohongshu_positions(payload):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    if not self.accepts(job["title"], job["location"]):
                        continue
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                if page >= int(data.get("totalPage") or 0) or not data.get("list"):
                    break
        return jobs


def parse_xiaohongshu_positions(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in (payload.get("data") or {}).get("list") or []:
        source_job_id = str(item.get("positionId") or "").strip()
        title = str(item.get("positionName") or "").strip()
        if not source_job_id or not title:
            continue
        places = [part for part in _PLACE_SEPARATORS.split(str(item.get("workplace") or "")) if part]
        location = " / ".join(dict.fromkeys(places)) or "Unknown"
        category = classify_official_location(location)
        sections = [
            str(value).strip()
            for value in (item.get("duty"), item.get("qualification"))
            if value and str(value).strip()
        ]
        metadata = [
            f"{label}: {item[key]}"
            for label, key in (("Category", "jobType"), ("Direction", "subDirectionName"))
            if item.get(key)
        ]
        if metadata:
            sections.append("\n".join(metadata))
        description = "\n\n".join(sections)
        source_url = f"{XHS_ROOT}/social/position/{source_job_id}"
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": XHS_COMPANY,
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
