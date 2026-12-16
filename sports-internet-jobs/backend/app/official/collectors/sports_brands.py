"""International sports brands whose China hiring runs on a China-specific
portal (alone or next to the global ATS)."""

from typing import Any, Dict, List

import httpx

from app.core.config import get_settings
from app.official.collectors.beisen import parse_beisen_jobs
from app.official.collectors.hotjob import HOTJOB_USER_AGENT, HotJobOfficialCollector
from app.official.collectors.moka import MokaOfficialCollector
from app.official.collectors.workday import WorkdayCollector

ZHIYE_PAGE_SIZE = 20
SKECHERS_COMPANY = "Skechers / 斯凯奇"
SKECHERS_ZHIYE_ROOT = "https://skechers1.zhiye.com"
DECATHLON_HOTJOB_TENANT = "SU64631fe6bef57c0907f133c4"


def fetch_zhiye_jobs(
    client: httpx.Client, portal_root: str, company: str, *, limit: int, max_pages: int
) -> List[Dict[str, Any]]:
    """Every posting of a Beisen Zhiye portal (all cities, social and campus)."""
    jobs: List[Dict[str, Any]] = []
    for page_index in range(max_pages):
        response = client.post(
            f"{portal_root}/api/Jobad/GetJobAdPageList",
            json={
                "PageIndex": page_index,
                "PageSize": ZHIYE_PAGE_SIZE,
                "KeyWords": "",
                "SpecialType": 0,
                "PortalId": "",
                "DisplayFields": ["Category", "Kind", "LocId", "PostDate"],
            },
            headers={"Referer": f"{portal_root}/social/jobs"},
        )
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("Data") or []
        jobs.extend(parse_beisen_jobs(payload, company=company, portal_root=portal_root))
        total = int(payload.get("Count") or 0)
        if len(batch) < ZHIYE_PAGE_SIZE or (page_index + 1) * ZHIYE_PAGE_SIZE >= total or len(jobs) >= limit:
            break
    return jobs[:limit]


class SkechersOfficialCollector(WorkdayCollector):
    """Skechers China (斯凯奇中国) recruits on its Beisen Zhiye portal; the global
    Workday site (fronted by careers.skechers.com) adds the Dongguan sourcing
    office roles."""

    def __init__(self) -> None:
        super().__init__(
            "skechers", SKECHERS_COMPANY, tenant="skechers", site="One-career-site", data_center="wd5"
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        rows = super().fetch_raw()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={"User-Agent": HOTJOB_USER_AGENT},
        ) as client:
            china_rows = fetch_zhiye_jobs(
                client,
                SKECHERS_ZHIYE_ROOT,
                SKECHERS_COMPANY,
                limit=settings.official_source_max_jobs_per_source,
                max_pages=settings.official_source_max_pages_per_source,
            )
        seen = {row["source_job_id"] for row in rows}
        for row in china_rows:
            if row["source_job_id"] in seen or not self.accepts(row["title"], row["location"]):
                continue
            seen.add(row["source_job_id"])
            rows.append(row)
        return rows[: settings.official_source_max_jobs_per_source]


class DecathlonOfficialCollector(HotJobOfficialCollector):
    """recruitment.decathlon.com.cn links to this HotJob tenant."""

    def __init__(self) -> None:
        super().__init__(
            source_id="decathlon",
            company="Decathlon / 迪卡侬",
            tenant=DECATHLON_HOTJOB_TENANT,
        )


class AmerSportsOfficialCollector(MokaOfficialCollector):
    """Amer Sports' China portal (Arc'teryx, Salomon, Wilson, Peak Performance,
    Atomic). Its global channels (Salomon SmartRecruiters, Workable, Wilson
    iCIMS, Peak Performance Teamtailor) carry no mainland roles."""

    def __init__(self) -> None:
        super().__init__(
            source_id="amer_sports",
            company="Amer Sports / 亚玛芬体育",
            portal_url="https://app.mokahr.com/social-recruitment/amersports/149369",
            org_id="amersports",
            site_id="149369",
        )
