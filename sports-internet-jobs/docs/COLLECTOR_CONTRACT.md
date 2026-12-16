# Collector contract

Every source is a class in `backend/app/official/collectors/<module>.py` that
subclasses `OfficialCollectorBase` (`app/official/collectors/base.py`) and is
registered in `catalog.py` under a `source_id` that exists in
`app/official/registry.py`.

```python
from app.core.config import get_settings
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase
from app.official.registry import get_official_source
from app.profile import search_keywords  # profile keywords for keyword-scoped portals


class ExampleCollector(OfficialCollectorBase):
    naive_timezone = CHINA_TIMEZONE  # portal timestamps without offset are Beijing time

    def __init__(self) -> None:
        super().__init__(get_official_source("example"), method="json", parser_name="example-json")

    def fetch_raw(self):
        settings = get_settings()
        rows = []
        # page through the portal with httpx, timeout=settings.official_source_timeout_seconds,
        # verify=settings.official_source_verify_tls; stop at
        # settings.official_source_max_jobs_per_source / official_source_max_pages_per_source
        for item in ...:
            title, location = ..., ...
            if not self.accepts(title, location):  # mainland only (+ profile roles for scope="keyword")
                continue
            rows.append({
                "source_job_id": str(item_id),
                "company": "Example / 示例",      # the employer (job boards: the hiring company)
                "title": title,
                "location": location,             # raw place text, e.g. "上海 / 杭州"
                "description": description_text,  # plain text, may be ""
                "source_url": detail_url,
                "apply_url": detail_url,
                "posted_at": publish_time,        # datetime / ISO string / epoch / "2026-11-05"
                "content_hash": self.build_hash(str(item_id), title, location, description_text),
                "location_category": self.location_category(location),
            })
        return rows
```

Rules:

- Mainland China only. `self.accepts()` drops Hong Kong, Macau, Taiwan and
  overseas postings. Prefer filtering by China/mainland in the request when the
  portal supports it.
- `scope="all"` sources (brands) keep every mainland job; `scope="keyword"`
  sources (platforms, job boards) only keep titles that match the profile.
  When the portal has a keyword search, query each of `search_keywords()` and
  de-duplicate by id.
- Deduplicate within a run by `source_job_id`.
- No hard-coded secrets. Anything account-specific goes through settings/env.
- Probe live: `python scripts/probe_source.py --class app.official.collectors.<module>:<Class>`.
- Parser tests use saved JSON/HTML fixtures, no network:
  `backend/tests/official/test_<module>.py`.
