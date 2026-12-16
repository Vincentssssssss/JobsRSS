"""Beisen (*.zhiye.com) portals of keyword-scoped sources: nationwide 社招
list, then the profile filter."""

from typing import Any, Dict, List

from app.official.collectors.ats_variants import BeisenMainlandCollector


class BeisenKeywordCollector(BeisenMainlandCollector):
    def fetch_raw(self) -> List[Dict[str, Any]]:
        return [job for job in super().fetch_raw() if self.accepts(job["title"], job["location"])]


class DingdongOfficialCollector(BeisenKeywordCollector):
    """叮咚买菜 social hiring (上海壹佰米网络科技有限公司). ddmcxz.zhiye.com is the
    campus site; the old Moka site (100me/28588) is disabled."""

    def __init__(self) -> None:
        super().__init__(
            source_id="dingdong",
            company="Dingdong / 叮咚买菜",
            portal_root="https://ddmc.zhiye.com",
        )


class ShouqianbaOfficialCollector(BeisenKeywordCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="shouqianba",
            company="Shouqianba / 收钱吧",
            portal_root="https://shouqianba.zhiye.com",
        )


class HuifuOfficialCollector(BeisenKeywordCollector):
    def __init__(self) -> None:
        super().__init__(
            source_id="huifu",
            company="Huifu / 汇付天下",
            portal_root="https://huifu.zhiye.com",
        )


class ChinaUmsOfficialCollector(BeisenKeywordCollector):
    """chinaums.com links to this portal; it usually lists only a handful of
    headquarters roles."""

    def __init__(self) -> None:
        super().__init__(
            source_id="chinaums",
            company="China UMS / 银联商务",
            portal_root="https://chinaums.zhiye.com",
        )
