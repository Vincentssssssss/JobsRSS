from datetime import datetime, timezone

from app.official.collectors.alibaba import AlibabaPlatformCollector
from app.official.collectors.base import CHINA_TIMEZONE, OfficialCollectorBase, parse_source_datetime
from app.official.collectors.beisen import BeisenOfficialCollector
from app.official.collectors.feishu_jobs import FeishuJobsOfficialCollector
from app.official.collectors.hotjob import HotJobOfficialCollector
from app.official.collectors.moka import AntaOfficialCollector, MokaOfficialCollector
from app.official.collectors.tencent import TencentOfficialCollector, parse_tencent_jobs


def test_chinese_portal_dates_are_parsed():
    expected = datetime(2026, 11, 5, tzinfo=timezone.utc)
    assert parse_source_datetime("2026年11月05日") == expected
    assert parse_source_datetime("2026/11/5") == expected
    assert parse_source_datetime("2026.11.05") == expected
    assert parse_source_datetime("2026-11-05") == expected
    assert parse_source_datetime("2026年13月05日") is None
    assert parse_source_datetime("") is None
    assert parse_source_datetime("not a date") is None


def test_local_dates_take_the_portal_timezone():
    assert parse_source_datetime("2026年11月05日", CHINA_TIMEZONE) == datetime(
        2026, 11, 5, tzinfo=CHINA_TIMEZONE
    )


def test_tencent_jobs_keep_their_update_date():
    payload = {"Data": {"Posts": [{
        "PostId": "2038814816268873728",
        "RecruitPostName": "电商运营总监",
        "LocationName": "上海",
        "Responsibility": "负责电商平台运营。",
        "LastUpdateTime": "2026年11月05日",
    }]}}
    raw = parse_tencent_jobs(payload)[0]
    job = TencentOfficialCollector().normalize(raw)
    assert job.posted_at == datetime(2026, 11, 5, tzinfo=CHINA_TIMEZONE)


def test_chinese_portals_read_offsetless_times_as_beijing_time():
    # A Moka portal sent 10:14 while it was 02:14 UTC; read as UTC, the job was
    # posted 8 hours in the future and sorted above everything else.
    raw = {"source_job_id": "1", "title": "电商运营经理", "source_url": "https://e.x/1",
           "content_hash": "h", "posted_at": "2026-11-05T10:14:03"}
    assert AntaOfficialCollector().normalize(raw).posted_at == datetime(
        2026, 11, 5, 2, 14, 3, tzinfo=timezone.utc
    )
    # Offsets and epoch values are unaffected.
    raw["posted_at"] = "2026-11-05T10:14:03+00:00"
    assert AntaOfficialCollector().normalize(raw).posted_at.hour == 10
    raw["posted_at"] = 1793606931000
    assert AntaOfficialCollector().normalize(raw).posted_at == datetime.fromtimestamp(
        1793606931, tz=timezone.utc
    )


def test_every_chinese_portal_family_uses_beijing_time():
    for collector in (MokaOfficialCollector, BeisenOfficialCollector, HotJobOfficialCollector,
                      TencentOfficialCollector, FeishuJobsOfficialCollector, AlibabaPlatformCollector):
        assert collector.naive_timezone is CHINA_TIMEZONE, collector.__name__
    assert OfficialCollectorBase.naive_timezone is timezone.utc
