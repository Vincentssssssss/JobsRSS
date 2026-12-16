"""智联招聘 Zhaopin: the search page's positions API in anonymous mode.

The HTML search pages sit behind a Tencent EdgeOne captcha and the older
``/c/i/sou`` API answers with no results, but ``/c/i/search/positions`` serves
anonymous visitors up to about five pages of 20 per query, with full
descriptions.
"""

from typing import Any, Dict, List, Tuple

from app.official.collectors.job_board import (
    BoardBlocked,
    JobBoardCollector,
    board_row,
    join_parts,
)

ZHAOPIN_SEARCH_URL = "https://fe-api.zhaopin.com/c/i/search/positions"
ZHAOPIN_PAGE_SIZE = 20
ZHAOPIN_CITY_CODES = {
    "上海": "538",
    "杭州": "653",
    "苏州": "639",
    "南京": "635",
    "宁波": "654",
    "北京": "530",
    "广州": "763",
    "深圳": "765",
}


def zhaopin_request_body(keyword: str, city_code: str, page: int) -> Dict[str, Any]:
    return {
        "S_SOU_FULL_INDEX": keyword,
        "S_SOU_WORK_CITY": city_code,
        "pageIndex": page + 1,
        "pageSize": ZHAOPIN_PAGE_SIZE,
        "order": 4,
        "anonymous": 1,
    }


def _https(url: str) -> str:
    return "https://" + url[len("http://"):] if url.startswith("http://") else url


def parse_zhaopin_jobs(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], bool]:
    data = payload.get("data") or {}
    items = data.get("list") or []
    rows = []
    for item in items:
        number = str(item.get("number") or item.get("jobId") or "").strip()
        title = str(item.get("name") or "").strip()
        company = str(item.get("companyName") or "").strip()
        if not number or not title or not company:
            continue
        location = join_parts(item.get("workCity"), item.get("cityDistrict"), sep="·")
        position = (item.get("jobDetailData") or {}).get("position") or {}
        body = ((position.get("desc") or {}).get("description") or item.get("jobSummary") or "").strip()
        description = join_parts(
            join_parts(
                item.get("salary60") and f"薪资 {item['salary60']}",
                item.get("workingExp") and f"经验 {item['workingExp']}",
                item.get("education") and f"学历 {item['education']}",
                item.get("industryName"),
                item.get("companySize"),
                item.get("propertyName"),
            ),
            body,
            sep="\n\n",
        )
        url = _https(str(item.get("positionURL") or item.get("positionUrl") or "")) or (
            f"https://jobs.zhaopin.com/{number}.htm"
        )
        rows.append(
            board_row(
                source_job_id=number,
                company=company,
                title=title,
                location=location,
                description=description,
                url=url,
                posted_at=item.get("publishTime") or item.get("firstPublishTime") or None,
            )
        )
    has_more = bool(items) and not data.get("isEndPage")
    return rows, has_more


class ZhaopinCollector(JobBoardCollector):
    city_codes = ZHAOPIN_CITY_CODES

    def __init__(self) -> None:
        super().__init__("zhaopin", parser_name="zhaopin-search-positions-json")

    def search_page(self, session, keyword: str, city_code: str, page: int):
        response = session.post(
            ZHAOPIN_SEARCH_URL,
            json=zhaopin_request_body(keyword, city_code, page),
            headers={"Origin": "https://sou.zhaopin.com", "Referer": "https://sou.zhaopin.com/"},
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("code") != 200:
            raise ValueError(f"Zhaopin code={payload.get('code')} {payload.get('message')}")
        if (payload.get("data") or {}).get("isVerification"):
            raise BoardBlocked("Zhaopin asks for a captcha")
        rows, has_more = parse_zhaopin_jobs(payload)
        count = int((payload.get("data") or {}).get("count") or 0)
        return rows, has_more and (page + 1) * ZHAOPIN_PAGE_SIZE < count
