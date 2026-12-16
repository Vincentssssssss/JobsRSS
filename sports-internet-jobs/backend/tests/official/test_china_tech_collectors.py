from app.official.collectors.moka import parse_moka_job
from app.official.location import LocationCategory


def test_parses_anta_moka_detail_payload():
    detail_item = {
        "id": "e105f85c-012a-43bb-9ca0-c48bc2a6a639",
        "title": "CRM会员运营主管",
        "jobDescription": "<p>岗位职责：负责会员数据治理。</p><p>任职要求：5年经验。</p>",
        "locations": [
            {
                "country": "中国",
                "address": "上海市闵行区中骏广场",
            }
        ],
        "publishedAt": "2026-09-02T15:19:56.000Z",
    }

    job = parse_moka_job(
        detail_item,
        company="ANTA Group / 安踏集团",
        source_root="https://jobs.anta.com/social-recruitment/antahr/146041/",
    )

    assert job is not None
    assert job["source_job_id"] == "e105f85c-012a-43bb-9ca0-c48bc2a6a639"
    assert "上海" in job["location"]
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value


def test_parses_kpmg_moka_detail_with_city_id_only():
    detail_item = {
        "id": "87db5020-8673-42f9-a8f5-0b7e983f19cc",
        "title": "Cyber Security Manager",
        "jobDescription": "<p>负责网络安全咨询与攻防演练。</p>",
        "locations": [
            {
                "country": "中国",
                "cityId": 310112,
                "address": "申长路988弄虹桥万科中心",
            }
        ],
        "publishedAt": "2026-09-02T15:19:56.000Z",
    }

    job = parse_moka_job(
        detail_item,
        company="KPMG / 毕马威",
        source_root="https://app.mokahr.com/social-recruitment/kpmg/68240",
    )

    assert job is not None
    assert "上海" in job["location"]
    assert job["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
