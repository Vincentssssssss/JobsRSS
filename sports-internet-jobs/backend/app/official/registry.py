from dataclasses import dataclass
from typing import Dict, List

SPORTS_CATEGORIES = {"sports_brand", "outdoor_brand", "sports_retail", "sports_internet"}

CATEGORY_LABELS = {
    "sports_brand": "Sports brand / 运动品牌",
    "outdoor_brand": "Outdoor brand / 户外品牌",
    "sports_retail": "Sports retail / 运动零售",
    "sports_internet": "Sports internet / 体育互联网",
    "internet_platform": "Internet & e-commerce / 互联网电商",
    "fintech": "Fintech & payments / 金融科技支付",
    "job_board": "Job board / 招聘平台",
}


@dataclass(frozen=True)
class OfficialSourceSpec:
    source_id: str
    company: str
    category: str
    career_url: str
    # "all": every mainland posting is kept (brands post few, mostly relevant roles).
    # "keyword": only roles matching the profile (platforms list thousands of
    # engineering roles).
    scope: str = "all"
    notes: str = ""

    @property
    def source_name(self) -> str:
        return f"official_{self.source_id}"


def _s(source_id: str, company: str, category: str, career_url: str, scope: str = "all", notes: str = "") -> OfficialSourceSpec:
    return OfficialSourceSpec(source_id, company, category, career_url, scope, notes)


