# SDD Implementation Tasks: 讯医智导 v2

- [x] 1. 安装官方 `mcp` SDK 并完成 L6 数据模型迁移与仓储层（`repositories/`）
  - _Requirements: Req-2, Req-3, Req-4_
- [x] 2. 实现 L5 真实地图 MCP Server（`app/mcp/map_mcp_server.py`）、MCP 客户端（`app/integrations/map_mcp_client.py`）与医院小程序适配器（`app/integrations/miniprogram_adapter.py`）
  - _Requirements: Req-2, Req-3_
- [x] 3. 实现 L4 领域服务（`hospital_dept_service.py` 真实医院×模拟科室号源融合、`miniprogram_service.py` 票据签发核销）
  - _Requirements: Req-2, Req-3_
- [x] 4. 实现 L3 蚂蚁阿福式多意图业务编排（`app/application/triage_workflow.py`）并接入会话持久化
  - _Requirements: Req-1, Req-5_
- [x] 5. 完善 L2 REST API 网关（`/api/lbs/*`、`/api/miniprogram/*`、`/api/guidance/appointments` 列表与退号、`/api/triage/sessions` 历史列表）
  - _Requirements: Req-1, Req-2, Req-3, Req-4_
- [x] 6. 升级 L1 前端界面（蚂蚁阿福式对话内嵌卡、定位切换、真实医院×模拟科室/小程序预约弹窗、挂号记录抽屉、历史会话抽屉、RAG 循证卡片、Map MCP 自检）
  - _Requirements: Req-1, Req-2, Req-3, Req-4_
- [x] 7. 补充后端自动化测试并跑通全部 `pytest` + 前端 `npm run build`
  - _Requirements: Req-1..5_
- [x] 8. 更新 `README.md` 与 `docs/`，在 `http://127.0.0.1:8000/` 启动常驻服务并完成真实浏览器端到端验收
  - _Requirements: Req-1..5_
