import re
from typing import Any, Dict, List

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

TRIP_ROOT = "https://careers.ctrip.com"
TRIP_COMPANY = "Trip.com Group / 携程"
TRIP_PAGE_SIZE = 100
# category 1 is 社会招聘 (2 is campus). Without the language cookie the API
# answers with English city names, and small cities ("Lijiang") then read as
# overseas.
TRIP_SOCIAL_CATEGORY = 1
TRIP_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
_TITLE_CODE = re.compile(r"\s*[（(]MJ\d+[)）]\s*$")


class TripComOfficialCollector(OfficialCollectorBase):
    """careers.ctrip.com (careers.trip.com is the overseas front end of the
    same API). ~400 social roles with the full description in the list, so
    every page is read and the profile filter applies."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("trip_com"),
            method="json",
            parser_name="ctrip-hrrecruit-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": TRIP_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Origin": TRIP_ROOT,
                "Referer": f"{TRIP_ROOT}/",
            },
            cookies={"language": "zh_CN"},
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                response = client.post(
                    f"{TRIP_ROOT}/api/hrrecruit/getJobAd",
                    json={
                        "condition": {
                            "fromId": [],
                            "keyword": "",
                            "kind": [],
                            "country": [],
                            "city": [],
                            "bucode": [],
                            "jobFamilyCode": [],
                            "jobFamilyGroupCode": [],
                            "category": TRIP_SOCIAL_CATEGORY,
                        },
                        "pager": {"index": str(page), "size": str(TRIP_PAGE_SIZE)},
                        "head": {"language": "zh_CN", "version": "1"},
                    },
                )
                response.raise_for_status()
                payload = response.json()
                if str(payload.get("retCode")) != "201":
                    raise RuntimeError(
                        f"Trip.com API returned {payload.get('retCode')}: {payload.get('retMessage')}"
                    )
                value = payload.get("retValue") or {}
                rows = value.get("recruitJobAdList") or []
                for job in parse_trip_jobs(payload):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    if not self.accepts(job["title"], job["location"]):
                        continue
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                if not rows or page * TRIP_PAGE_SIZE >= int(value.get("total") or 0):
                    break
        return jobs


def parse_trip_jobs(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    for item in (payload.get("retValue") or {}).get("recruitJobAdList") or []:
        source_job_id = str(item.get("fromId") or item.get("id") or "").strip()
        title = _TITLE_CODE.sub("", str(item.get("jobTitle") or "")).strip()
        if not source_job_id or not title:
            continue
        location = str(item.get("cityName") or "").strip() or "Unknown"
        category = classify_official_location(location)
        sections = [
            _clean_html(str(value))
            for value in (item.get("duty"), item.get("requirements"))
            if value
        ]
        metadata = [
            f"{label}: {item[key]}"
            for label, key in (("Business", "buName"), ("Job family", "jobFamilyGroupName"))
            if item.get(key)
        ]
        if metadata:
            sections.append("\n".join(metadata))
        description = "\n\n".join(section for section in sections if section)
        source_url = f"{TRIP_ROOT}/#/experienced/job-detail/{source_job_id}"
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": TRIP_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("publishDate"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs


def _clean_html(value: str) -> str:
    return BeautifulSoup(value, "html.parser").get_text("\n", strip=True)
