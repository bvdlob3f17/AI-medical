# SDD Architecture & Design Specification: 讯医智导 v2

---

## 1. 企业级六层架构总览

严格按企业级六层分层重构，职责清晰、单向依赖、可测试：

```mermaid
flowchart TB
  L1["L1 · 接入展示层 (Presentation)\nReact 19 + TypeScript + Tailwind v4\n蚂蚁阿福内嵌导诊流 / 挂号弹窗 / 抽屉 / 大屏"]
  L2["L2 · 接口网关层 (API Gateway)\nFastAPI Routers: /api/triage, /api/lbs, /api/miniprogram, /api/guidance, /api/knowledge, /api/admin"]
  L3["L3 · 业务编排层 (Application Workflow)\napp/application/triage_workflow.py\n多意图路由 (挂号找医院 vs 症状导诊) + 5-Agent 流水线 + 消息元卡片持久化"]
  L4["L4 · 领域服务层 (Domain Services)\napp/domain/hospital_dept_service.py (真实医院×模拟科室号源)\napp/domain/miniprogram_service.py (一次性Ticket签发与核销)\napp/engine/* (NLP/红标/贝叶斯/RAG/医生匹配/分级诊疗)"]
  L5["L5 · 外部能力与MCP集成层 (MCP & Integrations)\napp/mcp/map_mcp_server.py (FastMCP 标准地图服务端)\napp/integrations/map_mcp_client.py (MCP客户端桥接)\napp/integrations/miniprogram_adapter.py (微信URL Link/navigateToMiniProgram)\napp/engine/llm_client.py (glm-5.3-flash OpenAI兼容客户端)"]
  L6["L6 · 基础设施与数据仓储层 (Infrastructure & Repositories)\napp/repositories/triage_repo.py & appointment_repo.py\nSQLAlchemy ORM + SQLite自动迁移 + 内存TTL缓存"]

  L1 --> L2 --> L3 --> L4 --> L5
  L3 --> L6
  L4 --> L6
```

---

## 2. 蚂蚁阿福式对话内嵌交互状态机

```mermaid
sequenceDiagram
  actor U as 患者
  participant UI as L1 对话工作台
  participant WF as L3 TriageWorkflow
  participant LLM as L5 glm-5.3-flash
  participant MCP as L5 Map MCP Server
  participant MP as L4/L5 小程序适配器

  U->>UI: 点击热门问题“体检挂什么科？”
  UI->>WF: POST /api/triage/sessions (含city/lat/lon)
  WF->>LLM: 5-Agent 临床推理 + 169科室防幻觉核验
  LLM-->>WF: 分析文案 + 推荐科室[体检中心, 全科医学科]
  WF-->>UI: 返回助手消息(meta.recommended_depts + meta.analysis)
  UI->>U: 渲染「已完成分析 展开」+「推荐您前往以下科室：体检中心 预约 >」
  U->>UI: 点击 体检中心「预约 >」
  UI->>WF: POST /api/triage/sessions/{id}/messages ("体检中心挂号")
  WF->>MCP: maps_ip_location + maps_around_hospitals
  MCP-->>WF: 真实城市(南昌市) + 周边真实医院(距离/地址/三甲)
  WF-->>UI: 返回助手消息(meta.booking_hospitals)
  UI->>U: 渲染「AI 挂号 · 南昌市」真实医院列表 + 挂号记录入口
  U->>UI: 点击某医院 -> 选择“跳转医院小程序预约”
  UI->>MP: POST /api/miniprogram/handoff
  MP-->>UI: 一次性安全 ticket + wx.navigateToMiniProgram + URL Link
```

---

## 3. 真实 Map MCP 服务规范（`app/mcp/map_mcp_server.py`）

