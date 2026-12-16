import re
from enum import Enum


class LocationCategory(str, Enum):
    CONFIRMED_SHANGHAI = "confirmed_shanghai"
    CONFIRMED_YANGTZE_DELTA = "confirmed_yangtze_delta"
    CONFIRMED_MAINLAND = "confirmed_mainland"
    UNCLASSIFIED = "unclassified"
    EXCLUDED = "excluded"


# Ingestion keeps every category except EXCLUDED; ranking uses this order.
LOCATION_PRIORITY = {
    LocationCategory.CONFIRMED_SHANGHAI: 0,
    LocationCategory.CONFIRMED_YANGTZE_DELTA: 1,
    LocationCategory.CONFIRMED_MAINLAND: 2,
    LocationCategory.UNCLASSIFIED: 3,
}


def country_for_category(
    category: LocationCategory, default: str = "China", location: str = ""
) -> str:
    return default


SHANGHAI_DIRECT_MARKERS = {
    "shanghai",
    "上海",
}
SHANGHAI_DISTRICT_MARKERS = {
    "pudong", "浦东", "xuhui", "徐汇", "minhang", "闵行", "jing'an", "静安", "huangpu", "黄浦",
    "changning", "长宁", "hongkou", "虹口", "yangpu", "杨浦", "baoshan", "宝山",
    "jiading", "嘉定", "songjiang", "松江", "qingpu", "青浦", "fengxian", "奉贤", "chongming", "崇明",
    "lingang", "临港", "zhangjiang", "张江", "虹桥",
}
# Jiangsu and Zhejiang outside Shanghai.
YANGTZE_DELTA_MARKERS = {
    "jiangsu", "江苏", "suzhou", "苏州", "kunshan", "昆山", "taicang", "太仓", "nanjing", "南京",
    "wuxi", "无锡", "changzhou", "常州", "nantong", "南通", "zhejiang", "浙江", "hangzhou", "杭州",
    "ningbo", "宁波", "jiaxing", "嘉兴", "shaoxing", "绍兴", "huzhou", "湖州", "wenzhou", "温州",
    "zhoushan", "舟山", "xuzhou", "徐州", "yangzhou", "扬州", "zhenjiang", "镇江", "yancheng", "盐城",
    "huai'an", "huaian", "淮安", "lianyungang", "连云港", "suqian", "宿迁", "泰州", "jinhua", "金华",
    "yiwu", "义乌", "台州", "quzhou", "衢州", "lishui", "丽水", "常熟", "张家港", "江阴", "宜兴",
    "余杭", "萧山", "滨江", "慈溪", "余姚", "海宁", "桐乡", "诸暨", "德清",
}
# Mainland provinces and cities beyond Shanghai, Jiangsu and Zhejiang. Chinese
# portals often list smaller cities (晋江 for Anta/Xtep/361, 莆田, 东莞), so any
# Chinese place text without an excluded marker also counts as mainland.
MAINLAND_MARKERS = {
    "beijing", "北京", "shenzhen", "深圳", "guangzhou", "广州", "chengdu", "成都", "chongqing", "重庆",
    "wuhan", "武汉", "xi'an", "xian", "西安", "tianjin", "天津", "hefei", "合肥", "xiamen", "厦门",
    "fuzhou", "福州", "quanzhou", "泉州", "jinjiang", "晋江", "putian", "莆田", "dalian", "大连",
    "shenyang", "沈阳", "qingdao", "青岛", "jinan", "济南", "zhengzhou", "郑州", "changsha", "长沙",
    "zhuhai", "珠海", "dongguan", "东莞", "foshan", "佛山", "kunming", "昆明", "nanchang", "南昌",
    "harbin", "哈尔滨", "changchun", "长春", "shijiazhuang", "石家庄", "taiyuan", "太原",
    "nanning", "南宁", "guiyang", "贵阳", "lanzhou", "兰州", "urumqi", "乌鲁木齐", "haikou", "海口",
    "sanya", "三亚", "hohhot", "呼和浩特", "yinchuan", "银川", "xining", "西宁", "lhasa", "拉萨",
    "huizhou", "惠州", "zhongshan", "中山", "wuhu", "芜湖", "yantai", "烟台", "weifang", "潍坊",
    "luoyang", "洛阳", "langfang", "廊坊", "baoding", "保定", "tangshan", "唐山", "xiangyang", "襄阳",
    "guangdong", "广东", "fujian", "福建", "sichuan", "四川", "hubei", "湖北", "hunan", "湖南",
    "anhui", "安徽", "shandong", "山东", "henan", "河南", "hebei", "河北", "liaoning", "辽宁",
    "jilin", "吉林", "heilongjiang", "黑龙江", "shaanxi", "陕西", "shanxi", "山西", "jiangxi", "江西",
    "guangxi", "广西", "yunnan", "云南", "guizhou", "贵州", "hainan", "海南", "gansu", "甘肃",
    "qinghai", "青海", "ningxia", "宁夏", "xinjiang", "新疆", "inner mongolia", "内蒙古", "tibet", "西藏",
    "雄安",
}
BROAD_CHINA_MARKERS = (
    "中国大陆", "中国内地", "中国", "全国", "大中华", "大陆", "内地", "远程", "不限", "多地", "多城市",
)
# Outside mainland China: Hong Kong, Macau, Taiwan and abroad.
EXCLUDED_MARKERS = {
    "hong kong", "hongkong", "kowloon", "香港", "九龙", "macau", "macao", "澳门", "taiwan", "台湾",
    "臺灣", "taipei", "台北", "臺北", "新竹", "hsinchu", "singapore", "新加坡", "malaysia", "马来西亚",
    "吉隆坡", "kuala lumpur", "japan", "日本", "东京", "tokyo", "korea", "韩国", "首尔", "seoul",
    "united states", "usa", "美国", "canada", "加拿大", "united kingdom", "英国", "london", "伦敦",
    "germany", "德国", "france", "法国", "paris", "巴黎", "netherlands", "荷兰", "amsterdam",
    "switzerland", "瑞士", "australia", "澳大利亚", "india", "印度", "indonesia", "印尼", "印度尼西亚",
    "thailand", "泰国", "vietnam", "越南", "philippines", "菲律宾", "brazil", "巴西", "mexico", "墨西哥",
    "dubai", "迪拜", "saudi", "沙特", "uae", "阿联酋", "turkey", "土耳其", "russia", "俄罗斯",
    "spain", "西班牙", "italy", "意大利", "portugal", "葡萄牙", "sweden", "瑞典", "norway", "挪威",
    "finland", "芬兰", "denmark", "丹麦", "belgium", "比利时", "ireland", "爱尔兰", "poland", "波兰",
    "new zealand", "新西兰", "pakistan", "巴基斯坦", "egypt", "埃及", "nigeria", "south africa",
    "海外", "overseas", "europe", "欧洲", "north america", "北美", "latin america", "拉美", "中东",
    "middle east", "东南亚", "southeast asia", "portland", "波特兰", "boston", "波士顿", "herzogenaurach",
    "new york", "纽约", "los angeles", "洛杉矶", "san francisco", "seattle", "西雅图",
    # Chinese portals write overseas cities in Chinese; unlisted Chinese text
    # would otherwise count as mainland.
    "槟城", "八打灵再也", "马六甲", "怡保", "古晋", "雅加达", "曼谷", "河内", "胡志明", "岘港",
    "马尼拉", "宿务", "大阪", "班加罗尔", "孟买", "海得拉巴", "悉尼", "墨尔本", "旧金山", "都柏林",
    "苏黎世", "巴塞尔", "雷德蒙德", "柏林", "慕尼黑", "米兰", "圣保罗", "利雅得", "伊斯坦布尔",
}
_EXCLUDED_CODES = re.compile(r"\b(hkg|twn|mac|sgp|mys|usa|jpn|kor|gbr|deu)\b")
_CJK = re.compile(r"[\u3400-\u9fff]")


