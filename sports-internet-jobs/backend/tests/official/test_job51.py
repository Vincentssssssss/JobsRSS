from urllib.parse import parse_qs, urlparse

import pytest

from app.official.collectors.job51 import (
    JOB51_MAX_FAILED_RESETS,
    Job51Collector,
    job51_search_url,
    parse_job51_jobs,
)
from app.official.collectors.job_board import BoardBlocked
from app.official.location import LocationCategory

PAYLOAD = {
    "status": "1",
    "message": "成功",
    "resultbody": {
        "job": {
            "totalCount": 189,
            "items": [
                {
                    "jobId": "174508014",
                    "jobName": "招商副总监",
                    "companyName": "平谦（苏州）工业发展",
                    "fullCompanyName": "平谦（苏州）工业发展有限公司",
                    "jobAreaString": "苏州·相城区",
                    "provideSalaryString": "1-1.8万·13薪",
                    "workYearString": "5年及以上",
                    "degreeString": "本科",
                    "companyIndustryType1Str": "机械/设备/重工",
                    "companyTypeString": "外资（非欧美）",
                    "companySizeString": "50-150人",
                    "issueDateString": "2026-12-15 11:10:52",
                    "jobHref": "https://jobs.51job.com/suzhou-xcq/174508014.html?s=sou_sou_soulb&t=0_0",
                    "jobDescribe": "岗位内容：\n1. 招商战略与目标管理",
                },
                {"jobId": "2", "jobName": "买手", "companyName": "", "jobAreaString": "上海"},
            ],
        }
    },
}


def test_parses_51job_items():
    rows, total = parse_job51_jobs(PAYLOAD)

    assert total == 189
    assert len(rows) == 1
    row = rows[0]
    assert row["source_job_id"] == "174508014"
    assert row["company"] == "平谦（苏州）工业发展有限公司"
    assert row["location_category"] == LocationCategory.CONFIRMED_YANGTZE_DELTA.value
    assert row["source_url"] == "https://jobs.51job.com/suzhou-xcq/174508014.html"
    assert row["description"].startswith("薪资 1-1.8万·13薪 | 经验 5年及以上 | 学历 本科")
    assert "招商战略与目标管理" in row["description"]
    assert row["posted_at"] == "2026-12-15 11:10:52"


class FakeSession:
    def __init__(self):
        self.resets = 0

    def reset(self):
        self.resets += 1


def test_51job_retries_in_fresh_context(monkeypatch):
    answers = iter([None, PAYLOAD])
    monkeypatch.setattr(Job51Collector, "_load", staticmethod(lambda *args: next(answers)))
    session = FakeSession()

    rows, more = Job51Collector().search_page(session, "买手", "020000", 0)

    assert session.resets == 1
    assert len(rows) == 1


def test_51job_stops_after_repeated_failed_resets(monkeypatch):
    monkeypatch.setattr(Job51Collector, "_load", staticmethod(lambda *args: None))
    collector = Job51Collector()
    session = FakeSession()

    for _ in range(JOB51_MAX_FAILED_RESETS - 1):
        assert collector.search_page(session, "买手", "020000", 0) == ([], False)
    with pytest.raises(BoardBlocked):
        collector.search_page(session, "买手", "020000", 0)


def test_51job_search_url_carries_keyword_and_area():
    query = parse_qs(urlparse(job51_search_url("买手", "020000")).query)

    assert query["keyword"] == ["买手"]
    assert query["jobArea"] == ["020000"]
