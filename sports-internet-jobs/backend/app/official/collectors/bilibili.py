from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

BILIBILI_ROOT = "https://jobs.bilibili.com"
BILIBILI_COMPANY = "Bilibili / 哔哩哔哩"
BILIBILI_PAGE_SIZE = 100
BILIBILI_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
# The portal's API gateway rejects calls without these app headers and the
# x-csrf token it hands out at /api/auth/v1/csrf/token.
BILIBILI_HEADERS = {"x-appkey": "ops.ehr-api.auth", "x-usertype": "2", "x-channel": "social"}


class BilibiliOfficialCollector(OfficialCollectorBase):
    """jobs.bilibili.com lists ~500 social roles with the description in the
    list response; every page is read and the profile filter applies."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("bilibili"),
            method="json_csrf",
            parser_name="bilibili-social-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": BILIBILI_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Referer": f"{BILIBILI_ROOT}/social/positions",
                **BILIBILI_HEADERS,
            },
        ) as client:
            token = client.get(f"{BILIBILI_ROOT}/api/auth/v1/csrf/token")
            token.raise_for_status()
            client.headers["x-csrf"] = str(token.json().get("data") or "")
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                response = client.post(
                    f"{BILIBILI_ROOT}/api/srs/position/positionList",
                    json={
                        "pageSize": BILIBILI_PAGE_SIZE,
                        "pageNum": page,
                        "positionName": "",
                        "postCode": [],
                        "postCodeList": [],
                        "workLocationList": [],
                        "workTypeList": ["3"],
                        "positionTypeList": ["3"],
                        "deptCodeList": [],
                        "recruitType": 0,
                        "practiceTypes": [],
                        "onlyHotRecruit": 0,
                    },
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("code") != 0:
                    raise RuntimeError(
                        f"Bilibili API returned {payload.get('code')}: {payload.get('message')}"
                    )
                data = payload.get("data") or {}
                for job in parse_bilibili_positions(payload):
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


def parse_bilibili_positions(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in (payload.get("data") or {}).get("list") or []:
        source_job_id = str(item.get("id") or "").strip()
        title = str(item.get("positionName") or "").strip()
        if not source_job_id or not title:
            continue
        places = [part.strip() for part in str(item.get("workLocation") or "").split("/")]
        location = " / ".join(part for part in places if part) or "Unknown"
        category = classify_official_location(location)
        description = str(item.get("positionDescription") or "").strip()
        if item.get("postCodeName"):
            description = f"{description}\n\nCategory: {item['postCodeName']}".strip()
        source_url = f"{BILIBILI_ROOT}/social/positions/{source_job_id}"
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": BILIBILI_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("pushTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs
