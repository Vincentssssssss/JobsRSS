from typing import Callable, Dict

from app.collectors.base import BaseCollector
from app.official.collectors.alibaba import AlibabaOfficialCollector
from app.official.collectors.feishu_jobs import (
    ByteDanceOfficialCollector,
    XiaomiOfficialCollector,
)
from app.official.collectors.anta_group import (
    AmerSportsChinaCollector,
    AntaStoresCollector,
    FilaStoresCollector,
)
from app.official.collectors.china_sports import (
    BeneunderOfficialCollector,
    Brand361OfficialCollector,
    DongqiudiOfficialCollector,
    ErkeOfficialCollector,
    HupuOfficialCollector,
    KailasOfficialCollector,
    KeepOfficialCollector,
    LeFitOfficialCollector,
    LiNingOfficialCollector,
    PeakOfficialCollector,
    PelliotOfficialCollector,
    PouShengOfficialCollector,
    QiaodanOfficialCollector,
    SuperMonkeyOfficialCollector,
    TopsportsOfficialCollector,
    XtepOfficialCollector,
)
from app.official.collectors.moka import AntaOfficialCollector
from app.official.collectors.tencent import TencentOfficialCollector

OFFICIAL_COLLECTOR_FACTORIES: Dict[str, Callable[[], BaseCollector]] = {
    "anta": AntaOfficialCollector,
    "anta_stores": AntaStoresCollector,
    "fila_stores": FilaStoresCollector,
    "amer_sports_cn": AmerSportsChinaCollector,
    "li_ning": LiNingOfficialCollector,
    "xtep": XtepOfficialCollector,
    "brand_361": Brand361OfficialCollector,
    "peak": PeakOfficialCollector,
    "erke": ErkeOfficialCollector,
    "qiaodan": QiaodanOfficialCollector,
    "topsports": TopsportsOfficialCollector,
    "pou_sheng": PouShengOfficialCollector,
    "keep": KeepOfficialCollector,
    "hupu": HupuOfficialCollector,
    "dongqiudi": DongqiudiOfficialCollector,
    "lefit": LeFitOfficialCollector,
    "supermonkey": SuperMonkeyOfficialCollector,
    "kailas": KailasOfficialCollector,
    "pelliot": PelliotOfficialCollector,
    "beneunder": BeneunderOfficialCollector,
    "alibaba": AlibabaOfficialCollector,
    "bytedance": ByteDanceOfficialCollector,
    "tencent": TencentOfficialCollector,
    "xiaomi": XiaomiOfficialCollector,
}


def create_official_collector(source_id: str) -> BaseCollector:
    try:
        factory = OFFICIAL_COLLECTOR_FACTORIES[source_id]
    except KeyError as exc:
        raise ValueError(f"No operational collector for {source_id}") from exc
    return factory()


def official_fixed_companies() -> Dict[str, str]:
    """Map source names to the single company every row of that source must
    carry, for collectors whose portal company field is not the employer."""
    fixed: Dict[str, str] = {}
    for factory in OFFICIAL_COLLECTOR_FACTORIES.values():
        collector = factory()
        company = getattr(collector, "fixed_company", None)
        if company:
            fixed[collector.meta.source_name] = company
    return fixed
