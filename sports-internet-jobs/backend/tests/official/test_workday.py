import json
from datetime import date

import httpx

from app.official.collectors.workday import (
    ConverseOfficialCollector,
    NikeOfficialCollector,
    WorkdayCollector,
    is_converse_posting,
    parse_workday_job,
    parse_workday_posted_on,
    workday_china_facets,
)

TODAY = date(2026, 12, 16)

# Trimmed from vfc.wd5 vfc_careers: a flat country facet.
VF_FACETS = [
    {"facetParameter": "jobFamilyGroup", "values": [{"descriptor": "Design", "id": "d1", "count": 3}]},
    {
        "facetParameter": "Location_Country",
        "values": [
            {"descriptor": "Hong Kong", "id": "hk", "count": 2},
            {"descriptor": "China", "id": "6cb77610a8a543aea2d6bc10457e35d4", "count": 21},
            {"descriptor": "Taiwan", "id": "tw", "count": 1},
        ],
    },
]

# Trimmed from nike.wd1 nke: only a city-level locations facet, nested in a group.
NIKE_FACETS = [
    {"facetParameter": "timeType", "values": [{"descriptor": "Full time", "id": "ft"}]},
    {
        "facetParameter": "locationMainGroup",
        "values": [
            {
                "facetParameter": "locations",
                "values": [
                    {"descriptor": "Shanghai, China Mainland", "id": "sh", "count": 54},
                    {"descriptor": "Hong Kong, Hong Kong", "id": "hk", "count": 3},
                    {"descriptor": "CFS CN BEIJING BADALING", "id": "bj", "count": 1},
                    {"descriptor": "Beaverton, Oregon", "id": "bvt", "count": 300},
                    {"descriptor": "Tokyo, Japan", "id": "tyo", "count": 9},
                    {"descriptor": "Hangzhou, China Mainland", "id": "hz", "count": 1},
                    {"descriptor": "Baotou, China Mainland", "id": "bt", "count": 1},
                    {"descriptor": "Kowloon, Hong Kong, China", "id": "kln", "count": 1},
                ],
            }
        ],
    },
]


def test_country_facet_selects_china_only():
    assert workday_china_facets(VF_FACETS) == {
        "Location_Country": ["6cb77610a8a543aea2d6bc10457e35d4"]
    }


def test_location_facet_selects_mainland_places_when_no_country_facet():
    assert workday_china_facets(NIKE_FACETS) == {"locations": ["sh", "bj", "hz", "bt"]}


def test_no_china_value_means_no_facet():
    facets = [
        {
            "facetParameter": "locationCountry",
            "values": [{"descriptor": "United States of America", "id": "us"}],
        }
    ]
    assert workday_china_facets(facets) == {}


def test_posted_on_relative_text_becomes_a_date():
    assert parse_workday_posted_on("Posted Today", TODAY) == "2026-12-16"
    assert parse_workday_posted_on("Posted Yesterday", TODAY) == "2026-12-15"
    assert parse_workday_posted_on("Posted 5 Days Ago", TODAY) == "2026-12-11"
    assert parse_workday_posted_on("Posted 30+ Days Ago", TODAY) is None
    assert parse_workday_posted_on("", TODAY) is None


POSTING = {
    "title": "Senior Director, Creative Design, Local Creation GC",
    "externalPath": "/job/Shanghai-China-Mainland/Senior-Director--Creative-Design--Local-Creation-GC_R-98450",
    "locationsText": "2 Locations",
    "postedOn": "Posted 11 Days Ago",
    "bulletFields": ["R-98450"],
}
DETAIL = {
    "jobPostingInfo": {
        "title": "Senior Director, Creative Design, Local Creation GC",
        "jobDescription": "<p><b>Become a Part of the NIKE, Inc. Team</b></p><p>Lead GC design.</p>",
        "location": "Shanghai, China Mainland",
        "additionalLocations": ["Guangzhou, China Mainland"],
        "postedOn": "Posted 11 Days Ago",
        "startDate": "2026-12-05",
        "jobReqId": "R-98450",
        "externalUrl": "https://nike.wd1.myworkdayjobs.com/nke/job/Shanghai-China-Mainland/x_R-98450",
    },
    "hiringOrganization": {"name": "Nike Sports (China) Co."},
}


