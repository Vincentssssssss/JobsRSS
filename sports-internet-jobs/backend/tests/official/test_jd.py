import json
from urllib.parse import parse_qs

import httpx
import pytest

from app.official.collectors import jd
from app.official.collectors.jd import JDOfficialCollector, parse_jd_jobs
from app.official.location import LocationCategory

# Trimmed from https://zhaopin.jd.com/web/job/job_list (served as text/plain).
ROW = {
    "formatPublishTime": "2026-12-14",
    "id": 185774,
    "jobType": "运营类",
    "positionDeptName": "京东零售",
    "positionId": 228476,
    "positionName": "招商运营岗",
    "positionNameOpen": "招商运营",
    "publishTime": 1797177600000,
    "qualification": "1、3年以上零售、快消行业运营经验；",
    "requirementId": 228550,
    "workCity": "上海市",
    "workCityCode": "31",
    "workContent": "1. 负责梳理品牌招商清单，拓展商家资源；",
}


def test_parses_jd_job_row():
    [job] = parse_jd_jobs([ROW])

    assert job["source_job_id"] == "228550"
    assert job["title"] == "招商运营"
    assert job["company"] == "JD.com / 京东"
    assert job["location"] == "上海市"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "拓展商家资源" in job["description"]
    assert "3年以上" in job["description"]
    assert "京东零售" in job["description"]
    assert job["posted_at"] == 1797177600000
    assert job["source_url"].endswith("job_info_list/3#requirementId=228550")


def test_skips_jd_rows_outside_mainland():
    assert parse_jd_jobs([{**ROW, "workCity": "香港特别行政区"}]) == []


def _mock(monkeypatch, pages):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        form = parse_qs(request.content.decode(), keep_blank_values=True)
        seen.append(form)
        page = int(form["pageIndex"][0])
        return httpx.Response(200, text=json.dumps(pages.get(page, [])))

    real_client = httpx.Client
    monkeypatch.setattr(
        jd.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )
    return seen


def test_fetch_sweeps_pages_filters_titles_and_dedupes(monkeypatch):
    full_page = [{**ROW, "requirementId": index, "positionNameOpen": "Java开发工程师"} for index in range(100)]
    full_page[0] = ROW
    seen = _mock(
        monkeypatch,
        {1: full_page, 2: [ROW, {**ROW, "requirementId": 9001, "positionNameOpen": "采销经理"}]},
    )

    jobs = JDOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["228550", "9001"]
    assert [form["pageIndex"] for form in seen] == [["1"], ["2"]]
    assert seen[0]["jobSearch"] == [""] and seen[0]["pageSize"] == ["100"]


def test_fetch_raises_when_first_page_fails(monkeypatch):
    real_client = httpx.Client
    monkeypatch.setattr(
        jd.httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(lambda request: httpx.Response(502)), **kwargs
        ),
    )

    with pytest.raises(httpx.HTTPStatusError):
        JDOfficialCollector().fetch_raw()
