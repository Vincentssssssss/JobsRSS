"""Eightfold PCS career sites (``/api/pcsx/search`` + ``/api/pcsx/position_details``)."""

from typing import Any, Dict, List, Optional, Sequence

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

# pcsx search returns at most 10 positions per request.
EIGHTFOLD_PAGE_SIZE = 10
EIGHTFOLD_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)


class EightfoldPcsxCollector(OfficialCollectorBase):
    """``location`` searches match standardized locations, so "China" finds
    every mainland city; Shanghai is searched too in case a posting only
    carries the city."""

    def __init__(
        self,
        source_id: str,
        company: str,
        site_root: str,
        domain: str,
        locations: Sequence[str] = ("China", "Shanghai"),
    ) -> None:
        super().__init__(get_official_source(source_id), method="json", parser_name="eightfold-pcsx-json")
        self.company = company
        self.site_root = site_root.rstrip("/")
        self.domain = domain
        self.locations = tuple(locations)

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        limit = settings.official_source_max_jobs_per_source
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={"User-Agent": EIGHTFOLD_USER_AGENT, "Accept": "application/json"},
        ) as client:
            positions: Dict[str, Dict[str, Any]] = {}
            for location in self.locations:
                for page in range(settings.official_source_max_pages_per_source):
                    response = client.get(
                        f"{self.site_root}/api/pcsx/search",
                        params={
                            "domain": self.domain,
                            "query": "",
                            "location": location,
                            "sort_by": "timestamp",
                            "start": page * EIGHTFOLD_PAGE_SIZE,
                            "num": EIGHTFOLD_PAGE_SIZE,
                        },
                    )
                    response.raise_for_status()
                    batch = (response.json().get("data") or {}).get("positions") or []
                    for position in batch:
                        positions.setdefault(str(position.get("id")), position)
                    if len(batch) < EIGHTFOLD_PAGE_SIZE or len(positions) >= limit:
                        break
            rows: List[Dict[str, Any]] = []
            for position in positions.values():
                if not self.accepts(str(position.get("name") or ""), eightfold_location(position)):
                    continue
                detail: Dict[str, Any] = {}
                response = client.get(
                    f"{self.site_root}/api/pcsx/position_details",
                    params={"position_id": position.get("id"), "domain": self.domain},
                )
                if response.status_code == 200:
                    detail = response.json().get("data") or {}
                row = parse_eightfold_position(position, detail, company=self.company, site_root=self.site_root)
                if row is not None:
                    rows.append(row)
                if len(rows) >= limit:
                    break
        return rows


def eightfold_location(position: Dict[str, Any]) -> str:
    values = [str(value).strip() for value in position.get("locations") or [] if str(value).strip()]
    return " / ".join(dict.fromkeys(values))


def parse_eightfold_position(
    position: Dict[str, Any], detail: Dict[str, Any], *, company: str, site_root: str
) -> Optional[Dict[str, Any]]:
    source_job_id = str(position.get("displayJobId") or position.get("id") or "").strip()
    title = str(detail.get("name") or position.get("name") or "").strip()
    if not source_job_id or not title:
        return None
    location = eightfold_location(detail) or eightfold_location(position) or "Unknown"
    description = BeautifulSoup(str(detail.get("jobDescription") or ""), "html.parser").get_text(
        "\n", strip=True
    )
    path = str(position.get("positionUrl") or f"/careers/job/{position.get('id')}")
    source_url = f"{site_root.rstrip('/')}{path}"
    return {
        "source_job_id": source_job_id,
        "company": company,
        "title": title,
        "location": location,
        "description": description,
        "source_url": source_url,
        "apply_url": source_url,
        "posted_at": position.get("postedTs") or detail.get("postedTs"),
        "content_hash": OfficialCollectorBase.build_hash(
            source_job_id, title, company, location, description, source_url
        ),
        "location_category": classify_official_location(location).value,
    }


class OnRunningOfficialCollector(EightfoldPcsxCollector):
    def __init__(self) -> None:
        super().__init__("on_running", "On / 昂跑", "https://jobs.on.com", "on.com")
