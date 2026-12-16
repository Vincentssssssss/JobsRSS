"""Variants of the shared ATS collectors for portals the base classes do not
cover: Beisen tenants searched nationwide, Feishu "saas-career" sites
(*.jobs.feishu.cn) and Moka organisations that split jobs across sites."""

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import httpx

from app.core.config import get_settings
from app.official.collectors.base import OfficialCollectorBase
from app.official.collectors.beisen import BeisenOfficialCollector, parse_beisen_jobs
from app.official.collectors.feishu_jobs import (
    FeishuJobsOfficialCollector,
    parse_feishu_jobs,
)
from app.official.collectors.moka import (
    MOKA_API_ROOT,
    MokaOfficialCollector,
    parse_moka_job,
)
from app.official.registry import (
    OFFICIAL_SOURCE_BY_ID,
    OfficialSourceSpec,
)

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
)
# Beisen appends the requisition code to every title: "策略产品经理(J10455)".
_BEISEN_TITLE_CODE = re.compile(r"\s*[（(]J\d+[)）]\s*$")


def resolve_spec(spec: OfficialSourceSpec) -> OfficialSourceSpec:
    """The registry entry once one exists for ``spec.source_id``, else ``spec``."""
    return OFFICIAL_SOURCE_BY_ID.get(spec.source_id, spec)


def clean_beisen_title(title: str) -> str:
    return _BEISEN_TITLE_CODE.sub("", title).strip() or title


class BeisenMainlandCollector(BeisenOfficialCollector):
    """Beisen (*.zhiye.com or a custom domain) without the base class's
    Shanghai-only filter. Category "1" is 社会招聘 on these tenants."""

    page_size = 100

    def __init__(
        self,
        source_id: str,
        company: str,
        portal_root: str,
        categories: Sequence[str] = ("1",),
    ) -> None:
        super().__init__(source_id=source_id, company=company, portal_root=portal_root.rstrip("/"))
        self.categories = list(categories)

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": BROWSER_USER_AGENT,
                "Referer": f"{self.portal_root}/social/jobs",
            },
        ) as client:
            for page_index in range(settings.official_source_max_pages_per_source):
                response = client.post(
                    f"{self.portal_root}/api/Jobad/GetJobAdPageList",
                    json=beisen_list_body(page_index, self.page_size, self.categories),
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("Code") not in (None, 200):
                    raise RuntimeError(f"Beisen API returned code {payload.get('Code')}")
                for job in parse_beisen_mainland_jobs(payload, self.company, self.portal_root):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                rows = payload.get("Data") or []
                total = int(payload.get("Count") or 0)
                if not rows or (page_index + 1) * self.page_size >= total:
                    break
        return jobs


def beisen_list_body(page_index: int, page_size: int, categories: Sequence[str]) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "PageIndex": page_index,
        "PageSize": page_size,
        "KeyWords": "",
        "SpecialType": 0,
        "PortalId": "",
        "DisplayFields": ["Category", "Kind", "LocId", "PostDate"],
    }
    if categories:
        body["Category"] = list(categories)
    return body


def parse_beisen_mainland_jobs(
    payload: Dict[str, Any], company: str, portal_root: str
) -> List[Dict[str, Any]]:
    jobs = parse_beisen_jobs(payload, company=company, portal_root=portal_root)
    for job in jobs:
        job["title"] = clean_beisen_title(job["title"])
    return jobs


