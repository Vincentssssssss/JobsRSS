from typing import Any, Dict, List

from app.official.collectors.ats_variants import FeishuSaasCollector


class DewuOfficialCollector(FeishuSaasCollector):
    """dewu.com links its careers page to poizon.jobs.feishu.cn. The portal
    lists ~600 roles (mostly 社招) with descriptions, so every page is read and
    the profile filter keeps the relevant ones."""

    def __init__(self) -> None:
        super().__init__(
            source_id="dewu",
            api_root="https://poizon.jobs.feishu.cn",
            company="Dewu / 得物",
        )

    def fetch_raw(self) -> List[Dict[str, Any]]:
        return [job for job in super().fetch_raw() if self.accepts(job["title"], job["location"])]
