"""启动时写入脱敏演示数据，使运营大屏与 HIS 工作站首次打开即有内容。"""
from __future__ import annotations

import datetime as dt
import random

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db.models import Appointment, TriageReport, TriageSession
from .engine import session_service as svc
from .knowledge.hospitals import get_doctors

DEMO_COMPLAINTS = [
    ("发烧38.6度咳嗽三天有黄痰，不胸痛", 35, "male"), ("上腹痛反酸烧心，饭后胀", 41, "female"),
    ("尿频尿急尿痛两天", 29, "female"), ("头痛恶心，怕光，反复发作", 33, "female"),
    ("腰痛伴腿麻，弯腰加重", 48, "male"), ("鼻塞流鼻涕打喷嚏，嗓子疼", 24, "male"),
    ("牙痛，冷热刺激牙疼，有蛀牙", 31, "female"), ("失眠，情绪低落，没胃口", 37, "female"),
    ("突发剧烈压榨性胸痛向左肩放射伴大汗淋漓", 58, "male"), ("突然说话不清，口角歪斜，一侧肢体无力", 72, "male"),
    ("拉肚子，肚子疼，恶心", 26, "male"), ("身上起风团，很痒", 22, "female"),
    ("关节痛，早晨手指僵硬", 52, "female"), ("眼睛红，眼屎多，眼痒", 8, "male"),
    ("宝宝发烧，咳嗽，流鼻涕", 3, "female"), ("口渴多饮，多尿，体重下降", 55, "male"),
    ("心慌，心跳快，头晕", 44, "female"), ("月经不调，闭经三个月", 27, "female"),
    ("嗓子疼，吞咽疼痛，发烧", 19, "male"), ("咳嗽咳痰，吸烟二十年，活动后气短", 63, "male"),
    ("体检，防癌筛查", 46, "female"), ("白带异常，外阴瘙痒", 30, "female"),
    ("右下腹痛，恶心，发烧", 21, "male"), ("手麻，颈肩痛，头晕", 50, "female"),
]


async def seed_demo(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(TriageSession)):
        return
    rng = random.Random(7)
    docs = get_doctors()
    now = dt.datetime.now()
    n = 0
    for rep in range(3):
        for text, age, gender in DEMO_COMPLAINTS:
            when = now - dt.timedelta(days=rng.randint(0, 6), hours=rng.randint(0, 20), minutes=rng.randint(0, 59))
            s = svc.new_session(db, age, gender, "general", demo=True, created_at=when)
            svc.ingest_text(db, s, text)
            res = svc.run_analysis(s, force_finish=True)
            s.state, s.level, s.emergency = res["state"], res["level"], res["emergency"]
            s.rounds = rng.randint(1, 4)
            payload = await svc.build_report(db, s, res)
            row = db.get(TriageReport, s.id)
            row.created_at = when
            roll = rng.random()
            row.his_status = "accepted" if roll < 0.35 else ("synced" if roll < 0.7 else "none")
            if rng.random() < 0.45 and not res["emergency"]:
                cand = [d for d in docs if d["dept"] == res["primary_dept"]] or docs[:1]
                doc = rng.choice(cand)
                db.add(Appointment(id=f"APDEMO{n:05d}", session_id=s.id, doctor_id=doc["id"], patient_name="演示患者",
                                   phone="13800000000", slot=f"{(now.date() + dt.timedelta(days=1)).isoformat()}-AM",
                                   fee=doc["fee"], created_at=when))
                n += 1
    db.commit()
