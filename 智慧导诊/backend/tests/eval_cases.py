"""分诊准确率批量评估脚本：python -m tests.eval_cases"""
from __future__ import annotations

# (主诉文本, 期望科室集合(任一即正确), 期望是否红标)
CASES = [
    ("发烧38.6度咳嗽三天有黄痰，不胸痛", {"呼吸内科"}, False),
    ("男，45岁，突发剧烈压榨性胸痛向左肩放射伴大汗淋漓", {"胸痛中心", "急诊科"}, True),
    ("女，30岁，上腹痛，反酸烧心，饭后胀", {"消化内科"}, False),
    ("反复拉肚子，肚子疼，还吐了，吃了不干净的东西", {"消化内科"}, False),
    ("右下腹痛，恶心，发烧，转移性右下腹痛", {"普通外科"}, False),
    ("头痛，恶心，畏光，反复发作的偏头痛", {"头痛门诊", "神经内科"}, False),
    ("腰痛伴腿麻，坐骨神经痛，弯腰加重", {"脊柱外科", "骨科"}, False),
    ("尿频尿急尿痛，小便疼", {"泌尿外科"}, False),
    ("女，28岁，白带异常，外阴瘙痒，白带发黄", {"妇科"}, False),
    ("女，26岁，月经没来，怀孕了，恶心想吐", {"产科"}, False),
    ("5岁孩子发烧，手心脚心起疹子，口腔溃疡", {"儿科"}, False),
    ("眼睛红，眼屎多，眼痒", {"眼科"}, False),
    ("嗓子疼，吞咽疼痛，发烧", {"耳鼻咽喉科"}, False),
    ("牙痛，冷热刺激牙疼，有蛀牙", {"牙体牙髓科", "口腔科"}, False),
    ("身上起风团，很痒，忽起忽消", {"皮肤科"}, False),
    ("情绪低落，失眠，什么都不想做，食欲不好", {"心理科", "精神科"}, False),
    ("口渴多饮，多尿，体重下降，乏力", {"内分泌科"}, False),
    ("突然说话不清，口角歪斜，一侧肢体无力", {"脑血管病科", "急诊科"}, True),
    ("鼻塞流鼻涕打喷嚏，嗓子有点疼", {"呼吸内科", "耳鼻咽喉科"}, False),
    ("关节痛，早晨手指僵硬，晨僵", {"风湿免疫科"}, False),
    ("乳房胀痛，经前加重", {"乳腺外科"}, False),
    ("男，70岁，夜尿增多，排尿困难，尿线细", {"泌尿外科"}, False),
    ("吃了海鲜后嘴唇肿，喉咙发紧，喘不过气", {"急诊科"}, True),
    ("大便带血，肛门疼，便后滴血", {"肛肠外科"}, False),
    ("心慌，心跳快，头晕", {"心血管内科", "心律失常科"}, False),
    ("女，55岁，潮热，失眠，月经紊乱，更年期", {"妇科内分泌科"}, False),
    ("想打狂犬疫苗，被狗咬了", {"急诊科"}, False),
    ("牙齿不齐想矫正", {"口腔正畸科"}, False),
    ("咳嗽咳痰，吸烟二十年，活动后气短", {"呼吸内科"}, False),
    ("体检，防癌筛查", {"体检中心"}, False),
]


def run(verbose: bool = True) -> float:
    from app.engine.nlp_extractor import extract_symptoms
    from app.engine.orchestrator import analyze

    ok = 0
    for text, exp, exp_rf in CASES:
        ex = extract_symptoms(text)
        r = analyze(ex.positives, ex.negatives, ex.age, ex.gender, "general", [], 0, force_finish=True)
        good = r["primary_dept"] in exp and (bool(r["red_flags"]) == exp_rf or (exp_rf and r["emergency"]))
        ok += good
        if verbose and not good:
            print("FAIL", text, "->", r["primary_dept"], [c["name"] for c in r["candidates"][:3]],
                  "rf", [h["id"] for h in r["red_flags"]], "pos", ex.positives, "neg", ex.negatives)
    acc = ok / len(CASES)
    if verbose:
        print(f"accuracy {ok}/{len(CASES)} = {acc:.2%}")
    return acc


if __name__ == "__main__":
    run()
