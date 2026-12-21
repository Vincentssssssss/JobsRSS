import pytest

from app.normalization.location_standard import (
    CITIES,
    SearchTerm,
    canonical_city,
    canonical_country,
    location_label,
    order_cities,
    parse_search,
    standardize_location,
)
from app.official.location import LocationCategory, classify_official_location


@pytest.mark.parametrize(
    ("location", "cities", "country"),
    [
        ("上海-浦东新区", ("Shanghai",), "China"),
        ("Shanghai, CHN", ("Shanghai",), "China"),
        ("Shanghai, Shanghai, China's Mainland", ("Shanghai",), "China"),
        ("China\\Shanghai-Shanghai", ("Shanghai",), "China"),
        ("上海市-上海市,广东省-佛山", ("Shanghai", "Foshan"), "China"),
        ("闵行区, 上海, 上海市, 中国", ("Shanghai",), "China"),
        ("上海市·浦东新区", ("Shanghai",), "China"),
        ("北京 / 杭州", ("Hangzhou", "Beijing"), "China"),  # Jiangsu/Zhejiang city first
        ("北京市、上海市、深圳市", ("Shanghai", "Beijing", "Shenzhen"), "China"),
        ("钱塘区, 浙江, 中国", ("Hangzhou",), "China"),  # district only
        ("滨湖区, 江苏, 中国", ("Wuxi",), "China"),
        ("义乌市, 浙江, 中国", ("Jinhua",), "China"),
        ("晋江", ("Jinjiang",), "China"),
        ("香港/上海", ("Shanghai", "Hong Kong"), "China"),
        ("Hong Kong", ("Hong Kong",), "Hong Kong"),
        ("中国香港", ("Hong Kong",), "Hong Kong"),
        ("Taipei", ("Taipei",), "Taiwan"),
        ("Portland, Oregon, USA", (), "United States"),
        ("中国", (), "China"),
        ("江苏省", (), "China"),
        ("Unknown", (), None),
    ],
)
def test_source_formats_map_to_one_standard_city_and_country(location, cities, country):
    standard = standardize_location(location)
    assert standard.cities == cities
    assert standard.country == country


def test_primary_city_follows_the_location_category():
    assert standardize_location("深圳 / 苏州 / 上海").city == "Shanghai"
    assert order_cities(["Beijing", "Hong Kong", "Hangzhou", "Shanghai"]) == [
        "Shanghai", "Hangzhou", "Beijing", "Hong Kong",
    ]


def test_district_names_shared_by_two_cities_follow_the_named_city():
    assert standardize_location("Putuo District, Zhoushan, Zhejiang, China").cities == ("Zhoushan",)
    assert standardize_location("Pudong / Beijing").cities == ("Shanghai", "Beijing")


def test_chongqing_jiulongpo_is_not_kowloon():
    assert standardize_location("九龙坡区, 重庆市, 中国").cities == ("Chongqing",)
    assert classify_official_location("九龙坡区, 重庆市, 中国") == LocationCategory.CONFIRMED_MAINLAND


def test_fallback_country_is_canonicalized():
    assert standardize_location("Remote", "CN").country == "China"
    assert standardize_location("Remote", "Unknown").country is None


JIANGSU_ZHEJIANG = {
    "Hangzhou", "Suzhou", "Kunshan", "Taicang", "Nanjing", "Wuxi", "Changzhou", "Nantong",
    "Xuzhou", "Yangzhou", "Zhenjiang", "Yancheng", "Huai'an", "Lianyungang", "Suqian",
    "Taizhou (Jiangsu)", "Ningbo", "Jiaxing", "Shaoxing", "Huzhou", "Wenzhou", "Jinhua",
    "Taizhou (Zhejiang)", "Quzhou", "Lishui", "Zhoushan",
}


def test_standard_cities_agree_with_the_location_classifier():
    for city in CITIES:
        if city.country != "China":
            assert classify_official_location(city.name) == LocationCategory.EXCLUDED, city.name
            continue
        category = classify_official_location(city.name_zh)
        if city.name == "Shanghai":
            assert category == LocationCategory.CONFIRMED_SHANGHAI
        elif city.name in JIANGSU_ZHEJIANG:
            assert category == LocationCategory.CONFIRMED_YANGTZE_DELTA, city.name
        else:
            assert category == LocationCategory.CONFIRMED_MAINLAND, city.name


@pytest.mark.parametrize(
    "location",
    ["曼谷", "雅加达", "胡志明市", "马尼拉", "悉尼", "大阪", "槟城", "八打灵再也", "旧金山"],
)
def test_overseas_cities_written_in_chinese_are_excluded(location):
    assert classify_official_location(location) == LocationCategory.EXCLUDED


def test_aliases_resolve_to_canonical_names():
    assert canonical_city("上海") == "Shanghai"
    assert canonical_city("SH") == "Shanghai"
    assert canonical_city("晋江") == "Jinjiang"
    assert canonical_city("Atlantis") is None
    assert canonical_country("中国大陆") == "China"
    assert canonical_country("HKG") == "Hong Kong"


def test_location_label_shows_chinese_and_english_names():
    assert location_label(["Shanghai"], "China") == "上海 Shanghai · 中国 China"
    assert location_label(["Shanghai", "Beijing", "Shenzhen", "Hangzhou"], "China") == (
        "上海 Shanghai / 北京 Beijing / 深圳 Shenzhen / +1 · 中国 China"
    )
    assert location_label([], "China") == "中国 China"
    assert location_label([], None) == ""


def test_search_splits_place_names_from_keywords():
    assert parse_search("运营 杭州") == [SearchTerm("杭州", city="Hangzhou"), SearchTerm("运营")]
    assert parse_search("上海运营") == [SearchTerm("上海", city="Shanghai"), SearchTerm("运营")]
    assert parse_search("SH") == [SearchTerm("sh", city="Shanghai", place_only=True)]
    assert parse_search("电商 运营") == [SearchTerm("电商"), SearchTerm("运营")]


def test_search_does_not_widen_a_district_or_province():
    assert parse_search("浦东") == [SearchTerm("浦东")]
    assert parse_search("浙江") == [SearchTerm("浙江")]
