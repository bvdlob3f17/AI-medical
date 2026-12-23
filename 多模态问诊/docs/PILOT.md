# 知问健康 1.1.0 医院内网试点手册

## 交付边界与容量假设

本次验证覆盖问诊、导诊、MaaS 管理端与推理网关。默认的 start.ps1 仍启动本机 SQLite 体验环境。试点入口是 scripts/pilot.py，需要两个独立的 PostgreSQL 数据库、一个有访问控制的 MaaS 目录和反向代理。两个患者节点组可以接续已提交的会话。正在生成的流无法迁移，断开时应先刷新核对最后一轮。

没有院区峰值、科室分布或云模型配额数据。本次用 100 个独立模拟用户作为短时验证负载，不能据此承诺某个地区或医院的全天容量。当前只适合院内隔离环境的虚构病例试点。真实患者接入前须完成文末的准入检查。

建议以最忙 5 分钟的真实匿名汇总量估算。每秒问诊轮数 = 活跃用户数 × 每人每分钟轮数 / 60。模型并发约等于每秒模型调用量 × 平均占用秒数。例如 100 个活跃用户每分钟各提问 2 次，若每轮都调用一次模型、每次占用 8 秒，则平均占用约 27 条流。每轮 1,200 个输入和 300 个输出 Token 时，需要至少 200 RPM、30 万 TPM。按双倍峰值准备约 54 条流、400 RPM、60 万 TPM。额外计算导诊、评测、图像和重试负载，按单节点故障时剩余容量核准。供应商若按最大输出量预限流，需用其口径重算。

## 方案选取与实现

