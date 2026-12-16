"""SAP SuccessFactors career sites.

* Recruiting Marketing (RMK, "jobs2web") sites such as jobs.adidas-group.com and
  careers.underarmour.com render search results as HTML, either as a table
  (``tr.data-row``) or as tiles (``li.job-tile``). Their location search is a
  geocoded radius, which misses cities, so the collector pages through every
  posting and filters locally; only mainland postings get a detail request.
* Classic career sites (``career<N>.successfactors.*/career?company=<id>``)
  publish every posting in one XML feed.
"""

import re
import xml.etree.ElementTree as ET
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import OfficialCollectorBase
from app.official.location import classify_official_location
from app.official.registry import get_official_source

SF_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
_RMK_TOTAL = re.compile(r"of\s+([\d,]+)")
_RMK_JOB_ID = re.compile(r"/(\d+)/?$")


class SuccessFactorsRmkCollector(OfficialCollectorBase):
    def __init__(self, source_id: str, company: str, site_root: str) -> None:
        super().__init__(get_official_source(source_id), method="html", parser_name="successfactors-rmk-html")
        self.company = company
        self.site_root = site_root.rstrip("/")

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        limit = settings.official_source_max_jobs_per_source
        rows: List[Dict[str, Any]] = []
        seen: set = set()
        with _client() as client:
            startrow = 0
            for _ in range(settings.official_source_max_pages_per_source):
                response = client.get(
                    f"{self.site_root}/search/",
                    params={
                        "q": "",
                        "sortColumn": "referencedate",
                        "sortDirection": "desc",
                        "startrow": startrow,
                    },
                )
                response.raise_for_status()
                listings, total = parse_rmk_search_page(response.text, self.site_root)
                for listing in listings:
                    if listing["source_job_id"] in seen:
                        continue
                    seen.add(listing["source_job_id"])
                    if not self.accepts(listing["title"], listing["location"]):
                        continue
                    detail = client.get(listing["source_url"])
                    detail_html = detail.text if detail.status_code == 200 else ""
                    rows.append(parse_rmk_job(listing, detail_html, company=self.company))
                    if len(rows) >= limit:
                        return rows
                startrow += len(listings)
                if not listings or total is None or startrow >= total:
                    break
        return rows


class SuccessFactorsXmlFeedCollector(OfficialCollectorBase):
    def __init__(self, source_id: str, company: str, host: str, company_id: str) -> None:
        super().__init__(get_official_source(source_id), method="xml", parser_name="successfactors-xml-feed")
        self.company = company
        self.host = host
        self.company_id = company_id

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        with _client() as client:
            response = client.get(
                f"https://{self.host}/career",
                params={
                    "company": self.company_id,
                    "career_ns": "job_listing_summary",
                    "resultType": "XML",
                },
            )
            response.raise_for_status()
        rows = [
            row
            for row in parse_sf_xml_feed(
                response.content, company=self.company, host=self.host, company_id=self.company_id
            )
            if self.accepts(row["title"], row["location"])
        ]
        return rows[: settings.official_source_max_jobs_per_source]


def parse_rmk_search_page(html: str, site_root: str) -> Tuple[List[Dict[str, Any]], Optional[int]]:
    soup = BeautifulSoup(html, "html.parser")
    listings: List[Dict[str, Any]] = []
    for row in soup.select("tr.data-row"):
        link = row.select_one("a.jobTitle-link") or row.select_one("a[href*='/job/']")
        location = row.select_one("span.jobLocation")
        posted = row.select_one("span.jobDate")
        listing = _rmk_listing(
            site_root,
            link.get("href") if link else "",
            link.get_text(" ", strip=True) if link else "",
            location.get_text(" ", strip=True) if location else "",
            posted.get_text(" ", strip=True) if posted else "",
        )
        if listing:
            listings.append(listing)
    for tile in soup.select("li.job-tile"):
        link = tile.select_one("a.jobTitle-link")
        location = tile.select_one("[id$='-desktop-section-location-value']")
        posted = tile.select_one("[id$='-desktop-section-date-value']")
        listing = _rmk_listing(
            site_root,
            tile.get("data-url") or (link.get("href") if link else ""),
            link.get_text(" ", strip=True) if link else "",
            location.get_text(" ", strip=True) if location else "",
            posted.get_text(" ", strip=True) if posted else "",
        )
        if listing:
            listings.append(listing)
    label = soup.select_one(".paginationLabel") or soup.select_one("#tile-search-results-label")
    match = _RMK_TOTAL.search(label.get_text(" ", strip=True)) if label else None
    total = int(match.group(1).replace(",", "")) if match else None
    return listings, total


