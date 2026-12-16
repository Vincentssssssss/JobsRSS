"""快手 Kuaishou social recruitment (zhaopin.kuaishou.cn).

The list endpoint wants a "sign" header: HMAC-SHA256 over the timestamp, the
sorted query string and a salt, keyed by that salt. The salt is a constant in
the portal's public JavaScript (src/utils/sinature.ts), not an account secret;
KUAISHOU_SIGN_SALT overrides it if the portal rotates it.

The social list is only ~700 roles: sweeping it takes ~8 calls, fewer than
one "name" search per profile keyword, and also keeps titles that match the
profile's role words but none of its search keywords. So the whole list is
swept and filtered by title here."""

import hashlib
import hmac
import logging
import os
import time
from typing import Any, Dict, List, Mapping, Optional
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

logger = logging.getLogger(__name__)

KUAISHOU_ROOT = "https://zhaopin.kuaishou.cn"
KUAISHOU_API = f"{KUAISHOU_ROOT}/recruit/e/api/v1"
KUAISHOU_COMPANY = "Kuaishou / 快手"
KUAISHOU_PAGE_SIZE = 100
KUAISHOU_DEFAULT_SIGN_SALT = "652f962a-0575-4575-98d2-f04e2291bee2"
# C001 is full-time; socialr is the social (experienced) recruiting project.
KUAISHOU_QUERY = {"positionNatureCode": "C001", "recruitProject": "socialr"}


def kuaishou_sign_salt() -> str:
    return os.environ.get("KUAISHOU_SIGN_SALT") or KUAISHOU_DEFAULT_SIGN_SALT


def _canonical_query(query: Mapping[str, Any]) -> str:
    parts = []
    for key in sorted(query):
        value = query[key]
        values = value if isinstance(value, (list, tuple)) else [value]
        kept = sorted(str(item) for item in values if item is not None and item != "")
        if kept:
            # Matches the browser's encodeURIComponent with %20 written as "+".
            encoded = ",".join(quote(item, safe="-_.!~*'()").replace("%20", "+") for item in kept)
            parts.append(f"{key}={encoded}")
    return "&".join(parts)


def kuaishou_sign(query: Mapping[str, Any], timestamp_ms: int, salt: Optional[str] = None) -> str:
    salt = salt or kuaishou_sign_salt()
    message = f"{timestamp_ms}{_canonical_query(query)}{salt}"
    return hmac.new(salt.encode(), message.encode(), hashlib.sha256).hexdigest()


class KuaishouOfficialCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(
            get_official_source("kuaishou"), method="signed_json", parser_name="kuaishou-official-json"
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
                "Referer": f"{KUAISHOU_ROOT}/",
                "Accept": "application/json, text/plain, */*",
            },
        ) as client:
            city_names = self._city_names(client)
            for page in range(1, settings.official_source_max_pages_per_source + 1):
                try:
                    result = self._fetch_page(client, page)
                except (httpx.HTTPError, RuntimeError, ValueError) as exc:
                    if page == 1:
                        raise
                    logger.warning("Kuaishou list page %s failed: %s", page, exc)
                    break
                items = result.get("list") or []
                for job in parse_kuaishou_jobs(items, city_names):
                    if self.accepts(job["title"], job["location"]):
                        jobs.setdefault(job["source_job_id"], job)
                total = int(result.get("total") or 0)
                if len(items) < KUAISHOU_PAGE_SIZE or page * KUAISHOU_PAGE_SIZE >= total:
                    break
        return list(jobs.values())[: settings.official_source_max_jobs_per_source]

    def _city_names(self, client: httpx.Client) -> Dict[str, str]:
        try:
            response = client.get(
                f"{KUAISHOU_API}/dictionary/batch", params={"types": "workLocation"}
            )
            response.raise_for_status()
            entries = ((response.json().get("result") or {}).get("workLocation")) or []
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Kuaishou city dictionary failed: %s", exc)
            return {}
        return {
            str(entry["code"]): str(entry.get("name") or entry["code"])
            for entry in entries
            if isinstance(entry, dict) and entry.get("code")
        }

    def _fetch_page(self, client: httpx.Client, page: int) -> Dict[str, Any]:
        query = {"pageNum": page, "pageSize": KUAISHOU_PAGE_SIZE, **KUAISHOU_QUERY}
        timestamp = int(time.time() * 1000)
        response = client.get(
            f"{KUAISHOU_API}/open/positions/simple",
            params=query,
            headers={"sign": kuaishou_sign(query, timestamp), "signTimestamp": str(timestamp)},
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0 or not isinstance(body.get("result"), dict):
            raise RuntimeError(f"Kuaishou position list failed: {body.get('message')}")
        return body["result"]


def kuaishou_job_url(position_id: str) -> str:
    return f"{KUAISHOU_ROOT}/#/official/social/job-info/{position_id}"


def parse_kuaishou_jobs(
    items: List[Dict[str, Any]], city_names: Optional[Mapping[str, str]] = None
) -> List[Dict[str, Any]]:
    city_names = city_names or {}
    jobs: List[Dict[str, Any]] = []
    for item in items:
        source_job_id = str(item.get("id") or "").strip()
        title = str(item.get("name") or "").strip()
        if not source_job_id or not title:
            continue
        codes = item.get("workLocationsCode") or [item.get("workLocationCode")]
        location = " / ".join(
            dict.fromkeys(city_names.get(str(code), str(code)) for code in codes if code)
        ) or "Unknown"
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        sections = [
            ("职位描述", item.get("description")),
            ("任职要求", item.get("positionDemand")),
        ]
        description = "\n\n".join(
            f"{label}：\n{str(text).strip()}" for label, text in sections if text and str(text).strip()
        )
        source_url = kuaishou_job_url(source_job_id)
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": KUAISHOU_COMPANY,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("releaseTime") or item.get("updateTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs
