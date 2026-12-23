# 知问 MaaS 1.0.0 · 模型服务、训练与托管

[管理台](http://127.0.0.1:8017/admin.html) · [患者问诊](http://127.0.0.1:8017/) · [完整导诊](http://127.0.0.1:8018/) · [接口清单](openapi.json) · [安装与联动](03-部署与验收.md) · [知识、安全及权限](09-MaaS平台与验收.md)

## 1. 验收范围

面向单机开发与受控试用。只用虚构病例和有权使用的素材。对应参考图中「模型服务」6 个菜单、「模型训练与托管」8 个菜单，以及新增的「模型广场 → 自主接入模型」。沿用知问品牌、患者端和已有后台数据。参考 [讯飞模型服务](https://training.xfyun.cn/modelService)、[零代码精调](https://training.xfyun.cn/zeroCodeFineTune)、[公开数据集说明](https://www.xfyun.cn/doc/spark/数据集格式说明.html) 和 [RL 奖励函数](https://www.xfyun.cn/doc/spark/RL奖励函数.html)。两处控制台需要登录，按提供的截图和公开资料拆解。登录后的隐藏流程、私有接口、完整 SDK、真实订阅、充值扣款和云资源调度未做等价核验。

![实时推理服务与端点](maas-inference.png)

| 菜单 | 功能验收 | 实现边界 |
| --- | --- | --- |
| 实时推理 | 切换文本、向量、重排，复制地址与 modelId，分类、来源、搜索、刷新、翻页，查看速率、调用示例、体验、发布和 Key | 本地端点跟随页面来源，速率取决于授权 Key |
| 批量推理 | 选择已有数据集或上传 JSONL，查询进度、每行成功或失败，取消、重试、导出结果 | 每个上传批次至多 100 条，不支持流式行。取消在请求边界生效 |
| 模型体验 | 单模型或双模型对比、多轮、系统提示、采样参数、图片、视频三帧、流式输出、停止与清空 | 视觉输入需要模型声明和安全开关。上游若整包返回，结果只能整包显示 |
| API Key 管理 | 按模型授权，设置期限、RPM、TPM、并发和每月 Token 上限，签发、轮换、撤销 | 管理员操作。平台密钥只显示一次。轮换立即替换凭证，保留该 Key 的使用历史 |
| 用量统计 | 按模型筛选，查看本月请求、Token、时延、费用、趋势和 CSV | 包含网关、探测和直接问诊模型调用。未接管的原导诊外部服务、独立训练等未经过网关的活动不计入 |
| 账户服务 | 每百万输入及输出 Token 分别定价，预算阈值提示，超预算拒绝 | 本机内部核算。默认费率为零，预算为零表示无限额。无支付功能，供应商账单另计 |

![零代码精调的模型与数据配置](maas-training.png)

| 菜单 | 功能验收 | 实现边界 |
| --- | --- | --- |
| 零代码精调 | Post-pretrain、SFT、RL / GRPO，设置 LoRA、合并或全参，选择训练集与适用的验证集，调参、提交、跟踪曲线及产物 | 固定本机 Qwen2.5-0.5B-Instruct。右侧显示本地资源及预计条次。没有代金券和云端购买 |
| 自有模型托管 | 从本机目录注册权重，或挂接兼容端点。探测、启停、重新验证和查看操作日志 | 按需载入权重。外部服务的启停仅影响平台路由，不控制供应商进程 |
| 我的模型 | 查看接入模型版本、训练产物和发布历史，按历史重新申请发布 | 复用发布范围，仍须通过当前版本门禁。不会恢复已删除凭证或上游旧权重 |
| 数据清洗与增强 | 预览去空及去重计数，同问异答阻止保存，选择规则增强后另存 | 基础文本规则，需人工核对，无医学事实校验 |
| 数据集 | CSV、TSV、XLSX、JSON、JSONL、TXT 转为样本，手工编辑、生成版本、导出与归档 | 表格取前两列。多轮导入取末对，TXT 可用作续训文本。单次解析最多 500 条或 10 万字，训练另有限额 |
| 问答对抽取 | 从已发布知识或文本、PDF、DOCX 提取，选择本地问答格式或授权模型抽取，人工修改后入库 | PDF 取文本层，至多 100 页。文档片段交模型处理前核对外发范围 |
| Prompt 工程 | 编辑双花括号变量、渲染预览、模型测试，保存草稿和发布版本，体验页加载 | 同名模板单一发布版本，不自动覆盖患者安全提示 |
| 模型评测 | 选同一独立集对比，查看逐条结果、风险、时延、人工评分与复核备注 | 生成式命中以标准化目标包含为主，路由任务用标签匹配。人工评分单独记录，不能覆盖发布约束 |

## 2. 从接入到发布

![模型广场](maas-gallery.png)

1. 使用管理员凭证登录。首次启动在本机生成 `var/maas/admin.key`。可在 PowerShell 执行 `Get-Content -LiteralPath .\var\maas\admin.key -Raw | Set-Clipboard` 后在登录页粘贴。不要将凭证写入工单、截图或代码仓库。
2. 在「模型广场」点「自主接入模型」。选择 Chat、Responses、Messages、Embedding、Rerank 或本机权重。填写真实上游型号、含版本的服务地址及适用凭证。选择 Ollama、LM Studio 等预设仅填入地址，仍需本机服务已运行。保存不会自动开通调用。编辑配置会撤回该模型的发布。
3. 测试并启用。外部服务需安全策略允许，且须确认发送合成探测内容。模型服务的「体验」可对比两个模型。先验证纯文本和异常处理，再按需启用视觉。跨供应商切换前清空敏感输入。
4. 供程序调用时，在「发布管理」勾选「开放 API」，再到「API Key 管理」按最小范围签发 Key。调用使用平台 modelId 和平台 Key。上游凭证仅服务端解密，不能用管理凭证调用开放端点。
5. 供患者端使用时，在「模型评测」用独立数据集跑同版本评测。要求至少 5 条、命中率 ≥80%、风险条数为零，再由管理员确认发布。重新接入须重新评测。该阈值用于工程回归，无法证明临床质量。问诊需遵守患者端 JSON 输出契约，导诊需满足其结构化任务。正式切换前额外核对协议、隐私、紧急处理、药物边界和失败回退。
6. 原文件配置的模型沿用旧问诊可见性，首次保存后按平台勾选渠道管理。导诊同时只选一个模型。首次由平台管理后撤回导诊会回到本地规则。撤回后刷新患者页核对模型列表。应急可在安全中心关闭外发或相应渠道，撤销泄漏的 Key，再在「我的模型」核查发布历史。

### 调用示例

在受信任进程内将平台密钥和 modelId 分别放入环境变量 ZW_KEY、ZW_MODEL。下例适用于 PowerShell 和已发布的文本服务。

~~~powershell
$headers = @{Authorization = "Bearer $env:ZW_KEY"}
$origin = "http://127.0.0.1:8017"
Invoke-RestMethod -Uri "$origin/v1/models" -Headers $headers
$data = @{model=$env:ZW_MODEL; messages=@(@{role="user";content="请回复连接成功"});max_tokens=32}
$json = ConvertTo-Json $data -Depth 6
Invoke-RestMethod -Uri "$origin/v1/chat/completions" -Method Post -Headers $headers -ContentType "application/json" -Body ([Text.Encoding]::UTF8.GetBytes($json))
~~~

- Chat 使用 `/v1/chat/completions` 或 `/v2/chat/completions`。Responses 使用 `/v1/responses`。Messages 使用 `/anthropic/v1/messages`。支持单候选文本生成与 SSE。多轮需客户端提交上下文。未提供工具调用、上次响应 ID 续写或供应商全部扩展。图片走限定格式的内联数据，不由服务端抓取任意图片地址。
- 向量和重排分别使用 `/v1/embeddings` 与 `/v1/rerank`，需同类上游。批处理先将 JSONL 作为 multipart 文件提交至 `POST /v1/files`，再向 `POST /v1/batches` 提交 input_file_id。用 `GET /v1/batches/{id}` 查看进度，取 output_file_id 访问 `GET /v1/files/{output_file_id}/content`。使用同一 Key 身份。请求失败先核对 401 凭证、403 授权、409 发布状态、422 参数、429 配额和 502 上游。
- 计量按自然月和本机时区。请求前预留最大输出，结束后按用量结算。上游没给用量时按字节估算，视觉输入可能偏差很大。配额只约束经平台计量的调用，不能保证供应商余额。原始批次、训练数据、评测详情需按本地数据制度单独保管。

## 3. 单机部署、数据保护与恢复

### 启动

解包后保留同级目录「多模态问诊」和「智慧导诊」。需要 Node.js、npm、uv，视频处理还需 ffmpeg 和 ffprobe。在「多模态问诊」执行。已有环境可直接启动，首次安装时再创建导诊环境。离线模型和前端依赖都不随源码打包。

~~~powershell
Push-Location ..\智慧导诊\backend
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.windows.lock.txt
Pop-Location
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
~~~

升级现有环境先停机备份，再执行 `start.ps1 -Rebuild` 同步锁文件并重构前端。双服务使用同一个 MAAS_HOME，默认 `var/maas`，管理台和完整导诊使用同一主机名。标准端口为 8017 和 8018。测试环境使用 `-TestPair`，端口为 18017 和 18000。两套数据库和模型注册表分离，配置文件及基座权重可共用。

### 模型接入与本机训练

- 公网接入默认要求 HTTPS 443，拒绝含用户信息、查询、片段和非公网解析的任意目标。默认允许 127.0.0.1 的 11434、1234、8080 端口。扩展内网需在服务端配置 `MAAS_TRUSTED_HOSTS`，仅填写可信的 host:port，以英文逗号分隔。该名单允许 HTTP，请优先使用受保护的专网与 TLS。上游不得指回本平台。API 连接配置的凭证密文与 `var/maas/vault.key` 都需保护。原环境变量和配置文件凭证由原方案管理。
- 接入本机权重时，管理员把经核验的模型目录置于 `var/maas/weights/<目录名>`。需包含 config.json、tokenizer.json、单个 model.safetensors 及兼容聊天模板。禁止目录链接、代码、pickle 和分片模型。限制操作系统级写权限，防止模型在验证后被替换。仅支持已安装 Transformers 可离线加载的因果语言模型。平台不下载任意用户输入的仓库。
- 基座固定在 `var/qwen-base`。CPU 环境安装步骤见[原平台手册](09-MaaS平台与验收.md)。Windows CUDA 12.8 环境的安装与验收示例如下。先确认驱动、显存、磁盘空间和模型许可。验收脚本用临时目录运行三种训练及重载，不修改已发布模型。

~~~powershell
uv venv --python 3.12 .venv-train
uv pip install --python .venv-train\Scripts\python.exe --index-url https://download.pytorch.org/whl/cu128 torch==2.10.0
uv pip install --python .venv-train\Scripts\python.exe transformers==4.57.6 peft==0.18.1 accelerate==1.12.0
.venv\Scripts\python.exe scripts/fetch_sft.py
.venv\Scripts\python.exe scripts/check_training.py .venv-train\Scripts\python.exe cuda
if ($LASTEXITCODE -eq 0) { New-Item -ItemType File -Path .venv-train\ready -Force }
~~~

- 启动脚本优先选取有 ready 标记的 .venv-train。否则使用本机 `var/trainer-path.txt` 指定的解释器或 MAAS_TRAIN_PYTHON，默认回退到带 ready 标记的 .venv-sft。重启生效。训练环境未配置时仍可使用外部接入、知识路由与规则功能。
- 训练至少 2 条，每个样本输入和目标各不超过 500 字，语言模型样本数乘轮数上限 250。批大小和梯度累积通过逐条累加后更新实现。Post-pretrain 只取文本，SFT 仅计算回答损失。GRPO 按组采样并使用相对奖励做单次在线更新，没有独立参考模型 KL 约束，若组内奖励无差异则无法有效训练。验证集与训练集做规范化问题查重，GRPO 完成后另行评测。
- 模型和评测为单机小批任务。本机权重按请求启动独立进程加载，生成最多 256 个新 Token，输入按模板裁剪。大模型并发服务宜接入已独立部署的推理服务器。外部服务的开关只控制流量。任务进度、审计、使用账和发布历史通过数据库持久化，任务执行池及并发计数限单进程。重启前排空队列，重启后检查中断任务。

### 管理与回滚

1. 分配限时成员凭证。管理者负责模型配置、密钥、费率和发布，操作员负责试用、训练与评测。编辑员可维护数据，审计员查看授权的记录。按部门和数据用途隔离使用环境。
2. 升级前停止两个服务，备份问诊和导诊数据库、整个 MAAS_HOME、模型权重及当前部署版本。首次启动用 Alembic Operations 建立用量表，原模型、知识和任务沿用原数据。对 SQLite 采用在线 backup 或停写后的完整一致副本，并验证 integrity_check。磁盘备份按敏感数据管理，凭证与业务数据分开保管。
3. 应用回滚先停机，保留本次版本的故障副本，在隔离目录恢复旧源代码与同一时间点的数据库、模型目录和密钥，清理过期会话与临时票据，重构前端并重启。验证登录、问诊列表、选科和权限。数据库时间点回滚会丢失该点以后的写入，先核对增量。
4. 本版供本机评估。公网使用前还需完成医学审核、个人信息合规、授权和留存制度、身份体系、TLS、密钥托管、依赖与许可审核、文件解析隔离、负载与恢复演练。未验收外部云厂商真实计费、生产级多租户、多节点调度、全部模型格式、Docker 和 PostgreSQL 实际部署。

## 4. 验收结果与复测

本轮在 Windows 单机使用虚构样本。外部模型协议通过本地模拟上游复测，未向付费供应商提交测试病例。以下结果验证功能路径，样本数量不足以评价模型质量或证明临床安全。

| 项目 | 实测结果 |
| --- | --- |
| 后端回归 | 问诊与管理后台 75 项、导诊 56 项通过。覆盖流式协议、批次上传与导出、Key 轮换和撤销、额度隔离、版本评测及发布约束 |
| 资料检索 | 34 条本地资料匹配用例通过 |
| 管理端 | Chromium 在 1512 与 390 像素宽度下逐页打开模型广场及两组共 14 个菜单，检查横向溢出、接入预设、训练参数展开和本地问答抽取。[查看手机界面](maas-mobile.png) |
| 接入与发布 | 本地模拟 LM Studio 兼容服务，走界面注册、探测、启用、流式体验、发布 API、发 Key、实际请求、撤销与查用量。用 5 条独立样本评测后验证患者模型列表及配对导诊请求，撤回并移除测试模型 |
| 管理与导诊 | 核对共享登录及退出后的权限、知识检索、路由训练评估与部署。联动测试中的 12 次快速选科中位耗时约 140 毫秒，5 次桌面完整接续约 420 毫秒。数值取自本机测试环境，未测公网或高并发 |
| 本机训练 | Qwen2.5-0.5B-Instruct 在 CPU 与 GeForce RTX 5070 Ti Laptop GPU 上分别跑通 Post-pretrain、SFT 和 GRPO 的 LoRA 小批训练、权重保存、重载和推理。另从后台接口验证 CPU 合并及 CUDA 训练，后者训练 540672 个参数，产物在模型体验接口返回非空文本。未穷举全参和大批超参组合 |
| 本机服务 | 8017 管理台、患者页与 8018 导诊页均返回 HTTP 200。后台读取到 169 个科室。导诊审计接口在管理员登录后返回 200，退出后返回 401。运行版本与归档 OpenAPI 一致 |

### 重跑

从「多模态问诊」目录执行。先按第 3 节准备环境。本组浏览器脚本使用固定端口和隔离数据库，会留下测试任务及操作历史。模型接入脚本运行期间占用本机 1234 端口，临时切换测试导诊模型并在测试结束时撤回。请用独立测试环境，避免覆盖已配置的业务路由。训练环境复测单独按第 3 节进行。

~~~powershell
.venv\Scripts\python.exe -m pytest -q
Push-Location ..\智慧导诊\backend
.venv\Scripts\python.exe -m pytest -q
Pop-Location
.venv\Scripts\python.exe scripts/check_library.py
.venv\Scripts\python.exe -m playwright install chromium
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -TestPair
try {
    foreach ($script in 'check_console', 'check_model_access', 'check_maas', 'check_bridge') {
        .venv\Scripts\python.exe "scripts/$script.py"
        if ($LASTEXITCODE) { throw "$script failed" }
    }
} finally {
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1 -TestPair
}
~~~

### 交付物校验

源码包包含两个同级项目、依赖锁文件、验收脚本与文档。数据库、真实凭证、日志、虚拟环境、训练权重和本地模型需要另行准备。将交付的 zip 与同名 .sha256 文件放在同一目录，在该目录执行以下命令检查文件完整性。

~~~powershell
$zip = 'zhiwen-maas-1.0.0.zip'
$expected = (Get-Content -LiteralPath "$zip.sha256" -Raw).Split(" ")[0]
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
    throw "Checksum mismatch"
}
~~~
