from app.official.collectors.zhaopin import parse_zhaopin_jobs, zhaopin_request_body
from app.official.location import LocationCategory

PAYLOAD = {
    "code": 200,
    "data": {
        "count": 70,
        "isEndPage": 0,
        "isVerification": 0,
        "list": [
            {
                "number": "CC465922120J41055905602",
                "jobId": 41055905602,
                "name": "招商总监",
                "companyName": "上海某体育用品有限公司",
                "workCity": "上海",
                "cityDistrict": "徐汇",
                "salary60": "2-3万",
                "workingExp": "5-10年",
                "education": "大专",
                "industryName": "体育用品",
                "companySize": "500-999人",
                "propertyName": "民营",
                "publishTime": "2026-12-10 16:40:13",
                "positionURL": "http://jobs.zhaopin.com/CC465922120J41055905602.htm",
                "jobDetailData": {
                    "position": {"desc": {"description": "负责品牌招商与渠道拓展。"}}
                },
            },
            {"number": "CC1", "name": "品类运营", "companyName": "", "workCity": "杭州"},
        ],
    },
}


def test_parses_zhaopin_positions():
    rows, has_more = parse_zhaopin_jobs(PAYLOAD)

    assert has_more is True
    assert len(rows) == 1
    row = rows[0]
    assert row["source_job_id"] == "CC465922120J41055905602"
    assert row["company"] == "上海某体育用品有限公司"
    assert row["location"] == "上海·徐汇"
    assert row["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert row["source_url"] == "https://jobs.zhaopin.com/CC465922120J41055905602.htm"
    assert row["description"].startswith("薪资 2-3万 | 经验 5-10年 | 学历 大专")
    assert "负责品牌招商与渠道拓展。" in row["description"]
    assert row["posted_at"] == "2026-12-10 16:40:13"


def test_zhaopin_end_page_stops():
    payload = {"code": 200, "data": {**PAYLOAD["data"], "isEndPage": 1}}

    assert parse_zhaopin_jobs(payload)[1] is False


def test_zhaopin_request_is_one_based():
    body = zhaopin_request_body("商品运营", "538", 0)

    assert (body["S_SOU_FULL_INDEX"], body["S_SOU_WORK_CITY"], body["pageIndex"]) == ("商品运营", "538", 1)
