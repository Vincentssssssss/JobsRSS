import base64
import json
from html import escape

import httpx
import pytest
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.official.collectors.ats_variants import (
    BeisenMainlandCollector,
    FeishuSaasCollector,
    MokaMultiSiteCollector,
    MokaSite,
    clean_beisen_title,
    parse_beisen_mainland_jobs,
    resolve_spec,
)
from app.official.location import LocationCategory
from app.official.registry import OfficialSourceSpec, get_official_source

HUPU_ROW = {
    "Id": "f3af61e3-7f0e-4b18-99b9-2f2992215b44",
    "JobAdName": "策略产品经理(J10455)",
    "LocNames": ["上海市"],
    "PostDate": "2026-11-04T10:19:45",
    "ChangeDate": "2026-11-04T10:19:45",
    "Duty": "1、负责内容平台推荐、搜索、增长或创作者生态方向的策略设计与迭代；",
    "Require": "1、本科及以上学历，3 年以上互联网产品经验；",
    "Category": "社会招聘",
    "Kind": "全职",
}

DONGQIUDI_POST = {
    "id": "7711284855917480201",
    "title": "内容平台服务端leader",
    "description": "岗位职责：\n1.负责懂球帝内容服务的整体架构设计；",
    "requirement": "任职要求\n1. 全日制本科及以上学历；",
    "city_list": [{"code": "CT_11", "name": "北京", "en_name": "Beijing"}],
    "publish_time": 1795423533303,
}


def _mock_http(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_clean_beisen_title_drops_requisition_code():
    assert clean_beisen_title("策略产品经理(J10455)") == "策略产品经理"
    assert clean_beisen_title("天津自招（店铺）(J10782)") == "天津自招（店铺）"
    assert clean_beisen_title("高级区域商品运营经理") == "高级区域商品运营经理"


def test_parse_beisen_mainland_jobs_keeps_mainland_and_falls_back_to_change_date():
    payload = {
        "Code": 200,
        "Count": 3,
        "Data": [
            HUPU_ROW,
            {
                **HUPU_ROW,
                "Id": "b",
                "JobAdName": "门店店长(J1)",
                "LocNames": ["广东省·广州市"],
                "PostDate": "0001-01-01T00:00:00",
                "ChangeDate": "2025-12-23T17:52:31",
            },
            {**HUPU_ROW, "Id": "c", "LocNames": ["香港特别行政区"]},
        ],
    }

    jobs = parse_beisen_mainland_jobs(payload, "Hupu / 虎扑", "https://hupu.zhiye.com")

    assert [job["source_job_id"] for job in jobs] == [HUPU_ROW["Id"], "b"]
    first = jobs[0]
    assert first["title"] == "策略产品经理"
    assert first["location"] == "上海市"
    assert first["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "策略设计" in first["description"] and "互联网产品经验" in first["description"]
    assert first["source_url"] == (
        f"https://hupu.zhiye.com/social/detail?jobAdId={HUPU_ROW['Id']}"
    )
    assert jobs[1]["posted_at"] == "2025-12-23T17:52:31"


def test_beisen_mainland_collector_pages_nationwide_and_dedupes(monkeypatch):
    bodies = []
    pages = {
        0: [HUPU_ROW, {**HUPU_ROW, "Id": "b", "LocNames": ["北京市"]}],
        1: [{**HUPU_ROW, "Id": "b", "LocNames": ["北京市"]}, {**HUPU_ROW, "Id": "c"}],
    }

    def handler(request):
        assert request.url.path == "/api/Jobad/GetJobAdPageList"
        body = json.loads(request.content)
        bodies.append(body)
        return httpx.Response(
            200, json={"Code": 200, "Count": 4, "Data": pages.get(body["PageIndex"], [])}
        )

    _mock_http(monkeypatch, handler)
    monkeypatch.setattr(BeisenMainlandCollector, "page_size", 2)
    collector = BeisenMainlandCollector("hupu", "Hupu / 虎扑", "https://hupu.zhiye.com/")

    jobs = collector.fetch_raw()

    assert [job["source_job_id"] for job in jobs] == [HUPU_ROW["Id"], "b", "c"]
    assert [body["PageIndex"] for body in bodies] == [0, 1]
    assert all("LocId" not in body and body["Category"] == ["1"] for body in bodies)
    normalized = collector.normalize(jobs[0])
    assert normalized.source == "official_hupu"
    assert normalized.posted_at.isoformat() == "2026-11-04T10:19:45+08:00"


def test_feishu_saas_collector_uses_index_portal_and_pages_by_count(monkeypatch):
    requests = []

    def handler(request):
        assert request.url.path == "/api/v1/search/job/posts"
        assert request.headers["website-path"] == "index"
        assert request.headers["portal-channel"] == "saas-career"
        body = json.loads(request.content)
        requests.append(body)
        posts = {
            0: [DONGQIUDI_POST, {**DONGQIUDI_POST, "id": "2"}],
            2: [{**DONGQIUDI_POST, "id": "2"}, {**DONGQIUDI_POST, "id": "3", "city_list": [{"name": "香港"}]}],
        }[body["offset"]]
        return httpx.Response(200, json={"code": 0, "data": {"job_post_list": posts, "count": 4}})

    _mock_http(monkeypatch, handler)
    monkeypatch.setattr(FeishuSaasCollector, "page_size", 2)
    collector = FeishuSaasCollector(
        "dongqiudi", "https://iairnznqr8.jobs.feishu.cn", "Dongqiudi / 懂球帝"
    )

    jobs = collector.fetch_raw()

    assert [job["source_job_id"] for job in jobs] == [DONGQIUDI_POST["id"], "2"]
    assert [body["offset"] for body in requests] == [0, 2]
    assert all(body["portal_type"] == 6 and body["recruitment_id_list"] == [] for body in requests)
    assert jobs[0]["source_url"] == (
        "https://iairnznqr8.jobs.feishu.cn/index/position/7711284855917480201/detail"
    )
    assert jobs[0]["location"] == "北京"
    normalized = collector.normalize(jobs[0])
    assert normalized.posted_at.year == 2026
    assert "架构设计" in normalized.description


def _moka_encrypt(payload, key, iv):
    padder = padding.PKCS7(128).padder()
    data = padder.update(json.dumps(payload).encode("utf-8")) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key.encode()), modes.CBC(iv.encode())).encryptor()
    ciphertext = encryptor.update(data) + encryptor.finalize()
    return {"necromancer": key, "data": base64.b64encode(ciphertext).decode()}


