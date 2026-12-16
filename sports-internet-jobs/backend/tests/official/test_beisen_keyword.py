import json

import httpx
import pytest

from app.official.collectors import ats_variants
from app.official.collectors.beisen_keyword import (
    ChinaUmsOfficialCollector,
    DingdongOfficialCollector,
    HuifuOfficialCollector,
    ShouqianbaOfficialCollector,
)


def _ad(ad_id, title, locations=("上海市",)):
    return {
        "Id": ad_id,
        "JobAdName": f"{title}(J11434)",
        "LocNames": list(locations),
        "Duty": "负责KA客户拓展",
        "Require": "2年以上支付行业经验",
        "PostDate": "2026-10-22T15:05:56",
        "Category": "社会招聘",
    }


def test_shouqianba_keeps_social_profile_roles(monkeypatch):
    ads = [
        _ad("a", "KA大客户销售", ("上海市", "浙江省·杭州市")),
        _ad("b", "Java开发工程师"),
        _ad("c", "渠道经理", ("中国香港",)),
    ]
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"Code": 200, "Count": len(ads), "Data": ads})

    real_client = httpx.Client
    monkeypatch.setattr(
        ats_variants.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = ShouqianbaOfficialCollector().fetch_raw()

    assert [job["title"] for job in jobs] == ["KA大客户销售"]
    assert jobs[0]["source_url"] == "https://shouqianba.zhiye.com/social/detail?jobAdId=a"
    assert "负责KA客户拓展" in jobs[0]["description"]
    assert bodies[0]["Category"] == ["1"]
    assert "LocId" not in bodies[0]


@pytest.mark.parametrize(
    "collector_class, portal_root",
    [
        (DingdongOfficialCollector, "https://ddmc.zhiye.com"),
        (HuifuOfficialCollector, "https://huifu.zhiye.com"),
        (ChinaUmsOfficialCollector, "https://chinaums.zhiye.com"),
    ],
)
def test_beisen_portals(collector_class, portal_root):
    assert collector_class().portal_root == portal_root
