import json

import httpx

from app.official.collectors import migu
from app.official.collectors.migu import MiguOfficialCollector, parse_migu_job
from app.official.location import LocationCategory

OK = {"resultCode": "2310000000", "resultMessage": "成功"}
LISTED = {
    "id": 63937,
    "jobFunction": "市场类",
    "publishTime": "2026-12-03",
    "organizationName": "咪咕互娱",
    "jobName": "销售拓展专家",
    "jobAddress": "北京，上海",
}


def test_parses_migu_detail():
    job = parse_migu_job({**LISTED, "jobDesc": "负责体育赛事商务拓展", "jobRequire": "5年以上经验", "jobLife": "5-10年"})

    assert job["source_job_id"] == "63937"
    assert job["location"] == "北京 / 上海"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://www.migu.cn/join/recruitmentDetails?id=63937&jobFlag=1"
    assert job["description"].startswith("负责体育赛事商务拓展\n\n5年以上经验")


def test_fetch_requests_detail_only_for_profile_roles(monkeypatch):
    detail_ids = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/detail"):
            detail_ids.append(body["id"])
            return httpx.Response(200, json={"result": OK, "record": {**LISTED, "jobDesc": "职责"}})
        records = [LISTED, {**LISTED, "id": 3627, "jobName": "产品及系统运维工程师"}]
        return httpx.Response(
            200, json={"result": OK, "pagingInfo": {"pageCount": 1}, "records": records}
        )

    real_client = httpx.Client
    monkeypatch.setattr(
        migu.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    jobs = MiguOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["63937"]
    assert detail_ids == [63937]
    assert jobs[0]["description"].startswith("职责")