| 领域 | 调研依据 | 本项目采取的措施 |
| --- | --- | --- |
| 调度与故障 | [LiteLLM 路由](https://docs.litellm.ai/docs/routing)、[AWS 退避](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) | 复用 HTTP 连接，剥离池中 Cookie，按依赖熔断。连续 3 次失败后暂停 15 秒，只放行 1 次恢复探测。连接失败最多重试 1 次，带 35 到 120 毫秒抖动。只读或有幂等保护的请求可重试瞬时读取错误和部分 5xx。已输出正文的推理不自动重放。 |
| 准入 | [Envoy 令牌桶](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/local_rate_limit_filter)、[全局限流项目](https://github.com/envoyproxy/ratelimit) | NGINX 按 IP 控制突发，应用按浏览器和请求类型控制并发，MaaS API Key 与模型组合的 RPM、TPM、并行数和月额度通过数据库协调。复用现有数据库及网关，减少试点时独立服务数量。 |
| 计费 | [LiteLLM 源码](https://github.com/BerriAI/litellm)、[成本追踪](https://docs.litellm.ai/docs/proxy/cost_tracking)、[Claude 缓存口径](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) | 写入调用时费率，调用前预占，结束后一次结算。区分缓存命中、写入和普通输入。小数计算后保留 8 位。 |
| 敏感信息 | [Presidio 识别器](https://microsoft.github.io/presidio/analyzer/)、[OWASP 日志](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html) | 采用有长度限制的规则及字段上下文，检查手机号、座机、身份证号、邮箱、带标签的姓名、地址、病案号、卡号及常见密钥格式。覆盖输入、生成片段、输出和导诊转交，保留急症优先级。数据库异常隐藏 SQL 参数，指标不含患者文本、Key 或请求标识。 |
| 观测 | [OpenTelemetry 模型指标](https://opentelemetry.io/docs/specs/semconv/gen-ai/gen-ai-metrics/)、[探针设计](https://kubernetes.io/docs/concepts/configuration/liveness-readiness-startup-probes/) | 提供存活、就绪、受保护的指标接口和 X-Request-ID。分别记录首段模型输出、首段可见回复、检索与完整请求时间。 |
| 接入 | [NGINX 负载均衡](https://docs.nginx.com/nginx/admin-guide/load-balancer/http-load-balancer/index.html) | 使用最少活跃连接，关闭流缓冲，限制故障尝试次数。已发送的非幂等 POST 不配置强制重试。 |

以上参考用于设计取舍。交付代码沿用 FastAPI、SQLAlchemy、httpx、React 和现有推理网关。两端共享运行时以 backend/reliability.py 为准，修改后执行 scripts/sync_runtime.py，并用 --check 检查一致性。

### 并发保护与数据路径

- 默认每进程 PILOT_INFLIGHT=128，问诊轮次和推理各最多 64，媒体最多 4。已获得浏览器凭据的相关写请求按每进程 PILOT_BURST=30、PILOT_RPM=90 连续补充。桶余额 = min(桶容量, 原余额 + 经过秒数 × 每分钟额度 / 60)。更换 Cookie 或切换节点会影响这一层，外层仍需院内统一身份和限流。模板按来源 IP 每秒 80 次，突发 160。院内 NAT 共享出口需按现场流量校准。
- 超载拒绝返回 503，超频返回 429。浏览器仅在问诊请求收到明确的 X-Zhiwen-Admission=rejected 且 503 的短等待指示时携同一请求编号重试一次。数据库异常及不确定是否已写入的失败不能按此策略重试。并发更新同一会话返回 409，刷新后核对。PostgreSQL 写租约含随机所有权标记，最长 5 分钟，突然停机后未释放的同会话写入可能需等待租约失效。
- 会话历史按所有者和更新时间索引，投影摘要，最多取 100 条。导诊模型等待期间归还连接。SQLite 模式启用 WAL。试点中每个问诊进程最多 12+4 个数据库连接，导诊 10+4，默认 3 秒池等待、4 秒建连、12 秒语句超时、3 秒锁超时。
- 缓存校验后的目录和匹配规则。导诊只缓存有限的结构化症状组合计算。线上检索必须另行同意，只查询审核过的主题，按主题合并并发请求，最多同时 8 个查询，正常结果缓存 12 小时，不用患者原话做公共缓存键。检索不可用时保留本地知识和原有来源。模型或外部检索故障不作为本地存活探针的失败条件。
- 规则不能可靠识别所有自然语言姓名、方言、图片水印、视频背景、语音和嵌入元数据。医疗内容本身也可能敏感。真实部署须在上传前增加院方认可的 OCR、音视频审查和去标识处理，未通过审查时关闭外发。临床规则与知识内容须独立审批。

### 费用、限额与对账

在 MaaS 账户服务配置月预算、报警阈值和每百万 Token 的人民币价格，按普通输入、输出、缓存读、缓存写排序。旧两项费率延用普通输入价计算两类缓存。未设价格默认金额为零，预算为零表示不限额。启用模型前必须核对正式报价并验证非零预算。

费用 = (普通输入 × 输入价 + 输出 × 输出价 + 命中 × 读价 + 写入 × 写价) / 1,000,000。OpenAI 兼容协议的输入总量通常已含命中，扣除命中后计普通输入。含独立缓存字段的 Claude 格式把普通输入、读和写相加。输出总量已含的推理 Token 不重复计算。测试费率 [10,20,1,15]，总输入 100、命中 40、输出 10，得到 (60 × 10 + 40 × 1 + 10 × 20) / 1,000,000 = 0.00084000 元。这个例子仅用于验算。

API Key 以估计输入和最大输出预占 TPM 与额度，完成时按 usage 释放差额或补扣。无完整 usage 时采用 UTF-8 字节数除以 3 向上取整估算，图像、音频、不同分词器、推理隐藏量和缓存时长可能造成明显偏差。月界取服务本地时区，节点统一设为 Asia/Shanghai 并校时。按调用开始月归属。预算控制依赖估算，不能确保上游账单绝对封顶，还需供应商侧硬限额。

网关用短事务串行化预占及结算，网络等待不持有该事务。高频推理需监控该锁的等待。中断未结算的预留满 15 分钟后，在主节点启动或每小时维护时分批标记 interrupted，保留估算金额，按供应商账单人工核对。月汇总首次从旧流水补建。最近 500 条明细用于排障，按完整月汇总及供应商账单核对，另行制定加密归档与保留政策。

## 部署、观测和回退

1. 先冻结发布、核对运行中任务并备份两端数据库、MAAS_HOME、私有配置和原版本。将交付包解压至全新目录，保留两个项目同级。按照[双项目安装](03-部署与验收.md)准备两套虚拟环境、Web 构建和语音权重。Windows 可先运行隔离安装和自检，再停止测试双服务。不要将普通 start.ps1 实例和 pilot.py 连接到同一个数据库或密钥目录。
2. 准备两个独立的空 PostgreSQL 库及专用角色。建议与本次验证一致采用 PostgreSQL 17。首次建表需要各自 schema 的 DDL 权限，不授予超级用户权限。两组节点最多合计 60 条池连接，数据库另留迁移、监控、维护和故障切换余量。院方配置数据库双机、TLS 主机校验、时间点恢复及定期恢复演练。初版不自动迁移旧 SQLite 数据。需要保留旧记录时须先做独立迁移、归属核验、条数和抽样校验。
3. 用专用服务账号创建独享的 MAAS_HOME 目录并限制 ACL。两个问诊进程和两个导诊进程同机共享这个目录，必须支持原子替换。根凭据 admin.key、内部 bridge.key、加密 vault.key 和适配器文件随数据库一致备份，单独加密保管。禁止从患者端开放该目录。
4. 通过院内密钥系统向进程环境注入 CONSULT_DATABASE_URL、DATABASE_URL 和 PILOT_METRICS_TOKEN。前两项分别对应问诊和导诊，采用 postgresql+psycopg 驱动，指定不同库名。远程库使用 sslmode=verify-full 和可信 CA。指标令牌至少 32 个随机字符。不可把明文写入源码、命令历史和日志。下面以 Windows 试点环境为例，进入多模态问诊目录执行。

```powershell
uv python install 3.12 3.13
uv venv --python 3.13 ..\智慧导诊\backend\.venv
uv pip install --python ..\智慧导诊\backend\.venv\Scripts\python.exe -r ..\智慧导诊\backend\requirements.windows.lock.txt
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -Rebuild -TestPair
.\.venv\Scripts\python.exe scripts\check_library.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1 -TestPair
```

以下为已注入机密的进程启动示例，将主机名与路径改为院方实际值。

```powershell
$env:MAAS_HOME='D:\hospital-data\maas'
$env:CONSULT_HOSTS='127.0.0.1,localhost,care.hospital.example'
$env:TRIAGE_WEB_URL='https://care.hospital.example:8443'
$env:CORS_ORIGINS='https://care.hospital.example:8443'
$env:PILOT_INFLIGHT='128'
$env:PILOT_RPM='90'
$env:PILOT_BURST='30'
.\.venv\Scripts\python.exe scripts\pilot.py
```

5. 启动器只监听回环。主问诊节点 19017 初始化数据库、策略和凭据，主导诊节点 19018 初始化导诊库，接着启动副节点 19117 与 19118。每个节点等待就绪后再启动下一个。启动器检查进程退出并退避拉起，最长 60 秒。应使用服务管理器托管启动器，单独监控僵死与就绪失败。主节点独占运维和任务恢复，禁止多个主节点同时写文件。启用 PILOT_REQUIRE_GATEWAY 后两端只使用 MaaS 已发布的模型。空库先用本地引导，通过内网安全隧道访问主节点 http://127.0.0.1:19017/admin.html，完成接入、测评、费率和路由发布。
6. 安装 [NGINX 配置](../deploy/pilot.conf)，在独立 http 配置块中引入一次。模板假定代理与应用共享回环网络，按环境替换域名 example.invalid、TLS 证书、私钥和日志路径，先执行 nginx -t。对患者只开放同一主机的 HTTPS 443、8443，前者为问诊，后者为导诊。相同域名保证浏览器可共享路径为 /api 的安全 Cookie。19217 仅供导诊访问内部模型网关，19218 仅供问诊访问导诊 API，禁止向外暴露。患者入口屏蔽管理、推理 API、指标与内部转交端点。正式环境须部署受管的反向代理并阻止未知 Host。容器网络的回环与宿主机不同，不得直接把内网端口映射到所有网卡。
7. 以独立进程从内网检查各节点。按需配置监控系统使用 Bearer 令牌，每 15 秒从回环抓取指标。启动器不会自动安装 Prometheus、告警服务或数据库备份。

| 节点 | 存活 | 就绪 | 指标 |
| --- | --- | --- | --- |
| 问诊 19017、19117 | /api/v1/live | /api/v1/ready | /api/v1/metrics |
| 导诊 19018、19118 | /api/live | /api/ready | /api/metrics |

```powershell
foreach ($port in 19017,19117,19018,19118) {
    $prefix = if ($port -in 19017,19117) {'api/v1'} else {'api'}
    $base = "http://127.0.0.1:$port/$prefix"
    Invoke-RestMethod "$base/ready" -TimeoutSec 5
    Invoke-RestMethod "$base/metrics" -Headers @{ Authorization="Bearer $env:PILOT_METRICS_TOKEN" }
}
```

- 就绪检查访问数据库与运行配置。连续三次就绪失败应由外部负载均衡摘除并通知值班人员，存活失败再重启。模板 NGINX 只提供被动故障切换。云模型失效时先停用相应发布，保留本地问答和快速选科。
- zhiwen_window 按节点保留各阶段最近 1,024 次计时，单位毫秒，提供 n、p50、p95、p99。visible_ttft 取服务端第一段 delta 或无增量时的 done，排除心跳与状态事件。model_first 指模型端首段，retrieval 指本地匹配，turn 包括完整流。服务端指标不含浏览器渲染和末段网络耗时。各节点分位数不能相加或求平均后当作集群分位数。
- 建议试运行门槛为本地问诊 P95 小于 1.5 秒，普通读和选科 P95 小于 1 秒，真实模型客户端首段 P95 小于 3 秒，业务失败率小于 0.5%。由医院按真实人流校准。5 分钟内超载拒绝超过 1%、持续熔断、数据库异常增长、流错误、预算达到 80% 或预占未结算异常增长时告警。通过 zhiwen_active、zhiwen_counters、zhiwen_circuits 和供应商账单交叉定位。节点重启后运行统计清零。
- 回退先停止入口新流量，等待在途请求和训练、评测、批处理完成。保留故障现场及增量账单，停止试点启动器，切换到上个已验证应用版本与一致的数据库、策略和密钥快照，检查权限、记录归属、就绪与流式问诊后再放流。若升级后已有新增临床数据，必须先完成增量对账与恢复审批，禁止直接覆盖。管理员需要重新登录。

## 实测与验收

[下载压测统计与故障演练记录](pilot-results.json)。before 为优化前，after2 为优化后的 40 用户对照，60、100 为不重试的不同并发，retry 为 100 用户允许一次准入重试，postgres_dual 为双实例复测。每轮出现错误后会终止该轮剩余步骤。

测试环境为同一台 Windows 开发机，导诊与问诊本地运行，PostgreSQL 17 在 Docker Desktop。压测脚本每个模拟用户使用独立 Cookie，连续运行 5 轮，无人工间隔。每轮依次初始化、发送本地流式图解问诊、读取会话、快速导诊、删除会话。下表耗时为客户端 P95 毫秒。每秒成功请求数含这五种操作，不等于每秒完整问诊数。短压测直接访问应用进程，未计入 TLS 代理、音视频处理、训练任务和真实上游。

| 场景 | 完成请求 | 成功请求/秒 | 初始化 | 完整问诊 | 读取 | 快速导诊 | 删除 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 优化前 SQLite 40 用户 | 1,000 | 131.75 | 531.7 | 1288.8 | 244.0 | 250.8 | 726.4 |
| 优化后 SQLite 40 用户 | 1,000 | 192.85 | 410.0 | 498.3 | 209.5 | 285.4 | 366.6 |
| SQLite 60 用户 | 1,500 | 202.44 | 568.1 | 706.8 | 270.7 | 423.1 | 552.7 |
| SQLite 100 用户，准入重试 | 2,500 | 201.24 | 973.0 | 1205.0 | 470.6 | 680.3 | 882.6 |
| PostgreSQL 双实例 100 用户，复测 | 2,500 | 191.07 | 982.0 | 772.6 | 603.0 | 708.1 | 573.1 |

- 40 用户混合负载中成功吞吐提高约 46%，完整问诊 P95 降低约 61%。同组快速导诊 P95 增加 34.6 毫秒。独立导诊压测用 40 个并发客户端分两轮各发 600 次，改造前 P95 为 1282.1、1396.3 毫秒，改造后为 1163.8、1195.8 毫秒。单接口高压仍需跟踪尾延迟，未达到建议的 1 秒门槛。
- SQLite 100 用户不重试时，16 次问诊触发 503。启用准入重试的独立一轮有 10 次重试，最终无失败，完整问诊 P99 为 3007.8 毫秒。遇突发时会等待，建议用 PostgreSQL 双实例验证院内负载。
- PostgreSQL 两轮均无重试和失败，首轮成功吞吐 187.2 请求/秒，复测 13.08 秒，完整问诊 P99 为 864.3 毫秒。模拟流式模型人为延迟后续片段，两次客户端首段为 139.6、129.2 毫秒，结束为 678.2、694.4 毫秒，验证正文可以在结束前抵达。真实模型 TTFT、影像、网络波动及长时稳定性未测。
- 同一调用并发写返回 409，跨节点同 Key 触发 429，账单只记录一次。异浏览器不可读他人问诊和导诊。主动停止两台主进程后，从副进程复读两端会话，重复请求编号版本保持 1，继续提问成功产生版本 2。另经 Docker Desktop 和本地临时 TLS 证书验证 NGINX 安全 Cookie、患者端管理接口隔离、SSE、导诊转交及停主后双端连续读取。浏览器在 HTTPS 环境中能刷新模型目录，并从完整导诊返回原问诊。代理容器内固定使用 Docker 宿主的私网 IPv4，避免无路由的 IPv6 地址引起间歇性 502。
- 后端 94 + 56 项通过，本地检索 34/34。Chromium 覆盖即时回显、停止、断流、相同请求编号恢复、模型接入与撤销、账单、后台桌面和移动端、选科、授权及返回。隔离环境末次快速选科中位 62 毫秒，完整路径中位 355 毫秒。
- 计费精度、业务隔离和正常故障处理均为工程验证，不具备医疗效果或合规认证含义。

### 可重复验证

仅在测试机运行，浏览器测试要求安装 Playwright Chromium。首次验证先运行上述安装命令。负载脚本读写固定测试端口，切勿将测试端口指向生产。

```powershell
.\.venv\Scripts\python.exe -m pytest -q
Push-Location ..\智慧导诊\backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start.ps1 -TestPair
.\.venv\Scripts\python.exe scripts\load_pilot.py --users 40 --rounds 5 --out var\test-40.json
.\.venv\Scripts\python.exe scripts\load_pilot.py --users 100 --rounds 5 --retry --out var\test-100.json
.\.venv\Scripts\python.exe scripts\check_stream.py
.\.venv\Scripts\python.exe scripts\check_model_access.py
.\.venv\Scripts\python.exe scripts\check_console.py
.\.venv\Scripts\python.exe scripts\check_bridge.py
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop.ps1 -TestPair
```

分别为两个演练脚本准备全新空库。每次通过环境注入 VERIFY_CONSULT_DATABASE_URL 和 VERIFY_DATABASE_URL，均需 postgresql+psycopg 格式、主机为 127.0.0.1、库名不同且无表。脚本不清空数据库。先用 scripts/check_pilot.py 进行跨节点压力、模拟模型计费和故障验证。再切换到另一对空库，用 scripts/check_edge.py 验证代理和浏览器。后者需 Windows Docker Desktop、nginx:stable-alpine、OpenSSL、Chromium 和空闲的试点端口。演练完成由测试环境回收临时数据库。

### 真实患者接入前的放行与阻断项

1. 由医院临床、信息、隐私和安全负责人确认用途、急症和人工兜底、医疗内容审核、外部模型和地图授权、访问范围、日志审计和数据生命周期。参考国家卫健委[医疗卫生机构网络安全管理相关文件](https://www.nhc.gov.cn/bgt/c100251/202302/96218ad117b54853afdaccd38323d7af/files/1733795759650_44285.pdf#page=44)。系统现有浏览器隔离无法代替实名授权。公用终端需接入院方身份、独立用户会话、离开清屏与自动注销，避免共用浏览器泄露历史。模拟挂号、HIS 状态和医生排班不能作为院方正式业务凭据。
2. 本次同机多进程只覆盖进程故障。入口、宿主机、数据库、MaaS 文件及管理主节点仍有单点风险。跨机部署前须提供双入口或院方负载均衡、跨故障域应用节点、数据库主备和共享密钥与文件、管理写入主从隔离、外部监控和备份恢复。当前启动器仅适用同机，跨机需按目标拓扑重新配置代理、内部认证与服务发现并演练。管理任务中断后需核对状态再发起。
3. 经授权使用虚构病例和实际生产同规格模型，按真实流量分布完成常态、双倍峰值、突发及至少 24 小时稳定性测试。覆盖图片、视频、长对话、慢客户端、外部模型限流、时延及断网、单节点容量、数据库切换、入口和主机故障。核实真实客户端首段时间、预算与账单，按院方同意的恢复时间和允许数据丢失量做还原演练。发生跨用户泄漏、重复扣费、急症流程异常或数据不可恢复时停止放量。
4. 全部门槛经院方签字后再分阶段放量。建议由专用设备小范围试点开始，按 5%、25%、50%、100% 逐级核验。每阶段复查监控、人工抽查质量和实际成本，未达标则保持或回退。
