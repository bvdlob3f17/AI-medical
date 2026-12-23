from __future__ import annotations


def test_map_mcp_tools_and_lbs_endpoints(client):
    tools = client.get("/api/lbs/tools").json()
    names = {t["name"] for t in tools["tools"]}
    assert {"maps_ip_location", "maps_geocode", "maps_reverse_geocode", "maps_around_hospitals"} <= names

    loc = client.get("/api/lbs/locate").json()
    assert loc["city"] and "lat" in loc and "lon" in loc

    hos = client.get("/api/lbs/hospitals", params={"city": "南昌市", "dept": "体检中心"}).json()
    assert hos["city"] == "南昌市"
    assert hos["total"] >= 1
    first = hos["hospitals"][0]
    assert first["is_simulated_dept"] is True
    assert "体检中心" in first["recommended_depts"]

    slots = client.get(
        "/api/lbs/hospital-slots",
        params={"hospital_id": first["id"], "hospital_name": first["name"], "dept": "体检中心"},
    ).json()
    assert len(slots["doctors"]) == 3
    doc = slots["doctors"][0]
    assert doc["id"].startswith("MD_") and doc["slots"]


def test_ant_afu_booking_workflow_and_miniprogram_handoff(client):
    # 1. 咨询体检挂什么科 -> 返回推荐科室卡片 meta
    s1 = client.post("/api/triage/sessions", json={"text": "体检挂什么科？", "city": "南昌市"}).json()
    sid = s1["session_id"]
    last_msg = s1["messages"][-1]
    assert last_msg["meta"]["recommended_depts"]
    assert last_msg["meta"]["recommended_depts"][0]["dept"] == "体检中心"

    # 2. 点击预约发送“体检中心挂号” -> 返回 AI 挂号 · 南昌市 卡片
    s2 = client.post(f"/api/triage/sessions/{sid}/messages", json={"text": "体检中心挂号", "city": "南昌市"}).json()
    book_msg = s2["messages"][-1]
    assert book_msg["meta"]["kind"] == "booking_hospitals"
    card = book_msg["meta"]["booking_card"]
    assert card["city"] == "南昌市" and card["target_dept"] == "体检中心" and len(card["hospitals"]) >= 1

    # 3. 历史会话列表包含该会话
    hist = client.get("/api/triage/sessions").json()
    assert any(i["session_id"] == sid for i in hist["items"])

    # 4. 签发微信小程序一次性安全票据并验证回调核销与防重放
    hosp = card["hospitals"][0]
    hoff = client.post(
        "/api/miniprogram/handoff",
        json={"session_id": sid, "hospital_id": hosp["id"], "hospital_name": hosp["name"], "dept_name": "体检中心"},
    ).json()
    assert hoff["ticket"].startswith("MPTK")
    assert "139" not in hoff["query"] and "张" not in hoff["query"]
    assert hoff["wx_navigate_params"]["appId"]

    cb = client.post(
        "/api/miniprogram/callback",
        json={"ticket": hoff["ticket"], "patient_name": "李明", "phone": "13812345678"},
    )
    assert cb.status_code == 200
    apt = cb.json()
    assert apt["appointment_id"].startswith("AP") and apt["channel"] == "miniprogram"

    # 重复核销同一 ticket 返回 409
    replay = client.post(
        "/api/miniprogram/callback",
        json={"ticket": hoff["ticket"], "patient_name": "李明", "phone": "13812345678"},
    )
    assert replay.status_code == 409

    # 5. 查询挂号记录并退号取消
    apts = client.get("/api/guidance/appointments", params={"session_id": sid}).json()
    assert any(a["appointment_id"] == apt["appointment_id"] and a["status"] == "booked" for a in apts["items"])

    cancel = client.delete(f"/api/guidance/appointments/{apt['appointment_id']}")
    assert cancel.status_code == 200 and cancel.json()["status"] == "cancelled"
    apts2 = client.get("/api/guidance/appointments", params={"session_id": sid}).json()
    assert any(a["appointment_id"] == apt["appointment_id"] and a["status"] == "cancelled" for a in apts2["items"])
