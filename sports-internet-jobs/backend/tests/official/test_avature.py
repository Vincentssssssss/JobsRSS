from app.official.collectors.avature import (
    build_avature_row,
    parse_avature_description,
    parse_avature_search_page,
)

# Trimmed from lululemonincchina.avature.cn/en_US/careers/SearchJobs.
SEARCH_PAGE = """
<div>Submit 1-10 of 596 results Filters applied</div>
<article class="article article--result">
 <div class="article__header"><div class="article__header__text">
  <h3 class="article__header__text__title article__header__text__title--5">
   <a href="https://lululemonincchina.avature.cn/en_US/careers/JobDetail/Shanghai-China-Manager-Guest-Communications/35294">Manager, Guest Communications</a>
  </h3>
  <div class="article__header__text__subtitle"><span>
   China Mainland                ·                Shanghai                ·                上海
  </span></div>
 </div></div>
 <div class="article__content">who we are lululemon is an innovative performance apparel company...</div>
</article>
<article class="article article--result">
 <div class="article__header"><div class="article__header__text">
  <h3 class="article__header__text__title"><a href="https://lululemonincchina.avature.cn/en_US/careers/JobDetail/35318">产品教育家，兰州中心店</a></h3>
  <div class="article__header__text__subtitle"><span>China Mainland · Gansu · 兰州</span></div>
 </div></div>
 <div class="article__content">产品教育家 我们是谁...</div>
</article>
"""

DETAIL_PAGE = """
<article class="article article--details"><div class="article__content">Location: China Mainland</div></article>
<article class="article article--details">
 <h3>Description &amp; Requirements</h3>
 <div class="article__content article__content--rich-text"><p>who we are</p><p>Own China guest communication.</p></div>
</article>
"""


def test_search_page_parses_cards_and_total():
    listings, total = parse_avature_search_page(SEARCH_PAGE)

    assert total == 596
    assert [item["source_job_id"] for item in listings] == ["35294", "35318"]
    assert listings[0]["title"] == "Manager, Guest Communications"
    assert listings[0]["location"] == "China Mainland, Shanghai, 上海"
    assert listings[1]["location"] == "China Mainland, Gansu, 兰州"
    assert listings[1]["snippet"] == "产品教育家 我们是谁..."


def test_detail_description_and_row():
    listing = parse_avature_search_page(SEARCH_PAGE)[0][0]
    description = parse_avature_description(DETAIL_PAGE)

    row = build_avature_row(listing, description, company="lululemon / 露露乐蒙")

    assert description == "who we are\nOwn China guest communication."
    assert row["location_category"] == "confirmed_shanghai"
    assert row["posted_at"] is None
    assert row["source_url"].endswith("/35294")
