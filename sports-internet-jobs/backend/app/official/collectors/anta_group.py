"""ANTA Group sites beyond the main portal (moka.AntaOfficialCollector, site
146041, which already carries ANTA, FILA, Descente, Kolon Sport, Jack
Wolfskin and MAIA office roles). FILA's old standalone Moka org is closed.

The store-hiring sites are almost entirely 导购/店员/店长 posts, collected from
the list API only. Amer Sports (Arc'teryx, Salomon, Wilson; ANTA-controlled)
runs its own Moka organisation."""

from app.official.collectors.ats_variants import MokaMultiSiteCollector, MokaSite
from app.official.registry import OfficialSourceSpec

ANTA_MOKA_ROOT = "https://app.mokahr.com/social-recruitment/antahr"
AMER_SPORTS_PORTAL = "https://app.mokahr.com/social-recruitment/amersports/149369"

AMER_SPORTS_SPEC = OfficialSourceSpec(
    "amer_sports_cn",
    "Amer Sports China / 亚玛芬体育 (Arc'teryx, Salomon, Wilson)",
    "sports_brand",
    AMER_SPORTS_PORTAL,
)
ANTA_STORES_SPEC = OfficialSourceSpec(
    "anta_stores",
    "ANTA Group stores / 安踏集团门店 (ANTA, Descente)",
    "sports_brand",
    f"{ANTA_MOKA_ROOT}/142234",
    notes="Store-floor hiring portals; office roles are in source anta.",
)
FILA_STORES_SPEC = OfficialSourceSpec(
    "fila_stores",
    "FILA China stores / 斐乐门店",
    "sports_brand",
    f"{ANTA_MOKA_ROOT}/148780",
    notes="Store-floor hiring portal; office roles are in source anta.",
)


class AmerSportsChinaCollector(MokaMultiSiteCollector):
    def __init__(self) -> None:
        super().__init__(
            AMER_SPORTS_SPEC,
            company="Amer Sports / 亚玛芬体育",
            org_id="amersports",
            sites=[MokaSite("149369", AMER_SPORTS_PORTAL)],
        )


class AntaStoresCollector(MokaMultiSiteCollector):
    def __init__(self) -> None:
        super().__init__(
            ANTA_STORES_SPEC,
            company="ANTA Group / 安踏集团",
            org_id="antahr",
            sites=[
                MokaSite("142234", f"{ANTA_MOKA_ROOT}/142234", fetch_details=False),
                MokaSite("142235", f"{ANTA_MOKA_ROOT}/142235", fetch_details=False),
            ],
        )


class FilaStoresCollector(MokaMultiSiteCollector):
    def __init__(self) -> None:
        super().__init__(
            FILA_STORES_SPEC,
            company="FILA / 斐乐 (ANTA Group)",
            org_id="antahr",
            sites=[MokaSite("148780", f"{ANTA_MOKA_ROOT}/148780", fetch_details=False)],
        )
