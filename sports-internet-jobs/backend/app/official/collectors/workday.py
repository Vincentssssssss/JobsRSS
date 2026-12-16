"""Workday candidate-experience (``/wday/cxs``) collectors.

The tenant hosts (``<tenant>.wd<N>.myworkdayjobs.com``) sit behind a Cloudflare
managed challenge for datacenter IPs, while the shared
``wd<N>.myworkdaysite.com`` host serves the same cxs API without it. Requests go
to myworkdaysite first and fall back to the tenant host; links stored on jobs
use the tenant host, which browsers open normally.
"""

import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

# The cxs search endpoint rejects limit > 20.
WORKDAY_PAGE_SIZE = 20
WORKDAY_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
# Used only when a tenant exposes no China facet value at all.
WORKDAY_FALLBACK_SEARCH_TEXTS = ("China", "Shanghai")

_CHINA_TEXT = re.compile(r"china|中国|\bprc\b|\bcn\b", re.IGNORECASE)
_NOT_MAINLAND = re.compile(
    r"hong\s*kong|kowloon|macau|macao|taiwan|taipei|香港|澳门|台湾|臺灣", re.IGNORECASE
)
_CJK = re.compile(r"[\u3400-\u9fff]")
_DAYS_AGO = re.compile(r"(\d+)\+?\s*days?\s+ago", re.IGNORECASE)
_CONFIRMED = {
    LocationCategory.CONFIRMED_SHANGHAI,
    LocationCategory.CONFIRMED_YANGTZE_DELTA,
    LocationCategory.CONFIRMED_MAINLAND,
}


class WorkdayCollector(OfficialCollectorBase):
    """Every mainland China posting of one Workday career site.

    China is selected with the site's own facets: a country facet value naming
    China when the site has one, otherwise every mainland value of its
    location facet (Nike only exposes cities). Each posting's detail is fetched
    for the description, the exact posting date and all of its locations.
    """

    naive_timezone = CHINA_TIMEZONE

    def __init__(
        self,
        source_id: str,
        company: str,
        tenant: str,
        site: str,
        data_center: str,
        parser_name: str = "workday-cxs-json",
    ) -> None:
        super().__init__(get_official_source(source_id), method="json", parser_name=parser_name)
        self.company = company
        self.tenant = tenant
        self.site = site
        self.data_center = data_center
        self.public_root = f"https://{tenant}.{data_center}.myworkdayjobs.com/{site}"
        self.api_roots = [
            f"https://{data_center}.myworkdaysite.com/wday/cxs/{tenant}/{site}",
            f"https://{tenant}.{data_center}.myworkdayjobs.com/wday/cxs/{tenant}/{site}",
        ]

    def keep(self, row: Dict[str, Any], detail: Dict[str, Any]) -> bool:
        """Hook for collectors that share a tenant with another brand."""
        return True

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        limit = settings.official_source_max_jobs_per_source
        with self._client() as client:
            first = self._search(client, {}, 0, "")
            facets = workday_china_facets(first.get("facets") or [])
            if facets:
                postings = self._list(client, facets, "", limit)
                fallback_location = "China"
            else:
                postings = []
                for text in WORKDAY_FALLBACK_SEARCH_TEXTS:
                    postings += [
                        posting
                        for posting in self._list(client, {}, text, limit)
                        if _maybe_mainland(posting.get("locationsText"))
                    ]
                fallback_location = ""
            rows: List[Dict[str, Any]] = []
            seen: set = set()
            job_ids: set = set()
            today = datetime.now(CHINA_TIMEZONE).date()
            for posting in postings:
                path = str(posting.get("externalPath") or "")
                if not path or path in seen:
                    continue
                seen.add(path)
                detail = self._detail(client, path)
                row = parse_workday_job(
                    posting,
                    detail,
                    company=self.company,
                    public_root=self.public_root,
                    today=today,
                    fallback_location=fallback_location,
                )
                if row is None or not self.accepts(row["title"], row["location"]):
                    continue
                if not self.keep(row, detail):
                    continue
                if row["source_job_id"] in job_ids:
                    continue
                job_ids.add(row["source_job_id"])
                rows.append(row)
                if len(rows) >= limit:
                    break
        return rows

    def _client(self) -> httpx.Client:
        settings = get_settings()
        return httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": WORKDAY_USER_AGENT,
                "Accept": "application/json",
                "Accept-Language": "en-US",
                "Content-Type": "application/json",
            },
        )

    def _search(
        self, client: httpx.Client, facets: Dict[str, List[str]], offset: int, text: str
    ) -> Dict[str, Any]:
        body = {
            "appliedFacets": facets,
            "limit": WORKDAY_PAGE_SIZE,
            "offset": offset,
            "searchText": text,
        }
        last_error: Optional[Exception] = None
        for index, root in enumerate(list(self.api_roots)):
            try:
                response = client.post(f"{root}/jobs", json=body)
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                continue
            if index:
                # Stick with the host that answered for the rest of the run.
                self.api_roots.insert(0, self.api_roots.pop(index))
            return payload
        raise RuntimeError(f"Workday search failed for {self.tenant}/{self.site}: {last_error}")

    def _list(
        self, client: httpx.Client, facets: Dict[str, List[str]], text: str, limit: int
    ) -> List[Dict[str, Any]]:
        settings = get_settings()
        postings: List[Dict[str, Any]] = []
        total: Optional[int] = None
        for page in range(settings.official_source_max_pages_per_source):
            payload = self._search(client, facets, page * WORKDAY_PAGE_SIZE, text)
            batch = payload.get("jobPostings") or []
            # Workday only reports the total on the first page (later pages say 0).
            if total is None:
                total = int(payload.get("total") or 0)
            postings.extend(batch)
            if len(batch) < WORKDAY_PAGE_SIZE or len(postings) >= min(total, limit):
                break
        return postings

    def _detail(self, client: httpx.Client, external_path: str) -> Dict[str, Any]:
        try:
            response = client.get(f"{self.api_roots[0]}{external_path}")
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError):
            return {}


