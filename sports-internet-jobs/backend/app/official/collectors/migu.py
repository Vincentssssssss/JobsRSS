import re
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

MIGU_ROOT = "https://www.migu.cn"
MIGU_API = f"{MIGU_ROOT}/api/starfish-server-web/recruit"
MIGU_COMPANY = "MIGU / 咪咕"
MIGU_PAGE_SIZE = 100
# jobFlag 1 is 社会招聘 (the portal also serves campus and intern lists).
MIGU_SOCIAL_FLAG = 1
MIGU_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
_PLACE_SEPARATORS = re.compile(r"\s*[，,、/]\s*")


class MiguOfficialCollector(OfficialCollectorBase):
    """www.migu.cn/join social list. The list has no description, so the
    detail endpoint is called for each role that passes the profile filter."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("migu"),
            method="json",
            parser_name="migu-recruit-json",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": MIGU_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Referer": f"{MIGU_ROOT}/join/recruitmentSociety",
                "token": "",
            },
        ) as client:
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                payload = _post(
                    client,
                    f"{MIGU_API}/list",
                    {
                        "jobFunctions": [],
                        "jobAddress": [],
                        "organizationNames": [],
                        "jobFlag": MIGU_SOCIAL_FLAG,
                        "pageNum": page,
                        "pageSize": MIGU_PAGE_SIZE,
                    },
                )
                records = payload.get("records") or []
                for record in records:
                    listed = parse_migu_job(record)
                    if listed is None or listed["source_job_id"] in seen:
                        continue
                    seen.add(listed["source_job_id"])
                    if not self.accepts(listed["title"], listed["location"]):
                        continue
                    detail = _post(client, f"{MIGU_API}/detail", {"id": record.get("id")})
                    job = parse_migu_job(detail.get("record") or record)
                    if job is not None:
                        jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                paging = payload.get("pagingInfo") or {}
                if not records or page >= int(paging.get("pageCount") or 0):
                    break
        return jobs


def _post(client: httpx.Client, url: str, body: Dict[str, Any]) -> Dict[str, Any]:
    response = client.post(url, json=body)
    response.raise_for_status()
    payload = response.json()
    code = (payload.get("result") or {}).get("resultCode")
    if code != "2310000000":
        raise RuntimeError(f"MIGU API returned {code}")
    return payload


def parse_migu_job(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    source_job_id = str(item.get("id") or "").strip()
    title = str(item.get("jobName") or "").strip()
    if not source_job_id or not title:
        return None
    places = [part for part in _PLACE_SEPARATORS.split(str(item.get("jobAddress") or "")) if part]
    location = " / ".join(dict.fromkeys(places)) or "Unknown"
    category = classify_official_location(location)
    sections = [
        str(value).strip()
        for value in (item.get("jobDesc"), item.get("jobRequire"))
        if value and str(value).strip()
    ]
    metadata = [
        f"{label}: {item[key]}"
        for label, key in (
            ("Business", "organizationName"),
            ("Category", "jobFunction"),
            ("Experience", "jobLife"),
        )
        if item.get(key)
    ]
    if metadata:
        sections.append("\n".join(metadata))
    description = "\n\n".join(sections)
    source_url = f"{MIGU_ROOT}/join/recruitmentDetails?id={source_job_id}&jobFlag={MIGU_SOCIAL_FLAG}"
    return {
        "source_job_id": source_job_id,
        "company": MIGU_COMPANY,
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
