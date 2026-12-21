from app.official.collectors.anta_group import (
    AmerSportsChinaCollector,
    AntaStoresCollector,
    FilaStoresCollector,
)


def test_amer_sports_fetches_job_details_from_its_own_org():
    collector = AmerSportsChinaCollector()

    assert collector.org_id == "amersports"
    assert [(site.site_id, site.fetch_details) for site in collector.sites] == [("149369", True)]
    assert collector.spec.source_id == "amer_sports_cn"
    assert collector.meta.source_name == "official_amer_sports_cn"
    assert collector.spec.scope == "all"


def test_store_portals_use_listing_only():
    anta = AntaStoresCollector()
    fila = FilaStoresCollector()

    assert anta.org_id == fila.org_id == "antahr"
    assert [site.site_id for site in anta.sites] == ["142234", "142235"]
    assert [site.site_id for site in fila.sites] == ["148780"]
    assert not any(site.fetch_details for site in anta.sites + fila.sites)
    assert anta.meta.source_name == "official_anta_stores"
    assert fila.meta.source_name == "official_fila_stores"