def test_parse_job_prefers_detail_start_date_and_joins_locations():
    row = parse_workday_job(
        POSTING, DETAIL, company="Nike / 耐克", public_root="https://nike.wd1.myworkdayjobs.com/nke", today=TODAY
    )

    assert row["source_job_id"] == "R-98450"
    assert row["location"] == "Shanghai, China Mainland / Guangzhou, China Mainland"
    assert row["location_category"] == "confirmed_shanghai"
    assert row["posted_at"] == "2026-12-05"
    assert row["description"] == "Become a Part of the NIKE, Inc. Team\nLead GC design."
    assert row["source_url"].endswith("x_R-98450")


def test_parse_job_without_detail_uses_listing_and_facet_fallback():
    row = parse_workday_job(
        POSTING,
        {},
        company="Nike / 耐克",
        public_root="https://nike.wd1.myworkdayjobs.com/nke",
        today=TODAY,
        fallback_location="China",
    )

    assert row["location"] == "China"
    assert row["posted_at"] == "2026-12-05"
    assert row["source_url"] == "https://nike.wd1.myworkdayjobs.com/nke" + POSTING["externalPath"]


def test_site_name_without_known_city_is_kept_through_the_posting_country():
    detail = {
        "jobPostingInfo": {
            "title": "Finance Manager",
            "location": "PGS China Office",
            "country": {"descriptor": "China", "id": "6cb77610a8a543aea2d6bc10457e35d4"},
        }
    }

    row = parse_workday_job(
        {"externalPath": "/job/PGS-China-Office/Finance-Manager_R1", "bulletFields": ["R1"]},
        detail,
        company="PUMA / 彪马",
        public_root="https://puma.wd502.myworkdayjobs.com/Jobs_at_Puma",
        today=TODAY,
    )

    assert row["location"] == "PGS China Office / China"
    assert row["location_category"] == "unclassified"


def test_converse_postings_are_split_from_nike():
    assert is_converse_posting({"title": "Store Associate I", "hiring_organization": "Converse Sporting Goods"})
    assert is_converse_posting({"title": "Senior PLM, APP/ACC, Converse", "hiring_organization": "NIKE Sourcing"})
    assert not is_converse_posting({"title": "Lead, Strategy GC", "hiring_organization": "Nike Sports (China) Co."})


def _mock_tenant(handler):
    class MockCollector(NikeOfficialCollector):
        def _client(self):
            return httpx.Client(transport=httpx.MockTransport(handler))

    return MockCollector()


def test_fetch_raw_falls_back_to_tenant_host_and_filters_mainland():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.host, request.url.path))
        if request.url.host == "wd1.myworkdaysite.com":
            return httpx.Response(503)
        if request.method == "POST":
            body = json.loads(request.content)
            if not body["appliedFacets"]:
                return httpx.Response(200, json={"total": 610, "facets": NIKE_FACETS, "jobPostings": []})
            assert body["appliedFacets"] == {"locations": ["sh", "bj", "hz", "bt"]}
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "jobPostings": [
                        POSTING,
                        {
                            "title": "Senior PLM, APP/ACC, Converse",
                            "externalPath": "/job/Shanghai-China-Mainland/Senior-PLM_R-97550",
                            "locationsText": "Shanghai, China Mainland",
                            "postedOn": "Posted Today",
                            "bulletFields": ["R-97550"],
                        },
                    ],
                },
            )
        if request.url.path.endswith("R-98450"):
            return httpx.Response(200, json=DETAIL)
        return httpx.Response(404)

    rows = _mock_tenant(handler).fetch_raw()

    assert [row["source_job_id"] for row in rows] == ["R-98450"]
    assert calls[0][1] == "wd1.myworkdaysite.com"
    assert all(host == "nike.wd1.myworkdayjobs.com" for _, host, _ in calls[2:])


def test_converse_collector_keeps_only_converse_rows():
    collector = ConverseOfficialCollector()
    assert collector.keep({"title": "Senior PLM, APP/ACC, Converse", "hiring_organization": ""}, {})
    assert not collector.keep({"title": "Lead, Strategy GC", "hiring_organization": "Nike Sports"}, {})
    assert isinstance(collector, WorkdayCollector)
