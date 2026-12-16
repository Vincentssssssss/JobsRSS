from app.core.config import Settings
from app.matching.scorer import score_job


def test_merchant_recruitment_director_outscores_engineering():
    director = score_job("招商运营总监", "", "上海")
    engineer = score_job("Java开发工程师", "", "上海")
    assert director > engineer
    assert engineer <= 15


def test_profile_roles_reach_the_llm_threshold():
    min_rule_score = Settings(_env_file=None).llm_min_rule_score
    for title, location in [
        ("招商运营总监", "上海"),
        ("运动鞋服品类负责人", "杭州"),
        ("Senior Manager, Digital Commerce", "Shanghai, China"),
        ("采销经理-运动户外", "北京"),
        ("渠道总监（经销商管理）", "晋江"),
    ]:
        assert score_job(title, "", location) >= min_rule_score, title


def test_core_roles_outscore_adjacent_roles():
    core = score_job("品类运营经理", "", "上海")
    adjacent = score_job("市场经理", "", "上海")
    assert core > adjacent > 0


def test_seniority_adds_to_the_score():
    assert score_job("招商总监", "", "上海") > score_job("招商经理", "", "上海") > score_job("招商专员", "", "上海")


def test_early_career_roles_score_zero():
    assert score_job("电商运营实习生", "", "上海") == 0
    assert score_job("招商运营（实习）", "", "上海") == 0
    assert score_job("E-commerce Intern", "", "Shanghai") == 0


def test_shanghai_beats_jiangsu_zhejiang_beats_other_mainland():
    title = "电商运营总监"
    shanghai = score_job(title, "", "上海")
    hangzhou = score_job(title, "", "杭州")
    beijing = score_job(title, "", "北京")
    assert shanghai > hangzhou > beijing
    assert shanghai - hangzhou == 5
    assert score_job(title, "", "全国") == beijing
    assert score_job(title, "", "Hong Kong") < beijing


def test_sports_category_earns_the_industry_bonus():
    plain = score_job("电商运营总监", "", "上海")
    assert score_job("电商运营总监", "", "上海", category="sports_brand") == plain + 10
    assert score_job("电商运营总监", "", "上海", category="outdoor_brand") == plain + 10
    assert score_job("电商运营总监", "", "上海", category="internet_platform") == plain


def test_sports_words_in_the_description_earn_the_bonus_once():
    plain = score_job("电商运营总监", "", "上海")
    assert score_job("电商运营总监", "负责运动鞋服品类", "上海") == plain + 10
    assert score_job("电商运营总监", "负责运动鞋服品类", "上海", category="sports_brand") == plain + 10


def test_scores_stay_between_0_and_100():
    for title, category in [
        ("运动品牌电商招商总监负责人", "sports_brand"),
        ("", None),
        ("司机", None),
    ]:
        assert 0 <= score_job(title, "运动 sports 户外", "上海", category=category) <= 100
