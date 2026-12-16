import json

import httpx

from app.official.collectors.sports_brands import (
    SKECHERS_COMPANY,
    SKECHERS_ZHIYE_ROOT,
    AmerSportsOfficialCollector,
    DecathlonOfficialCollector,
    fetch_zhiye_jobs,
)


def _zhiye_item(index: int, locations):
    return {
        "Id": f"job-{index}",
        "JobAdName": f"运营经理-零售运营(J{index})",
        "LocNames": locations,
        "Duty": "负责零售运营",
        "Require": "8年以上经验",
        "PostDate": "2026-10-21T10:00:00",
    }


def test_zhiye_pages_all_cities_until_count():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        assert "LocId" not in body and "Category" not in body
        start = body["PageIndex"] * 20
        items = [
            _zhiye_item(start + i, ["上海市"] if (start + i) % 2 else ["广东省·广州市/深圳市", "香港"])
            for i in range(min(20, 25 - start))
        ]
        if start == 0:
            items.append(_zhiye_item(999, ["中国香港"]))
        return httpx.Response(200, json={"Code": 200, "Count": 25, "Data": items})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        jobs = fetch_zhiye_jobs(client, SKECHERS_ZHIYE_ROOT, SKECHERS_COMPANY, limit=100, max_pages=10)

    assert [body["PageIndex"] for body in bodies] == [0, 1]
    assert len(jobs) == 25
    assert "job-999" not in {job["source_job_id"] for job in jobs}
    assert jobs[0]["location"] == "广东省·广州市/深圳市 / 香港"
    assert jobs[0]["location_category"] == "confirmed_mainland"
    assert jobs[1]["source_url"] == f"{SKECHERS_ZHIYE_ROOT}/social/detail?jobAdId=job-1"
    assert jobs[1]["description"] == "负责零售运营\n\n8年以上经验"


def test_china_portal_collectors_are_bound_to_registry_ids():
    assert DecathlonOfficialCollector().meta.source_name == "official_decathlon"
    assert AmerSportsOfficialCollector().meta.source_name == "official_amer_sports"
