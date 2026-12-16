import contextlib
import json

import pytest

from app.official.collectors import pdd
from app.official.collectors.pdd import (
    PddBlocked,
    PddOfficialCollector,
    _PddBrowser,
    apply_pdd_detail,
    parse_pdd_jobs,
)
from app.official.location import LocationCategory

# Trimmed from https://careers.pddglobalhr.com/api/recruit/position/list and /detail.
LIST_ROW = {
    "name": "招商运营",
    "code": "I023481",
    "workLocation": "上海",
    "job": "招商运营类",
    "updateTime": "2026-12-09",
    "updateDate": 1796780129000,
}
DETAIL = {
    "verifyAuthToken": None,
    "name": "招商运营",
    "code": "I023481",
    "recruitType": "招商运营类",
    "workLocation": "上海",
    "serveRequirement": "<p>1、本科及以上学历，2年以上相关经验；</p><p>2、熟悉电商品类</p>",
    "jobDuty": "<p>1、根据平台需求，制定优质商家的定向招商计划；</p>",
    "bonus": "<p>英文口语流利</p>",
    "updateTime": "2026-12-09",
}


def test_parses_pdd_list_row():
    [job] = parse_pdd_jobs([LIST_ROW])

    assert job["source_job_id"] == "I023481"
    assert job["company"] == "PDD / 拼多多 (Temu)"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["description"] == "招商运营类"
    assert job["posted_at"] == 1796780129000
    assert job["source_url"] == "https://careers.pddglobalhr.com/jobs/detail?code=I023481"


def test_drops_hong_kong_rows():
    assert parse_pdd_jobs([{**LIST_ROW, "workLocation": "中国香港"}]) == []


def test_detail_fills_plain_text_description_and_rehashes():
    [job] = parse_pdd_jobs([LIST_ROW])
    old_hash = job["content_hash"]

    apply_pdd_detail(job, DETAIL)

    assert "定向招商计划" in job["description"]
    assert "2年以上相关经验" in job["description"]
    assert "<p>" not in job["description"]
    assert job["content_hash"] != old_hash


class FakePage:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def goto(self, url, **kwargs):
        self.url = url

    def evaluate(self, script, arg):
        self.calls.append(arg)
        code, result = self.responses.pop(0)
        return {"status": 200, "body": json.dumps({"errorCode": code, "result": result})}


class FakeContext:
    def __init__(self, page):
        self.page = page
        self.closed = False

    def add_init_script(self, script):
        pass

    def new_page(self):
        return self.page

    def close(self):
        self.closed = True


class FakeBrowser:
    def __init__(self, responses):
        self.responses = responses
        self.contexts = []

    def new_context(self, **kwargs):
        context = FakeContext(FakePage(self.responses))
        self.contexts.append(context)
        return context


def test_session_rotates_context_on_captcha_and_retries(monkeypatch):
    monkeypatch.setattr(pdd.time, "sleep", lambda seconds: None)
    browser = FakeBrowser([(54001, {"verifyAuthToken": "x"}), (1000000, {"total": "1", "list": []})])
    session = _PddBrowser(browser, timeout_ms=1000)

    result = session.post("/api/recruit/position/list", {"page": 1})

    assert result == {"total": "1", "list": []}
    assert len(browser.contexts) == 2
    assert browser.contexts[0].closed


def test_session_rotates_proactively_and_gives_up_eventually(monkeypatch):
    monkeypatch.setattr(pdd.time, "sleep", lambda seconds: None)
    ok = (1000000, {"list": []})
    browser = FakeBrowser([ok] * (pdd.PDD_CALLS_PER_CONTEXT + 1))
    session = _PddBrowser(browser, timeout_ms=1000)
    for _ in range(pdd.PDD_CALLS_PER_CONTEXT + 1):
        session.post("/api/recruit/position/list", {})
    assert len(browser.contexts) == 2

    blocked = FakeBrowser([(54001, None)] * (pdd.PDD_MAX_CONTEXTS + 1))
    with pytest.raises(PddBlocked):
        _PddBrowser(blocked, timeout_ms=1000).post("/api/recruit/position/list", {})


def test_fetch_sweeps_list_and_fetches_details_when_enabled(monkeypatch):
    monkeypatch.setattr(pdd.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("PDD_DETAIL_LIMIT", "5")
    page_one = [LIST_ROW] + [
        {**LIST_ROW, "code": f"T{n}", "name": "Java研发工程师"} for n in range(pdd.PDD_PAGE_SIZE - 1)
    ]
    page_two = [LIST_ROW, {**LIST_ROW, "code": "M1", "name": "品牌运营经理", "workLocation": "杭州"}]
    browser = FakeBrowser(
        [
            (1000000, {"total": str(pdd.PDD_PAGE_SIZE + 2), "list": page_one}),
            (1000000, {"total": str(pdd.PDD_PAGE_SIZE + 2), "list": page_two}),
            (1000000, DETAIL),
            (1000000, {**DETAIL, "code": "M1", "jobDuty": "<p>负责品牌运营</p>"}),
        ]
    )

    @contextlib.contextmanager
    def fake_browser(self):
        yield _PddBrowser(browser, timeout_ms=1000)

    monkeypatch.setattr(PddOfficialCollector, "_browser", fake_browser)

    jobs = PddOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["I023481", "M1"]
    assert "定向招商计划" in jobs[0]["description"]
    assert "负责品牌运营" in jobs[1]["description"]
    calls = browser.contexts[0].page.calls
    assert [call["path"] for call in calls] == [
        "/api/recruit/position/list",
        "/api/recruit/position/list",
        "/api/recruit/position/detail",
        "/api/recruit/position/detail",
    ]
    assert calls[0]["body"]["pageSize"] == pdd.PDD_PAGE_SIZE
    assert calls[3]["body"] == {"code": "M1"}
