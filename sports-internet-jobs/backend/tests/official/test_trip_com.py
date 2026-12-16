from app.official.collectors.trip_com import parse_trip_jobs
from app.official.location import LocationCategory


def test_parses_trip_job_and_strips_requisition_code():
    payload = {
        "retCode": "201",
        "retValue": {
            "total": 1,
            "recruitJobAdList": [
                {
                    "id": "31702724",
                    "fromId": "MJ038127",
                    "jobTitle": "商务合作（体育赛事方向）(MJ038127)",
                    "publishDate": "2026-12-15",
                    "cityName": "上海",
                    "requirements": "<p>职位描述</p><p>1. 负责体育赛事商务合作</p>",
                    "duty": None,
                    "jobFamilyGroupName": "商务拓展",
                    "buName": "门票业务",
                }
            ],
        },
    }

    [job] = parse_trip_jobs(payload)

    assert job["source_job_id"] == "MJ038127"
    assert job["title"] == "商务合作（体育赛事方向）"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://careers.ctrip.com/#/experienced/job-detail/MJ038127"
    assert "负责体育赛事商务合作" in job["description"]
    assert "<p>" not in job["description"]
    assert "Business: 门票业务" in job["description"]
    assert job["posted_at"] == "2026-12-15"


def test_trip_overseas_city_is_excluded():
    payload = {"retValue": {"recruitJobAdList": [{"fromId": "MJ1", "jobTitle": "渠道经理", "cityName": "新加坡"}]}}

    [job] = parse_trip_jobs(payload)

    assert job["location_category"] == LocationCategory.EXCLUDED.value
