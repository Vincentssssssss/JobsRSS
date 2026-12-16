from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.routes.jobs import jobs_count, jobs_locations, list_jobs
from app.db.session import Base
from app.models.job import Job
from app.normalization.normalizer import normalize_job
from app.pipeline import ingest_collector, standardize_stored_locations
from app.schemas.job import JobOut, UnifiedJob
from tests.test_pipeline_updates import StubOfficialCollector


def _unified(source_job_id: str, location: str, *, title: str = "电商运营总监",
             company: str = "Acme", country=None) -> UnifiedJob:
    now = datetime.now(timezone.utc)
    return UnifiedJob(
        source="official_test_company",
        source_job_id=source_job_id,
        company=company,
        title=title,
        location=location,
        country=country,
        description="负责电商平台运营。",
        apply_url=f"https://example.com/{source_job_id}",
        source_url=f"https://example.com/{source_job_id}",
        posted_at=now,
        updated_at=now,
        first_seen_at=now,
        last_seen_at=now,
        content_hash=f"hash-{source_job_id}",
    )


def _store(db: Session, job: UnifiedJob) -> Job:
    job = normalize_job(job)
    row = Job(**job.model_dump(exclude={"match_score"}), match_score=50)
    db.add(row)
    db.commit()
    return row


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        _store(session, _unified("anta-sh", "Shanghai, CHN"))
        _store(session, _unified("moka-sh", "闵行区, 上海, 上海市, 中国", title="招商经理"))
        _store(session, _unified("ali-hz", "北京 / 杭州", title="品类运营专家"))
        _store(session, _unified("bd-sz", "Beijing, Beijing, CN / Suzhou, Jiangsu, CN"))
        _store(session, _unified("tc-shenzhen", "深圳", title="商家运营负责人"))
        _store(session, _unified("xtep-jj", "福建省晋江市", title="渠道总监"))
        _store(session, _unified("bank", "Beijing", title="数据分析经理", company="Bank of Shanghai"))
        yield session


def _ids(jobs) -> set:
    return {job.source_job_id for job in jobs}


def _list(db, **filters):
    params = dict(limit=100, min_score=0, source=None, q=None, offset=0, location_category=None,
                  min_llm_score=None, llm_verdict=None, status="active", mark=None)
    params.update(filters)
    return list_jobs(db=db, **params)


def _count(db, **filters):
    params = dict(min_score=0, source=None, q=None, location_category=None, min_llm_score=None,
                  llm_verdict=None, status="active", mark=None)
    params.update(filters)
    return jobs_count(db=db, **params)["total"]


def test_place_names_in_any_language_find_the_same_jobs(db):
    shanghai = {"anta-sh", "moka-sh"}
    assert _ids(_list(db, q="上海")) == shanghai
    assert _ids(_list(db, q="SH")) == shanghai
    # A place term still matches as text, so the company name is found too.
    assert _ids(_list(db, q="Shanghai")) == shanghai | {"bank"}


def test_place_and_keyword_terms_must_all_match(db):
    assert _ids(_list(db, q="运营 杭州")) == {"ali-hz"}
    assert _ids(_list(db, q="Hangzhou 品类")) == {"ali-hz"}
    assert _ids(_list(db, q="上海招商")) == {"moka-sh"}
    assert _ids(_list(db, q="电商 苏州")) == {"bd-sz"}
    assert _ids(_list(db, q="深圳 商家")) == {"tc-shenzhen"}


def test_city_search_includes_every_city_of_a_multi_location_role(db):
    assert _ids(_list(db, q="北京")) == {"ali-hz", "bd-sz", "bank"}
    assert _ids(_list(db, q="晋江")) == {"xtep-jj"}


def test_city_and_country_filters_accept_aliases(db):
    assert _ids(_list(db, city="Shanghai")) == {"anta-sh", "moka-sh"}
    assert _ids(_list(db, city="苏州")) == {"bd-sz"}
    assert _ids(_list(db, city="Beijing")) == {"ali-hz", "bd-sz", "bank"}
    assert _ids(_list(db, city="Hangzhou,Suzhou")) == {"ali-hz", "bd-sz"}
    assert _ids(_list(db, city="上海，深圳")) == {"anta-sh", "moka-sh", "tc-shenzhen"}
    assert _count(db, country="China") == 7
    assert _count(db, country="中国") == 7
    assert _count(db, country="Hong Kong") == 0


def test_location_category_filter_accepts_several_values(db):
    assert _ids(_list(db, location_category="confirmed_shanghai")) == {"anta-sh", "moka-sh"}
    assert _ids(_list(db, location_category="confirmed_shanghai,confirmed_yangtze_delta")) == {
        "anta-sh", "moka-sh", "ali-hz", "bd-sz",
    }
    assert _count(db, location_category="confirmed_mainland") == 3


