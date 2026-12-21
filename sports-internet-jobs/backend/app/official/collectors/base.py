import re
from datetime import datetime, timedelta, timezone, tzinfo
from typing import Any, Callable, Dict, Hashable, Iterable, List, Optional, Tuple, TypeVar

from app.collectors.base import BaseCollector, CollectorMeta
from app.enrichment.external_job import ExternalJobEnricher
from app.official.location import LocationCategory, classify_official_location
from app.official.registry import OfficialSourceSpec
from app.profile import is_relevant_title
from app.schemas.job import UnifiedJob

T = TypeVar("T")
CHINA_TIMEZONE = timezone(timedelta(hours=8), "Asia/Shanghai")
_LOCAL_DATE = re.compile(r"(\d{4})\s*[年/.]\s*(\d{1,2})\s*[月/.]\s*(\d{1,2})\s*日?")


class OfficialCollectorBase(BaseCollector):
    spec: OfficialSourceSpec
    # Rows from a portal this source no longer collects are closed on every run
    # instead of waiting for official_source_stale_after_days.
    retired_source_url_prefixes: Tuple[str, ...] = ()
    # Set when the portal's own company field is a region or business unit
    # rather than the employer. Every row then carries this name, and startup
    # rewrites stored rows of this source that say anything else.
    fixed_company: Optional[str] = None
    # Zone of timestamps the portal sends without an offset. Chinese portals send
    # Beijing time, which read as UTC lands 8 hours late (often in the future).
    naive_timezone: tzinfo = timezone.utc

    def __init__(self, spec: OfficialSourceSpec, method: str, parser_name: str) -> None:
        self.spec = spec
        self.meta = CollectorMeta(
            source_name=f"official_{spec.source_id}",
            source_type="company_site",
            collection_method=method,
            polling_interval_minutes=360,
            search_configuration=f"official-registry:{spec.source_id}",
            parser_name=parser_name,
            normalization_logic="app.normalization.normalizer.normalize_job",
        )

    def accepts(self, title: str, location: str) -> bool:
        """Mainland China only; keyword-scoped sources also need a profile role."""
        if classify_official_location(location) == LocationCategory.EXCLUDED:
            return False
        return self.spec.scope != "keyword" or is_relevant_title(title)

    def location_category(self, location: str) -> str:
        return classify_official_location(location).value

    def normalize(self, raw: Dict[str, Any]) -> UnifiedJob:
        now = self.now()
        posted_at = parse_source_datetime(raw.get("posted_at"), self.naive_timezone)
        location = raw.get("location") or "Unknown"
        location_category = raw.get(
            "location_category", LocationCategory.UNCLASSIFIED.value
        )
        source_url = raw["source_url"]
        apply_url = raw.get("apply_url") or source_url
        if not ExternalJobEnricher.is_safe_public_url(apply_url):
            apply_url = source_url
        return UnifiedJob(
            source=self.meta.source_name,
            source_job_id=str(raw["source_job_id"]),
            company=self.fixed_company or raw.get("company") or self.spec.company,
            title=raw["title"],
            location=location,
            country="China",
            description=raw.get("description") or raw["title"],
            apply_url=apply_url,
            source_url=source_url,
            posted_at=posted_at,
            updated_at=now,
            first_seen_at=now,
            last_seen_at=now,
            content_hash=raw["content_hash"],
            status="active",
            enrichment_source=self.spec.source_id,
            location_category=location_category,
        )


def interleave_capped(
    groups: Iterable[Iterable[T]],
    limit: int,
    key: Callable[[T], Hashable],
    exclude: Iterable[Hashable] = (),
) -> List[T]:
    """Round-robin across per-location result lists, dropping repeats and
    ``exclude`` keys, until ``limit`` items are taken, so one busy location
    cannot crowd out another."""
    iterators = [iter(group) for group in groups]
    seen: set = set(exclude)
    merged: List[T] = []
    while iterators and len(merged) < limit:
        still_open = []
        for iterator in iterators:
            for item in iterator:
                item_key = key(item)
                if item_key in seen:
                    continue
                seen.add(item_key)
                merged.append(item)
                still_open.append(iterator)
                break
            if len(merged) >= limit:
                break
        iterators = still_open
    return merged

def parse_source_datetime(value: Any, naive_timezone: tzinfo = timezone.utc) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=naive_timezone)
    if isinstance(value, (int, float)):
        if value > 10_000_000_000:
            value = value / 1000
        return datetime.fromtimestamp(value, tz=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    # Tencent writes "2026年11月05日"; other Chinese portals use 2026/11/05 or 2026.11.05.
    local_date = _LOCAL_DATE.fullmatch(text)
    if local_date:
        try:
            return datetime(*(int(part) for part in local_date.groups()), tzinfo=naive_timezone)
        except ValueError:
            return None
    for parser in (
        lambda: datetime.fromisoformat(text),
        lambda: datetime.strptime(text, "%B %d, %Y"),
        lambda: datetime.strptime(text, "%Y-%m-%d"),
    ):
        try:
            parsed = parser()
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=naive_timezone)
        except ValueError:
            continue
    return None
