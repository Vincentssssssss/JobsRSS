import httpx

from app.official.collectors import ant_group
from app.official.collectors.ant_group import (
    ANT_COMPANY,
    AntGroupOfficialCollector,
    parse_ant_positions,
)
from app.official.location import LocationCategory

POSITION = {
    "id": 261110012833164,
    "name": "蚂蚁健康-招商运营 / 招商策划（医疗健康方向）-杭州",
    "categories": ["运营类-商家运营"],
    "publishTime": "2026-12-14T10:55:24.000+00:00",
    "workLocations": ["上海", "杭州"],
    "requirement": "3 年以上医疗健康行业招商经验",
    "description": "<p>负责阿福福选的医疗健康行业策略</p>",
    "experience": {"from": 3, "to": None},
    "department": "蚂蚁集团",
}


def test_parses_ant_position():
    [job] = parse_ant_positions([POSITION])

    assert job["source_job_id"] == "261110012833164"
    assert job["company"] == ANT_COMPANY
    assert job["location"] == "上海 / 杭州"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://talent.antgroup.com/off-campus-position?positionId=261110012833164"
    assert "负责阿福福选的医疗健康行业策略" in job["description"]
    assert "<p>" not in job["description"]
    assert "Category: 运营类-商家运营" in job["description"]
    assert "Experience: 3+ years" in job["description"]
    assert job["posted_at"] == "2026-12-14T10:55:24.000+00:00"


def test_skips_positions_without_id_or_title():
    assert parse_ant_positions([{"id": 1, "name": ""}, {"name": "招商"}]) == []


def test_fetch_keeps_profile_roles_in_mainland(monkeypatch):
    rows = [
        POSITION,
        {**POSITION, "id": 2, "name": "高级Java开发工程师", "workLocations": ["上海"]},
        {**POSITION, "id": 3, "name": "商家运营专家", "workLocations": ["新加坡"]},
        {**POSITION, "id": 261110012833164},
    ]
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content)
        return httpx.Response(
            200, json={"success": True, "errorCode": "success", "content": rows, "totalCount": 4}
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        ant_group.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = AntGroupOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["261110012833164"]
    assert len(bodies) == 1