def workday_china_facets(facets: Iterable[Dict[str, Any]]) -> Dict[str, List[str]]:
    """``appliedFacets`` selecting mainland China, or ``{}`` when the site has
    no China value (then it currently has no China postings either)."""
    flat = list(_flatten_facets(facets))
    for facet in flat:
        parameter = str(facet.get("facetParameter") or "")
        if "country" not in parameter.lower():
            continue
        ids = [
            str(value["id"])
            for value in facet.get("values") or []
            if value.get("id") and _is_china_country(str(value.get("descriptor") or ""))
        ]
        if ids:
            return {parameter: ids}
    location_facets = [
        facet
        for facet in flat
        if "location" in str(facet.get("facetParameter") or "").lower()
        and "country" not in str(facet.get("facetParameter") or "").lower()
    ]
    # "locations" is the most granular; region/state facets only as a fallback.
    location_facets.sort(key=lambda facet: facet.get("facetParameter") != "locations")
    for facet in location_facets:
        ids = [
            str(value["id"])
            for value in facet.get("values") or []
            if value.get("id") and _is_mainland_place(str(value.get("descriptor") or ""))
        ]
        if ids:
            return {str(facet["facetParameter"]): ids}
    return {}


def parse_workday_posted_on(text: Any, today: date) -> Optional[str]:
    """Workday lists only relative dates. "Posted 30+ Days Ago" has no usable
    date, so it stays None rather than pretending the job is 30 days old."""
    value = str(text or "").strip().lower()
    if not value or "+" in value:
        return None
    if "today" in value:
        return today.isoformat()
    if "yesterday" in value:
        return (today - timedelta(days=1)).isoformat()
    match = _DAYS_AGO.search(value)
    if match:
        return (today - timedelta(days=int(match.group(1)))).isoformat()
    return None


def parse_workday_job(
    posting: Dict[str, Any],
    detail: Dict[str, Any],
    *,
    company: str,
    public_root: str,
    today: date,
    fallback_location: str = "",
) -> Optional[Dict[str, Any]]:
    info = detail.get("jobPostingInfo") or {}
    external_path = str(posting.get("externalPath") or "")
    bullets = posting.get("bulletFields") or []
    source_job_id = str(
        info.get("jobReqId") or (bullets[0] if bullets else "") or external_path.rsplit("/", 1)[-1]
    ).strip()
    title = str(info.get("title") or posting.get("title") or "").strip()
    if not source_job_id or not title:
        return None
    locations = [info.get("location")] + list(info.get("additionalLocations") or [])
    location = " / ".join(dict.fromkeys(str(value).strip() for value in locations if value))
    if not location:
        listed = str(posting.get("locationsText") or "").strip()
        # "3 Locations" says nothing about where; the China facet does.
        location = fallback_location if re.fullmatch(r"\d+\s+locations?", listed, re.I) else listed
    location = location or fallback_location or "Unknown"
    country = str((info.get("country") or {}).get("descriptor") or "")
    # Site names like "PGS China Office" or "ASIA > CHN > Zhong Shan > ..." name
    # no city the classifier knows; the posting's country still says China.
    if (
        classify_official_location(location) == LocationCategory.EXCLUDED
        and _is_china_country(country)
    ):
        location = f"{location} / {country}"
    description = BeautifulSoup(str(info.get("jobDescription") or ""), "html.parser").get_text(
        "\n", strip=True
    )
    source_url = str(info.get("externalUrl") or f"{public_root}{external_path}")
    posted_at = info.get("startDate") or parse_workday_posted_on(
        info.get("postedOn") or posting.get("postedOn"), today
    )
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
        "hiring_organization": str((detail.get("hiringOrganization") or {}).get("name") or ""),
    }


