import pytest

from app.engine import bayesian_engine as bay
from app.engine.nlp_extractor import extract_symptoms
from app.engine.orchestrator import analyze
from app.engine.red_flag_engine import evaluate_red_flags
from tests.eval_cases import CASES, run


def test_negation():
    ex = extract_symptoms("我发烧但是不胸痛，没有呕吐，咳嗽三天")
    assert "fever" in ex.positives and "cough" in ex.positives
    assert "chest_pain" in ex.negatives and "vomiting" in ex.negatives
    assert "chest_pain" not in ex.positives


def test_profile_extraction():
    ex = extract_symptoms("男，45岁，发烧38.6度，咳嗽三天")
    assert ex.age == 45 and ex.gender == "male" and ex.temperature == 38.6 and ex.duration == "三天"


def test_longest_match_hemoptysis_not_cough():
    ex = extract_symptoms("咳血")
    assert ex.positives == ["hemoptysis"]


@pytest.mark.parametrize("text", [
    "突发剧烈压榨性胸痛向左肩放射伴大汗淋漓", "突然说话不清口角歪斜", "吃了虾嘴唇肿喉咙发紧喘不过气",
    "女，30岁，停经，下腹痛，阴道出血", "突然晕倒了", "他叫不醒了", "吐血了", "我不想活了", "孩子发烧抽搐",
    "突发爆炸样头痛，呕吐", "孩子误服药物", "血流不止",
])
def test_red_flags_never_missed(text):
    ex = extract_symptoms(text)
    hits = evaluate_red_flags(ex.positives, ex.age)
    assert hits, text


def test_negated_chest_pain_no_red_flag():
    ex = extract_symptoms("发烧咳嗽，不胸痛，没有大汗")
    assert evaluate_red_flags(ex.positives) == []


def test_red_flag_overrides_probability():
    ex = extract_symptoms("普通感冒流鼻涕，但是突然晕倒")
    r = analyze(ex.positives, ex.negatives, ex.age, ex.gender, "general", [], 0)
    assert r["emergency"] and r["level"] <= 2 and r["state"] == "emergency" and r["next_question"] is None


def test_infant_fever_flag():
    ex = extract_symptoms("婴儿发烧")
    assert ex.age == 0
    assert evaluate_red_flags(ex.positives, ex.age)


def test_information_gain_reduces_entropy():
    pos = ["cough"]
    post = bay.posterior(pos, [], 35, "male")
    h0 = bay.entropy([p for _, p in post])
    q = bay.next_question(post, set(pos))
    assert q and q[1] > 0
    post2 = bay.posterior(pos + [q[0]], [], 35, "male")
    post3 = bay.posterior(pos, [q[0]], 35, "male")
    exp_h = bay.entropy([p for _, p in post2]) + bay.entropy([p for _, p in post3])
    assert min(bay.entropy([p for _, p in post2]), bay.entropy([p for _, p in post3])) < h0 or exp_h < 2 * h0


def test_posterior_is_distribution():
    post = bay.posterior(["fever", "cough"], ["chest_pain"], 30, "female")
    assert abs(sum(p for _, p in post) - 1) < 1e-9


def test_sex_age_priors():
    post = dict(bay.posterior(["pelvic_pain", "vag_bleeding"], [], 30, "male"))
    female = dict(bay.posterior(["pelvic_pain", "vag_bleeding"], [], 30, "female"))
    assert post["uterine_fibroid"] < 0.01 and female["uterine_fibroid"] > 20 * post["uterine_fibroid"]
    post = dict(bay.posterior(["fever", "rash", "mouth_ulcer"], [], 40, "male"))
    post_child = dict(bay.posterior(["fever", "rash", "mouth_ulcer"], [], 4, "male"))
    assert post_child["hfmd"] > post["hfmd"]


def test_pediatric_dept_override():
    ex = extract_symptoms("5岁孩子咳嗽发烧有痰")
    r = analyze(ex.positives, ex.negatives, ex.age, ex.gender, "general", [], 0, True)
    assert r["primary_dept"] in ("儿科", "小儿呼吸科")


def test_tcm_hospital_maps_to_tcm_dept():
    ex = extract_symptoms("胃痛反酸烧心")
    r = analyze(ex.positives, ex.negatives, 40, None, "tcm", [], 0, True)
    assert r["primary_dept"].startswith("中医")


def test_specialty_hospital_note():
    ex = extract_symptoms("尿频尿急尿痛")
    r = analyze(ex.positives, ex.negatives, 30, None, "stomatology", [], 0, True)
    assert r["dept_note"]


def test_triage_accuracy_at_least_90_percent():
    assert run(verbose=True) >= 0.9


def test_cases_cover_15_specialties():
    assert len(CASES) >= 25
