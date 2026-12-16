import json

import httpx

from app.official.collectors import meituan
from app.official.collectors.meituan import MeituanOfficialCollector, parse_meituan_jobs
from app.official.location import LocationCategory

# Trimmed from https://zhaopin.meituan.com/api/official/job/getJobList (typeCode 3).
ITEM = {
    "jobUnionId": "4709087193",
    "name": "招商高阶岗",
    "jobType": "3",
    "jobFamily": "零售类",
    "cityList": [{"code": None, "name": "北京市"}, {"code": None, "name": "上海市"}],
    "department": [{"code": None, "name": "食杂零售-快驴事业部"}],
    "jobDuty": "1. 负责制定并执行公司年度招商策略，拓展优质品牌及供应商资源。",
    "jobRequirement": "1. 10年以上招商或商品供应链管理相关工作经验。",
    "precedence": None,
    "firstPostTime": None,
    "refreshTime": 1795079269000,
}


def _data(items, total_pages=1):
    return {"list": items, "page": {"pageNo": 1, "pageSize": 100, "totalPage": total_pages, "totalCount": len(items)}}


def test_parses_meituan_job():
    [job] = parse_meituan_jobs(_data([ITEM]))

    assert job["source_job_id"] == "4709087193"
    assert job["company"] == "Meituan / 美团"
    assert job["location"] == "北京市 / 上海市"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert "年度招商策略" in job["description"]
    assert "食杂零售-快驴事业部" in job["description"]
    assert job["posted_at"] == 1795079269000
    assert job["source_url"] == (
        "https://zhaopin.meituan.com/web/position/detail?jobUnionId=4709087193&highlightType=social"
    )


def test_keeps_multi_city_role_with_one_overseas_city():
    [job] = parse_meituan_jobs(_data([{**ITEM, "cityList": [{"name": "利雅得"}, {"name": "杭州市"}]}]))
    assert job["location_category"] == LocationCategory.CONFIRMED_YANGTZE_DELTA.value
    assert parse_meituan_jobs(_data([{**ITEM, "cityList": [{"name": "利雅得"}]}])) == []


def test_fetch_sweeps_social_list_and_filters_titles(monkeypatch):
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        page = body["page"]["pageNo"]
        if page == 1:
            items = [ITEM] + [{**ITEM, "jobUnionId": str(n), "name": "后端开发工程师"} for n in range(99)]
        else:
            items = [ITEM, {**ITEM, "jobUnionId": "77", "name": "品类运营专家"}]
        return httpx.Response(200, json={"status": 1, "message": "成功", "data": _data(items, total_pages=2)})

    real_client = httpx.Client
    monkeypatch.setattr(
        meituan.httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    )

    jobs = MeituanOfficialCollector().fetch_raw()

    assert [job["source_job_id"] for job in jobs] == ["4709087193", "77"]
    assert len(bodies) == 2
    assert bodies[0]["typeCode"] == ["3"]
    assert bodies[0]["jobType"] == [{"code": "3", "subCode": ["3"]}]
    assert bodies[0]["keywords"] == ""