def test_location_counts_group_cities_under_their_country(db):
    result = jobs_locations(
        db=db, min_score=0, source=None, q=None, location_category=None, min_llm_score=None,
        llm_verdict=None, status="active", mark=None,
    )
    countries = {item["country"]: item for item in result["countries"]}
    assert result["total"] == 7
    assert result["unknown"] == 0
    assert set(countries) == {"China"}
    assert countries["China"]["count"] == 7
    assert countries["China"]["label"] == "中国 China"
    china_cities = {city["city"]: city["count"] for city in countries["China"]["cities"]}
    assert china_cities == {
        "Beijing": 3, "Shanghai": 2, "Hangzhou": 1, "Suzhou": 1, "Shenzhen": 1, "Jinjiang": 1,
    }


def test_location_counts_follow_the_other_filters(db):
    result = jobs_locations(
        db=db, min_score=0, source=None, q="运营", location_category=None,
        min_llm_score=None, llm_verdict=None, status="active", mark=None,
    )
    assert result["total"] == 4


def test_job_output_carries_the_standard_location(db):
    row = db.query(Job).filter(Job.source_job_id == "ali-hz").one()
    out = JobOut.model_validate(row)
    assert out.cities == ["Hangzhou", "Beijing"]
    assert out.country == "China"
    assert out.location_label == "杭州 Hangzhou / 北京 Beijing · 中国 China"
    assert out.location == "北京 / 杭州"


def test_shanghai_listing_keeps_its_other_cities_after_normalization():
    job = normalize_job(_unified("x", "Shanghai, CHN / Beijing, CHN"))
    assert job.location == "上海"
    assert job.location_cities == "|Shanghai|Beijing|"
    assert job.country == "China"


def test_job_board_rows_get_a_location_category():
    job = _unified("lp-1", "上海-浦东新区")
    job.source = "official_liepin"
    assert normalize_job(job).location_category == "confirmed_shanghai"


def test_ingest_stores_and_refreshes_standard_cities():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        ingest_collector(db, StubOfficialCollector(_unified("job-1", "Hangzhou, CHN")))
        row = db.query(Job).one()
        assert (row.location_cities, row.country) == ("|Hangzhou|", "China")
        ingest_collector(db, StubOfficialCollector(_unified("job-1", "苏州工业园区")))
        db.refresh(row)
        assert (row.location_cities, row.location_category) == ("|Suzhou|", "confirmed_yangtze_delta")
        # A sighting outside the mainland is skipped, so the stored row is untouched.
        ingest_collector(db, StubOfficialCollector(_unified("job-1", "Hong Kong, Hong Kong SAR, HKG")))
        db.refresh(row)
        assert (row.location_cities, row.country) == ("|Suzhou|", "China")


def test_stored_rows_are_standardized_once_and_keep_collected_cities():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)

    def row(source, source_job_id, location, country, category="unclassified", cities=None):
        return Job(
            source=source, source_job_id=source_job_id, company="Acme", title="招商总监",
            location=location, country=country, description="d", apply_url="https://e.x",
            source_url="https://e.x", first_seen_at=now, last_seen_at=now, content_hash="h",
            location_category=category, location_cities=cities,
        )

    with Session(engine) as db:
        db.add_all([
            row("official_liepin", "lp", "杭州市余杭区", "Unknown"),
            row("official_anta", "hk", "香港", "China", "confirmed_shanghai"),
            row("official_alibaba", "sh", "上海", "China", "confirmed_shanghai", "|Shanghai|Beijing|"),
            row("official_tencent", "cd", "武侯区, 四川, China", "China"),
            row("official_anta", "cq", "九龙坡区, 重庆市, 中国", "China", "excluded"),
        ])
        db.commit()

        assert standardize_stored_locations(db) == 4
        stored = {job.source_job_id: job for job in db.query(Job).all()}
        assert (stored["lp"].location_cities, stored["lp"].country) == ("|Hangzhou|", "China")
        assert stored["lp"].location_category == "confirmed_yangtze_delta"
        assert (stored["hk"].location_cities, stored["hk"].country) == ("|Hong Kong|", "Hong Kong")
        assert stored["hk"].location_category == "excluded"
        assert stored["sh"].location_cities == "|Shanghai|Beijing|"
        assert stored["cd"].location_cities == "|Chengdu|"
        assert stored["cd"].location_category == "confirmed_mainland"
        assert stored["cq"].location_cities == "|Chongqing|"
        assert stored["cq"].location_category == "confirmed_mainland"

        assert standardize_stored_locations(db) == 0
