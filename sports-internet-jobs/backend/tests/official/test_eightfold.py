from app.official.collectors.base import parse_source_datetime
from app.official.collectors.eightfold import eightfold_location, parse_eightfold_position

# Trimmed from jobs.on.com/api/pcsx/search and /api/pcsx/position_details.
POSITION = {
    "id": 563980770854663,
    "displayJobId": "JR26101285",
    "name": "Head – B2B Merchandise Planning, APAC",
    "locations": ["Shanghai", "Hong Kong"],
    "standardizedLocations": ["Shanghai, Shanghai, CN", "HK"],
    "postedTs": 1791452628,
    "department": "Sales",
    "positionUrl": "/careers/job/563980770854663",
}
DETAIL = {
    "id": 563980770854663,
    "name": "Head – B2B Merchandise Planning, APAC",
    "locations": ["Shanghai", "Hong Kong"],
    "jobDescription": "<p><strong>At a Glance:</strong></p><p>Lead APAC B2B planning.</p>",
}


def test_position_with_hong_kong_and_shanghai_is_a_shanghai_job():
    row = parse_eightfold_position(POSITION, DETAIL, company="On / 昂跑", site_root="https://jobs.on.com")

    assert row["source_job_id"] == "JR26101285"
    assert row["location"] == "Shanghai / Hong Kong"
    assert row["location_category"] == "confirmed_shanghai"
    assert row["description"] == "At a Glance:\nLead APAC B2B planning."
    assert row["source_url"] == "https://jobs.on.com/careers/job/563980770854663"
    assert parse_source_datetime(row["posted_at"]).year == 2026


def test_country_only_position_stays_unclassified_not_excluded():
    position = {**POSITION, "locations": ["China"], "displayJobId": "JR1"}

    row = parse_eightfold_position(position, {}, company="On / 昂跑", site_root="https://jobs.on.com")

    assert eightfold_location(position) == "China"
    assert row["location_category"] == "unclassified"
    assert row["description"] == ""
