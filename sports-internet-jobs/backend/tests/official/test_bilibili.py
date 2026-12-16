import httpx

from app.official.collectors import bilibili
from app.official.collectors.bilibili import BilibiliOfficialCollector, parse_bilibili_positions
from app.official.location import LocationCategory

ROW = {
    "id": 30634,
    "positionName": "商业化策略渠道负责人",
    "positionDescription": "工作职责:\n1. 负责渠道策略",
    "positionTypeName": "全职",
    "postCodeName": "运营类",
    "pushTime": "2026-12-11 15:56:41",
    "workLocation": "上海/北京",
}


def test_parses_bilibili_position():
    [job] = parse_bilibili_positions({"code": 0, "data": {"list": [ROW]}})

    assert job["source_job_id"] == "30634"
    assert job["location"] == "上海 / 北京"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://jobs.bilibili.com/social/positions/30634"
    assert "负责渠道策略" in job["description"]
    assert job["posted_at"] == "2026-12-11 15:56:41"


def test_fetch_sends_csrf_token_and_filters(monkeypatch):
    seen_csrf = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/csrf/token"):
            return httpx.Response(200, json={"code": 0, "data": "token-1"})
        seen_csrf.append(request.headers.get("x-csrf"))
        rows = [ROW, {**ROW, "id": 2, "positionName": "C++开发工程师"}]
        return httpx.Response(200, json={"code": 0, "data": {"list": rows, "pages": 1, "total": 2}})

    real_client = httpx.Client
    monkeypatch.setattr(
        bilibili.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = BilibiliOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["30634"]
    assert seen_csrf == ["token-1"]
