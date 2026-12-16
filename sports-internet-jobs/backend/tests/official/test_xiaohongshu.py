import json

import httpx

from app.official.collectors import xiaohongshu
from app.official.collectors.xiaohongshu import (
    XiaohongshuOfficialCollector,
    parse_xiaohongshu_positions,
)
from app.official.location import LocationCategory


def _payload(rows, page=1, total_page=1):
    return {
        "statusCode": 200,
        "alertMsg": "成功",
        "data": {"pageNum": page, "pageSize": 100, "total": len(rows), "totalPage": total_page, "list": rows},
    }


ROW = {
    "positionId": 16892,
    "positionName": "「小红书电商」服饰行业招商运营",
    "workplace": "北京市，上海市",
    "publishTime": "2026-12-16",
    "duty": "负责服饰行业商家招商",
    "qualification": "5年以上电商招商经验",
    "jobType": "运营",
    "subDirectionName": "运营",
}


def test_parses_xiaohongshu_position():
    [job] = parse_xiaohongshu_positions(_payload([ROW]))

    assert job["source_job_id"] == "16892"
    assert job["location"] == "北京市 / 上海市"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://job.xiaohongshu.com/social/position/16892"
    assert job["description"].startswith("负责服饰行业商家招商\n\n5年以上电商招商经验")
    assert job["posted_at"] == "2026-12-16"


def test_fetch_pages_and_filters(monkeypatch):
    pages = {
        1: _payload([ROW, {**ROW, "positionId": 2, "positionName": "前端开发工程师"}], 1, 2),
        2: _payload([ROW, {**ROW, "positionId": 3, "positionName": "品类运营经理"}], 2, 2),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=pages[json.loads(request.content)["pageNum"]])

    real_client = httpx.Client
    monkeypatch.setattr(
        xiaohongshu.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = XiaohongshuOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["16892", "3"]
