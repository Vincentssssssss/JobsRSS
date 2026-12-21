"""LinkedIn guest job search (no login): HTML job cards from the seeMoreJobPostings API.

LinkedIn rate-limits guests hard (HTTP 429, then a login wall). The collector
waits between requests and on the first 429 stops and keeps what it has.
LinkedIn postings in mainland China are mostly titled in English, so it
searches English role keywords rather than the profile's Chinese board list.
"""

import re
from typing import Any, Dict, List, Tuple

from bs4 import BeautifulSoup

from app.official.collectors.job_board import (
    BoardBlocked,
    JobBoardCollector,
    board_queries,
    board_row,
)

LINKEDIN_SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
LINKEDIN_PAGE_SIZE = 10
LINKEDIN_REQUEST_DELAY_SECONDS = 4.0
LINKEDIN_KEYWORDS = (
    "merchandising director",
    "buyer",
    "category manager",
    "e-commerce director",
    "marketplace",
    "key account director",
    "channel director",
    "distributor",
    "business development director",
    "brand partnership",
    "supply chain director",
    "demand planning",
    "business planning",
    "sports",
    "outdoor",
)
LINKEDIN_LOCATIONS = {
    "上海": "Shanghai, China",
    "杭州": "Hangzhou, Zhejiang, China",
    "苏州": "Suzhou, Jiangsu, China",
    "南京": "Nanjing, Jiangsu, China",
    "宁波": "Ningbo, Zhejiang, China",
    "北京": "Beijing, China",
    "广州": "Guangzhou, Guangdong, China",
    "深圳": "Shenzhen, Guangdong, China",
}
_JOB_URN = re.compile(r"jobPosting:(\d+)")
_VIEW_ID = re.compile(r"/jobs/view/[^/?]*?-?(\d+)(?:[/?]|$)")


def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def parse_linkedin_cards(html: str) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html or "", "html.parser")
    rows = []
    for card in soup.select("div.base-card, div.job-search-card"):
        urn = card.get("data-entity-urn") or ""
        link = card.select_one("a.base-card__full-link") or card.select_one("a[href*='/jobs/view/']")
        href = (link.get("href") if link else "") or ""
        match = _JOB_URN.search(urn) or _VIEW_ID.search(href)
        title = _text(card.select_one(".base-search-card__title"))
        company = _text(card.select_one(".base-search-card__subtitle"))
        if not match or not title or not company:
            continue
        job_id = match.group(1)
        location = _text(card.select_one(".job-search-card__location"))
        time_node = card.select_one("time")
        posted_at = time_node.get("datetime") if time_node else None
        rows.append(
            board_row(
                source_job_id=job_id,
                company=company,
                title=title,
                location=location,
                description="",
                url=f"https://www.linkedin.com/jobs/view/{job_id}/",
                posted_at=posted_at,
            )
        )
    return rows


class LinkedInCollector(JobBoardCollector):
    city_codes = LINKEDIN_LOCATIONS
    request_delay_seconds = LINKEDIN_REQUEST_DELAY_SECONDS

    def __init__(self) -> None:
        super().__init__("linkedin", parser_name="linkedin-guest-search-html", method="html")

    def queries(self) -> List[Tuple[str, str, str]]:
        cities = dict.fromkeys((city, code) for _, city, code in board_queries(self.city_codes))
        return [(keyword, city, code) for city, code in cities for keyword in LINKEDIN_KEYWORDS]

    def search_page(self, session, keyword: str, city_code: str, page: int):
        response = session.get(
            LINKEDIN_SEARCH_URL,
            params={"keywords": keyword, "location": city_code, "start": page * LINKEDIN_PAGE_SIZE},
            headers={"Accept-Language": "en-US,en;q=0.9"},
        )
        if response.status_code in (429, 999):
            raise BoardBlocked(f"LinkedIn HTTP {response.status_code} (rate limited)")
        if response.status_code == 400 or not response.text.strip():
            return [], False
        response.raise_for_status()
        rows = parse_linkedin_cards(response.text)
        return rows, len(rows) >= LINKEDIN_PAGE_SIZE
