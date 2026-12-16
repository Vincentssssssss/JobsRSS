from app.official.collectors.moka_keyword import (
    LianlianOfficialCollector,
    SheinOfficialCollector,
    VipshopOfficialCollector,
)
from app.official.location import LocationCategory

SHANGHAI = [{"cityName": "上海市", "provinceName": "上海", "country": "中国"}]


def _list_row(job_id, title, locations=SHANGHAI):
    return {"id": job_id, "title": title, "locations": locations}


def test_requests_detail_only_for_profile_roles_in_mainland():
    collector = SheinOfficialCollector()
    rows = [
        _list_row("a", "高级品类经理（运动）"),
        _list_row("b", "资深算法工程师"),
        _list_row("c", "商家运营专家", [{"cityName": "新加坡", "country": "新加坡"}]),
        _list_row("a", "高级品类经理（运动）"),
        _list_row("d", "买手经理", []),
    ]
    details = []

    def post(client, url, body, iv):
        if "/website/jobs/v2" in url:
            return {"code": 0, "data": {"jobs": rows, "jobStats": {"total": len(rows)}}}
        details.append(body["jobId"])
        locations = SHANGHAI if body["jobId"] == "a" else [{"cityName": "香港", "country": "中国香港"}]
        return {
            "code": 0,
            "data": {
                "job": {
                    "id": body["jobId"],
                    "title": next(row["title"] for row in rows if row["id"] == body["jobId"]),
                    "locations": locations,
                    "jobDescription": "<p>负责运动品类</p>",
                    "publishedAt": "2026-12-15T21:47:41",
                }
            },
        }

    collector._bootstrap = lambda client: "0123456789abcdef"
    collector._post_decrypted = post

    jobs = collector.fetch_raw()

    assert details == ["a", "d"]
    assert [job["source_job_id"] for job in jobs] == ["a"]
    assert jobs[0]["company"] == "SHEIN / 希音"
    assert jobs[0]["description"] == "负责运动品类"
    assert jobs[0]["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert jobs[0]["source_url"] == "https://app.mokahr.com/social-recruitment/shein/2933/#/job/a"


def test_vipshop_uses_its_moka_host():
    collector = VipshopOfficialCollector()
    urls = []

    def post(client, url, body, iv):
        urls.append(url)
        return {"code": 0, "data": {"jobs": [], "jobStats": {"total": 0}}}

    collector._bootstrap = lambda client: "0123456789abcdef"
    collector._post_decrypted = post

    assert collector.fetch_raw() == []
    assert urls[0].startswith("https://app-tc.mokahr.com/api/outer/ats-apply/website/jobs/v2")


def test_lianlian_portal():
    collector = LianlianOfficialCollector()

    assert collector.org_id == "yintong"
    assert collector.site_id == "45487"
