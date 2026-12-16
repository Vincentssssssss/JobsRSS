from datetime import datetime

from app.official.collectors.base import CHINA_TIMEZONE
from app.official.collectors.liepin import (
    LiepinCollector,
    liepin_request_body,
    parse_liepin_jobs,
)
from app.official.location import LocationCategory


def _card(job_id, title, comp_name, dq, kind="2", **job):
    return {
        "comp": {"compName": comp_name, "compIndustry": "服装/纺织", "compScale": "1000-2000人"},
        "job": {
            "jobId": job_id,
            "jobKind": kind,
            "title": title,
            "dq": dq,
            "salary": "50-80k·14薪",
            "requireWorkYears": "10年以上",
            "requireEduLevel": "本科",
            "refreshTime": "20261208101953",
            "link": f"https://www.liepin.com/job/19{job_id}.shtml?d_sfrom=search",
            "labels": ["运动品牌"],
            **job,
        },
    }


PAYLOAD = {
    "flag": 1,
    "data": {
        "data": {
            "jobCardList": [
                _card("85994143", "电商运营总监", "上海某运动品牌有限公司", "上海-静安区"),
                _card("83020107", "商品企划总监", "某知名户外品牌", "上海", kind="1",
                      link="https://www.liepin.com/a/83020107.shtml"),
                _card("1", "品类运营", "", "上海"),
            ]
        },
        "pagination": {"currentPage": 0, "pageSize": 40, "totalPage": 3, "totalCounts": 113},
    },
}


def test_parses_liepin_cards():
    rows, has_more = parse_liepin_jobs(PAYLOAD)

    assert has_more is True
    assert [row["source_job_id"] for row in rows] == ["2-85994143", "1-83020107"]
    first = rows[0]
    assert first["company"] == "上海某运动品牌有限公司"
    assert first["location"] == "上海-静安区"
    assert first["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert first["source_url"] == "https://www.liepin.com/job/1985994143.shtml"
    assert "薪资 50-80k·14薪" in first["description"]
    assert "经验 10年以上" in first["description"]
    assert first["posted_at"] == datetime(2026, 12, 8, 10, 19, 53, tzinfo=CHINA_TIMEZONE)
    assert "猎头职位" in rows[1]["description"]


def test_last_liepin_page_has_no_more():
    payload = {"flag": 1, "data": {**PAYLOAD["data"], "pagination": {"currentPage": 2, "totalPage": 3}}}

    assert parse_liepin_jobs(payload)[1] is False


def test_liepin_request_uses_city_and_zero_based_page():
    form = liepin_request_body("招商总监", "020", 1)["data"]["mainSearchPcConditionForm"]

    assert (form["key"], form["city"], form["dq"], form["currentPage"]) == ("招商总监", "020", "020", 1)


def test_liepin_normalizes_board_rows():
    rows, _ = parse_liepin_jobs(PAYLOAD)

    job = LiepinCollector().normalize(rows[0])

    assert job.company == "上海某运动品牌有限公司"
    assert job.source == "official_liepin"
