import httpx

from app.official.collectors import tencent
from app.official.collectors.tencent import TencentOfficialCollector, parse_tencent_jobs
from app.official.location import LocationCategory

# Trimmed from https://careers.tencent.com/tencentcareer/api/post/Query.
POST = {
    "PostId": "2116010017491697664",
    "RecruitPostName": "微信小店-产品运营-招商方向",
    "CountryName": "中国",
    "LocationName": "上海",
    "BGName": "WXG",
    "CategoryName": "产品",
    "Responsibility": "1.从产品基建视角，发掘商家在招入环节中的体验断点，搭建招商作业系统；",
    "LastUpdateTime": "2026年11月10日",
}


def _payload(posts, count=None):
    return {"Code": 200, "Data": {"Count": len(posts) if count is None else count, "Posts": posts}}


def test_parses_tencent_post():
    [job] = parse_tencent_jobs(_payload([POST]))

    assert job["source_job_id"] == "2116010017491697664"
    assert job["company"] == "Tencent / 腾讯"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "招商作业系统" in job["description"]
    assert job["posted_at"] == "2026年11月10日"
    assert job["source_url"] == "https://careers.tencent.com/jobdesc.html?postId=2116010017491697664"


def test_drops_hong_kong_posts():
    assert parse_tencent_jobs(_payload([{**POST, "LocationName": "香港"}])) == []


def _mock(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(
        tencent.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )


def test_sweeps_social_china_list_and_filters_titles(monkeypatch):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        if params["pageIndex"] == "1":
            posts = [POST] + [{**POST, "PostId": str(n), "RecruitPostName": "后台开发"} for n in range(99)]
        else:
            posts = [{**POST, "PostId": "500", "RecruitPostName": "电商运营经理"}]
        return httpx.Response(200, json=_payload(posts, count=101))

    _mock(monkeypatch, handler)

    jobs = TencentOfficialCollector().fetch_raw()

    assert sorted(job["source_job_id"] for job in jobs) == ["2116010017491697664", "500"]
    assert [(call["keyword"], call["pageIndex"]) for call in calls] == [("", "1"), ("", "2")]
    assert {(call["attrId"], call["countryId"]) for call in calls} == {("1", "1")}


def test_searches_each_keyword_in_social_china_and_survives_failures(monkeypatch):
    monkeypatch.setattr(TencentOfficialCollector, "search_all", False)
    monkeypatch.setattr(tencent, "search_keywords", lambda: ["招商", "品牌", "采购"])
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        calls.append(params)
        if params["keyword"] == "品牌":
            return httpx.Response(503)
        posts = [POST, {**POST, "PostId": "9", "RecruitPostName": "后台开发工程师"}]
        if params["keyword"] == "采购":
            posts = [POST, {**POST, "PostId": "10", "RecruitPostName": "采购经理", "LocationName": "深圳"}]
        return httpx.Response(200, json=_payload(posts))

    _mock(monkeypatch, handler)

    jobs = TencentOfficialCollector().fetch_raw()

    assert sorted(job["source_job_id"] for job in jobs) == ["10", "2116010017491697664"]
    assert [call["keyword"] for call in calls] == ["招商", "品牌", "采购"]
    assert {(call["attrId"], call["countryId"]) for call in calls} == {("1", "1")}