def parse_rmk_job(listing: Dict[str, Any], detail_html: str, *, company: str) -> Dict[str, Any]:
    soup = BeautifulSoup(detail_html or "", "html.parser")
    body = soup.select_one("span.jobdescription") or soup.select_one("[itemprop='description']")
    description = body.get_text("\n", strip=True) if body else ""
    date_node = soup.select_one("meta[itemprop='datePosted']") or soup.select_one(
        "[data-careersite-propertyid='date']"
    )
    detail_date = ""
    if date_node is not None:
        detail_date = str(date_node.get("content") or date_node.get_text(" ", strip=True))
    posted_at = parse_sf_date(detail_date) or parse_sf_date(listing.get("posted_text"))
    location = listing["location"]
    source_job_id = listing["source_job_id"]
    title = listing["title"]
    source_url = listing["source_url"]
    return {
        "source_job_id": source_job_id,
        "company": company,
        "title": title,
        "location": location,
        "description": description,
        "source_url": source_url,
        "apply_url": source_url,
        "posted_at": posted_at,
        "content_hash": OfficialCollectorBase.build_hash(
            source_job_id, title, company, location, description, source_url
        ),
        "location_category": classify_official_location(location).value,
    }


def parse_sf_xml_feed(
    content: bytes, *, company: str, host: str, company_id: str
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for job in ET.fromstring(content).findall("Job"):
        source_job_id = (job.findtext("ReqId") or "").strip()
        title = (job.findtext("JobTitle") or "").strip()
        location = (job.findtext("Location") or "").strip()
        # A blank location on a global tenant is not evidence of China.
        if not source_job_id or not title or not location:
            continue
        description = BeautifulSoup(job.findtext("Job-Description") or "", "html.parser").get_text(
            "\n", strip=True
        )
        source_url = (
            f"https://{host}/career?company={company_id}"
            f"&career_ns=job_listing&career_job_req_id={source_job_id}"
        )
        rows.append(
            {
                "source_job_id": source_job_id,
                "company": company,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": parse_sf_date(job.findtext("Posted-Date")),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, company, location, description, source_url
                ),
                "location_category": classify_official_location(location).value,
            }
        )
    return rows


def parse_sf_date(value: Any) -> Optional[str]:
    """SuccessFactors dates as ISO dates: "Dec 16, 2026" (RMK listings),
    "Sun Dec 06 08:00:00 UTC 2026" (RMK datePosted) and "09/29/2026" (feed)."""
    text = " ".join(str(value or "").split())
    if not text:
        return None
    for pattern in ("%b %d, %Y", "%B %d, %Y", "%a %b %d %H:%M:%S UTC %Y", "%m/%d/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    return None


def _rmk_listing(
    site_root: str, href: Any, title: str, location: str, posted_text: str
) -> Optional[Dict[str, Any]]:
    href = str(href or "")
    match = _RMK_JOB_ID.search(href)
    if not match or not title:
        return None
    return {
        "source_job_id": match.group(1),
        "title": title,
        "location": location or "Unknown",
        "posted_text": posted_text,
        "source_url": urljoin(f"{site_root}/", href),
    }


def _client() -> httpx.Client:
    settings = get_settings()
    return httpx.Client(
        timeout=settings.official_source_timeout_seconds,
        verify=settings.official_source_verify_tls,
        follow_redirects=True,
        headers={"User-Agent": SF_USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
    )


class AdidasOfficialCollector(SuccessFactorsRmkCollector):
    def __init__(self) -> None:
        super().__init__("adidas", "adidas / 阿迪达斯", "https://jobs.adidas-group.com")


class UnderArmourOfficialCollector(SuccessFactorsRmkCollector):
    def __init__(self) -> None:
        super().__init__("under_armour", "Under Armour / 安德玛", "https://careers.underarmour.com")


class AsicsOfficialCollector(SuccessFactorsXmlFeedCollector):
    """The feed is ASICS America's; ASICS China has no career site of its own and
    recruits through third-party job boards."""

    def __init__(self) -> None:
        super().__init__("asics", "ASICS / 亚瑟士", "career5.successfactors.eu", "S003910448P")