def _clean(location: str) -> str:
    return " ".join((location or "").lower().split())


def _contains(text: str, markers) -> bool:
    return any(marker in text for marker in markers)


def classify_location_listing(location: str) -> LocationCategory:
    """One place (no multi-city separators)."""
    normalized = _clean(location)
    if not normalized or normalized in {"unknown", "n/a", "-"}:
        return LocationCategory.UNCLASSIFIED
    # Chongqing's 九龙坡 district contains Kowloon's Chinese name; 香港中路 is a Qingdao street.
    text = normalized.replace("九龙坡", "").replace("香港中路", "").replace("香港路", "")
    if _contains(text, SHANGHAI_DIRECT_MARKERS):
        return LocationCategory.CONFIRMED_SHANGHAI
    if _contains(text, YANGTZE_DELTA_MARKERS):
        return LocationCategory.CONFIRMED_YANGTZE_DELTA
    if _contains(text, MAINLAND_MARKERS):
        return LocationCategory.CONFIRMED_MAINLAND
    if _contains(text, EXCLUDED_MARKERS) or _EXCLUDED_CODES.search(text):
        return LocationCategory.EXCLUDED
    if _contains(text, SHANGHAI_DISTRICT_MARKERS):
        return LocationCategory.CONFIRMED_SHANGHAI
    if _is_broad_china_only(text):
        return LocationCategory.UNCLASSIFIED
    if _CJK.search(text):
        return LocationCategory.CONFIRMED_MAINLAND
    return LocationCategory.EXCLUDED


_LISTING_SPLIT = re.compile(r"[/、;；|\\]+")


def classify_official_location(location: str) -> LocationCategory:
    """The best category across a multi-city listing, so "Hong Kong / Shanghai"
    is a Shanghai job and "Beijing / Hangzhou" a Jiangsu/Zhejiang one."""
    parts = [part for part in _LISTING_SPLIT.split(location or "") if part.strip()] or [location]
    categories = [classify_location_listing(part) for part in parts]
    eligible = [category for category in categories if category != LocationCategory.EXCLUDED]
    if not eligible:
        return LocationCategory.EXCLUDED
    return min(eligible, key=lambda category: LOCATION_PRIORITY[category])


def is_mainland_location(location: str) -> bool:
    return classify_official_location(location) != LocationCategory.EXCLUDED


def _is_broad_china_only(normalized: str) -> bool:
    chinese_remainder = normalized
    for marker in BROAD_CHINA_MARKERS:
        chinese_remainder = chinese_remainder.replace(marker, "")
    if normalized != chinese_remainder and not re.sub(
        r"[\s/|,，;；:：()（）\-]+", "", chinese_remainder
    ):
        return True
    words = set(re.findall(r"[a-z]+", normalized))
    broad_words = {"china", "mainland", "greater", "prc", "remote", "cn", "chn", "nationwide", "multiple", "locations"}
    return bool(words) and words.issubset(broad_words)
