import csv
import io

from app.export import build_company_matchers, export_rows, job_industry, write_csv
from app.models.job import Job


def _job(source: str, company: str, location_category="confirmed_shanghai", score=50.0) -> Job:
    return Job(
        source=source,
        source_job_id="1",
        company=company,
        title="商品运营总监",
        location="上海",
        description="",
        apply_url="https://example.com/apply",
        source_url="https://example.com/job",
        content_hash="h",
        match_score=score,
        status="active",
        location_category=location_category,
    )


def test_official_rows_take_their_source_category():
    assert job_industry(_job("official_nike", "Nike"), build_company_matchers()) == ("sports_brand", "source")


def test_job_board_rows_match_tracked_employers_by_name():
    matchers = build_company_matchers()
    assert job_industry(_job("official_liepin", "上海拼多多网络科技有限公司"), matchers)[0] == "internet_platform"
    assert job_industry(_job("official_liepin", "The North Face 中国"), matchers)[0] == "outdoor_brand"
    assert job_industry(_job("official_zhaopin", "某上海大型批发/零售公司"), matchers) == (
        "job_board",
        "job board, industry not stated",
    )


def test_untracked_job_board_employers_get_an_industry_from_the_job_text():
    matchers = build_company_matchers()
    sports = _job("official_liepin", "百秋尚美")
    sports.title = "电商运营总监-运动户外"
    assert job_industry(sports, matchers) == ("sports_outdoor", "job title or employer")
    payments = _job("official_liepin", "某支付公司")
    payments.description = "负责收单商户拓展"
    assert job_industry(payments, matchers) == ("fintech", "job title or employer")
    ecommerce = _job("official_zhaopin", "上海某贸易公司")
    ecommerce.description = "负责天猫旗舰店招商与运营"
    assert job_industry(ecommerce, matchers) == ("internet_platform", "job description")


def test_latin_aliases_need_word_boundaries():
    matchers = build_company_matchers()
    assert job_industry(_job("official_liepin", "Peakview Consulting"), matchers)[1] != "employer name"


def test_rows_sort_shanghai_first_then_by_relevance():
    rows = export_rows(
        [
            _job("official_nike", "Nike", "confirmed_mainland", 90),
            _job("official_nike", "Nike", "confirmed_shanghai", 40),
            _job("official_nike", "Nike", "confirmed_shanghai", 80),
            _job("official_nike", "Nike", "confirmed_yangtze_delta", 99),
        ]
    )
    assert [(row["region"][:2], row["relevance"]) for row in rows] == [
        ("上海", 80),
        ("上海", 40),
        ("江浙", 99),
        ("其他", 90),
    ]

    handle = io.StringIO()
    assert write_csv(rows, handle) == 4
    parsed = list(csv.DictReader(io.StringIO(handle.getvalue())))
    assert parsed[0]["company"] == "Nike" and "_region_order" not in parsed[0]
