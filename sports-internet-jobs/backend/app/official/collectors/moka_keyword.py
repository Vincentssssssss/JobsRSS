"""Moka portals of keyword-scoped sources. MokaOfficialCollector requests the
detail of every listed job; these portals list hundreds of unrelated roles, so
the profile filter runs on the list row (title + city) first and only the
survivors get a detail request."""

from typing import Any, Dict, List, Optional

import httpx

from app.core.config import get_settings
from app.official.collectors.moka import (
    MOKA_API_ROOT,
    MokaOfficialCollector,
    _moka_location,
    parse_moka_job,
)

MOKA_PAGE_SIZE = 50


class MokaKeywordCollector(MokaOfficialCollector):
    def __init__(
        self,
        source_id: str,
        company: str,
        portal_url: str,
        org_id: str,
        site_id: str,
        api_root: str = MOKA_API_ROOT,
        location_ids: Optional[List[int]] = None,
        detail_route: str = "/#/job/{id}",
    ) -> None:
        super().__init__(
            source_id=source_id,
            company=company,
            portal_url=portal_url,
            org_id=org_id,
            site_id=site_id,
            location_ids=location_ids,
            detail_route=detail_route,
        )
        # Some tenants (Vipshop) live on app-tc.mokahr.com and answer 404 on
        # app.mokahr.com.
        self.api_root = api_root.rstrip("/")

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        jobs: List[Dict[str, Any]] = []
        seen: set = set()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            follow_redirects=False,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json,*/*",
                "Origin": self.api_root,
                "Referer": self.portal_url,
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            },
        ) as client:
            iv = self._bootstrap(client)
            offset = 0
            for _ in range(settings.official_source_max_pages_per_source):
                body: Dict[str, Any] = {
                    "orgId": self.org_id,
                    "siteId": self.site_id,
                    "site": "social",
                    "limit": MOKA_PAGE_SIZE,
                    "offset": offset,
                    "needStat": True,
                    "locale": "zh-CN",
                }
                if self.location_ids:
                    body["locationIds"] = self.location_ids
                decoded = self._post_decrypted(
                    client,
                    f"{self.api_root}/api/outer/ats-apply/website/jobs/v2?orgId={self.org_id}",
                    body,
                    iv,
                )
                data = decoded.get("data") or {}
                rows = data.get("jobs") or []
                for row in rows:
                    job_id = str(row.get("id") or "")
                    if not job_id or job_id in seen:
                        continue
                    seen.add(job_id)
                    if not self.accepts(str(row.get("title") or ""), _moka_location(row)):
                        continue
                    job = self._detail(client, row, iv)
                    if job is not None and self.accepts(job["title"], job["location"]):
                        jobs.append(job)
                    if len(jobs) >= settings.official_source_max_jobs_per_source:
                        return jobs
                offset += len(rows)
                total = int((data.get("jobStats") or {}).get("total") or 0)
                if not rows or offset >= total:
                    break
        return jobs

    def _detail(self, client: httpx.Client, row: Dict[str, Any], iv: str) -> Optional[Dict[str, Any]]:
        decoded = self._post_decrypted(
            client,
            f"{self.api_root}/api/outer/ats-apply/website/job?orgId={self.org_id}",
            {"orgId": self.org_id, "siteId": self.site_id, "jobId": row.get("id"), "locale": "zh-CN"},
            iv,
        )
        data = decoded.get("data") or {}
        detail = data.get("job") or data or row
        return parse_moka_job(
            detail,
            company=self.company,
            source_root=self.portal_url,
            detail_route=self.detail_route,
        )


class SheinOfficialCollector(MokaKeywordCollector):
    """careers.shein.com aggregates this Moka site (plus Avature for overseas
    roles) but drops ~10% of the Moka jobs, so the Moka site is read directly."""

    def __init__(self) -> None:
        super().__init__(
            source_id="shein",
            company="SHEIN / 希音",
            portal_url="https://app.mokahr.com/social-recruitment/shein/2933",
            org_id="shein",
            site_id="2933",
        )


class VipshopOfficialCollector(MokaKeywordCollector):
    """job.vip.com redirects to this Moka site."""

    def __init__(self) -> None:
        super().__init__(
            source_id="vipshop",
            company="Vipshop / 唯品会",
            portal_url="https://app-tc.mokahr.com/social-recruitment/vipshophr/10038",
            org_id="vipshophr",
            site_id="10038",
            api_root="https://app-tc.mokahr.com",
        )


class LianlianOfficialCollector(MokaKeywordCollector):
    """global.lianlianpay.com/company/join links to this Moka site (连连银通).
    lianlian.jobs.feishu.cn exists but lists nothing, and lianlian.zhiye.com
    belongs to an unrelated company (联联优品)."""

    def __init__(self) -> None:
        super().__init__(
            source_id="lianlian",
            company="LianLian / 连连数字",
            portal_url="https://app.mokahr.com/social-recruitment/yintong/45487",
            org_id="yintong",
            site_id="45487",
        )
