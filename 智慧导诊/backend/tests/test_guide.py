from sqlalchemy import func, select

from app.db.database import SessionLocal
from app.db.models import TriageSession
from app.engine import session_service

GUIDE = "/api/triage/guide"
LINK = "/api/triage/handoffs"
SESSIONS = "/api/triage/sessions"


def total():
    with SessionLocal() as db:
        return db.scalar(select(func.count()).select_from(TriageSession))


def test_preview_stateless_and_consent_boundary(client, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("快速选科不应启动模型、地图和报告")

    monkeypatch.setattr(session_service, "process_pipeline", forbidden)
    monkeypatch.setattr(session_service, "build_report", forbidden)
    before = total()
    data = {"text": "咳嗽应该挂什么科", "answers": []}
    for _ in range(2):
        response = client.post(GUIDE, json=data).json()
        assert response["department"] == "呼吸内科"
        assert response["question"] and not response["emergency"]
        assert "candidates" not in response
        data["answers"].append(
            {"symptom_id": response["question"]["symptom_id"], "answer": "unknown"}
        )
    result = client.post(GUIDE, json=data).json()
    assert result["question"] is None
    assert total() == before
    headers = {"Idempotency-Key": "a" * 64}
    sid = client.post(LINK, json=data, headers=headers).json()["session_id"]
    assert client.post(LINK, json=data, headers=headers).json()["session_id"] == sid
    assert total() == before + 1
    assert client.post(LINK, json={"text": "体检"}, headers=headers).status_code == 409
    chat = client.get(SESSIONS + "/" + sid).json()
    assert chat["rounds"] == 2 and chat["primary_dept"] == result["department"]
    assert (
        chat["messages"][-1]["meta"]["recommended_depts"][0]["dept"]
        == result["department"]
    )
    assert sid not in client.get(SESSIONS).text


def test_preview_safety_and_validation(client):
    assert not client.post(GUIDE, json={"text": "请帮我选科"}).json()["department"]
    assert (
        client.post(GUIDE, json={"text": "体检挂什么科"}).json()["department"]
        == "体检中心"
    )
    for body in [
        {"text": " "},
        {"text": "咳嗽", "frames": ["a"]},
        {"text": "咳嗽", "city": "南昌市"},
    ]:
        assert client.post(GUIDE, json=body).status_code == 422
    assert (
        client.post(
            GUIDE,
            json={
                "text": "咳嗽",
                "answers": [{"symptom_id": "unknown", "answer": "yes"}],
            },
        ).status_code
        == 409
    )
    red = {"text": "晕厥"}
    preview = client.post(GUIDE, json=red).json()
    assert (
        preview["emergency"] and not preview["department"] and not preview["question"]
    )
    assert (
        client.post(LINK, json=red, headers={"Idempotency-Key": "b" * 64}).status_code
        == 409
    )
    assert client.post(LINK, json=red).status_code == 422


def test_continuation_booking_offline(client):
    result = client.post(
        LINK, json={"text": "咳嗽三天"}, headers={"Idempotency-Key": "c" * 64}
    )
    sid = result.json()["session_id"]
    booked = client.post(
        SESSIONS + "/" + sid + "/messages",
        json={"text": "呼吸内科挂号", "city": "南昌市"},
    )
    assert booked.status_code == 200
    card = booked.json()["messages"][-1]["meta"]["booking_card"]
    assert card["city"] == "南昌市" and card["target_dept"] == "呼吸内科"
    assert card["hospitals"]


def test_direct_and_handoff_followup_stay_local(client, monkeypatch):
    def forbidden(*args, **kw):
        raise AssertionError("快捷选科不得调用外部模型")

    monkeypatch.setattr(session_service, "process_pipeline", forbidden)
    data = {"text": "咳嗽应该挂什么科"}
    for sid in (
        client.post(SESSIONS, json=data).json()["session_id"],
        client.post(LINK, json=data, headers={"Idempotency-Key": "d" * 64}).json()[
            "session_id"
        ],
    ):
        path = SESSIONS + "/" + sid
        first = client.get(path).json()
        assert first["primary_dept"] == "呼吸内科"
        reply = {"symptom_id": first["next_question"]["symptom_id"], "answer": "no"}
        second = client.post(path + "/answer", json=reply).json()
        assert (
            second["rounds"] == 1
            and second["negatives"][0]["id"] == reply["symptom_id"]
        )
        assert client.post(path + "/answer", json=reply).status_code == 409


def test_hospital_lookup_preserves_questions_and_department(client):
    sid = client.post(
        LINK, json={"text": "咳嗽三天"}, headers={"Idempotency-Key": "e" * 64}
    ).json()["session_id"]
    path = SESSIONS + "/" + sid
    question = client.get(path).json()["next_question"]
    seen = client.post(
        path + "/messages", json={"text": "眼科挂号", "city": "南昌市"}
    ).json()
    assert seen["messages"][-1]["meta"]["booking_card"]["distance_origin"] == "city"
    assert question and seen["next_question"] == question
    assert client.get(LINK + "/" + sid + "/status").json()["department"] == "呼吸内科"


def test_hospital_lookup_emergency_first(client, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("危险信号不能走查医院流程")

    monkeypatch.setattr(session_service.wf, "handle_booking_turn", forbidden)
    result = client.post(
        SESSIONS, json={"text": "晕厥，想找医院挂号", "city": "南昌市"}
    ).json()
    assert result["emergency"]
    assert all(
        not (msg.get("meta") or {}).get("booking_card") for msg in result["messages"]
    )


def test_specialty_not_assigned_unrelated_mock_department():
    from app.domain.hospital_dept_service import enrich_hospitals_with_depts

    hospitals = [
        {"id": str(i), "name": name, "distance_km": i}
        for i, name in enumerate(["口腔医院", "儿童医院", "眼科医院", "综合医院"])
    ]
    items = enrich_hospitals_with_depts(hospitals, "呼吸内科")
    assert items[0]["name"] == "综合医院"
    assert all("呼吸内科" not in item["recommended_depts"] for item in items[1:])


def test_hospital_points_exclude_non_patient_locations():
    from app.mcp.map_mcp_server import _is_valid_hospital

    assert _is_valid_hospital("某市胸科医院")
    assert _is_valid_hospital("某社区卫生服务中心")
    assert not any(
        _is_valid_hospital(name)
        for name in (
            "某市中心血站",
            "某应急指挥中心",
            "某市医院献血点",
            "某医院旧址",
            "某市疾病预防控制中心",
        )
    )
