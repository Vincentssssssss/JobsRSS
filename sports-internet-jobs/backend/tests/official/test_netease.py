from app.official.collectors.netease import parse_netease_positions
from app.official.location import LocationCategory


def test_parses_netease_position():
    payload = {
        "code": 200,
        "data": {
            "pages": 1,
            "total": 1,
            "list": [
                {
                    "id": 77695,
                    "name": "品牌招商商务（羚羊短剧）",
                    "requirement": "有品牌广告招商相关商务经验",
                    "description": "挖掘匹配短剧赛道的品牌客户",
                    "reqWorkYearsName": "3-5年",
                    "firstDepName": "元气事业部",
                    "firstPostTypeName": "内容",
                    "productName": "网易元气",
                    "updateTime": 1785984544000,
                    "workPlaceNameList": ["杭州市", "上海市"],
                }
            ],
        },
    }

    [job] = parse_netease_positions(payload)

    assert job["source_job_id"] == "77695"
    assert job["company"] == "NetEase / 网易"
    assert job["location"] == "杭州市 / 上海市"
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert job["source_url"] == "https://hr.163.com/job-detail.html?id=77695&lang=zh"
    assert job["description"].startswith("挖掘匹配短剧赛道的品牌客户\n\n有品牌广告招商相关商务经验")
    assert "Business: 网易元气" in job["description"]
    assert job["posted_at"] == 1785984544000


def test_netease_without_places_is_unknown():
    [job] = parse_netease_positions({"data": {"list": [{"id": 1, "name": "渠道经理"}]}})

    assert job["location"] == "Unknown"
    assert job["location_category"] == LocationCategory.UNCLASSIFIED.value
