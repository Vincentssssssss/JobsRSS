"""BOSS直聘 BOSS Zhipin: the web search's joblist API with a user-supplied cookie.

Anonymous calls get ``code 37`` ("您的环境存在异常") and a ``__zp_stoken__``
challenge; even headless Chromium is sent to the login page. The collector
therefore only runs when ``BOSS_COOKIE`` holds the Cookie header of a logged-in
browser session (it must include ``__zp_stoken__`` and ``wt2``). The token
rotates, so expect the cookie to need refreshing; when BOSS rejects it the run
stops and keeps what it has.
"""

import logging
from typing import Any, Dict, List, Tuple

from app.official.collectors.job_board import (
    BoardBlocked,
    JobBoardCollector,
    board_row,
    env_cookie,
    join_parts,
)

logger = logging.getLogger(__name__)

BOSS_COOKIE_ENV = "BOSS_COOKIE"
BOSS_SEARCH_URL = "https://www.zhipin.com/wapi/zpgeek/search/joblist.json"
BOSS_PAGE_SIZE = 30
BOSS_CITY_CODES = {
    "上海": "101020100",
    "杭州": "101210100",
    "苏州": "101190400",
    "南京": "101190100",
    "宁波": "101210400",
    "北京": "101010100",
    "广州": "101280100",
    "深圳": "101280600",
}


def parse_boss_jobs(payload: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], bool]:
    data = payload.get("zpData") or {}
    items = data.get("jobList") or []
    rows = []
    for item in items:
        job_id = str(item.get("encryptJobId") or "").strip()
        title = str(item.get("jobName") or "").strip()
        company = str(item.get("brandName") or "").strip()
        if not job_id or not title or not company:
            continue
        location = join_parts(
            item.get("cityName"), item.get("areaDistrict"), item.get("businessDistrict"), sep="·"
        )
        description = join_parts(
            item.get("salaryDesc") and f"薪资 {item['salaryDesc']}",
            item.get("jobExperience") and f"经验 {item['jobExperience']}",
            item.get("jobDegree") and f"学历 {item['jobDegree']}",
            item.get("brandIndustry"),
            item.get("brandScaleName"),
            item.get("brandStageName"),
            "、".join(str(skill) for skill in item.get("skills") or [] if skill),
        )
        url = f"https://www.zhipin.com/job_detail/{job_id}.html"
        rows.append(
            board_row(
                source_job_id=job_id,
                company=company,
                title=title,
                location=location,
                description=description,
                url=url,
                posted_at=None,
            )
        )
    return rows, bool(items) and bool(data.get("hasMore"))


class BossCollector(JobBoardCollector):
    city_codes = BOSS_CITY_CODES

    def __init__(self) -> None:
        super().__init__("boss", parser_name="boss-joblist-json")

    def ready(self) -> bool:
        if not env_cookie(BOSS_COOKIE_ENV):
            logger.warning("BOSS直聘 skipped: set %s to a logged-in browser Cookie header", BOSS_COOKIE_ENV)
            return False
        return True

    def search_page(self, session, keyword: str, city_code: str, page: int):
        response = session.get(
            BOSS_SEARCH_URL,
            params={
                "scene": 1,
                "query": keyword,
                "city": city_code,
                "page": page + 1,
                "pageSize": BOSS_PAGE_SIZE,
            },
            headers={
                "Cookie": env_cookie(BOSS_COOKIE_ENV) or "",
                "Referer": "https://www.zhipin.com/web/geek/job",
                "Accept": "application/json, text/plain, */*",
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        response.raise_for_status()
        payload = response.json()
        code = payload.get("code")
        if code != 0:
            raise BoardBlocked(f"BOSS code={code} {payload.get('message')}; refresh {BOSS_COOKIE_ENV}")
        return parse_boss_jobs(payload)
