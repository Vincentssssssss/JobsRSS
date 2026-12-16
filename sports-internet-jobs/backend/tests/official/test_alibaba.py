import json

import httpx
import pytest

from app.official.collectors import alibaba
from app.official.collectors.alibaba import (
    ALIBABA_COMPANY,
    AlibabaOfficialCollector,
    parse_alibaba_position,
)
from app.official.location import LocationCategory


def _item(**overrides):
    # Trimmed from https://talent.alibaba.com/position/search (channel group_official_site).
    item = {
        "id": 100058060002,
        "name": "阿里控股-园区办公招商负责人-南京",
        "description": "1、负责园区办公的整体招商管理，制定招商策略及价格体系；",
        "requirement": "1、本科及以上学历，有5年以上产业园区工作经验；",
        "workLocations": ["南京"],
        "experience": {"from": 5, "to": None},
        "publishTime": 1797216039000,
        "modifyTime": 1797216039000,
    }
    item.update(overrides)
    return item


def test_parses_alibaba_social_position():
    job = parse_alibaba_position(_item(workLocations=["杭州", "上海"]))

    assert job["source_job_id"] == "100058060002"
    assert job["company"] == ALIBABA_COMPANY
    assert job["location"] == "杭州 / 上海"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "招商策略" in job["description"]
    assert "Experience: 5+ years" in job["description"]
    assert job["posted_at"] == 1797216039000
    assert job["source_url"] == (
        "https://talent.alibaba.com/off-campus/position-detail?positionId=100058060002"
    )


def test_keeps_any_mainland_city_and_drops_overseas():
    assert parse_alibaba_position(_item(workLocations=["北京", "深圳"]))["location_category"] == (
        LocationCategory.CONFIRMED_MAINLAND.value
    )
    assert parse_alibaba_position(_item(workLocations=["新加坡"])) is None


def _mock_portal(monkeypatch, datas_for):
    searches = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(302, headers={"set-cookie": "XSRF-TOKEN=tok; Path=/", "location": "/"})
        assert request.headers["x-xsrf-token"] == "tok"
        body = json.loads(request.content)
        searches.append(body)
        datas = datas_for(body)
        if datas is None:
            return httpx.Response(500)
        return httpx.Response(200, json={"success": True, "content": {"datas": datas}})

    real_client = httpx.Client
    monkeypatch.setattr(
        alibaba.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    return searches


def test_searches_each_profile_keyword_filters_and_dedupes(monkeypatch):
    monkeypatch.setattr(AlibabaOfficialCollector, "search_all", False)
    monkeypatch.setattr(alibaba, "search_keywords", lambda: ["招商", "品牌", "采购"])
    zhaoshang = _item()
    brand = _item(id=2, name="淘宝-品牌运营专家-上海", workLocations=["上海"])
    engineer = _item(id=3, name="品牌技术部-Java开发工程师", workLocations=["杭州"])
    overseas = _item(id=4, name="品牌运营-新加坡", workLocations=["新加坡"])
    results = {"招商": [zhaoshang], "品牌": [brand, engineer, overseas, zhaoshang], "采购": None}
    searches = _mock_portal(monkeypatch, lambda body: results[body["key"]])

    jobs = AlibabaOfficialCollector().fetch_raw()

    assert sorted(job["source_job_id"] for job in jobs) == ["100058060002", "2"]
    assert [body["key"] for body in searches] == ["招商", "品牌", "采购"]
    assert {body["channel"] for body in searches} == {"group_official_site"}
    assert {body["language"] for body in searches} == {"zh"}


def test_sweeps_whole_list_until_short_page(monkeypatch):
    full = [_item(id=n, name=f"品类运营专家{n}", workLocations=["上海"]) for n in range(1, 101)]
    full[5] = _item(id=6, name="Java开发工程师", workLocations=["上海"])
    searches = _mock_portal(
        monkeypatch, lambda body: full if body["pageIndex"] == 1 else [_item(id=500, name="品类经理")]
    )

    jobs = AlibabaOfficialCollector().fetch_raw()

    assert len(jobs) == 100
    assert [(body["key"], body["pageIndex"]) for body in searches] == [("", 1), ("", 2)]


def test_later_page_failure_keeps_earlier_pages(monkeypatch):
    full = [_item(id=n, name=f"品类运营专家{n}", workLocations=["上海"]) for n in range(1, 101)]
    _mock_portal(monkeypatch, lambda body: full if body["pageIndex"] == 1 else None)

    assert len(AlibabaOfficialCollector().fetch_raw()) == 100


def test_raises_only_when_every_keyword_fails(monkeypatch):
    monkeypatch.setattr(AlibabaOfficialCollector, "search_all", False)
    monkeypatch.setattr(alibaba, "search_keywords", lambda: ["招商", "品牌"])
    _mock_portal(monkeypatch, lambda body: None)

    with pytest.raises(httpx.HTTPStatusError):
        AlibabaOfficialCollector().fetch_raw()
