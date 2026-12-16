from datetime import datetime, timezone

from app.normalization.normalizer import normalize_job
from app.schemas.job import UnifiedJob


def _make_job(location: str) -> UnifiedJob:
    now = datetime.now(timezone.utc)
    return UnifiedJob(
        source="official_anta",
        source_job_id="job-1",
        company="ANTA Group / 安踏集团",
        title="电商运营总监",
        location=location,
        description="负责天猫旗舰店运营。",
        apply_url="https://example.com/apply",
        source_url="https://example.com/jobs/1",
        posted_at=now,
        updated_at=now,
        first_seen_at=now,
        last_seen_at=now,
        content_hash="hash-1",
    )


def test_shanghai_name_is_normalized_to_chinese():
    normalized = normalize_job(_make_job("Shanghai, China"))
    assert normalized.location == "上海"


def test_shanghai_district_alias_is_normalized_to_chinese():
    normalized = normalize_job(_make_job("Pudong New Area"))
    assert normalized.location == "上海"


def test_non_shanghai_city_keeps_original_location():
    normalized = normalize_job(_make_job("Shenzhen, China"))
    assert normalized.location == "Shenzhen, China"


def test_non_target_city_with_same_district_name_is_not_misclassified():
    normalized = normalize_job(_make_job("Putuo District, Zhoushan, Zhejiang, China"))
    assert normalized.location == "Putuo District, Zhoushan, Zhejiang, China"


def test_location_category_is_filled_in_when_the_collector_left_it_unclassified():
    assert normalize_job(_make_job("杭州市余杭区")).location_category == "confirmed_yangtze_delta"
    assert normalize_job(_make_job("福建省晋江市")).location_category == "confirmed_mainland"
    assert normalize_job(_make_job("Hong Kong")).location_category == "excluded"
    assert normalize_job(_make_job("全国")).location_category == "unclassified"


def test_collector_location_category_is_kept():
    job = _make_job("上海")
    job.location_category = "confirmed_yangtze_delta"
    assert normalize_job(job).location_category == "confirmed_yangtze_delta"
