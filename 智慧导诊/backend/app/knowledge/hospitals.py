"""16 家区域四级分级诊疗医疗机构（演示数据）与专家医生档案生成。"""
from __future__ import annotations

import random

from .departments import DEPARTMENTS, DEPT_BY_ID, HOSPITAL_TYPES, dept_available

TIER_META = {
    "community": {"label": "基层医疗机构（社区）", "order": 1, "note": "基层首诊：常见病、多发病、慢性病管理与康复"},
    "secondary": {"label": "二级医院", "order": 2, "note": "区域诊疗中心：常见病疑难病初步诊治、急慢分治"},
    "tertiary": {"label": "三级综合医院", "order": 3, "note": "急危重症、疑难复杂疾病诊治"},
    "specialty": {"label": "三级专科医院", "order": 4, "note": "专科疑难重症诊治（肿瘤、心血管、精神、妇幼等）"},
}

# id, name, tier, 医院类型, 等级描述, 距离km, 地址
_HOSPITALS = [
    ("H01", "阳光社区卫生服务中心", "community", "general", "基层医疗机构", 0.8, "阳光路 12 号"),
    ("H02", "康宁社区卫生服务中心", "community", "general", "基层医疗机构", 1.5, "康宁街 66 号"),
    ("H03", "和平街道卫生服务站", "community", "general", "基层医疗机构", 2.1, "和平街 8 号"),
    ("H04", "市第二人民医院", "secondary", "general", "二级甲等综合医院", 3.4, "解放路 105 号"),
    ("H05", "区中心医院", "secondary", "general", "二级甲等综合医院", 4.6, "中山大道 220 号"),
    ("H06", "市中医医院", "secondary", "tcm", "二级甲等中医医院", 5.2, "文化路 31 号"),
    ("H07", "市妇幼保健院", "secondary", "maternal_child", "二级甲等妇幼保健院", 5.8, "育才路 18 号"),
    ("H08", "省人民医院", "tertiary", "general", "三级甲等综合医院", 7.5, "东风路 1 号"),
    ("H09", "市第一人民医院", "tertiary", "general", "三级甲等综合医院", 8.1, "人民路 58 号"),
    ("H10", "医科大学附属第一医院", "tertiary", "general", "三级甲等综合医院（教学）", 9.6, "学院路 300 号"),
    ("H11", "省肿瘤医院", "specialty", "tumor", "三级甲等肿瘤专科医院", 10.2, "花园路 88 号"),
    ("H12", "市口腔医院", "specialty", "stomatology", "三级甲等口腔专科医院", 6.3, "新华路 45 号"),
    ("H13", "心血管病医院", "specialty", "cardiovascular", "三级甲等心血管专科医院", 11.0, "长江路 9 号"),
    ("H14", "精神卫生中心", "specialty", "psychiatric", "三级甲等精神专科医院", 12.4, "宁静路 5 号"),
    ("H15", "儿童医院", "specialty", "maternal_child", "三级甲等儿童专科医院", 8.9, "童心路 2 号"),
    ("H16", "眼耳鼻喉专科医院", "specialty", "eye_ent", "三级甲等眼耳鼻喉专科医院", 7.2, "明光路 77 号"),
]

HOSPITALS: list[dict] = [
    {"id": h[0], "name": h[1], "tier": h[2], "type": h[3], "grade": h[4], "distance_km": h[5], "address": h[6]}
    for h in _HOSPITALS
]
HOSPITAL_BY_ID = {h["id"]: h for h in HOSPITALS}


def hospital_has_dept(h: dict, dept_id: str) -> bool:
    return dept_available(dept_id, h["type"])


# ---------------------------------------------------------------- 医生
_SURNAMES = list("王李张刘陈杨黄赵周吴徐孙马朱胡郭何林高罗郑梁谢宋唐许韩冯邓曹彭曾萧田董")
_GIVEN = ["建国", "文华", "志强", "明辉", "晓东", "海燕", "秀英", "伟", "静", "磊", "敏", "婷", "浩然", "子轩", "雅琴",
          "国梁", "丽华", "春生", "立新", "思远", "云峰", "嘉怡", "德明", "红梅", "永强", "玉兰", "冬梅", "俊杰"]
_TITLES = [("主任医师", 1.0), ("副主任医师", 0.8), ("主治医师", 0.6)]


def _build_doctors() -> list[dict]:
    from .diseases import DISEASES  # 延迟导入避免循环

    rng = random.Random(20240901)
    by_dept: dict[str, list[dict]] = {}
    for d in DISEASES.values():
        by_dept.setdefault(d["dept"], []).append(d)

    docs: list[dict] = []
    idx = 1
    for dept in DEPARTMENTS:
        dept_id = dept["id"]
        if dept["category"] == "医技其他" and dept_id not in by_dept:
            continue
        n = 1 + (1 if dept_id in by_dept else 0) + (1 if len(by_dept.get(dept_id, [])) >= 4 else 0)
        n = min(n, 3)
        hosps = [h for h in HOSPITALS if hospital_has_dept(h, dept_id)]
        spec_pool = [x["name"] for x in by_dept.get(dept_id, [])]
        for k in range(n):
            title, tscore = _TITLES[k % 3] if n > 1 else _TITLES[1]
            name = rng.choice(_SURNAMES) + rng.choice(_GIVEN)
            hosp = hosps[(idx + k) % len(hosps)]
            specs = spec_pool[k::n] or spec_pool[:3] or [dept_id + "常见病、多发病"]
            docs.append({
                "id": f"DR{idx:03d}",
                "name": name,
                "title": title,
                "title_score": tscore,
                "dept": dept_id,
                "hospital_id": hosp["id"],
                "specialties": specs[:4],
                "intro": f"{hosp['name']}{dept_id}{title}，擅长{('、'.join(specs[:3]))}的诊治。（演示数据）",
                "capacity": 4 + rng.randint(0, 4),
                "fee": {"主任医师": 80, "副主任医师": 50, "主治医师": 25}[title],
            })
            idx += 1
    return docs


DOCTORS: list[dict] = []


def get_doctors() -> list[dict]:
    if not DOCTORS:
        DOCTORS.extend(_build_doctors())
    return DOCTORS
