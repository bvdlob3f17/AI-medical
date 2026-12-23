# SDD Requirements Specification: 讯医智导 v2（smart-triage-v2）

> 开发范式：Spec-Driven Development (SDD)  
> 对标来源：[README 核心功能矩阵](../README.md) · 讯飞医疗智能导诊 · 蚂蚁阿福智能导诊交互 · 真实 Map MCP · 医院微信小程序对接规范

---

## 1. README 核心功能矩阵缺口审计

| README 核心模块 | v1 已实现 | 审计发现的缺口 | v2 补齐目标 |
|---|---|---|---|
| **智能分诊（找科室）** | 5-Agent 流水线、169 科室、语音输入/播报、人体图 | 1) 缺对话内嵌首屏引导卡与热门问题；2) 缺可折叠 `已完成分析 展开` 胶囊；3) 缺内嵌「推荐您前往以下科室：预约 >」卡片；4) 缺多会话历史列表与切换 | 在对话流内完整实现蚂蚁阿福式引导卡、折叠推理卡、推荐科室卡片与多会话抽屉 |
| **AI 辅助自查（病情分析）** | 红标硬拦截、否定词识别、OPQRST、SOAP、142 疾病 | 1) 报告中 `rag_citations` 未可视化；2) 体检/就医咨询类主诉易被当作普通症状缺省处理 | 报告页新增 RAG 循证指南引用卡；增强咨询意图识别与推荐科室卡片生成 |
| **精准导医（找医生）** | 医患匹配打分、单次下单、电子凭证 | 1) 缺全局挂号记录查询与退号取消；2) 缺对话内嵌 `AI 挂号 · 城市` 卡片（按科室/医院/症状）；3) 缺医院微信小程序预约跳转协议 | 新增挂号记录列表与退号接口；对话内嵌 `AI 挂号` 卡片；新增标准医院小程序跳转与回调接口 |
| **宣教知识推荐（查知识）** | 142 疾病百科 + 169 科室目录检索 | 已完整覆盖 | 保持兼容并增强 RAG 循证联动 |
| **分级诊疗推荐（找医院）** | 16 家硬编码示例医院 + 政策展示 | 未接入真实地图定位与真实医院 POI | 接入真实 Map MCP（IP/GPS 定位 + 周边真实医院 POI）并与模拟推荐科室排班融合 |
| **智慧医院运营与 HIS** | 运营大屏、HIS 队列、LLM 设置与测通 | 缺 Map MCP 工具状态与定位测试面板 | 设置页新增 Map MCP 工具列表与实时定位测试面板 |

---

## 2. 用户故事与 EARS 验收标准

### Req-1 对话内嵌导诊闭环（对标蚂蚁阿福）
- **US-1.1**：作为患者，我希望进入首页就能看到清晰的「智能导诊」引导卡片和热门问题，点击即可发起咨询。
  - *EARS*: When a new triage session has no user messages, the UI shall display the Smart Triage welcome card with clickable popular medical questions.
- **US-1.2**：作为患者，我希望在 AI 回复后看到可折叠的「已完成分析 · 展开」推理详情，并直接看到「推荐您前往以下科室」卡片及「预约 >」按钮。
  - *EARS*: When the triage workflow produces department recommendations, the assistant message shall embed a collapsible analysis trace card and an interactive recommended-departments card with a "Book >" action button.
- **US-1.3**：作为患者，当我点击推荐科室的「预约 >」或输入“XX科挂号”时，系统应自动定位我所在城市并在对话流内展示附近真实医院的「AI 挂号」卡片（支持按科室/按医院/按症状切换）。
  - *EARS*: When the user triggers booking intent for a recommended department, the workflow shall query the Map MCP server for the user's current city and nearby real hospitals and embed an `AI 挂号` hospital-list card in the chat stream.

### Req-2 真实地图 MCP 定位与周边真实医院检索
- **US-2.1**：系统必须通过标准 Model Context Protocol (MCP) 服务端暴露地理定位与周边医院查询工具。
  - *EARS*: The backend shall expose a FastMCP server providing `maps_ip_location`, `maps_geocode`, `maps_reverse_geocode`, and `maps_around_hospitals`, and list registered tools via `GET /api/lbs/tools`.
- **US-2.2**：系统应真实查询用户当前 IP 城市（或前端 GPS 经纬度）及周边真实医院，计算 Haversine 距离，并与后端模拟的推荐科室医生号源结合。
  - *EARS*: When `/api/lbs/hospitals` or booking workflow is invoked without explicit coordinates, the Map MCP client shall resolve the real IP city and return real nearby hospitals sorted by distance, enriched with simulated department schedules.

### Req-3 医院模拟科室接入与标准微信小程序预约对接接口
- **US-3.1**：点击任意真实地图医院后，既可直接使用模拟科室医生号源完成院内预约，也可生成标准医院微信小程序跳转凭证。
  - *EARS*: When the user requests a hospital mini-program handoff (`POST /api/miniprogram/handoff`), the system shall issue a one-time short-lived `ticket` without exposing raw sensitive patient PII in the URL query, and return standard `wx.navigateToMiniProgram` parameters and `URL Link`.
- **US-3.2**：支持模拟医院小程序回调核销票据完成预约，且一次性票据不得重复核销。
  - *EARS*: When `/api/miniprogram/callback` receives a valid unused `ticket`, the system shall persist the `Appointment`, mark the ticket as `consumed`, and reject any replay with HTTP `409`.

### Req-4 挂号记录管理与多会话历史
- **US-4.1**：用户可在对话内点击「挂号记录 >」查看所有预约并执行退号取消。
  - *EARS*: When the user cancels a booked appointment via `DELETE /api/guidance/appointments/{id}`, the system shall mark status as `cancelled` and release the slot capacity.
- **US-4.2**：用户可查看和切换历史导诊会话，恢复完整消息流与内嵌卡片。
  - *EARS*: When selecting a session from `GET /api/triage/sessions`, the UI shall restore all messages including embedded `meta` cards and clinical reasoning state.

### Req-5 医疗安全与降级边界
- **US-5.1**：急诊红标硬规则不可被大模型或意图路由降级；外部地图或 LLM 超时/断网时必须安全降级且不阻塞核心分诊。