def test_moka_multi_site_listing_skips_details_and_dedupes_across_sites(monkeypatch):
    iv, key = "0123456789abcdef", "fedcba9876543210"
    site_jobs = {
        "1": [
            {
                "id": "a",
                "title": "斐乐童装导购-上海环贸",
                "locations": [{"cityName": "徐汇区", "provinceName": "上海", "country": "中国"}],
                "publishedAt": "2026-12-16T10:37:03",
            },
            {
                "id": "hk",
                "title": "Store Manager",
                "locations": [{"cityName": "香港", "country": "中国香港"}],
            },
        ],
        "2": [
            {"id": "a", "title": "斐乐童装导购-上海环贸", "locations": []},
            {
                "id": "b",
                "title": "迪桑特 青岛地区 店长（管理岗）",
                "locations": [{"cityName": "市南区", "provinceName": "山东", "country": "中国"}],
            },
        ],
    }
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if request.method == "GET":
            init = escape(json.dumps({"aesIv": iv}))
            return httpx.Response(200, text=f'<input id="init-data" value="{init}">')
        assert request.url.path == "/api/outer/ats-apply/website/jobs/v2"
        body = json.loads(request.content)
        rows = site_jobs[body["siteId"]] if body["offset"] == 0 else []
        decoded = {"code": 0, "data": {"jobs": rows, "jobStats": {"total": len(rows)}}}
        return httpx.Response(200, json=_moka_encrypt(decoded, key, iv))

    _mock_http(monkeypatch, handler)
    root = "https://app.mokahr.com/social-recruitment/antahr"
    collector = MokaMultiSiteCollector(
        OfficialSourceSpec("anta_stores_test", "ANTA stores", "sports_brand", f"{root}/1"),
        company="ANTA Group / 安踏集团",
        org_id="antahr",
        sites=[
            MokaSite("1", f"{root}/1", fetch_details=False),
            MokaSite("2", f"{root}/2", fetch_details=False),
        ],
    )

    jobs = collector.fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["a", "b"]
    assert "/api/outer/ats-apply/website/job" not in paths
    assert jobs[0]["source_url"] == f"{root}/1/#/job/a"
    assert jobs[0]["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert jobs[1]["source_url"] == f"{root}/2/#/job/b"
    assert collector.meta.source_name == "official_anta_stores_test"


def test_resolve_spec_prefers_registry_entry():
    registered = get_official_source("anta")
    inline = OfficialSourceSpec("anta", "other", "sports_brand", "https://example.com")
    assert resolve_spec(inline) is registered
    unknown = OfficialSourceSpec("not_registered_x", "X", "sports_brand", "https://example.com")
    assert resolve_spec(unknown) is unknown


def test_moka_multi_site_requires_a_site():
    with pytest.raises(ValueError):
        MokaMultiSiteCollector(get_official_source("erke"), "ERKE", "erke", sites=[])