使用官方 `mcp.server.fastmcp.FastMCP("xunyi-map-mcp")` 定义 4 个标准工具：
1. `maps_ip_location()` -> `{ip, province, city, lat, lon, provider}`
   - 若 `.env` 存在 `AMAP_MAPS_API_KEY`，调用高德 IP 定位；
   - 否则调用太平洋 IP 接口 `https://whois.pconline.com.cn/ipJson.jsp?json=true` + Nominatim 城市地理编码。
2. `maps_geocode(city: str)` -> `{city, lat, lon, viewbox, provider}`
3. `maps_reverse_geocode(lat: float, lon: float)` -> `{city, district, display_name, provider}`
4. `maps_around_hospitals(city: str, lat: float, lon: float, keyword: str = "", limit: int = 12)` -> `{city, center, hospitals[], provider, mcp_tool}`
   - 优先高德 POI（若配 Key），否则调用 Nominatim 边界框检索 `q=hospital&bounded=1&viewbox=...&accept-language=zh-CN`，过滤施工/非医院噪点，计算 Haversine `distance_km`，推断医院等级（`三甲`/`专科`/`二级`/`社区`），并附带 15 分钟 TTL 缓存及城市断网应急兜底。

---

## 4. 医院微信小程序预约接口规范

- **安全性**：URL query 与 `extraData` 绝不明文传递手机号、姓名或完整病历，仅传递一次性 15 分钟有效的 `ticket`（`MPTK...`）。
- **`POST /api/miniprogram/handoff`**：
  - 请求：`{session_id?, hospital_id, hospital_name, hospital_grade?, dept_name, doctor_id?, doctor_name?, slot?}`
  - 响应：`{ticket, expires_at, mode: "wechat_live"|"sandbox_ready", app_id, env_version, path, query, url_link, wx_navigate_params, h5_fallback_url, webhook_callback_spec}`
- **`POST /api/miniprogram/callback`**：
  - 请求：`{ticket, patient_name, phone, slot?}`
  - 校验未过期且 `status == "issued"`，原子更新为 `consumed` 并创建 `Appointment(channel="miniprogram")`，返回完整挂号凭证。

---

## 5. UI Design Specification（L1 接入展示层）

```text
DESIGN SPECIFICATION (v2 Overhaul)
==================================
1. Purpose Statement:
   为“讯医智导”打造兼具蚂蚁阿福式轻盈对话引导与讯飞医疗专业临床深度的智能导诊界面。
   患者在同一对话流中完成问诊分析、查看折叠推理、点击推荐科室预约并直达定位城市真实医院列表。
2. Aesthetic Direction:
   Clinical Trust Conversational Workspace（临床信任感对话工作区）——高对比白卡片、呼吸感留白、细腻分层边框。
3. Color Palette (尊重项目既有品牌 Token，零禁用紫色/紫蓝渐变):
   - Primary Medical Blue : #0B63CE (主按钮、患者气泡、激活导航)
   - Brand Soft Surface   : #E8F1FC (引导芯片、推荐标签底色)
   - Clinical Cyan Accent : #0891B2 (辅助医疗徽章与图表)
   - Canvas Background    : #F4F7FB (冰灰画布)
   - Ink / Muted / Border : #12263F / #5B6B80 / #E3E9F1
   - Triage Semantic Colors: Red #DC2626 / Orange #EA580C / Yellow #CA8A04 / Green #16A34A
4. Typography:
   "PingFang SC", "Microsoft YaHei", "Noto Sans SC", system-ui, sans-serif (中文医疗可读性优先；数字使用 tabular-nums)。
5. Layout & Component Strategy:
   - 非对称双栏：左侧高沉浸对话工作台（含定位城市栏 + 首屏智能导诊卡 + 内嵌可折叠分析卡/推荐科室卡/AI挂号卡），右侧可收起临床辅助面板（病情分级、5-Agent 轨迹、OPQRST、症状标签）。
   - 全部图标使用 lucide-react，禁止将 emoji 作为功能图标；全页常驻合规医疗免责声明。
```
