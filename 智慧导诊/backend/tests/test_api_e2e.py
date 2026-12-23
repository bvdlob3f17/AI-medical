def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_meta_and_knowledge(client):
    m = client.get("/api/knowledge/meta").json()
    assert m["counts"]["departments"] == 169
    assert client.get("/api/knowledge/departments").json()["total"] == 169
    assert client.get("/api/knowledge/departments", params={"hospital_type": "stomatology"}).json()["total"] < 169
    zones = client.get("/api/knowledge/body-parts").json()
    assert any(z["id"] == "chest" and z["symptoms"] for z in zones)
    d = client.get("/api/knowledge/diseases", params={"q": "肺炎"}).json()
    assert d["total"] >= 1
    detail = client.get(f"/api/knowledge/diseases/{d['items'][0]['id']}").json()
    assert detail["overview"] and detail["source"]
    assert client.get("/api/knowledge/diseases/nope").status_code == 404


def test_full_loop(client):
    before = client.get("/api/admin/stats").json()["totals"]
    r = client.post("/api/triage/sessions", json={"age": 35, "gender": "male", "hospital_type": "general",
                                                  "text": "发烧38.6度咳嗽三天有黄痰，不胸痛"})
    assert r.status_code == 200
    st = r.json()
    sid = st["session_id"]
    assert not st["emergency"]
    assert any(n["id"] == "chest_pain" for n in st["negatives"])
    guard = 0
    while st["state"] == "asking" and guard < 8:
        q = st["next_question"]
        assert q and q["gain"] > 0
        st = client.post(f"/api/triage/sessions/{sid}/answer", json={"symptom_id": q["symptom_id"], "answer": "no"}).json()
        guard += 1
    assert guard <= 5
    rep = client.post(f"/api/triage/sessions/{sid}/finish").json()
    assert rep["primary_dept"] in ("呼吸内科", "发热门诊")
    assert rep["record"]["chief_complaint"] and rep["education"]
    assert rep["level"] >= 3
    # 医生与预约
    docs = client.get("/api/guidance/doctors", params={"session_id": sid}).json()["items"]
    assert docs and docs[0]["slots"]
    doc = next(d for d in docs if d["remaining_slots"] > 0)
    slot = next(s for s in doc["slots"] if s["remaining"] > 0)["slot"]
    bad = client.post("/api/guidance/appointments", json={"doctor_id": doc["id"], "patient_name": "测试", "phone": "123",
                                                          "slot": slot})
    assert bad.status_code == 422
    ap = client.post("/api/guidance/appointments", json={"session_id": sid, "doctor_id": doc["id"],
                                                         "patient_name": "测试", "phone": "13900001111", "slot": slot})
    assert ap.status_code == 200 and ap.json()["appointment_id"].startswith("AP")
    # HIS
    assert client.post(f"/api/triage/sessions/{sid}/his-sync").json()["his_status"] == "synced"
    q = client.get("/api/admin/his/queue").json()["items"]
    assert any(i["session_id"] == sid for i in q)
    assert client.post(f"/api/admin/his/{sid}/accept").json()["status"] == "accepted"
    # 大屏
    after = client.get("/api/admin/stats").json()["totals"]
    assert after["sessions"] == before["sessions"] + 1
    assert after["appointments"] == before["appointments"] + 1
    # 分级
    assert rep["referral"]["recommended_tier"] in ("community", "secondary")
    assert len(client.get("/api/guidance/hospitals").json()["items"]) == 16


def test_emergency_flow(client):
    st = client.post("/api/triage/sessions", json={"hospital_type": "general",
                                                   "text": "突发剧烈压榨性胸痛向左肩放射伴大汗淋漓"}).json()
    assert st["emergency"] and st["level"] == 1 and st["state"] == "emergency"
    assert st["red_flags"] and "120" in st["red_flags"][0]["advice"]
    assert st["next_question"] is None
    rep = client.get(f"/api/triage/sessions/{st['session_id']}/report").json()
    assert rep["emergency"] and rep["referral"]["recommended_tier"] == "tertiary"


def test_body_map_symptom_entry(client):
    st = client.post("/api/triage/sessions", json={"symptoms": ["chest_pain", "cough", "fever"]}).json()
    assert len(st["positives"]) == 3


def test_need_info_and_errors(client):
    st = client.post("/api/triage/sessions", json={}).json()
    assert st["state"] == "need_info"
    assert client.post(f"/api/triage/sessions/{st['session_id']}/finish").status_code == 400
    assert client.get("/api/triage/sessions/none").status_code == 404
    assert client.post("/api/triage/sessions", json={"symptoms": ["xx"]}).status_code == 400
    assert client.post("/api/triage/sessions", json={"hospital_type": "zzz"}).status_code == 400


def test_overbooking_blocked(client):
    st = client.post("/api/triage/sessions", json={"text": "尿频尿急尿痛"}).json()
    sid = st["session_id"]
    client.post(f"/api/triage/sessions/{sid}/finish")
    doc = client.get("/api/guidance/doctors", params={"dept": "泌尿外科"}).json()["items"][0]
    slot = doc["slots"][0]["slot"]
    cap = doc["slots"][0]["remaining"]
    codes = [client.post("/api/guidance/appointments", json={"doctor_id": doc["id"], "patient_name": "甲", "phone": "13700000000",
                                                             "slot": slot}).status_code for _ in range(cap + 1)]
    assert codes[-1] == 409 and all(c == 200 for c in codes[:-1])


def test_llm_settings_never_return_key(client):
    client.put("/api/admin/settings/llm", json={"api_base": "http://127.0.0.1:1/v1", "api_key": "sk-secret", "model": "m"})
    g = client.get("/api/admin/settings/llm").json()
    assert g["has_key"] and "sk-secret" not in str(g)
    # LLM 不可用时自动降级且不影响导诊
    st = client.post("/api/triage/sessions", json={"text": "鼻塞流鼻涕打喷嚏"}).json()
    rep = client.post(f"/api/triage/sessions/{st['session_id']}/finish").json()
    assert rep["engine"] == "builtin" and rep["summary"]
    client.put("/api/admin/settings/llm", json={"api_base": "", "api_key": "", "model": ""})