class FeishuSaasCollector(FeishuJobsOfficialCollector):
    """Feishu recruiting "saas-career" portals (<tenant>.jobs.feishu.cn/index).
    The list API answers without the browser's _signature or CSRF token."""

    page_size = 100

    def __init__(self, source_id: str, api_root: str, company: str) -> None:
        super().__init__(
            source_id=source_id,
            api_root=api_root.rstrip("/"),
            company=company,
            recruitment_id="",
            headers={"website-path": "index", "portal-channel": "saas-career"},
            detail_path="/index/position/{id}/detail",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={
                "User-Agent": BROWSER_USER_AGENT,
                "Accept": "application/json, text/plain, */*",
                "Origin": self.api_root,
                "Referer": f"{self.api_root}/index",
                "portal-platform": "pc",
                **self.portal_headers,
            },
        ) as client:
            offset = 0
            for _ in range(settings.official_source_max_pages_per_source):
                response = client.post(
                    f"{self.api_root}/api/v1/search/job/posts",
                    json=feishu_saas_list_body(offset, self.page_size),
                )
                response.raise_for_status()
                payload = response.json()
                if payload.get("code") not in (None, 0):
                    raise RuntimeError(f"Feishu API returned code {payload.get('code')}")
                data = payload.get("data") or {}
                rows = data.get("job_post_list") or []
                for job in parse_feishu_jobs(
                    payload,
                    company=self.company,
                    source_root=self.api_root,
                    detail_path=self.detail_path,
                ):
                    if job["source_job_id"] in seen:
                        continue
                    seen.add(job["source_job_id"])
                    jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                offset += len(rows)
                if not rows or offset >= int(data.get("count") or 0):
                    break
        return jobs


def feishu_saas_list_body(offset: int, limit: int) -> Dict[str, Any]:
    return {
        "keyword": "",
        "limit": limit,
        "offset": offset,
        "job_category_id_list": [],
        "tag_id_list": [],
        "location_code_list": [],
        "subject_id_list": [],
        "recruitment_id_list": [],
        "portal_type": 6,
        "job_function_id_list": [],
        "storefront_id_list": [],
        "portal_entrance": 1,
    }


@dataclass(frozen=True)
class MokaSite:
    site_id: str
    portal_url: str
    # Store-hiring sites list thousands of 导购/店员 posts; their list rows
    # already carry title, city and dates, so skip the per-job detail request.
    fetch_details: bool = True


class MokaMultiSiteCollector(MokaOfficialCollector):
    """One Moka organisation whose jobs are split across several sites
    (headquarters, branch offices, store hiring). Rows are de-duplicated by
    job id across sites."""

    def __init__(
        self,
        spec: OfficialSourceSpec,
        company: str,
        org_id: str,
        sites: Sequence[MokaSite],
        detail_route: str = "/#/job/{id}",
    ) -> None:
        # MokaOfficialCollector.__init__ requires a registered source id;
        # this accepts an inline spec for sources not yet in the registry.
        OfficialCollectorBase.__init__(
            self, resolve_spec(spec), method="encrypted_json", parser_name="moka-aes-json"
        )
        if not sites:
            raise ValueError("MokaMultiSiteCollector needs at least one site")
        self.company = company
        self.org_id = org_id
        self.sites = list(sites)
        self.location_ids: Optional[List[int]] = None
        self.detail_route = detail_route
        self.site_id = self.sites[0].site_id
        self.portal_url = self.sites[0].portal_url

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        for site in self.sites:
            self.site_id = site.site_id
            self.portal_url = site.portal_url
            rows = super().fetch_raw() if site.fetch_details else self._fetch_listing()
            for job in rows:
                if job["source_job_id"] in seen:
                    continue
                seen.add(job["source_job_id"])
                jobs.append(job)
                if len(jobs) >= settings.official_source_max_jobs_per_source:
                    return jobs
        return jobs

    def _fetch_listing(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            follow_redirects=False,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json,*/*",
                "Origin": MOKA_API_ROOT,
                "Referer": self.portal_url,
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            iv = self._bootstrap(client)
            offset = 0
            for _ in range(settings.official_source_max_pages_per_source):
                decoded = self._post_decrypted(
                    client,
                    f"{MOKA_API_ROOT}/api/outer/ats-apply/website/jobs/v2?orgId={self.org_id}",
                    {
                        "orgId": self.org_id,
                        "siteId": self.site_id,
                        "site": "social",
                        "limit": 50,
                        "offset": offset,
                        "needStat": True,
                        "locale": "zh-CN",
                    },
                    iv,
                )
                data = decoded.get("data") or {}
                rows = data.get("jobs") or []
                total = int((data.get("jobStats") or {}).get("total") or 0)
                for row in rows:
                    job = parse_moka_job(
                        row,
                        company=self.company,
                        source_root=self.portal_url,
                        detail_route=self.detail_route,
                    )
                    if job is not None:
                        jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                offset += len(rows)
                if not rows or offset >= total:
                    break
        return jobs
