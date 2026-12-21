import json

import httpx

from app.official.collectors import feishu_jobs
from app.official.collectors.feishu_jobs import (
    ByteDanceOfficialCollector,
    XiaomiOfficialCollector,
    parse_feishu_jobs,
)
from app.official.location import LocationCategory

# Trimmed from https://jobs.bytedance.com/api/v1/search/job/posts.
POST = {
    "id": "7507522751020992776",
    "title": "招商运营（健康行业方向）-抖音",
    "description": "1、深度洞察行业客户全年营销需求与节点；",
    "requirement": "1、5年以上互联网商业化、4A公司、媒体从业经验；",
    "city_info": {"code": "CT_11", "name": "北京"},
    "city_list": [{"code": "CT_11", "name": "北京"}, {"code": "CT_125", "name": "上海"}],
    "recruit_type": {"id": "101", "name": "正式", "parent": {"id": "1", "name": "社招"}},
    "publish_time": 1747981388977,
}


def _payload(posts, count=None):
    return {"code": 0, "data": {"count": len(posts) if count is None else count, "job_post_list": posts}}


def test_parses_feishu_post_with_city_list():
    [job] = parse_feishu_jobs(
        _payload([POST]),
        company="ByteDance / 字节跳动",
        source_root="https://jobs.bytedance.com",
        detail_path="/experienced/position/{id}/detail",
    )

    assert job["source_job_id"] == "7507522751020992776"
    assert job["location"] == "北京 / 上海"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "营销需求" in job["description"] and "4A公司" in job["description"]
    assert job["posted_at"] == 1747981388977
    assert job["source_url"] == (
        "https://jobs.bytedance.com/experienced/position/7507522751020992776/detail"
    )


def _mock(monkeypatch, posts_for):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append((dict(request.headers), body))
        result = posts_for(body)
        if result is None:
            return httpx.Response(405)
        return httpx.Response(200, json=result)

    real_client = httpx.Client
    monkeypatch.setattr(
        feishu_jobs.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )
    return calls


def test_bytedance_searches_each_keyword_over_all_cities(monkeypatch):
    monkeypatch.setattr(ByteDanceOfficialCollector, "search_all", False)
    monkeypatch.setattr(feishu_jobs, "search_keywords", lambda: ["招商", "品牌", "渠道"])
    engineer = {**POST, "id": "2", "title": "后端开发工程师"}
    overseas = {**POST, "id": "3", "title": "品牌运营", "city_list": [{"name": "新加坡"}]}
    results = {
        "招商": _payload([POST, engineer]),
        "品牌": _payload([POST, overseas]),
        "渠道": None,
    }
    calls = _mock(monkeypatch, lambda body: results[body["keyword"]])

    jobs = ByteDanceOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["7507522751020992776"]
    assert [body["keyword"] for _, body in calls] == ["招商", "品牌", "渠道"]
    assert {tuple(body["location_code_list"]) for _, body in calls} == {()}
    assert {tuple(body["recruitment_id_list"]) for _, body in calls} == {("101",)}
    assert calls[0][0]["website-path"] == "society"


def test_sweeps_all_cities_by_offset_until_count(monkeypatch):
    page = [{**POST, "id": str(n), "title": f"商家运营{n}"} for n in range(100)]
    page[3] = {**POST, "id": "3", "title": "后端开发工程师"}
    calls = _mock(
        monkeypatch,
        lambda body: _payload(page if body["offset"] == 0 else [{**POST, "id": "x", "title": "商家运营"}], count=101),
    )

    jobs = ByteDanceOfficialCollector().fetch_raw()

    assert len(jobs) == 100
    assert [(body["keyword"], body["offset"]) for _, body in calls] == [("", 0), ("", 100)]
    assert {tuple(body["location_code_list"]) for _, body in calls} == {()}


def test_later_page_failure_keeps_earlier_pages(monkeypatch):
    page = [{**POST, "id": str(n), "title": f"商家运营{n}"} for n in range(100)]
    _mock(monkeypatch, lambda body: _payload(page, count=300) if body["offset"] == 0 else None)

    assert len(ByteDanceOfficialCollector().fetch_raw()) == 100


def test_xiaomi_reads_the_social_index_site(monkeypatch):
    calls = _mock(monkeypatch, lambda body: _payload([{**POST, "id": "77", "title": "品牌合作经理"}]))

    [job] = XiaomiOfficialCollector().fetch_raw()

    headers, body = calls[0]
    assert headers["website-path"] == "index"
    assert body["recruitment_id_list"] == []
    assert job["company"] == "Xiaomi / 小米"
    assert job["source_url"] == "https://xiaomi.jobs.f.mioffice.cn/index/position/77/detail"
    assert XiaomiOfficialCollector.retired_source_url_prefixes == (
        "https://xiaomi.jobs.f.mioffice.cn/campus/",
    )
