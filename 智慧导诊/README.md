# 讯医智导（XunYi Smart Triage）· 智能导诊系统

> 复刻对标：[讯飞医疗 · 智能导诊系统](https://www.xunfeihealthcare.com/product/62.html#minban) · 交互借鉴蚂蚁阿福智能导诊 · SDD 规范驱动 + 企业级六层架构  
> ⚠️ 声明：本项目为 AI 智能导诊复刻与技术研究工程，内置演示级医学知识库与模拟科室排班，输出仅供就医辅助参考，不能替代执业医师诊断。紧急情况请立即拨打 120。

---

## 核心功能矩阵（对标讯飞医疗 + 蚂蚁阿福导诊闭环）

| 对标模块 | 实现特性 |
|---|---|
| **智能分诊（找科室）** | 5-Agent 临床推理（`glm-5.3-flash`/OpenAI兼容 + 离线贝叶斯双引擎）、蚂蚁阿福式首屏导诊卡与可折叠推理胶囊、内嵌「推荐您前往以下科室：预约 >」、语音输入/播报、多会话历史切换、交互式 SVG 人体部位导诊；覆盖 **169 个临床科室** |
| **AI 辅助自查（病情分析）** | **双层急诊红标安全护栏（只升不降）+ OPQRST 六要素采集 + BM25/贝叶斯 RAG 循证检索 + 香农信息增益追问**，输出疑似病情概率（ICD-10）、RAG 指南引用及标准 **SOAP 预问诊电子病历** |
| **精准导医与真实地图 MCP（找医院·找医生）** | 接入官方 `mcp` SDK 构建的 **`xunyi-map-mcp`** 真实地图服务端（实时 IP/GPS 定位 + 周边真实医院 POI 与距离），融合**模拟推荐科室排班与医生号源**，对话内嵌 `AI 挂号` 卡片，支持院内挂号、**挂号记录与一键退号** |
| **医院微信小程序预约对接接口** | 遵循微信医疗安全规范：签发 15 分钟一次性 `ticket` 授权票据，输出标准 `wx.navigateToMiniProgram` 参数与 `urllink.generate` 短链协议，并提供模拟回调核销接口 |
| **宣教知识推荐（查知识）** | 142 种结构化权威疾病百科（概述、护理与预防、用药安全、指南文献来源）及 169 科室全量检索 |
| **分级诊疗与智慧医院运营** | 落实急诊四级标准与分级诊疗政策、运营数据大屏（Recharts）、HIS 预问诊医生工作站、LLM 与 Map MCP 在线连通性自检 |

---

## 企业级六层架构

1. **L1 接入展示层**（`frontend/src/`）：React 19 + TypeScript + Vite 6 + Tailwind CSS v4 + Recharts
2. **L2 接口网关层**（`backend/app/api/`）：`/api/triage`、`/api/lbs`、`/api/miniprogram`、`/api/guidance`、`/api/knowledge`、`/api/admin`
3. **L3 业务编排层**（`backend/app/application/`）：多意图工作流路由（挂号找医院 vs 5-Agent 症状推理）与消息元卡片编排
4. **L4 领域服务层**（`backend/app/domain/` & `engine/`）：真实医院×模拟科室号源融合、微信小程序票据签发核销、NLP/红标/贝叶斯/RAG/医生匹配
5. **L5 外部能力与 MCP 集成层**（`backend/app/mcp/` & `integrations/`）：`xunyi-map-mcp`（FastMCP/MCPServer 真实地图服务）、OpenAI 兼容大模型客户端、微信 URL Link 适配器
6. **L6 基础设施与仓储层**（`backend/app/db/` & `repositories/`）：SQLAlchemy ORM、SQLite 自动迁移、会话与预约仓储

---

## 快速启动

### 方式一：单端口启动（推荐，访问 `http://127.0.0.1:8018/`）

```powershell
cd "D:\xunfei-medical\智慧导诊\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8018
```

### 方式二：Windows 一键启动开发模式（后端 8018 + 前端 5173）

```powershell
cd "D:\xunfei-medical\智慧导诊"
.\start.ps1
```

### 方式三：Docker Compose

```powershell
docker compose up --build
```

---

## 自动化测试

```powershell
cd "D:\xunfei-medical\智慧导诊\backend"
.venv\Scripts\python.exe -m pytest -v
```

---

## 文档索引

- SDD 需求与架构任务：`specs/smart-triage-v2/`（[requirements.md](specs/smart-triage-v2/requirements.md)、[design.md](specs/smart-triage-v2/design.md)、[tasks.md](specs/smart-triage-v2/tasks.md)）
- 研发文档体系：`docs/`（[01-竞品分析](docs/01-竞品分析与产品架构调研报告.md)、[02-PRD](docs/02-产品需求规格说明书-PRD.md)、[03-系统架构](docs/03-企业级系统架构与算法设计文档.md)、[04-数据库与API](docs/04-数据库设计与API接口文档.md)、[05-部署运维](docs/05-部署运维与测试验收手册.md)）
