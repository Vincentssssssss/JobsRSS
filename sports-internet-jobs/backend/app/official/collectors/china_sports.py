"""Chinese sports, outdoor and sports-internet companies.

No collectable official portal (checked 2026-12): TOREAD 探路者, MOBI GARDEN
牧高笛 and CAMEL 骆驼 only take emailed CVs and post on Zhaopin/Liepin/51job/BOSS
(camel.jobs.feishu.cn is the unrelated battery maker 骆驼集团股份有限公司);
Bosideng 波司登's careers page lists no jobs and links to a 51job WeChat
mini-program."""

import re
from typing import Any, Dict, List

import httpx
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.official.collectors.ats_variants import (
    BeisenMainlandCollector,
    FeishuSaasCollector,
    MokaMultiSiteCollector,
    MokaSite,
)
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.collectors.hotjob import HotJobOfficialCollector
from app.official.collectors.moka import MokaOfficialCollector
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import get_official_source

LI_NING_HOTJOB_TENANT = "SU6018f8695d83dc072073e990"
PEAK_JOBS_URL = "https://www.peaksport.com/cn/jobs"
_LI_NING_TITLE_CODE = re.compile(r"(?<=\D)\d{4}$")


class LiNingOfficialCollector(HotJobOfficialCollector):
    """Headquarters and regional office roles are on HotJob; store roles
    (导购/店长) are on a separate Moka site."""

    def __init__(self) -> None:
        super().__init__(
            source_id="li_ning",
            company="Li-Ning / 李宁",
            tenant=LI_NING_HOTJOB_TENANT,
        )
        self.store_collector = MokaMultiSiteCollector(
            get_official_source("li_ning"),
            company=self.company,
            org_id="lining",
            sites=[
                MokaSite(
                    "166080",
                    "https://app.mokahr.com/social-recruitment/lining/166080",
                    fetch_details=False,
                )
            ],
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        jobs = super().fetch_raw()
        for job in jobs:
            job["title"] = clean_li_ning_title(job["title"])
        seen = {job["source_job_id"] for job in jobs}
        limit = get_settings().official_source_max_jobs_per_source
        for job in self.store_collector.fetch_raw():
            if len(jobs) >= limit:
                break
            if job["source_job_id"] not in seen:
                seen.add(job["source_job_id"])
                jobs.append(job)
        return jobs


def clean_li_ning_title(title: str) -> str:
    """Li-Ning's HotJob titles end in the requisition number: "商品管理7898"."""
    return _LI_NING_TITLE_CODE.sub("", title).strip() or title


class XtepOfficialCollector(MokaOfficialCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="xtep",
            company="Xtep / 特步集团",
            portal_url="https://app.mokahr.com/social-recruitment/xtep/148870",
            org_id="xtep",
            site_id="148870",
        )


class Brand361OfficialCollector(MokaOfficialCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="brand_361",
            company="361° / 三六一度",
            portal_url="https://app.mokahr.com/social-recruitment/361sport/92203",
            org_id="361sport",
            site_id="92203",
        )


class ErkeOfficialCollector(MokaMultiSiteCollector):
    def __init__(self) -> None:
        root = "https://app.mokahr.com/social-recruitment/erke"
        super().__init__(
            get_official_source("erke"),
            company="ERKE / 鸿星尔克",
            org_id="erke",
            sites=[
                MokaSite("140825", f"{root}/140825"),  # 集团办公室
                MokaSite("150642", f"{root}/150642"),  # 分公司办公室
                MokaSite("148706", f"{root}/148706", fetch_details=False),  # 终端门店
            ],
        )


class PeakOfficialCollector(OfficialCollectorBase):
    """peaksport.com/cn/jobs; the endpoint ignores its page parameter and
    returns every posting at once."""

    naive_timezone = CHINA_TIMEZONE

    def __init__(self) -> None:
        super().__init__(get_official_source("peak"), method="json", parser_name="peaksport-json")

    def fetch_raw(self) -> List[Dict[str, Any]]:
        settings = get_settings()
        with httpx.Client(
            timeout=settings.official_source_timeout_seconds,
            verify=settings.official_source_verify_tls,
            headers={"User-Agent": "Mozilla/5.0", "Referer": PEAK_JOBS_URL},
        ) as client:
            response = client.post(
                "https://www.peaksport.com/cn/joboffersAjax",
                params={"recruitmenttype": "1"},
                data={"page": "1"},
            )
            response.raise_for_status()
            return parse_peak_jobs(response.json())[: settings.official_source_max_jobs_per_source]


def parse_peak_jobs(payload: Dict[str, Any], company: str = "PEAK / 匹克") -> List[Dict[str, Any]]:
    jobs: List[Dict[str, Any]] = []
    seen: set = set()
    for item in payload.get("value3") or []:
        source_job_id = str(item.get("id") or "").strip()
        title = str(item.get("positionName") or "").strip()
        if not source_job_id or not title or source_job_id in seen:
            continue
        if item.get("status") is False:
            continue
        location = str(item.get("workPlace") or "").strip() or "Unknown"
        category = classify_official_location(location)
        if category == LocationCategory.EXCLUDED:
            continue
        seen.add(source_job_id)
        facts = [
            f"{label}：{item.get(key)}"
            for label, key in (
                ("所属部门", "department"),
                ("学历要求", "education"),
                ("工作经验", "workExperience"),
                ("薪资", "salary"),
            )
            if item.get(key)
        ]
        body = BeautifulSoup(str(item.get("require") or ""), "html.parser").get_text("\n", strip=True)
        description = "\n".join(facts + ([body] if body else []))
        source_url = f"{PEAK_JOBS_URL}?recruitmenttype=1#{source_job_id}"
        jobs.append(
            {
                "source_job_id": source_job_id,
                "company": company,
                "title": title,
                "location": location,
                "description": description,
                "source_url": source_url,
                "apply_url": source_url,
                "posted_at": item.get("createTime"),
                "content_hash": OfficialCollectorBase.build_hash(
                    source_job_id, title, location, description
                ),
                "location_category": category.value,
            }
        )
    return jobs


class QiaodanOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="qiaodan",
            company="QIAODAN / 中乔体育",
            portal_root="https://qiaodantiyu.zhiye.com",
        )


class TopsportsOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="topsports",
            company="Topsports / 滔搏运动",
            portal_root="https://topsports.zhiye.com",
        )


class PouShengOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="pou_sheng",
            company="Pou Sheng / 宝胜国际",
            portal_root="https://pousheng.zhiye.com",
        )


class KeepOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(source_id="keep", company="Keep", portal_root="https://hr.keep.com")


class HupuOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="hupu",
            company="Hupu / 虎扑",
            portal_root="https://hupu.zhiye.com",
        )


class KailasOfficialCollector(BeisenMainlandCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="kailas",
            company="KAILAS / 凯乐石",
            portal_root="https://kailas.zhiye.com",
        )


class PelliotOfficialCollector(BeisenMainlandCollector):
    """The tenant is titled 奔赴自然户外运动集团, Pelliot's parent group."""

    def __init__(self) -> None:
        super().__init__(
            source_id="pelliot",
            company="Pelliot / 伯希和",
            portal_root="https://pelliot.zhiye.com",
        )


class BeneunderOfficialCollector(BeisenMainlandCollector):
    """Beneunder's operator 深圳减字科技 hires for all its brands here."""

    def __init__(self) -> None:
        super().__init__(
            source_id="beneunder",
            company="Beneunder / 蕉下",
            portal_root="https://janezt.zhiye.com",
        )


class DongqiudiOfficialCollector(FeishuSaasCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="dongqiudi",
            api_root="https://iairnznqr8.jobs.feishu.cn",
            company="Dongqiudi / 懂球帝",
        )


class LeFitOfficialCollector(FeishuSaasCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="lefit",
            api_root="https://leoao-inc.jobs.feishu.cn",
            company="LeFit / 乐刻运动",
        )


class SuperMonkeyOfficialCollector(FeishuSaasCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="supermonkey",
            api_root="https://supermonkey.jobs.feishu.cn",
            company="Super Monkey / 超级猩猩",
        )
