# 04 数据库设计与 API 接口

## 1. ER 图
```mermaid
erDiagram
  TRIAGE_SESSION ||--o{ TRIAGE_MESSAGE : has
  TRIAGE_SESSION ||--o| TRIAGE_REPORT : produces
  TRIAGE_REPORT ||--o{ APPOINTMENT : leads_to
  TRIAGE_SESSION { string id PK
    int age
    string gender
    string hospital_type
    string state
    int level
    bool emergency
    json positives
    json negatives
    json asked
    datetime created_at }
  TRIAGE_MESSAGE { int id PK
    string session_id FK
    string role
    string content
    datetime created_at }
  TRIAGE_REPORT { string session_id PK
    json payload
    string his_status
    string primary_dept
    datetime created_at }
  APPOINTMENT { string id PK
    string session_id
    string doctor_id
    string patient_name
    string phone
    string slot
    datetime created_at }
  AUDIT_LOG { int id PK
    string action
    string detail
    datetime created_at }
  SYSTEM_SETTING { string key PK
    string value }
```

## 2. API（前缀 /api）
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /triage/sessions | 创建会话 {age,gender,hospital_type,text?,symptoms?} → 状态 |
| POST | /triage/sessions/{id}/messages | 追加文本主诉 |
| POST | /triage/sessions/{id}/answer | 回答追问 {symptom_id, answer: yes/no/unknown} |
| POST | /triage/sessions/{id}/finish | 结束并生成报告 |
| GET | /triage/sessions/{id} | 会话状态 |
| GET | /triage/sessions/{id}/report | 报告 |
| POST | /triage/sessions/{id}/his-sync | 同步 HIS |
| GET | /knowledge/departments | 科室(支持 q、hospital_type) |
| GET | /knowledge/body-parts | 部位及症状 |
| GET | /knowledge/diseases, /knowledge/diseases/{id} | 宣教 |
| GET | /guidance/doctors | 医生推荐(dept, disease, session_id) |
| POST | /guidance/appointments | 预约挂号 |
| GET | /guidance/hospitals | 分级机构 |
| GET | /admin/stats | 大屏统计 |
| GET | /admin/his/queue ; POST /admin/his/{session_id}/accept | HIS |
| GET/PUT | /admin/settings/llm | LLM 配置 |
| GET | /health | 健康检查 |

会话状态响应字段：`session_id, state, emergency, level, red_flags[], positives[], negatives[], next_question{symptom_id,text,gain}|null, candidates[{disease_id,name,icd10,prob}], messages[]`。
