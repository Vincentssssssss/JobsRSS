"""CSV export of collected jobs, with an industry for every row.

Official sources carry their company's registry category. Job-board rows are
posted by any employer, so they take the category of the tracked company whose
name appears in the employer name; failing that, the industry is read from the
job text (sports words first, then fintech, then internet/e-commerce), and only
rows with none of those stay "job_board"."""

import csv
import re
from typing import IO, Iterable, List, Optional, Sequence, Tuple

from app.models.job import Job
from app.official.registry import CATEGORY_LABELS, OFFICIAL_SOURCE_BY_ID, OFFICIAL_SOURCE_REGISTRY
from app.profile import get_profile, matches_any

INDUSTRY_LABELS = {**CATEGORY_LABELS, "sports_outdoor": "Sports & outdoor / 运动户外"}
FINTECH_WORDS = ("支付", "金融科技", "收单", "聚合支付", "跨境支付", "fintech", "payment")
INTERNET_WORDS = (
    "电商", "互联网", "平台", "直播", "天猫", "淘宝", "抖音", "快手", "京东", "拼多多",
    "小红书", "得物", "唯品会", "小程序", "O2O", "e-commerce", "ecommerce",
)

REGION_LABELS = {
    "confirmed_shanghai": "上海 Shanghai",
    "confirmed_yangtze_delta": "江浙 Jiangsu/Zhejiang",
    "confirmed_mainland": "其他城市 Other mainland",
    "unclassified": "未注明 City not given",
}
REGION_ORDER = {key: index for index, key in enumerate(REGION_LABELS)}

CSV_COLUMNS = [
    "region",
    "city",
    "relevance",
    "company",
    "title",
    "industry",
    "industry_basis",
    "source",
    "posted_at",
    "first_seen_at",
    "last_seen_at",
    "status",
    "url",
]

_ALIAS_SPLIT = re.compile(r"[/()（）,，+&]")
_CJK = re.compile(r"[\u4e00-\u9fff]")
_GENERIC_ALIASES = {"china", "group", "stores", "careers", "job board", "guest search"}


def _aliases(company: str) -> List[str]:
    aliases = []
    for part in _ALIAS_SPLIT.split(company):
        alias = part.strip()
        if not alias or alias.lower() in _GENERIC_ALIASES:
            continue
        if _CJK.search(alias):
            if len(alias) >= 2:
                aliases.append(alias)
        elif len(alias) >= 3:
            aliases.append(alias)
    return aliases


def build_company_matchers() -> List[Tuple[re.Pattern, str]]:
    """(pattern, category) pairs for tracked companies, longest alias first."""
    pairs = []
    for spec in OFFICIAL_SOURCE_REGISTRY:
        if spec.category == "job_board":
            continue
        for alias in _aliases(spec.company):
            if _CJK.search(alias):
                pattern = re.compile(re.escape(alias))
            else:
                pattern = re.compile(rf"(?<![A-Za-z]){re.escape(alias)}(?![A-Za-z])", re.I)
            pairs.append((len(alias), pattern, spec.category))
    pairs.sort(key=lambda item: -item[0])
    return [(pattern, category) for _, pattern, category in pairs]


def job_industry(job: Job, matchers: Sequence[Tuple[re.Pattern, str]]) -> Tuple[str, str]:
    """(category id, basis) where basis is "source" or "employer name"."""
    spec = OFFICIAL_SOURCE_BY_ID.get(job.source.removeprefix("official_"))
    if spec is not None and spec.category != "job_board":
        return spec.category, "source"
    for pattern, category in matchers:
        if pattern.search(job.company or ""):
            return category, "employer name"
    headline = f"{job.title} {job.company}"
    text = f"{headline} {job.description or ''}"
    rules = (
        ("sports_outdoor", get_profile().industry),
        ("fintech", FINTECH_WORDS),
        ("internet_platform", INTERNET_WORDS),
    )
    for value, basis in ((headline, "job title or employer"), (text, "job description")):
        for category, words in rules:
            if matches_any(value, words):
                return category, basis
    return "job_board", "job board, industry not stated"


def source_label(source: str) -> str:
    spec = OFFICIAL_SOURCE_BY_ID.get(source.removeprefix("official_"))
    return spec.company if spec else source


def _iso(value) -> str:
    return value.isoformat() if value else ""


def export_rows(jobs: Iterable[Job]) -> List[dict]:
    matchers = build_company_matchers()
    rows = []
    for job in jobs:
        category, basis = job_industry(job, matchers)
        rows.append(
            {
                "region": REGION_LABELS.get(job.location_category, job.location_category),
                "city": job.location,
                "relevance": int(round(job.match_score or 0)),
                "company": job.company,
                "title": job.title,
                "industry": INDUSTRY_LABELS.get(category, category),
                "industry_basis": basis,
                "source": source_label(job.source),
                "posted_at": _iso(job.posted_at),
                "first_seen_at": _iso(job.first_seen_at),
                "last_seen_at": _iso(job.last_seen_at),
                "status": job.status,
                "url": job.source_url or job.apply_url,
                "_region_order": REGION_ORDER.get(job.location_category, len(REGION_ORDER)),
            }
        )
    rows.sort(key=lambda row: (row["_region_order"], -row["relevance"], row["company"], row["title"]))
    return rows


def write_csv(rows: Iterable[dict], handle: IO[str], columns: Optional[Sequence[str]] = None) -> int:
    columns = list(columns or CSV_COLUMNS)
    writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    count = 0
    for row in rows:
        writer.writerow(row)
        count += 1
    return count
