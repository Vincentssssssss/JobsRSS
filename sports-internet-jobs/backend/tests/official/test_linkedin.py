import httpx
import pytest

from app.official.collectors.job_board import BoardBlocked
from app.official.collectors.linkedin import LinkedInCollector, parse_linkedin_cards
from app.official.location import LocationCategory

HTML = """
<li>
  <div class="base-card relative w-full job-search-card" data-entity-urn="urn:li:jobPosting:4123456789">
    <a class="base-card__full-link" href="https://cn.linkedin.com/jobs/view/merchandising-director-at-anta-4123456789?position=1&amp;trk=x"></a>
    <div class="base-search-card__info">
      <h3 class="base-search-card__title">  Merchandising Director  </h3>
      <h4 class="base-search-card__subtitle"><a href="https://cn.linkedin.com/company/x">The North Face</a></h4>
      <div class="base-search-card__metadata">
        <span class="job-search-card__location">Shanghai, Shanghai, China</span>
        <time class="job-search-card__listdate" datetime="2026-12-01">2 weeks ago</time>
      </div>
    </div>
  </div>
</li>
<li>
  <div class="base-card job-search-card" data-entity-urn="urn:li:jobPosting:1">
    <h3 class="base-search-card__title">Buyer</h3>
  </div>
</li>
"""


def test_parses_linkedin_guest_cards():
    rows = parse_linkedin_cards(HTML)

    assert len(rows) == 1
    row = rows[0]
    assert row["source_job_id"] == "4123456789"
    assert row["title"] == "Merchandising Director"
    assert row["company"] == "The North Face"
    assert row["location_category"] == LocationCategory.CONFIRMED_SHANGHAI.value
    assert row["source_url"] == "https://www.linkedin.com/jobs/view/4123456789/"
    assert row["posted_at"] == "2026-12-01"


def test_linkedin_429_stops_the_run():
    client = httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(429)))

    with pytest.raises(BoardBlocked):
        LinkedInCollector().search_page(client, "buyer", "Shanghai, China", 0)


def test_linkedin_searches_shanghai_first():
    queries = LinkedInCollector().queries()

    assert queries[0][1] == "上海"
    assert queries[0][2] == "Shanghai, China"
