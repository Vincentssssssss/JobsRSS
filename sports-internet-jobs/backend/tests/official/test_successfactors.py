from app.official.collectors.successfactors import (
    parse_rmk_job,
    parse_rmk_search_page,
    parse_sf_date,
    parse_sf_xml_feed,
)

ADIDAS_ROOT = "https://jobs.adidas-group.com"
UA_ROOT = "https://careers.underarmour.com"

# Trimmed from jobs.adidas-group.com/search/ (table layout).
ADIDAS_TABLE = """
<span aria-label="Results 1 – 50" class="paginationLabel">Results <b>1 – 50</b> of <b>925</b></span>
<table><tbody>
<tr class="data-row">
 <td class="colTitle"><span class="jobTitle hidden-phone">
   <a class="jobTitle-link" href="/job/Shanghai-Director%2C-Kids-Footwear-Design-SH/1280787801/">Director, Kids Footwear Design</a>
  </span>
  <div class="jobdetail-phone visible-phone">
   <span class="jobLocation visible-phone"><span class="jobLocation">Shanghai, SH, CN</span></span>
  </div>
 </td>
 <td class="colLocation hidden-phone"><span class="jobLocation">Shanghai, SH, CN</span></td>
 <td class="colDate hidden-phone"><span class="jobDate">Dec 16, 2026</span></td>
</tr>
<tr class="data-row">
 <td class="colTitle"><span class="jobTitle hidden-phone">
   <a class="jobTitle-link" href="/job/Herzogenaurach-Senior-Manager/1450000001/">Senior Manager Brand</a>
 </span></td>
 <td class="colLocation hidden-phone"><span class="jobLocation">Herzogenaurach, BY, DE</span></td>
 <td class="colDate hidden-phone"><span class="jobDate">Dec 15, 2026</span></td>
</tr>
</tbody></table>
"""

# Trimmed from careers.underarmour.com/search/ (tile layout).
UA_TILES = """
<span id="tile-search-results-label">Showing 1 to 10 of 506 Jobs</span>
<ul>
<li class="job-tile job-id-1408519400" data-url="/job/Shanghai-FP&amp;A-Manager-SH-200023/1408519400/">
 <a class="jobTitle-link" href="/job/Shanghai-FP&amp;A-Manager-SH-200023/1408519400/">FP&amp;A Manager</a>
 <div id="job-1408519400-desktop-section-location-value">Shanghai, SH, CN, 200023</div>
</li>
<li class="job-tile job-id-1459049400" data-url="/job/Baltimore-Analyst-MD-21230/1459049400/">
 <a class="jobTitle-link" href="/job/Baltimore-Analyst-MD-21230/1459049400/">Analyst</a>
 <div id="job-1459049400-desktop-section-location-value">Baltimore, MD, US, 21230</div>
</li>
</ul>
"""

UA_DETAIL = """
<div itemscope itemtype="http://schema.org/JobPosting">
 <span itemprop="title">FP&amp;A Manager</span>
 <meta itemprop="datePosted" content="Sun Dec 06 08:00:00 UTC 2026">
 <span class="jobdescription"><p>Values &amp; Innovation</p><p>Own China FP&amp;A.</p></span>
</div>
"""


def test_rmk_table_rows_parse_with_dates_and_total():
    listings, total = parse_rmk_search_page(ADIDAS_TABLE, ADIDAS_ROOT)

    assert total == 925
    assert [item["source_job_id"] for item in listings] == ["1280787801", "1450000001"]
    assert listings[0]["location"] == "Shanghai, SH, CN"
    assert listings[0]["posted_text"] == "Dec 16, 2026"
    assert listings[0]["source_url"] == (
        "https://jobs.adidas-group.com/job/Shanghai-Director%2C-Kids-Footwear-Design-SH/1280787801/"
    )


def test_rmk_tiles_parse_with_total():
    listings, total = parse_rmk_search_page(UA_TILES, UA_ROOT)

    assert total == 506
    assert listings[0] == {
        "source_job_id": "1408519400",
        "title": "FP&A Manager",
        "location": "Shanghai, SH, CN, 200023",
        "posted_text": "",
        "source_url": "https://careers.underarmour.com/job/Shanghai-FP&A-Manager-SH-200023/1408519400/",
    }


def test_rmk_job_takes_description_and_date_from_detail():
    listing = parse_rmk_search_page(UA_TILES, UA_ROOT)[0][0]

    row = parse_rmk_job(listing, UA_DETAIL, company="Under Armour / 安德玛")

    assert row["posted_at"] == "2026-12-06"
    assert row["description"] == "Values & Innovation\nOwn China FP&A."
    assert row["location_category"] == "confirmed_shanghai"


def test_rmk_job_falls_back_to_listing_date():
    listing = parse_rmk_search_page(ADIDAS_TABLE, ADIDAS_ROOT)[0][0]

    row = parse_rmk_job(listing, "", company="adidas / 阿迪达斯")

    assert row["posted_at"] == "2026-12-16"
    assert row["description"] == ""


ASICS_FEED = b"""<?xml version="1.0" encoding="UTF-8"?>
<Job-Listing>
 <Job>
  <JobTitle><![CDATA[Assistant Store Manager - Las Vegas]]></JobTitle>
  <Job-Description><![CDATA[<p>Run the store.</p>]]></Job-Description>
  <ReqId>76620</ReqId>
  <Location>Nevada Retail (AAC-NV-FO)</Location>
  <Posted-Date>09/29/2026</Posted-Date>
 </Job>
 <Job>
  <JobTitle><![CDATA[Merchandising Manager]]></JobTitle>
  <Job-Description><![CDATA[<p>Plan the range.</p>]]></Job-Description>
  <ReqId>80001</ReqId>
  <Location>Shanghai Office (ACN-SH)</Location>
  <Posted-Date>12/01/2026</Posted-Date>
 </Job>
 <Job>
  <JobTitle><![CDATA[Area Manager]]></JobTitle>
  <ReqId>80002</ReqId>
  <Location></Location>
  <Posted-Date>12/02/2026</Posted-Date>
 </Job>
</Job-Listing>
"""


def test_xml_feed_parses_jobs_and_skips_blank_locations():
    rows = parse_sf_xml_feed(
        ASICS_FEED, company="ASICS / 亚瑟士", host="career5.successfactors.eu", company_id="S003910448P"
    )

    assert [row["source_job_id"] for row in rows] == ["76620", "80001"]
    shanghai = rows[1]
    assert shanghai["location_category"] == "confirmed_shanghai"
    assert shanghai["posted_at"] == "2026-12-01"
    assert shanghai["description"] == "Plan the range."
    assert shanghai["source_url"] == (
        "https://career5.successfactors.eu/career?company=S003910448P"
        "&career_ns=job_listing&career_job_req_id=80001"
    )
    assert rows[0]["location_category"] == "excluded"


def test_sf_dates():
    assert parse_sf_date("Dec 16, 2026") == "2026-12-16"
    assert parse_sf_date("Sun Dec 06 08:00:00 UTC 2026") == "2026-12-06"
    assert parse_sf_date("09/29/2026") == "2026-09-29"
    assert parse_sf_date("soon") is None
