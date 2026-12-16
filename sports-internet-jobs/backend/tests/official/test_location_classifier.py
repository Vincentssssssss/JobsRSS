import pytest

from app.official.location import (
    LOCATION_PRIORITY,
    LocationCategory,
    classify_official_location,
    country_for_category,
    is_mainland_location,
)

SHANGHAI = LocationCategory.CONFIRMED_SHANGHAI
DELTA = LocationCategory.CONFIRMED_YANGTZE_DELTA
MAINLAND = LocationCategory.CONFIRMED_MAINLAND
UNCLASSIFIED = LocationCategory.UNCLASSIFIED
EXCLUDED = LocationCategory.EXCLUDED


@pytest.mark.parametrize(
    "location",
    ["上海", "上海-浦东新区", "上海市浦东新区", "Shanghai, China", "Shanghai, CHN", "浦东新区",
     "Pudong New Area", "闵行区", "Xuhui District"],
)
def test_shanghai_is_confirmed(location):
    assert classify_official_location(location) == SHANGHAI


@pytest.mark.parametrize(
    "location",
    ["杭州", "杭州市余杭区", "Hangzhou, Zhejiang, China", "China, Jiangsu, Suzhou", "苏州", "南京",
     "Ningbo", "宁波市", "义乌", "Putuo District, Zhoushan, Zhejiang, China", "江苏省"],
)
def test_jiangsu_and_zhejiang_are_yangtze_delta(location):
    assert classify_official_location(location) == DELTA


@pytest.mark.parametrize(
    "location",
    ["晋江", "福建省泉州市晋江市", "北京", "Beijing, China", "深圳", "广州", "厦门", "莆田", "东莞市",
     "Chengdu"],
)
def test_other_mainland_cities_are_confirmed_mainland(location):
    assert classify_official_location(location) == MAINLAND


def test_unlisted_chinese_place_names_count_as_mainland():
    assert classify_official_location("文山壮族苗族自治州") == MAINLAND


@pytest.mark.parametrize(
    "location",
    ["全国", "中国", "中国大陆", "China", "Mainland China", "Greater China", "Remote", "", "Unknown"],
)
def test_broad_or_missing_locations_are_unclassified(location):
    assert classify_official_location(location) == UNCLASSIFIED


@pytest.mark.parametrize(
    "location",
    ["Hong Kong", "香港", "中国香港", "Kowloon, HKG", "Macau", "澳门", "Taipei", "台北", "Taipei, Taiwan",
     "Portland, Oregon, USA", "Portland USA", "Herzogenaurach, Germany", "Singapore",
     "Kuala Lumpur, Malaysia", "Tokyo, Japan", "香港 / 台北"],
)
def test_hong_kong_macau_taiwan_and_overseas_are_excluded(location):
    assert classify_official_location(location) == EXCLUDED
    assert not is_mainland_location(location)


def test_chongqing_jiulongpo_is_mainland_not_kowloon():
    assert classify_official_location("九龙坡区, 重庆市, 中国") == MAINLAND
    assert classify_official_location("重庆九龙坡") == MAINLAND


def test_qingdao_hong_kong_road_is_mainland():
    assert classify_official_location("青岛市市南区香港中路") == MAINLAND


@pytest.mark.parametrize(
    ("location", "category"),
    [
        ("北京/上海", SHANGHAI),
        ("Beijing / Shanghai / Shenzhen", SHANGHAI),
        ("香港/上海", SHANGHAI),
        ("Hong Kong / Shanghai", SHANGHAI),
        ("Shanghai / Singapore", SHANGHAI),
        ("Shanghai / Hangzhou", SHANGHAI),
        ("北京 / 杭州", DELTA),
        ("Shenzhen / Hong Kong", MAINLAND),
        ("全国 / 晋江", MAINLAND),
    ],
)
def test_multi_city_listings_take_the_best_eligible_category(location, category):
    assert classify_official_location(location) == category


def test_priority_orders_shanghai_first_and_skips_excluded():
    assert sorted(LOCATION_PRIORITY, key=LOCATION_PRIORITY.get) == [SHANGHAI, DELTA, MAINLAND, UNCLASSIFIED]
    assert EXCLUDED not in LOCATION_PRIORITY


def test_country_is_china_for_every_kept_category():
    for category in LOCATION_PRIORITY:
        assert country_for_category(category) == "China"
