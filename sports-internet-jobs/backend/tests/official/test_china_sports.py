import pytest

from app.official.collectors import china_sports
from app.official.collectors.ats_variants import (
    BeisenMainlandCollector,
    FeishuSaasCollector,
    MokaMultiSiteCollector,
)
from app.official.collectors.china_sports import (
    LiNingOfficialCollector,
    PeakOfficialCollector,
    clean_li_ning_title,
    parse_peak_jobs,
)
from app.official.collectors.hotjob import HotJobOfficialCollector
from app.official.collectors.moka import MokaOfficialCollector

PEAK_PAYLOAD = {
    "value1": True,
    "value2": 0,
    "value3": [
        {
            "id": "f3e06c37-6682-49cd-996c-b1e53ddbb7f9",
            "department": "销售管理中心",
            "positionName": "活动策划",
            "ageRequirement": "23-35",
            "jobType": "无危险性",
            "workExperience": "5",
            "gender": "不限",
            "workPlace": "福建泉州东海街道东宝工业区",
            "education": "大专",
            "salary": "6000-8000",
            "require": "<p><span>岗位职责</span><br/></p><p><span>1.完成季度重点品类及重大节假日的零促活动的规划。</span></p>",
            "createTime": 1565163693000,
            "recruitmentType": "1",
            "status": True,
        },
        {
            "id": "f3e06c37-6682-49cd-996c-b1e53ddbb7f9",
            "positionName": "活动策划",
            "workPlace": "福建泉州",
            "status": True,
        },
        {"id": "closed", "positionName": "旧岗位", "workPlace": "泉州", "status": False},
        {"id": "hk", "positionName": "区域经理", "workPlace": "香港", "status": True},
    ],
}


def test_parse_peak_jobs_renders_facts_and_html_body():
    jobs = parse_peak_jobs(PEAK_PAYLOAD)

    assert len(jobs) == 1
    job = jobs[0]
    assert job["title"] == "活动策划"
    assert job["company"] == "PEAK / 匹克"
    assert job["location"] == "福建泉州东海街道东宝工业区"
    assert job["location_category"] == "confirmed_mainland"
    assert job["description"].splitlines()[:4] == [
        "所属部门：销售管理中心",
        "学历要求：大专",
        "工作经验：5",
        "薪资：6000-8000",
    ]
    assert "零促活动的规划" in job["description"]
    assert "<p>" not in job["description"]
    assert job["source_url"].endswith("#f3e06c37-6682-49cd-996c-b1e53ddbb7f9")
    normalized = PeakOfficialCollector().normalize(job)
    assert normalized.posted_at.year == 2019


def test_li_ning_merges_hotjob_office_roles_with_moka_store_roles(monkeypatch):
    office = {"source_job_id": "6ae1ad8ef0cfabf2b40be1e2", "title": "团购业务管理8173"}
    store = {"source_job_id": "store-1", "title": "李宁导购-观音桥阳光世纪奥莱"}
    monkeypatch.setattr(HotJobOfficialCollector, "fetch_raw", lambda self: [dict(office)])
    collector = LiNingOfficialCollector()
    monkeypatch.setattr(
        collector.store_collector, "fetch_raw", lambda: [dict(office), dict(store)]
    )

    jobs = collector.fetch_raw()

    assert [job["source_job_id"] for job in jobs] == [office["source_job_id"], "store-1"]
    assert [job["title"] for job in jobs] == ["团购业务管理", "李宁导购-观音桥阳光世纪奥莱"]
    assert collector.fixed_company == "Li-Ning / 李宁"
    assert collector.store_collector.sites[0].fetch_details is False


def test_clean_li_ning_title_drops_requisition_number_only():
    assert clean_li_ning_title("李宁YOUNG事业部-商品管理岗(MD)6521") == "李宁YOUNG事业部-商品管理岗(MD)"
    assert clean_li_ning_title("零售经理-深圳5792") == "零售经理-深圳"
    assert clean_li_ning_title("Planning6326") == "Planning"
    assert clean_li_ning_title("客户代表") == "客户代表"
    assert clean_li_ning_title("8215") == "8215"


@pytest.mark.parametrize(
    "class_name, base, source_id",
    [
        ("XtepOfficialCollector", MokaOfficialCollector, "xtep"),
        ("Brand361OfficialCollector", MokaOfficialCollector, "brand_361"),
        ("ErkeOfficialCollector", MokaMultiSiteCollector, "erke"),
        ("QiaodanOfficialCollector", BeisenMainlandCollector, "qiaodan"),
        ("TopsportsOfficialCollector", BeisenMainlandCollector, "topsports"),
        ("PouShengOfficialCollector", BeisenMainlandCollector, "pou_sheng"),
        ("KeepOfficialCollector", BeisenMainlandCollector, "keep"),
        ("HupuOfficialCollector", BeisenMainlandCollector, "hupu"),
        ("KailasOfficialCollector", BeisenMainlandCollector, "kailas"),
        ("PelliotOfficialCollector", BeisenMainlandCollector, "pelliot"),
        ("BeneunderOfficialCollector", BeisenMainlandCollector, "beneunder"),
        ("DongqiudiOfficialCollector", FeishuSaasCollector, "dongqiudi"),
        ("LeFitOfficialCollector", FeishuSaasCollector, "lefit"),
        ("SuperMonkeyOfficialCollector", FeishuSaasCollector, "supermonkey"),
        ("PeakOfficialCollector", PeakOfficialCollector, "peak"),
        ("LiNingOfficialCollector", HotJobOfficialCollector, "li_ning"),
    ],
)
def test_collectors_bind_to_registered_sources(class_name, base, source_id):
    collector = getattr(china_sports, class_name)()

    assert isinstance(collector, base)
    assert collector.spec.source_id == source_id
    assert collector.spec.scope == "all"
    assert collector.meta.source_name == f"official_{source_id}"


def test_erke_collects_office_sites_with_details_and_stores_from_listing():
    sites = china_sports.ErkeOfficialCollector().sites

    assert [(site.site_id, site.fetch_details) for site in sites] == [
        ("140825", True),
        ("150642", True),
        ("148706", False),
    ]
