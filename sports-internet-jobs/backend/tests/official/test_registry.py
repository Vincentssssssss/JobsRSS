import pytest

from app.official.collectors.catalog import OFFICIAL_COLLECTOR_FACTORIES
from app.official.registry import (
    CATEGORY_LABELS,
    OFFICIAL_SOURCE_BY_ID,
    OFFICIAL_SOURCE_REGISTRY,
    SPORTS_CATEGORIES,
    get_official_source,
    source_category,
)


def test_source_ids_are_unique():
    source_ids = [source.source_id for source in OFFICIAL_SOURCE_REGISTRY]
    assert len(source_ids) == len(set(source_ids))
    assert set(OFFICIAL_SOURCE_BY_ID) == set(source_ids)


def test_every_source_has_identity_category_and_scope():
    for source in OFFICIAL_SOURCE_REGISTRY:
        assert source.company, source.source_id
        assert source.category in CATEGORY_LABELS, source.source_id
        assert source.career_url.startswith("https://"), source.source_id
        assert source.scope in {"all", "keyword"}, source.source_id
        assert source.source_name == f"official_{source.source_id}"


def test_sports_categories_have_labels():
    assert SPORTS_CATEGORIES <= set(CATEGORY_LABELS)


def test_every_category_has_at_least_one_source():
    assert {source.category for source in OFFICIAL_SOURCE_REGISTRY} == set(CATEGORY_LABELS)


def test_every_catalog_collector_is_registered():
    assert set(OFFICIAL_COLLECTOR_FACTORIES) <= set(OFFICIAL_SOURCE_BY_ID)


def test_catalog_collectors_report_their_registry_source_name():
    for source_id, factory in OFFICIAL_COLLECTOR_FACTORIES.items():
        assert factory().meta.source_name == f"official_{source_id}"


def test_core_sports_and_platform_companies_are_registered():
    for source_id, category in {
        "nike": "sports_brand",
        "adidas": "sports_brand",
        "anta": "sports_brand",
        "li_ning": "sports_brand",
        "amer_sports": "outdoor_brand",
        "topsports": "sports_retail",
        "keep": "sports_internet",
        "alibaba": "internet_platform",
        "bytedance": "internet_platform",
        "jd": "internet_platform",
        "ant_group": "fintech",
    }.items():
        assert OFFICIAL_SOURCE_BY_ID[source_id].category == category


def test_large_platforms_are_keyword_scoped_and_brands_keep_everything():
    for source in OFFICIAL_SOURCE_REGISTRY:
        if source.category in {"internet_platform", "fintech", "job_board"}:
            assert source.scope == "keyword", source.source_id
    assert get_official_source("anta").scope == "all"


def test_source_category_reads_prefixed_source_names():
    assert source_category("official_anta") == "sports_brand"
    assert source_category("anta") == "sports_brand"
    assert source_category("official_unknown") == ""


def test_unknown_source_is_rejected():
    with pytest.raises(ValueError):
        get_official_source("unknown")
