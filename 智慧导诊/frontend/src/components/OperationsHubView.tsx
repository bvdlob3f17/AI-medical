import { useCallback, useEffect, useState } from "react";
import { Activity, Check, ClipboardCheck, MapPin, Settings } from "lucide-react";
import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { api } from "../api/client";
import type { HisItem, LlmTestResult, McpToolInfo, Stats } from "../types";
import { ErrorBox, genderLabel, levelColorOf, Spinner, TIER_LABEL } from "./ui";

const LV_HEX: Record<string, string> = { red: "#dc2626", orange: "#ea580c", yellow: "#ca8a04", green: "#16a34a" };

export default function OperationsHubView() {
  const [sub, setSub] = useState<"dashboard" | "his" | "settings">("dashboard");
  const [stats, setStats] = useState<Stats | null>(null);
  const [his, setHis] = useState<HisItem[]>([]);
  const [audit, setAudit] = useState<{ action: string; detail: string; created_at: string }[]>([]);
  const [llm, setLlm] = useState({ api_base: "", api_key: "", model: "" });
  const [llmState, setLlmState] = useState({ has_key: false, mode: "builtin", source: "none", env_file: "" });
  const [testRes, setTestRes] = useState<LlmTestResult | null>(null);
  const [testing, setTesting] = useState(false);
  const [mcpTools, setMcpTools] = useState<McpToolInfo[]>([]);
  const [mcpTest, setMcpTest] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    setErr("");
    try {
      const [s, q, l, a, tools] = await Promise.all([api.stats(), api.hisQueue(), api.getLlm(), api.audit(), api.lbsTools()]);
      setStats(s);
      setHis(q.items);
      setLlmState({ has_key: l.has_key, mode: l.mode, source: l.source || "none", env_file: l.env_file || "" });
      setLlm((prev) => ({ ...prev, api_base: l.api_base, model: l.model }));
      setAudit(a);
      setMcpTools(tools.tools);
    } catch (e) {
      setErr((e as Error).message);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function acceptHis(sid: string) {
    try {
      await api.hisAccept(sid);
      await load();
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  async function saveLlm() {
    setMsg("");
    setTestRes(null);
    try {
      const r = await api.setLlm(llm);
      setLlmState((p) => ({ ...p, mode: r.mode, has_key: r.mode === "llm_agent", source: r.source || p.source }));
      setLlm((p) => ({ ...p, api_key: "" }));
      setMsg("配置已保存，当前模式：" + (r.mode === "llm_agent" ? "AI Multi-Agent 模式" : "内置引擎"));
    } catch (e) {
      setErr((e as Error).message);
    }
  }

  async function runMcpTest() {
    setMcpTest("正在通过 xunyi-map-mcp 执行定位与周边医院查询…");
    try {
      const r = await api.lbsHospitals({ limit: 5 });
      setMcpTest(`定位成功：${r.city}（来源：${r.provider}），检索到 ${r.hospitals.length} 家医院，最近：${r.hospitals[0]?.name ?? "-"} (${r.hospitals[0]?.distance_km ?? 0}km)`);
    } catch (e) {
      setMcpTest("Map MCP 检测失败：" + (e as Error).message);
    }
  }

  async function runLlmTest() {
    setTesting(true);
    setTestRes(null);
    try {
      setTestRes(await api.testLlm());
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setTesting(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center gap-2 p-3">
        <button onClick={() => setSub("dashboard")} data-testid="ops-dashboard"
          className={`btn ${sub === "dashboard" ? "btn-primary" : "btn-ghost"}`}><Activity size={15} />运营数据大屏</button>
        <button onClick={() => setSub("his")} data-testid="ops-his"
          className={`btn ${sub === "his" ? "btn-primary" : "btn-ghost"}`}><ClipboardCheck size={15} />HIS 预问诊工作站（{his.length}）</button>
        <button onClick={() => setSub("settings")} data-testid="ops-settings"
          className={`btn ${sub === "settings" ? "btn-primary" : "btn-ghost"}`}><Settings size={15} />混合引擎与审计</button>
      </div>

      {err && <ErrorBox msg={err} />}
      {!stats ? <Spinner /> : sub === "dashboard" ? (
        <div className="space-y-4" data-testid="dashboard-view">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["累计导诊会话", stats.totals.sessions, "人次"],
              ["急诊红标拦截", stats.totals.emergency, `占比 ${(stats.totals.emergency_rate * 100).toFixed(1)}%`],
              ["累计预约挂号", stats.totals.appointments, `转化 ${(stats.totals.booking_rate * 100).toFixed(1)}%`],
              ["平均追问轮次", stats.totals.avg_rounds, "轮/人"],
              ["HIS 闭环率", `${(stats.smart_service.closed_loop_rate * 100).toFixed(1)}%`, `已接诊 ${stats.his.accepted}`],
            ].map(([k, v, subtxt]) => (
              <div key={String(k)} className="card p-4">
                <div className="text-xs text-muted">{k}</div>
                <div className="mt-1 text-2xl font-bold text-brand tabular-nums">{v}</div>
                <div className="text-xs text-muted">{subtxt}</div>
              </div>
            ))}
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <div className="card p-4">
              <div className="mb-2 text-sm font-semibold">近 7 日导诊趋势</div>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={stats.trend}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e3e9f1" />
                    <XAxis dataKey="date" fontSize={12} />
                    <YAxis fontSize={12} allowDecimals={false} />
                    <Tooltip />
                    <Area type="monotone" dataKey="count" name="导诊数" stroke="#0b63ce" fill="#dbeafe" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-4">
              <div className="mb-2 text-sm font-semibold">急诊四级病情分布</div>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={stats.levels} dataKey="count" nameKey="label" cx="50%" cy="50%" innerRadius={48} outerRadius={82} label>
                      {stats.levels.map((l) => <Cell key={l.level} fill={LV_HEX[l.color] ?? "#0b63ce"} />)}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-4">
              <div className="mb-2 text-sm font-semibold">热门分流科室 Top 10</div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={stats.top_depts} layout="vertical" margin={{ left: 30 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e3e9f1" />
                    <XAxis type="number" fontSize={12} allowDecimals={false} />
                    <YAxis type="category" dataKey="dept" width={90} fontSize={11} />
                    <Tooltip />
                    <Bar dataKey="count" name="导诊数" fill="#0891b2" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="card p-4">
              <div className="mb-2 text-sm font-semibold">分级诊疗分流统计</div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={stats.tiers.map((t) => ({ ...t, name: TIER_LABEL[t.tier] ?? t.tier }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e3e9f1" />
                    <XAxis dataKey="name" fontSize={11} />
                    <YAxis fontSize={12} allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" name="分流人次" fill="#0b63ce" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      ) : sub === "his" ? (
        <div className="card overflow-hidden" data-testid="his-queue">
          <div className="border-b border-line px-4 py-3 text-sm text-muted">HIS 预问诊医生工作站队列（支持查看患者 AI 预问诊病历并确认接诊）</div>
          <div className="divide-y divide-line">
            {his.map((item) => (
              <div key={item.session_id} className="flex flex-wrap items-start gap-4 p-4">
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">{item.dept}</span>
                    <span className={`rounded-full border px-2 py-0.5 text-xs lv-${levelColorOf(item.level)}`}>{item.level_label}</span>
                    <span className="text-xs text-muted">{genderLabel(item.patient.gender)} · {item.patient.age ?? "—"}岁 · {item.created_at}</span>
                  </div>
                  <div className="text-sm"><b>主诉：</b>{item.record.chief_complaint}</div>
                  <div className="text-xs text-muted">{item.record.history}</div>
                  <div className="text-xs text-brand">AI 印象：{item.record.ai_impression}</div>
                </div>
                <div>
                  {item.status === "accepted" ? (
                    <span className="chip !bg-green-100 !text-green-700"><Check size={14} />已接诊</span>
                  ) : (
                    <button className="btn btn-primary" onClick={() => acceptHis(item.session_id)} data-testid={`accept-${item.session_id}`}>确认接诊</button>
                  )}
                </div>
              </div>
            ))}
            {his.length === 0 && <div className="p-8 text-center text-sm text-muted">暂无已同步的预问诊单</div>}
          </div>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card space-y-3 p-5">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold">AI Multi-Agent 大模型引擎配置</h3>
              <span className="chip">{llmState.mode === "llm_agent" ? "Multi-Agent · LLM 已启用" : "纯内置引擎"}</span>
            </div>
            <p className="text-xs text-muted">
              自动探测 <code>backend/.env</code>、<code>智慧导诊/.env</code>、<code>D:\xunfei-medical\.env</code> 及环境变量（支持 OPENAI / DASHSCOPE / DEEPSEEK / ZHIPU / SILICONFLOW 等）。
              当前来源：<b>{llmState.source}</b>。不配置 Key 时自动降级内置贝叶斯引擎；急症红标与 169 科室核验始终由确定性护栏保障。
            </p>
            <input className="input" placeholder="API Base，例如 https://api.deepseek.com/v1" value={llm.api_base} onChange={(e) => setLlm({ ...llm, api_base: e.target.value })} />
            <input className="input" placeholder={llmState.has_key ? "API Key（已保存，留空保持不变）" : "API Key（可选）"} type="password" value={llm.api_key} onChange={(e) => setLlm({ ...llm, api_key: e.target.value })} />
            <input className="input" placeholder="模型名称，例如 deepseek-chat / qwen-plus / gpt-4o-mini" value={llm.model} onChange={(e) => setLlm({ ...llm, model: e.target.value })} />
            <div className="flex flex-wrap gap-2">
              <button className="btn btn-primary" onClick={saveLlm}>保存配置</button>
              <button className="btn btn-ghost" onClick={runLlmTest} disabled={testing} data-testid="test-llm-btn">
                {testing ? "测试中…" : "测试模型连通性"}
              </button>
            </div>
            {msg && <div className="text-sm text-green-700">{msg}</div>}
            {testRes && (
              <div className={`rounded-lg border p-3 text-xs ${testRes.ok ? "border-green-200 bg-green-50 text-green-800" : "border-red-200 bg-red-50 text-red-700"}`} data-testid="llm-test-result">
                {testRes.ok ? (
                  <>连通成功 · 模型 <b>{testRes.model}</b> · 耗时 {testRes.latency_ms}ms · 回复：{testRes.reply_preview}</>
                ) : (
                  <>连通失败：{testRes.error}</>
                )}
              </div>
            )}
            <div className="border-t border-line pt-3 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold">
                <span className="flex items-center gap-1"><MapPin size={14} className="text-brand" />真实地图 MCP（xunyi-map-mcp · {mcpTools.length} 个工具）</span>
                <button className="btn btn-ghost !py-1 !px-2 text-xs" onClick={runMcpTest} data-testid="test-mcp-btn">测试定位与医院 POI</button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {mcpTools.map((t) => <span key={t.name} className="chip !text-[11px]">{t.name}</span>)}
              </div>
              {mcpTest && <div className="rounded bg-surface p-2 text-xs text-ink" data-testid="mcp-test-result">{mcpTest}</div>}
            </div>
          </div>
          <div className="card p-5">
            <h3 className="mb-3 font-semibold">最近操作审计日志</h3>
            <div className="max-h-72 space-y-1.5 overflow-y-auto text-xs">
              {audit.map((a, i) => (
                <div key={i} className="flex justify-between gap-2 rounded bg-surface px-2.5 py-1.5">
                  <span><b>{a.action}</b> {a.detail}</span>
                  <span className="shrink-0 text-muted">{a.created_at}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
