import httpx

from app.official.collectors import kuaishou
from app.official.collectors.kuaishou import (
    KuaishouOfficialCollector,
    kuaishou_sign,
    parse_kuaishou_jobs,
)
from app.official.location import LocationCategory

# Trimmed from https://zhaopin.kuaishou.cn/recruit/e/api/v1/open/positions/simple.
ITEM = {
    "id": 32010,
    "name": "招商策略/新达人引入运营-【电商】",
    "recruitProjectCode": "socialr",
    "positionNatureCode": "C001",
    "positionCategoryCode": "J0004",
    "workLocationCode": "Beijing",
    "workLocationsCode": ["Beijing", "Hangzhou"],
    "description": "1、负责快手电商达人引入项目的差异化策略和落地；\n",
    "positionDemand": "1、本科及以上学历，2年以上电商平台招商运营工作经验；",
    "updateTime": "2026-08-10T20:33:55.000+08:00",
    "releaseTime": None,
}
CITIES = {"Beijing": "北京", "Hangzhou": "杭州", "Shanghai": "上海", "hongkong": "香港"}


def test_sign_matches_portal_signature():
    # Captured from the portal: these headers were accepted by the server.
    query = {"pageNum": 1, "pageSize": 10, "positionNatureCode": "C001", "recruitProject": "socialr"}
    assert kuaishou_sign(query, 1797401661499) == (
        "23b781d1817d70d17ae95ccbdf5db0fc37f426e4547ecf009ee782effb15b75c"
    )


def test_parses_kuaishou_position_with_city_names():
    [job] = parse_kuaishou_jobs([ITEM], CITIES)

    assert job["source_job_id"] == "32010"
    assert job["company"] == "Kuaishou / 快手"
    assert job["location"] == "北京 / 杭州"
    assert job["location_category"] == LocationCategory.CONFIRMED_YANGTZE_DELTA.value
    assert "达人引入" in job["description"] and "2年以上" in job["description"]
    assert job["posted_at"] == "2026-08-10T20:33:55.000+08:00"
    assert job["source_url"] == "https://zhaopin.kuaishou.cn/#/official/social/job-info/32010"


def test_hong_kong_only_role_is_dropped_and_unknown_codes_kept_raw():
    assert parse_kuaishou_jobs([{**ITEM, "workLocationsCode": ["hongkong"]}], CITIES) == []
    [job] = parse_kuaishou_jobs([{**ITEM, "workLocationsCode": ["Shanghai"]}], {})
    assert job["location"] == "Shanghai"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value


def test_fetch_signs_every_list_call_and_filters(monkeypatch):
    list_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/dictionary/batch"):
            entries = [{"code": code, "name": name} for code, name in CITIES.items()]
            return httpx.Response(200, json={"code": 0, "result": {"workLocation": entries}})
        params = dict(request.url.params)
        list_calls.append(params)
        timestamp = int(request.headers["signTimestamp"])
        if request.headers["sign"] != kuaishou_sign(params, timestamp):
            return httpx.Response(200, json={"code": -1, "message": "系统错误", "result": None})
        rows = [ITEM, {**ITEM, "id": 2, "name": "C++开发工程师"}, {**ITEM, "id": 3, "workLocationsCode": ["hongkong"]}]
        return httpx.Response(200, json={"code": 0, "result": {"total": 3, "list": rows}})

    real_client = httpx.Client
    monkeypatch.setattr(
        kuaishou.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )

    jobs = KuaishouOfficialCollector().fetch_raw()

    assert [(job["source_job_id"], job["location"]) for job in jobs] == [("32010", "北京 / 杭州")]
    assert list_calls == [
        {"pageNum": "1", "pageSize": "100", "positionNatureCode": "C001", "recruitProject": "socialr"}
    ]