def is_converse_posting(row: Dict[str, Any]) -> bool:
    text = f"{row.get('title', '')} {row.get('hiring_organization', '')}".lower()
    return "converse" in text


def _flatten_facets(facets: Iterable[Dict[str, Any]]) -> Iterable[Dict[str, Any]]:
    for facet in facets or []:
        values = facet.get("values") or []
        if any(isinstance(value, dict) and "values" in value for value in values):
            yield from _flatten_facets(values)
        else:
            yield facet


def _is_china_country(descriptor: str) -> bool:
    """"China", "China Mainland", "Baotou, China Mainland" (a city the location
    classifier does not know) but not "Hong Kong, China" or "Taiwan, China"."""
    return bool(_CHINA_TEXT.search(descriptor)) and not _NOT_MAINLAND.search(descriptor)


def _is_mainland_place(descriptor: str) -> bool:
    if _is_china_country(descriptor):
        return True
    # Chinese-only labels would pass the classifier's catch-all for CJK text.
    return not _CJK.search(descriptor) and classify_official_location(descriptor) in _CONFIRMED


def _maybe_mainland(locations_text: Any) -> bool:
    text = str(locations_text or "")
    return bool(re.fullmatch(r"\d+\s+locations?", text, re.I)) or (
        classify_official_location(text) != LocationCategory.EXCLUDED
    )


class NikeOfficialCollector(WorkdayCollector):
    """Converse posts on the same tenant; its rows belong to ``converse``."""

    def __init__(self) -> None:
        super().__init__("nike", "Nike / 耐克", tenant="nike", site="nke", data_center="wd1")

    def keep(self, row: Dict[str, Any], detail: Dict[str, Any]) -> bool:
        return not is_converse_posting(row)


class ConverseOfficialCollector(WorkdayCollector):
    def __init__(self) -> None:
        super().__init__("converse", "Converse / 匡威", tenant="nike", site="nke", data_center="wd1")

    def keep(self, row: Dict[str, Any], detail: Dict[str, Any]) -> bool:
        return is_converse_posting(row)


class PumaOfficialCollector(WorkdayCollector):
    """about.puma.com/en/careers/job-openings mirrors this tenant (and lists fewer
    China roles), so Workday is the source."""

    def __init__(self) -> None:
        super().__init__("puma", "PUMA / 彪马", tenant="puma", site="Jobs_at_Puma", data_center="wd502")


class DeckersOfficialCollector(WorkdayCollector):
    def __init__(self) -> None:
        super().__init__(
            "deckers", "Deckers / 德克斯 (HOKA, UGG)", tenant="deckers", site="Deckers", data_center="wd5"
        )


class VfOfficialCollector(WorkdayCollector):
    def __init__(self) -> None:
        super().__init__(
            "vf",
            "VF Corp / 威富 (The North Face, Vans, Timberland)",
            tenant="vfc",
            site="vfc_careers",
            data_center="wd5",
        )


class ColumbiaOfficialCollector(WorkdayCollector):
    def __init__(self) -> None:
        super().__init__(
            "columbia",
            "Columbia Sportswear / 哥伦比亚",
            tenant="columbiasportswearcompany",
            site="CSC_Careers",
            data_center="wd5",
        )


class NewBalanceOfficialCollector(WorkdayCollector):
    """jobs.newbalance.com (Phenom) fronts this tenant. New Balance China does not
    post on it; it asks applicants to email Career_China@newbalance.com."""

    def __init__(self) -> None:
        super().__init__(
            "new_balance", "New Balance / 新百伦", tenant="newbalance", site="Careers", data_center="wd1"
        )
