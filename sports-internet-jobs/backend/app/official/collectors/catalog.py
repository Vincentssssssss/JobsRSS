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
from app.official.collectors.ant_group import AntGroupOfficialCollector
from app.official.collectors.avature import LululemonOfficialCollector
from app.official.collectors.beisen_keyword import (
    ChinaUmsOfficialCollector,
    DingdongOfficialCollector,
    HuifuOfficialCollector,
    ShouqianbaOfficialCollector,
)
from app.official.collectors.bilibili import BilibiliOfficialCollector
from app.official.collectors.dewu import DewuOfficialCollector
from app.official.collectors.boss import BossCollector
from app.official.collectors.jd import JDOfficialCollector
from app.official.collectors.job51 import Job51Collector
from app.official.collectors.liepin import LiepinCollector
from app.official.collectors.linkedin import LinkedInCollector
from app.official.collectors.zhaopin import ZhaopinCollector
from app.official.collectors.kuaishou import KuaishouOfficialCollector
from app.official.collectors.meituan import MeituanOfficialCollector
from app.official.collectors.migu import MiguOfficialCollector
from app.official.collectors.moka_keyword import (
    LianlianOfficialCollector,
    SheinOfficialCollector,
    VipshopOfficialCollector,
)
from app.official.collectors.netease import NetEaseOfficialCollector
from app.official.collectors.pdd import PddOfficialCollector
from app.official.collectors.trip_com import TripComOfficialCollector
from app.official.collectors.xiaohongshu import XiaohongshuOfficialCollector
from app.official.collectors.eightfold import OnRunningOfficialCollector
from app.official.collectors.moka import AntaOfficialCollector
from app.official.collectors.sports_brands import (
    DecathlonOfficialCollector,
    SkechersOfficialCollector,
)
from app.official.collectors.successfactors import (
    AdidasOfficialCollector,
    AsicsOfficialCollector,
    UnderArmourOfficialCollector,
)
from app.official.collectors.workday import (
    ColumbiaOfficialCollector,
    ConverseOfficialCollector,
    DeckersOfficialCollector,
    NewBalanceOfficialCollector,
    NikeOfficialCollector,
    PumaOfficialCollector,
    VfOfficialCollector,
)
from app.official.collectors.tencent import TencentOfficialCollector

OFFICIAL_COLLECTOR_FACTORIES: Dict[str, Callable[[], BaseCollector]] = {
    "jd": JDOfficialCollector,
    "pdd": PddOfficialCollector,
    "meituan": MeituanOfficialCollector,
    "kuaishou": KuaishouOfficialCollector,
    "dewu": DewuOfficialCollector,
    "vipshop": VipshopOfficialCollector,
    "xiaohongshu": XiaohongshuOfficialCollector,
    "shein": SheinOfficialCollector,
    "dingdong": DingdongOfficialCollector,
    "netease": NetEaseOfficialCollector,
    "bilibili": BilibiliOfficialCollector,
    "trip_com": TripComOfficialCollector,
    "migu": MiguOfficialCollector,
    "ant_group": AntGroupOfficialCollector,
    "lianlian": LianlianOfficialCollector,
    "shouqianba": ShouqianbaOfficialCollector,
    "huifu": HuifuOfficialCollector,
    "chinaums": ChinaUmsOfficialCollector,
    "nike": NikeOfficialCollector,
    "converse": ConverseOfficialCollector,
    "adidas": AdidasOfficialCollector,
    "puma": PumaOfficialCollector,
    "under_armour": UnderArmourOfficialCollector,
    "asics": AsicsOfficialCollector,
    "new_balance": NewBalanceOfficialCollector,
    "skechers": SkechersOfficialCollector,
    "lululemon": LululemonOfficialCollector,
    "on_running": OnRunningOfficialCollector,
    "decathlon": DecathlonOfficialCollector,
    "deckers": DeckersOfficialCollector,
    "vf": VfOfficialCollector,
    "columbia": ColumbiaOfficialCollector,
    "anta": AntaOfficialCollector,
    "liepin": LiepinCollector,
    "zhaopin": ZhaopinCollector,
    "job51": Job51Collector,
    "boss": BossCollector,
    "linkedin": LinkedInCollector,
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
