"""猎聘 Liepin: the PC search page's JSON API, which answers without a login."""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.official.collectors.base import CHINA_TIMEZONE
from app.official.collectors.job_board import JobBoardCollector, board_row, join_parts

LIEPIN_SEARCH_URL = "https://api-c.liepin.com/api/com.liepin.searchfront4c.pc-search-job"
LIEPIN_PAGE_SIZE = 40
LIEPIN_CITY_CODES = {
    "上海": "020",
    "杭州": "070020",
    "苏州": "060080",
    "南京": "060020",
    "宁波": "070030",
    "北京": "010",
    "广州": "050020",
    "深圳": "050090",
}
# jobKind "1" is a headhunter posting; its company name is often disguised
# ("某上海房地产开发经营公司") because the client is confidential.
LIEPIN_HEADHUNTER_KIND = "1"


def liepin_request_body(keyword: str, city_code: str, page: int) -> Dict[str, Any]:
    return {
        "data": {
            "mainSearchPcConditionForm": {
                "city": city_code,
                "dq": city_code,
                "pubTime": "",
                "currentPage": page,
                "pageSize": LIEPIN_PAGE_SIZE,
                "key": keyword,
                "suggestTag": "",
                "workYearCode": "0",
                "compId": "",
                "compName": "",
                "compTag": "",
                "industry": "",
                "salary": "",
                "jobKind": "",
                "compScale": "",
                "compKind": "",
                "compStage": "",
                "eduLevel": "",
            },
            "passThroughForm": {"scene": "input", "skId": "", "fkId": "", "ckId": "", "suggest": None},
        }
    }


def liepin_headers() -> Dict[str, str]:
    return {
        "Content-Type": "application/json;charset=UTF-8",
        "Origin": "https://www.liepin.com",
        "Referer": "https://www.liepin.com/",
        "X-Client-Type": "web",
        "X-Fscp-Version": "1.1",
        "X-Fscp-Std-Info": '{"client_id": "40108"}',
        "X-Fscp-Bi-Stat": '{"location": "https://www.liepin.com/zhaopin/"}',
        "X-Fscp-Trace-Id": str(uuid.uuid4()),
        "X-Requested-With": "XMLHttpRequest",
    }


def parse_liepin_time(value: Any) -> Optional[datetime]:
    """Liepin writes refresh times as 20261208101953."""
    text = str(value or "").strip()
    for fmt in ("%Y%m%d%H%M%S", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=CHINA_TIMEZONE)
        except ValueError:
            continue
    return None


def parse_liepin_jobs(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], bool]:
    """Rows from one search response and whether a further page exists."""
    data = payload.get("data") or {}
    cards = (data.get("data") or {}).get("jobCardList") or []
    pagination = data.get("pagination") or {}
    rows = []
    for card in cards:
        job = card.get("job") or {}
        comp = card.get("comp") or {}
        job_id = str(job.get("jobId") or "").strip()
        title = str(job.get("title") or "").strip()
        company = str(comp.get("compName") or "").strip()
        if not job_id or not title or not company:
            continue
        kind = str(job.get("jobKind") or "")
        location = str(job.get("dq") or "").strip()
        description = join_parts(
            job.get("salary") and f"薪资 {job['salary']}",
            job.get("requireWorkYears") and f"经验 {job['requireWorkYears']}",
            job.get("requireEduLevel") and f"学历 {job['requireEduLevel']}",
            comp.get("compIndustry"),
            comp.get("compScale"),
            "猎头职位" if kind == LIEPIN_HEADHUNTER_KIND else "",
            "、".join(str(label) for label in job.get("labels") or [] if label),
        )
        url = str(job.get("link") or "").split("?")[0] or f"https://www.liepin.com/job/{job_id}.shtml"
        rows.append(
            board_row(
                source_job_id=f"{kind or '0'}-{job_id}",
                company=company,
                title=title,
                location=location,
                description=description,
                url=url,
                posted_at=parse_liepin_time(job.get("refreshTime")),
            )
        )
    current = int(pagination.get("currentPage") or 0)
    total_pages = int(pagination.get("totalPage") or 0)
    # Past the last page Liepin repeats earlier results, so trust totalPage.
    return rows, bool(cards) and current + 1 < total_pages


class LiepinCollector(JobBoardCollector):
    city_codes = LIEPIN_CITY_CODES

    def __init__(self) -> None:
        super().__init__("liepin", parser_name="liepin-pc-search-json")

    def search_page(self, session, keyword: str, city_code: str, page: int):
        response = session.post(
            LIEPIN_SEARCH_URL,
            json=liepin_request_body(keyword, city_code, page),
            headers=liepin_headers(),
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("flag") != 1:
            raise ValueError(f"Liepin flag={payload.get('flag')} msg={payload.get('msg')}")
        return parse_liepin_jobs(payload)
