"""Avature career portals (``<tenant>.avature.net`` / ``.avature.cn``).

Search results are server-rendered HTML, ten per page regardless of
``jobRecordsPerPage``. Listing cards carry title, location and a description
snippet but no date, and detail pages carry no date either.
"""

import re
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

AVATURE_PAGE_SIZE = 10
AVATURE_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
_TOTAL = re.compile(r"of\s+([\d,]+)\s+results", re.IGNORECASE)
_JOB_ID = re.compile(r"/JobDetail/(?:.*/)?(\d+)/?$")


class AvatureCollector(OfficialCollectorBase):
    """Collects every posting matching ``filters``. Postings that also match
    ``detail_filters`` (e.g. head-office roles) get a detail request for the
    full description; the rest keep the listing snippet, which keeps hundreds
    of store postings to one request per ten jobs."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(
        self,
        source_id: str,
        company: str,
        portal_root: str,
        filters: Optional[Mapping[str, str]] = None,
        detail_filters: Optional[Mapping[str, str]] = None,
    ) -> None:
        super().__init__(get_official_source(source_id), method="html", parser_name="avature-html")
        self.company = company
        self.portal_root = portal_root.rstrip("/")
        self.filters = dict(filters or {})
        self.detail_filters = dict(detail_filters) if detail_filters else None

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        limit = settings.official_source_max_jobs_per_source
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            follow_redirects=True,
            headers={"User-Agent": AVATURE_USER_AGENT},
        ) as client:
            listings = self._list(client, self.filters, limit)
            detail_ids: Set[str] = set()
            if self.detail_filters:
                detail_ids = {
                    item["source_job_id"]
                    for item in self._list(client, {**self.filters, **self.detail_filters}, limit)
                }
            rows: List[Dict[str, Any]] = []
            for listing in listings:
                if not self.accepts(listing["title"], listing["location"]):
                    continue
                description = listing["snippet"]
                if listing["source_job_id"] in detail_ids:
                    response = client.get(listing["source_url"])
                    if response.status_code == 200:
                        description = parse_avature_description(response.text) or description
                rows.append(build_avature_row(listing, description, company=self.company))
        return rows[:limit]

    def _list(
        self, client: httpx.Client, filters: Mapping[str, str], limit: int
    ) -> List[Dict[str, Any]]:
        settings = get_settings()
        listings: List[Dict[str, Any]] = []
        seen: Set[str] = set()
        for page in range(settings.official_source_max_pages_per_source):
            params: Dict[str, Any] = {
                **filters,
                "jobRecordsPerPage": AVATURE_PAGE_SIZE,
                "jobOffset": page * AVATURE_PAGE_SIZE,
            }
            if filters:
                params["listFilterMode"] = 1
            response = client.get(f"{self.portal_root}/SearchJobs", params=params)
            response.raise_for_status()
            batch, total = parse_avature_search_page(response.text)
            fresh = [item for item in batch if item["source_job_id"] not in seen]
            seen.update(item["source_job_id"] for item in fresh)
            listings.extend(fresh)
            if not fresh or len(listings) >= limit or (total is not None and len(listings) >= total):
                break
        return listings


def parse_avature_search_page(html: str) -> Tuple[List[Dict[str, Any]], Optional[int]]:
    soup = BeautifulSoup(html, "html.parser")
    listings: List[Dict[str, Any]] = []
    for card in soup.select("article.article--result"):
        link = card.select_one(".article__header__text__title a") or card.select_one("a[href*='JobDetail']")
        if link is None:
            continue
        href = str(link.get("href") or "")
        match = _JOB_ID.search(href)
        title = link.get_text(" ", strip=True)
        if not match or not title:
            continue
        subtitle = card.select_one(".article__header__text__subtitle")
        parts = [part.strip() for part in (subtitle.get_text(" ", strip=True) if subtitle else "").split("·")]
        location = ", ".join(dict.fromkeys(part for part in parts if part)) or "Unknown"
        snippet_node = card.select_one(".article__content")
        snippet = snippet_node.get_text(" ", strip=True) if snippet_node else ""
        listings.append(
            {
                "source_job_id": match.group(1),
                "title": title,
                "location": location,
                "snippet": snippet,
                "source_url": href,
            }
        )
    text = soup.get_text(" ", strip=True)
    total_match = _TOTAL.search(text)
    total = int(total_match.group(1).replace(",", "")) if total_match else None
    return listings, total


def parse_avature_description(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    node = soup.select_one(".article__content--rich-text")
    return node.get_text("\n", strip=True) if node else ""


def build_avature_row(listing: Dict[str, Any], description: str, *, company: str) -> Dict[str, Any]:
    source_job_id = listing["source_job_id"]
    title = listing["title"]
    location = listing["location"]
    source_url = listing["source_url"]
    return {
        "source_job_id": source_job_id,
        "company": company,
        "title": title,
        "location": location,
        "description": description,
        "source_url": source_url,
        "apply_url": source_url,
        "posted_at": None,
        "content_hash": OfficialCollectorBase.build_hash(
            source_job_id, title, company, location, description, source_url
        ),
        "location_category": classify_official_location(location).value,
    }


class LululemonOfficialCollector(AvatureCollector):
    """lululemon China runs its own Avature portal (the global
    careers.lululemon.com lists no mainland roles). Store Support Centre
    (head-office) postings get full descriptions; store postings keep the
    listing snippet."""

    def __init__(self) -> None:
        super().__init__(
            "lululemon",
            "lululemon / 露露乐蒙",
            "https://lululemonincchina.avature.cn/en_US/careers",
            detail_filters={"6744": "436"},
        )
