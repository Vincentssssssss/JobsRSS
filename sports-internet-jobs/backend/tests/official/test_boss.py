import httpx
import pytest

from app.official.collectors.boss import BOSS_COOKIE_ENV, BossCollector, parse_boss_jobs
from app.official.collectors.job_board import BoardBlocked

PAYLOAD = {
    "code": 0,
    "message": "Success",
    "zpData": {
        "hasMore": True,
        "jobList": [
            {
                "encryptJobId": "abc123~",
                "jobName": "渠道总监",
                "brandName": "某户外运动品牌",
                "cityName": "上海",
                "areaDistrict": "长宁区",
                "businessDistrict": "虹桥",
                "salaryDesc": "40-60K·14薪",
                "jobExperience": "10年以上",
                "jobDegree": "本科",
                "brandIndustry": "服装/纺织",
                "skills": ["经销商管理", "渠道拓展"],
            },
            {"encryptJobId": "x", "jobName": "买手", "brandName": ""},
        ],
    },
}


def test_parses_boss_job_list():
    rows, has_more = parse_boss_jobs(PAYLOAD)

    assert has_more is True
    assert len(rows) == 1
    row = rows[0]
    assert row["company"] == "某户外运动品牌"
    assert row["location"] == "上海·长宁区·虹桥"
    assert row["source_url"] == "https://www.zhipin.com/job_detail/abc123~.html"
    assert "经销商管理、渠道拓展" in row["description"]


def test_boss_without_cookie_returns_nothing(monkeypatch):
    monkeypatch.delenv(BOSS_COOKIE_ENV, raising=False)

    assert BossCollector().fetch_raw() == []


def test_boss_rejected_cookie_is_blocked(monkeypatch):
    monkeypatch.setenv(BOSS_COOKIE_ENV, "wt2=x; __zp_stoken__=y")

    def handler(request):
        assert request.headers["Cookie"] == "wt2=x; __zp_stoken__=y"
        return httpx.Response(200, json={"code": 37, "message": "您的环境存在异常."})

    client = httpx.Client(transport=httpx.MockTransport(handler))

    with pytest.raises(BoardBlocked):
        BossCollector().search_page(client, "渠道总监", "101020100", 0)
