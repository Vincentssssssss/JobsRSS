import httpx

from app.official.collectors import ats_variants
from app.official.collectors.dewu import DewuOfficialCollector
from app.official.location import LocationCategory


def _post(post_id, title, city="上海"):
    return {
        "id": post_id,
        "title": title,
        "description": "负责运动鞋服品牌招商",
        "requirement": "5年以上电商招商经验",
        "city_info": None,
        "city_list": [{"code": "CT_125", "name": city}],
        "publish_time": 1797389921086,
    }


def test_dewu_keeps_profile_roles(monkeypatch):
    posts = [
        _post("1", "企业招商专家（运动鞋服）"),
        _post("2", "资深Java开发工程师"),
        _post("3", "商家运营", city="新加坡"),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "poizon.jobs.feishu.cn"
        return httpx.Response(200, json={"code": 0, "data": {"job_post_list": posts, "count": 3}})

    real_client = httpx.Client
    monkeypatch.setattr(
        ats_variants.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = DewuOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["1"]
    assert jobs[0]["company"] == "Dewu / 得物"
    assert jobs[0]["source_url"] == "https://poizon.jobs.feishu.cn/index/position/1/detail"
    assert jobs[0]["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "运动鞋服品牌招商" in jobs[0]["description"]