OFFICIAL_SOURCE_REGISTRY: List[OfficialSourceSpec] = [
    # Sports brands
    _s("nike", "Nike / 耐克", "sports_brand", "https://nike.wd1.myworkdayjobs.com/nke"),
    _s("adidas", "adidas / 阿迪达斯", "sports_brand", "https://jobs.adidas-group.com/"),
    _s("anta", "ANTA Group / 安踏集团 (ANTA, FILA, Descente, Kolon)", "sports_brand",
       "https://jobs.anta.com/social-recruitment/antahr/146041/"),
    _s("li_ning", "Li-Ning / 李宁", "sports_brand", "https://wecruit.hotjob.cn/SU6018f8695d83dc072073e990/pb/social.html"),
    _s("xtep", "Xtep / 特步集团 (Xtep, Saucony, Merrell)", "sports_brand", "https://app.mokahr.com/social-recruitment/xtep/148870"),
    _s("brand_361", "361° / 三六一度", "sports_brand", "https://app.mokahr.com/social-recruitment/361sport/92203"),
    _s("peak", "PEAK / 匹克", "sports_brand", "https://www.peaksport.com/cn/joboffers"),
    _s("erke", "ERKE / 鸿星尔克", "sports_brand", "https://app.mokahr.com/social-recruitment/erke/140825"),
    _s("qiaodan", "QIAODAN / 中国乔丹 (中乔体育)", "sports_brand", "https://qiaodantiyu.zhiye.com/"),
    _s("puma", "PUMA / 彪马", "sports_brand", "https://puma.wd502.myworkdayjobs.com/Jobs_at_Puma"),
    _s("under_armour", "Under Armour / 安德玛", "sports_brand", "https://careers.underarmour.com/"),
    _s("asics", "ASICS / 亚瑟士", "sports_brand", "https://www.asics.com/", notes="The SuccessFactors feed is ASICS America only; ASICS China recruits through job boards."),
    _s("new_balance", "New Balance / 新百伦", "sports_brand", "https://careers.newbalance.com/", notes="Workday currently has no mainland postings; NB China recruits by email (Career_China@newbalance.com)."),
    _s("skechers", "Skechers / 斯凯奇", "sports_brand", "https://skechers1.zhiye.com/"),
    _s("lululemon", "lululemon / 露露乐蒙", "sports_brand", "https://lululemonincchina.avature.cn/"),
    _s("on_running", "On / 昂跑", "sports_brand", "https://jobs.on.com/"),
    _s("decathlon", "Decathlon / 迪卡侬", "sports_brand", "https://wecruit.hotjob.cn/SU64631fe6bef57c0907f133c4/pb/social.html"),
    _s("deckers", "Deckers / 德克斯 (HOKA, UGG)", "sports_brand", "https://deckers.wd5.myworkdayjobs.com/Deckers"),
    _s("mizuno", "Mizuno / 美津浓", "sports_brand", "https://www.mizuno.com.cn/", notes="No careers page or ATS; covered through job boards."),
    _s("yonex", "YONEX / 尤尼克斯", "sports_brand", "https://www.yonex.cn/", notes="No live postings on yonex.cn; covered through job boards."),
    _s("converse", "Converse / 匡威", "sports_brand", "https://nike.wd1.myworkdayjobs.com/nke"),
    _s("anta_stores", "ANTA Group stores / 安踏集团门店 (ANTA, Descente)", "sports_brand",
       "https://app.mokahr.com/social-recruitment/antahr/142234",
       notes="Store-floor hiring (导购/店员); disabled by default. Office roles are in anta."),
    _s("fila_stores", "FILA China stores / 斐乐门店", "sports_brand",
       "https://app.mokahr.com/social-recruitment/antahr/148780",
       notes="Store-floor hiring (导购/店员); disabled by default. Office roles are in anta."),
    # Outdoor brands
    _s("vf", "VF Corp / 威富 (The North Face, Vans, Timberland)", "outdoor_brand", "https://vfc.wd5.myworkdayjobs.com/vfc_careers"),
    _s("columbia", "Columbia Sportswear / 哥伦比亚", "outdoor_brand", "https://columbiasportswearcompany.wd5.myworkdayjobs.com/CSC_Careers", notes="Workday currently has no mainland postings; China roles appear on Liepin."),
    _s("amer_sports", "Amer Sports / 亚玛芬 (Arc'teryx, Salomon, Wilson)", "outdoor_brand",
       "https://careers.amersports.com/", notes="Global careers site; China roles are in amer_sports_cn."),
    _s("amer_sports_cn", "Amer Sports China / 亚玛芬体育 (Arc'teryx, Salomon, Wilson)", "outdoor_brand",
       "https://app.mokahr.com/social-recruitment/amersports/149369"),
    _s("kailas", "KAILAS / 凯乐石", "outdoor_brand", "https://kailas.zhiye.com/"),
    _s("toread", "TOREAD / 探路者", "outdoor_brand", "https://www.toread.com.cn/", notes="No collectable official portal; covered through job boards."),
    _s("mobi_garden", "MOBI GARDEN / 牧高笛", "outdoor_brand", "https://www.mobigarden.com.cn/", notes="No collectable official portal; covered through job boards."),
    _s("camel", "CAMEL / 骆驼", "outdoor_brand", "https://www.camel.com.cn/", notes="No collectable official portal; covered through job boards."),
    _s("pelliot", "Pelliot / 伯希和", "outdoor_brand", "https://pelliot.zhiye.com/"),
    _s("beneunder", "Beneunder / 蕉下", "outdoor_brand", "https://janezt.zhiye.com/"),
    _s("bosideng", "Bosideng / 波司登", "outdoor_brand", "https://www.bosideng.com/", notes="No collectable official portal; covered through job boards."),
    # Sports retail
    _s("topsports", "Topsports / 滔搏运动", "sports_retail", "https://topsports.zhiye.com/"),
    _s("pou_sheng", "Pou Sheng / 宝胜国际", "sports_retail", "https://pousheng.zhiye.com/"),
    # Sports internet and fitness
    _s("keep", "Keep", "sports_internet", "https://hr.keep.com/"),
    _s("hupu", "Hupu / 虎扑 (识货)", "sports_internet", "https://hupu.zhiye.com/"),
    _s("dongqiudi", "Dongqiudi / 懂球帝", "sports_internet", "https://iairnznqr8.jobs.feishu.cn/"),
    _s("lefit", "LeFit / 乐刻运动", "sports_internet", "https://leoao-inc.jobs.feishu.cn/"),
    _s("supermonkey", "Super Monkey / 超级猩猩", "sports_internet", "https://supermonkey.jobs.feishu.cn/"),
    _s("migu", "MIGU / 咪咕 (体育)", "sports_internet", "https://www.migu.cn/", scope="keyword"),
    # Internet and e-commerce platforms
    _s("alibaba", "Alibaba Group / 阿里巴巴 (淘宝天猫, 阿里国际, 饿了么...)", "internet_platform",
       "https://talent.alibaba.com/off-campus/position-list?lang=zh", scope="keyword"),
    _s("jd", "JD.com / 京东", "internet_platform", "https://zhaopin.jd.com/", scope="keyword"),
    _s("pdd", "PDD / 拼多多 (Temu)", "internet_platform", "https://careers.pddglobalhr.com/", scope="keyword"),
    _s("bytedance", "ByteDance / 字节跳动 (抖音电商)", "internet_platform",
       "https://jobs.bytedance.com/experienced/position", scope="keyword"),
    _s("dewu", "Dewu / 得物", "internet_platform", "https://poizon.jobs.feishu.cn/", scope="keyword"),
    _s("vipshop", "Vipshop / 唯品会", "internet_platform", "https://job.vip.com/", scope="keyword"),
    _s("kuaishou", "Kuaishou / 快手", "internet_platform", "https://zhaopin.kuaishou.cn/", scope="keyword"),
    _s("xiaohongshu", "Xiaohongshu / 小红书", "internet_platform", "https://job.xiaohongshu.com/social", scope="keyword"),
    _s("meituan", "Meituan / 美团", "internet_platform", "https://zhaopin.meituan.com/", scope="keyword"),
    _s("tencent", "Tencent / 腾讯", "internet_platform", "https://careers.tencent.com/", scope="keyword"),
    _s("netease", "NetEase / 网易 (严选)", "internet_platform", "https://hr.163.com/", scope="keyword"),
    _s("bilibili", "Bilibili / 哔哩哔哩", "internet_platform", "https://jobs.bilibili.com/social/positions", scope="keyword"),
    _s("shein", "SHEIN / 希音", "internet_platform", "https://careers.shein.com/", scope="keyword"),
    _s("xiaomi", "Xiaomi / 小米 (有品)", "internet_platform", "https://xiaomi.jobs.f.mioffice.cn/", scope="keyword"),
    _s("dingdong", "Dingdong / 叮咚买菜", "internet_platform", "https://ddmc.zhiye.com/", scope="keyword"),
    _s("trip_com", "Trip.com / 携程", "internet_platform", "https://careers.ctrip.com/", scope="keyword"),
    # Fintech and payments
    _s("ant_group", "Ant Group / 蚂蚁集团 (支付宝)", "fintech", "https://talent.antgroup.com/", scope="keyword"),
    _s("lianlian", "LianLian / 连连数字", "fintech", "https://app.mokahr.com/social-recruitment/yintong/45487", scope="keyword"),
    _s("shouqianba", "Shouqianba / 收钱吧", "fintech", "https://shouqianba.zhiye.com/", scope="keyword"),
    _s("huifu", "Huifu / 汇付天下", "fintech", "https://huifu.zhiye.com/", scope="keyword"),
    _s("lakala", "Lakala / 拉卡拉", "fintech", "https://www.lakala.com/", notes="No official careers portal; hires through BOSS直聘.", scope="keyword"),
    _s("chinaums", "China UMS / 银联商务", "fintech", "https://chinaums.zhiye.com/", scope="keyword"),
    # Job boards: catch companies without a usable career site
    _s("liepin", "Liepin / 猎聘 (job board)", "job_board", "https://www.liepin.com/", scope="keyword"),
    _s("zhaopin", "Zhaopin / 智联招聘 (job board)", "job_board", "https://www.zhaopin.com/", scope="keyword"),
    _s("job51", "51job / 前程无忧 (job board)", "job_board", "https://we.51job.com/", scope="keyword"),
    _s("boss", "BOSS Zhipin / BOSS直聘 (job board)", "job_board", "https://www.zhipin.com/", scope="keyword"),
    _s("linkedin", "LinkedIn (guest search)", "job_board", "https://www.linkedin.com/jobs/", scope="keyword"),
]

OFFICIAL_SOURCE_BY_ID: Dict[str, OfficialSourceSpec] = {
    source.source_id: source for source in OFFICIAL_SOURCE_REGISTRY
}


def get_official_source(source_id: str) -> OfficialSourceSpec:
    try:
        return OFFICIAL_SOURCE_BY_ID[source_id]
    except KeyError as exc:
        raise ValueError(f"Unknown official source: {source_id}") from exc


def source_category(source_name: str) -> str:
    spec = OFFICIAL_SOURCE_BY_ID.get(source_name.removeprefix("official_"))
    return spec.category if spec else ""
