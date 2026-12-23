import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle, Bot, Building2, ChevronDown, ChevronRight, ClipboardList, Cpu, History, LocateFixed, MapPin,
  Mic, MicOff, PhoneCall, RotateCcw, Send, Sparkles, Stethoscope, Volume2, VolumeX, X,
} from "lucide-react";
import { api } from "../api/client";
import type { ChatMessage, LbsHospital, Meta, SessionState, SessionSummary } from "../types";
import type { Profile } from "../App";
import AppointmentsDrawer from "./AppointmentsDrawer";
import HospitalBookingModal from "./HospitalBookingModal";
import { ErrorBox, LevelBadge } from "./ui";

interface Props {
  meta: Meta | null;
  hospitalType: string;
  profile: Profile;
  onProfile: (p: Profile) => void;
  session: SessionState | null;
  onSession: (s: SessionState | null) => void;
  onOpenReport: (sid: string) => void;
}

const OPQRST_LABELS: [string, string][] = [
  ["onset", "O 起病"],
  ["provocation", "P 诱因"],
  ["quality", "Q 性质"],
  ["region", "R 部位"],
  ["severity", "S 程度"],
  ["time", "T 病程"],
];

const HOT_QUESTIONS = [
  "体检挂什么科？",
  "发烧38.6度咳嗽三天有黄痰，不胸痛",
  "昨天晚上吃了火锅之后半夜右上腹一阵阵绞痛，还往右肩膀串着疼，今早起来发现眼睛有点发黄",
  "突发剧烈压榨性胸痛向左肩放射伴大汗淋漓",
];

const CITIES = ["南昌市", "北京市", "上海市", "广州市", "杭州市", "合肥市", "武汉市", "成都市"];

function getBridge() {
  const params = new URLSearchParams(location.hash.slice(1));
  const sid = params.get("consult") || history.state?.consult;
  const from = params.get("from") || history.state?.from;
  if (!/^[a-f0-9]{16}$/.test(sid)) return null;
  return { consult: sid as string, from: /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(from) ? from as string : "" };
}

/* eslint-disable @typescript-eslint/no-explicit-any */
export default function ChatTriageView({ meta, hospitalType, profile, onProfile, session, onSession, onOpenReport }: Props) {
  const [text, setText] = useState("");
  const [bridge, setBridge] = useState(getBridge);
  const [busy, setBusy] = useState(!!bridge);
  const [pending, setPending] = useState("");
  const restoring = !!bridge && !session;
  const resume = (session?.session_id === bridge?.consult || restoring) && bridge?.from;
  const pairedTls = location.protocol === "https:" && location.port === "8443";
  const consult = new URL("/", location.origin);
  consult.port = pairedTls ? "" : location.port === "18000" ? "18017" : "8017";
  if (resume) consult.hash = new URLSearchParams({ resume }).toString();
  const consultUrl = consult.href;
  const [err, setErr] = useState("");
  const [tts, setTts] = useState(false);
  const [listening, setListening] = useState(false);
  const [llmInfo, setLlmInfo] = useState<{ mode: string; model: string } | null>(null);
  const [city, setCity] = useState("南昌市");
  const [coords, setCoords] = useState<{ lat: number; lon: number } | null>(null);
  const [locProvider, setLocProvider] = useState("");
  const [expandedMsg, setExpandedMsg] = useState<Record<number, boolean>>({});
  const [bookingModal, setBookingModal] = useState<{ hospital: LbsHospital; dept: string } | null>(null);
  const [showRecords, setShowRecords] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [historyList, setHistoryList] = useState<SessionSummary[]>([]);

  const recRef = useRef<any>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const spokenRef = useRef(0);

  useEffect(() => {
    api.getLlm().then((r) => setLlmInfo({ mode: r.mode, model: r.model })).catch(() => {});
  }, []);

  const msgs = session?.messages ?? [];
  useEffect(() => {
    const list = endRef.current?.parentElement;
    if (list) list.scrollTop = list.scrollHeight;
  }, [msgs.length, busy]);

  useEffect(() => {
    if (!tts || !("speechSynthesis" in window)) return;
    const last = msgs[msgs.length - 1];
    if (last && last.role === "assistant" && msgs.length > spokenRef.current) {
      spokenRef.current = msgs.length;
      const u = new SpeechSynthesisUtterance(last.content.replace(/[⚠️（）()]/g, " "));
      u.lang = "zh-CN";
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(u);
    }
  }, [msgs, tts]);

  const ageNum = profile.age ? Number(profile.age) : null;

  async function run<T>(fn: () => Promise<T>, ok: (v: T) => void, restore?: string) {
    setBusy(true);
    setErr("");
    try {
      ok(await fn());
    } catch (e) {
      if (restore) setText(restore);
      setErr((e as Error).message);
    } finally {
      setPending("");
      setBusy(false);
    }
  }

  function send(t?: string) {
    const content = (t ?? text).trim();
    if (!content || busy) return;
    if (!t) setText("");
    setPending(content);
    const locPayload = /挂号|预约|附近医院|找医院|哪家医院|怎么挂/.test(content)
      ? { city, lat: coords?.lat ?? null, lon: coords?.lon ?? null } : { city };
    if (!session) {
      run(
        () => api.createSession({ age: ageNum, gender: profile.gender || null, hospital_type: hospitalType, text: content, ...locPayload }),
        onSession, t ? undefined : content,
      );
    } else {
      run(() => api.sendMessage(session.session_id, content, locPayload), onSession, t ? undefined : content);
    }
  }

  function answer(a: "yes" | "no" | "unknown") {
    if (busy || !session?.next_question) return;
    setPending({yes: '有', no: '没有', unknown: '不确定'}[a]);
    run(() => api.answer(session.session_id, session.next_question!.symptom_id, a), onSession);
  }

  function reset() {
    leaveBridge();
    setText("");
    onSession(null);
    setErr("");
    setExpandedMsg({});
    spokenRef.current = 0;
  }

  function switchCity(newCity: string) {
    setCity(newCity);
    setCoords(null);
    setLocProvider("");
  }

  function locateByGps() {
    if (!navigator.geolocation) {
      setErr("当前浏览器不支持 GPS 定位，请手动选择就诊城市。");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const { latitude, longitude } = pos.coords;
        setCoords({ lat: latitude, lon: longitude });
        api.lbsLocate({ lat: latitude, lon: longitude }).then((loc) => {
          if (loc.city) setCity(loc.city);
          setLocProvider(loc.provider);
        }).catch(() => {});
      },
      () => setErr("未获得浏览器位置权限，请手动选择就诊城市。"),
    );
  }

  function openHistory() {
    setShowHistory(true);
    api.sessions().then((r) => setHistoryList(r.items)).catch(() => {});
  }

  function leaveBridge() {
    setBridge(null);
    history.replaceState(null, "", location.pathname + location.search);
  }

  function loadSession(sid: string) {
    setShowHistory(false);
    run(() => api.getSession(sid), (s) => {
      leaveBridge();
      setText("");
      onSession(s);
    });
  }

  useEffect(() => {
    if (!bridge) return;
    history.replaceState(bridge, "", location.pathname + location.search);
    let ignore = false;
    api.getSession(bridge.consult)
      .then(s => { if (!ignore) onSession(s); })
      .catch(() => { if (!ignore) setErr("未能载入原导诊，请重试或返回原问诊。"); })
      .finally(() => { if (!ignore) setBusy(false); });
    return () => { ignore = true; };
  }, [bridge]);

  function toggleMic() {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setErr("当前浏览器不支持语音识别，请使用 Chrome / Edge，或直接输入文字。");
      return;
    }
    if (listening) {
      recRef.current?.stop();
      return;
    }
    const rec = new SR();
    rec.lang = "zh-CN";
    rec.interimResults = false;
    rec.onresult = (e: any) => setText((prev) => prev + e.results[0][0].transcript);
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recRef.current = rec;
    setListening(true);
    rec.start();
  }

  const preliminary = !session?.emergency && msgs.some(m => m.meta?.source) && !msgs.some(m => m.meta?.kind === "triage_analysis");
  const done = session && (session.state === "ready" || session.state === "emergency");
  const emergency = session?.emergency;
  const activeMode = session?.engine_mode ?? llmInfo?.mode ?? "builtin";
  const activeModel = session?.model_name || llmInfo?.model || "";
  const isLlmFollowup = session?.next_question?.symptom_id === "_llm_followup";
  const quickOpts = session?.quick_options ?? [];

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
      <section className="triage-chat card flex h-[calc(100vh-190px)] min-h-[560px] flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-2.5">
          <div className="flex items-center gap-2 font-semibold">
            <Bot size={18} className="text-brand" />智能导诊
          </div>
          <span className={`hidden sm:inline-flex !text-[11px] ${activeMode === "llm_agent" ? "!bg-emerald-50 !text-emerald-700" : ""}`} data-testid="engine-badge">
            <Cpu size={12} />
            {activeMode === "llm_agent" ? `Multi-Agent · ${activeModel || "LLM"}` : "内置医学认知引擎"}
          </span>

          <div className="flex items-center gap-1 rounded-lg border border-line bg-surface px-2 py-1 text-xs" title={locProvider || '手动选择就诊城市，查医院时使用'}>
            <MapPin size={13} className="text-brand" />
            <select
              className="bg-transparent font-medium text-ink outline-none"
              value={city}
              onChange={(e) => switchCity(e.target.value)}
              aria-label="就诊城市"
              data-testid="city-selector"
            >
              {!CITIES.includes(city) && <option value={city}>{city}</option>}
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <button onClick={locateByGps} className="text-muted hover:text-brand" title="GPS 精准定位" aria-label="GPS 定位">
              <LocateFixed size={12} />
            </button>
          </div>

          <div className={`triage-tools ml-auto flex flex-wrap items-center gap-1.5 text-sm ${session ? "has-session" : ""}`}>
            <input
              className="input !w-16 !py-1" type="number" min={0} max={120} placeholder="年龄" aria-label="年龄"
              value={session ? session.age ?? '' : profile.age} disabled={!!session}
              onChange={(e) => onProfile({ ...profile, age: e.target.value })}
            />
            <select className="input !w-20 !py-1" aria-label="性别" value={session ? session.gender ?? '' : profile.gender} disabled={!!session}
              onChange={(e) => onProfile({ ...profile, gender: e.target.value as Profile["gender"] })}>
              <option value="">性别</option>
              <option value="male">男</option>
              <option value="female">女</option>
            </select>
            {(pairedTls || ["localhost", "127.0.0.1"].includes(window.location.hostname)) && (
              <a className="btn btn-ghost !py-1 !px-2.5 text-xs return-consult" href={consultUrl} rel="noreferrer">
                {resume ? "返回原问诊" : "多模态问诊"}
              </a>
            )}
            <button className="btn btn-ghost !py-1 !px-2.5 text-xs" disabled={busy} onClick={openHistory} data-testid="history-btn">
              <History size={14} />历史
            </button>
            <button className="btn btn-ghost !py-1 !px-2.5 text-xs" onClick={() => setShowRecords(true)} data-testid="records-btn">
              <ClipboardList size={14} />挂号记录
            </button>
            <button className="btn btn-ghost !py-1 !px-2" onClick={() => setTts(!tts)} title="语音播报">
              {tts ? <Volume2 size={14} /> : <VolumeX size={14} />}
            </button>
            <button className="btn btn-ghost !py-1 !px-2.5 text-xs" disabled={busy} onClick={reset} data-testid="new-session">
              <RotateCcw size={14} />新会话
            </button>
          </div>
        </div>

        {emergency && session && (
          <div className="alert-pulse m-3 rounded-xl border-2 border-red-500 bg-red-50 p-4" role="alert" data-testid="emergency-banner">
            <div className="flex items-center gap-2 text-lg font-bold text-red-700">
              <AlertTriangle /> {session.level_meta.label} · {session.level_meta.zone} · 请立即就医
            </div>
            {session.red_flags.map((f) => (
              <p key={f.id} className="mt-2 text-sm text-red-800"><b>{f.name}：</b>{f.advice}</p>
            ))}
            <a href="tel:120" className="btn btn-danger mt-3"><PhoneCall size={16} />拨打 120 急救电话</a>
          </div>
        )}

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4" data-testid="chat-list">
          {restoring && !busy && <button className="btn btn-ghost" onClick={() => setBridge({...bridge!})}>重试载入</button>}
          {preliminary && resume && <p className="rounded-lg bg-brand-soft px-3 py-2 text-xs text-brand" data-testid="received">
            已接续问诊，查医院前请核对城市（{city}）。号源仅供演示。
          </p>}
          {msgs.length === 0 && !busy && !restoring && (
            <div className="fade-up space-y-3" data-testid="welcome-guide-card">
              <div className="rounded-2xl border border-brand/20 bg-gradient-to-br from-brand-soft/80 to-white p-4 shadow-xs">
                <div className="flex items-center gap-2 text-base font-bold text-brand">
                  <div className="grid h-7 w-7 place-items-center rounded-lg bg-brand text-white"><Stethoscope size={16} /></div>
                  智能导诊
                </div>
                <p className="mt-2 text-sm leading-relaxed text-ink">
                  请描述哪里不舒服、持续了多久，或直接输入想找的科室。查医院时使用上方所选城市，可按需开启定位。排班和挂号仅供演示。
                </p>
                <div className="mt-3 space-y-2">
                  {HOT_QUESTIONS.map((q, idx) => (
                    <button
                      key={q}
                      onClick={() => send(q)}
                      className="flex w-full items-center justify-between rounded-xl border border-line bg-white px-3.5 py-2.5 text-left text-sm text-ink transition hover:border-brand/50 hover:bg-brand-soft/40"
                      data-testid={`hot-q-${idx}`}
                    >
                      <span className="flex items-center gap-2">
                        <Sparkles size={14} className="shrink-0 text-brand" />
                        <span>{q}</span>
                      </span>
                      <ChevronRight size={15} className="shrink-0 text-muted" />
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {msgs.map((m, i) => (
            <MessageRow
              key={i}
              msg={emergency && m.meta ? {...m, meta: {...m.meta, recommended_depts: [], booking_card: undefined}} : m}
              expanded={!!expandedMsg[i]}
              onToggleExpand={() => setExpandedMsg((p) => ({ ...p, [i]: !p[i] }))}
              onActionText={(t) => send(t)}
              onOpenHospital={(hospital, dept) => setBookingModal({ hospital, dept })}
              onOpenRecords={() => setShowRecords(true)}
            />
          ))}
          {pending && <div className="ml-auto w-fit max-w-[80%] whitespace-pre-wrap break-words rounded-2xl bg-brand px-4 py-3 text-sm text-white">{pending}</div>}
          {busy && <div className="text-sm text-muted" role="status">{restoring ? "正在接续原问诊…" : /挂号|医院|预约/.test(pending) ? `正在查询${city}的医院…` : "正在分析补充信息…"}</div>}
          <div ref={endRef} />
        </div>

        {err && <div className="px-4 pb-2"><ErrorBox msg={err} /></div>}

        {session?.state === "asking" && session.next_question && (
          <div className="mx-4 mb-3 flex flex-wrap items-center gap-2 rounded-xl border border-brand/30 bg-brand-soft/60 p-3 fade-up" data-testid="question-card">
            <span className="text-sm font-medium text-brand">{session.next_question.text}</span>
            <div className="ml-auto flex flex-wrap gap-2">
              {isLlmFollowup && quickOpts.length > 0 ? (
                quickOpts.map((opt) => (
                  <button key={opt} className="btn btn-ghost !py-1.5 text-xs hover:bg-brand hover:text-white"
                    onClick={() => send(opt)} disabled={busy}>
                    {opt}
                  </button>
                ))
              ) : (
                <>
                  <button className="btn btn-primary" onClick={() => answer("yes")} disabled={busy} data-testid="ans-yes">有</button>
                  <button className="btn btn-ghost" onClick={() => answer("no")} disabled={busy} data-testid="ans-no">没有</button>
                  <button className="btn btn-ghost" onClick={() => answer("unknown")} disabled={busy}>不确定</button>
                </>
              )}
            </div>
          </div>
        )}

        {done && !emergency && session && session.positives.length > 0 && (
          <div className="mx-4 mb-2 flex items-center gap-3 rounded-xl border border-green-300 bg-green-50 px-3 py-2.5 fade-up">
            <ClipboardList className="text-green-700" size={17} />
            <span className="text-sm text-green-800">初步推荐「<b>{session.primary_dept}</b>」</span>
            <button className="btn btn-primary ml-auto !py-1.5 text-xs" onClick={() => onOpenReport(session.session_id)} data-testid="open-report">
              查看 SOAP 报告与医生
            </button>
          </div>
        )}

        {!preliminary && !done && session && session.positives.length > 0 && session.state === "asking" && (
          <div className="px-4 pb-1 text-right">
            <button className="btn btn-ghost !py-1 text-xs" disabled={busy}
              onClick={() => run(() => api.finish(session.session_id), () => onOpenReport(session.session_id))}>
              信息已足够，直接出报告
            </button>
          </div>
        )}

        <div className="border-t border-line p-3">
          <div className="mb-2 text-xs text-muted">仅限虚构病例。提问可能调用外部模型，查医院使用地图。</div>
          {!session && !busy && !restoring && meta?.quick_complaints && (
            <div className="mb-2 flex flex-wrap gap-1.5">
              {meta.quick_complaints.slice(0, 5).map((q) => (
                <button key={q} className="chip hover:bg-brand hover:text-white" onClick={() => send(q)}>{q}</button>
              ))}
            </div>
          )}
          <div className="flex gap-2">
            <button className={`btn ${listening ? "btn-danger" : "btn-ghost"}`} disabled={busy || restoring} onClick={toggleMic} aria-label="语音输入" title="语音输入">
              {listening ? <MicOff size={16} /> : <Mic size={16} />}
            </button>
            <input
              className="input" placeholder="补充症状或输入想挂的科室"
              disabled={busy || restoring} value={text} onChange={(e) => setText(e.target.value)} maxLength={500}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.nativeEvent.isComposing) send(); }}
              data-testid="chat-input"
            />
            <button className="btn btn-primary" onClick={() => send()} disabled={busy || !text.trim()} data-testid="send-btn">
              <Send size={16} />发送
            </button>
          </div>
        </div>
      </section>

      <aside className="space-y-3 overflow-y-auto lg:max-h-[calc(100vh-190px)]">
        {preliminary ? (
          <div className="card space-y-3 p-4 text-sm">
            <h3 className="font-semibold">就诊准备</h3>
            <p>本次为初步选科，请以医院分诊为准。可继续补充症状和持续时间。</p>
            <p>查找医院前，请先核对就诊城市。模拟挂号不会产生真实预约。</p>
          </div>
        ) : <>
        <div className="card p-4">
          <div className="mb-2 text-sm font-semibold">病情分级（双层安全护栏）</div>
          {session ? (
            <>
              <LevelBadge meta={session.level_meta} big />
              <p className="mt-2 text-xs text-muted">{session.level_meta.desc}；建议处置时限：{session.level_meta.wait}</p>
            </>
          ) : <p className="text-sm text-muted">开始描述症状后，系统将实时给出分级。</p>}
        </div>

        {session?.agent_trace && session.agent_trace.length > 0 && (
          <div className="card p-4" data-testid="agent-trace">
            <div className="mb-2 flex items-center justify-between text-sm font-semibold">
              <span>Multi-Agent 协同轨迹</span>
              <span className="text-[11px] font-normal text-muted">状态图执行</span>
            </div>
            <div className="space-y-1.5">
              {session.agent_trace.map((step) => (
                <div key={step.agent} className="rounded-lg border border-line bg-surface/60 px-2.5 py-1.5 text-xs">
                  <div className="flex items-center justify-between gap-1">
                    <span className="font-medium text-ink">{step.title}</span>
                    <span className="text-[10px] text-muted tabular-nums">{step.duration_ms}ms</span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-muted">{step.summary}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {session && (
          <div className="card p-4">
            <div className="mb-2 text-sm font-semibold">OPQRST 临床要素采集</div>
            <div className="grid grid-cols-2 gap-1.5 text-[11px]">
              {OPQRST_LABELS.map(([k, label]) => {
                const val = session.opqrst?.[k as keyof typeof session.opqrst];
                return (
                  <div key={k} className={`rounded border px-2 py-1 ${val ? "border-brand/40 bg-brand-soft/60 text-brand" : "border-line text-muted"}`}>
                    <div className="font-medium">{label}</div>
                    <div className="truncate">{val || "待补充"}</div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        <div className="card p-4">
          <div className="mb-2 flex items-center justify-between text-sm font-semibold">
            <span>AI 临床分析 · 疑似病情</span>
            {session && <span className="text-xs font-normal text-muted">第 {session.rounds} 轮</span>}
          </div>
          {session?.clinical_reasoning && (
            <p className="mb-2.5 rounded-lg bg-surface p-2.5 text-xs leading-relaxed text-ink">{session.clinical_reasoning}</p>
          )}
          {session && session.candidates.length > 0 ? (
            <div className="space-y-2" data-testid="candidates">
              {session.candidates.slice(0, 4).map((c) => (
                <div key={c.disease_id}>
                  <div className="flex justify-between text-xs">
                    <span className="font-medium">{c.name} <span className="text-muted">({c.icd10})</span></span>
                    <span className="tabular-nums text-brand">{(c.prob * 100).toFixed(1)}%</span>
                  </div>
                  <div className="mt-1 h-1.5 overflow-hidden rounded bg-line">
                    <div className="h-full rounded bg-gradient-to-r from-brand to-accent" style={{ width: `${Math.max(c.prob * 100, 2)}%` }} />
                  </div>
                </div>
              ))}
              <p className="pt-1 text-xs text-muted">核验推荐科室：<b className="text-ink">{session.primary_dept}</b></p>
            </div>
          ) : <p className="text-sm text-muted">暂无足够信息。</p>}
        </div>

        </>}
        <div className="card p-4">
          <div className="mb-2 text-sm font-semibold">已识别症状</div>
          <div className="flex flex-wrap gap-1.5" data-testid="symptom-tags">
            {session?.positives.map((s) => <span key={s.id} className="chip">{s.name}</span>)}
            {session?.negatives.map((s) => (
              <span key={s.id} className="chip !bg-slate-100 !text-slate-500 line-through" title="已否认">{s.name}</span>
            ))}
            {!session && <span className="text-sm text-muted">—</span>}
          </div>
        </div>
      </aside>

      {bookingModal && (
        <HospitalBookingModal
          hospital={bookingModal.hospital}
          initialDept={bookingModal.dept}
          sessionId={session?.session_id}
          onClose={() => setBookingModal(null)}
          onBooked={() => {}}
        />
      )}

      {showRecords && <AppointmentsDrawer onClose={() => setShowRecords(false)} />}

      {showHistory && (
        <div className="fixed inset-0 z-50 flex justify-end bg-black/40" role="dialog" aria-modal="true" data-testid="history-drawer">
          <div className="flex h-full w-full max-w-sm flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-line px-4 py-3.5">
              <span className="flex items-center gap-2 font-bold"><History size={17} className="text-brand" />历史导诊会话</span>
              <button onClick={() => setShowHistory(false)} className="rounded p-1 hover:bg-surface"><X size={18} /></button>
            </div>
            <div className="flex-1 space-y-2 overflow-y-auto p-3">
              {historyList.map((item) => (
                <button
                  key={item.session_id}
                  onClick={() => loadSession(item.session_id)}
                  className="block w-full rounded-xl border border-line p-3 text-left hover:border-brand/50 hover:bg-brand-soft/30"
                >
                  <div className="truncate text-sm font-medium text-ink">{item.chief}</div>
                  <div className="mt-1 flex items-center justify-between text-xs text-muted">
                    <span>{item.primary_dept}</span>
                    <span>{item.created_at.slice(5, 16)}</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function MessageRow({
  msg,
  expanded,
  onToggleExpand,
  onActionText,
  onOpenHospital,
  onOpenRecords,
}: {
  msg: ChatMessage;
  expanded: boolean;
  onToggleExpand: () => void;
  onActionText: (t: string) => void;
  onOpenHospital: (h: LbsHospital, dept: string) => void;
  onOpenRecords: () => void;
}) {
  if (msg.role === "user") {
    return (
      <div className="fade-up flex justify-end">
        <div className="max-w-[82%] whitespace-pre-wrap break-words rounded-2xl bg-brand px-4 py-2.5 text-sm text-white shadow-xs">{msg.content}</div>
      </div>
    );
  }

  const meta = msg.meta || {};
  const depts = meta.recommended_depts || [];
  const bookCard = meta.booking_card;

  return (
    <div className="fade-up space-y-2.5">
      <div className={`max-w-[92%] rounded-2xl border px-4 py-3 text-sm leading-relaxed ${
        msg.content.startsWith("⚠️") ? "border-red-300 bg-red-50 text-red-800" : "border-line bg-surface/70 text-ink"
      }`}>
        {meta.analysis && (meta.analysis.trace?.length || meta.analysis.summary) ? (
          <div className="mb-2">
            <button
              onClick={onToggleExpand}
              className="inline-flex items-center gap-1.5 rounded-full border border-line bg-white px-2.5 py-1 text-xs font-medium text-ink hover:border-brand/50"
              data-testid="analysis-toggle"
            >
              <span className="h-2 w-2 rounded-full bg-brand" />
              已完成分析
              <span className="text-muted">{expanded ? "收起" : "展开"}</span>
              <ChevronDown size={13} className={`transition-transform ${expanded ? "rotate-180" : ""}`} />
            </button>
            {expanded && (
              <div className="mt-2 rounded-xl border border-line bg-white p-2.5 text-xs space-y-1.5" data-testid="analysis-detail">
                {meta.analysis.summary && <div className="text-ink">{meta.analysis.summary}</div>}
                {meta.analysis.trace?.map((t) => (
                  <div key={t.agent} className="flex justify-between gap-2 text-[11px] text-muted">
                    <span>• <b>{t.title}</b>：{t.summary}</span>
                    <span className="shrink-0 tabular-nums">{t.duration_ms}ms</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : null}

        <div className="whitespace-pre-wrap">{msg.content}</div>
        {meta.learning && <details className="mt-3 text-sm rounded-xl bg-teal-50 p-3 text-teal-900">
          <summary className="cursor-pointer">相关科普 · {meta.learning.title} · v{meta.learning.revision}</summary>
          {meta.learning.steps.map(([label,text])=><p key={label} className="my-2">{label}　{text}</p>)}
          <a href={meta.learning.url} target="_blank" rel="noreferrer" className="underline">[1] 本地知识库 · {meta.learning.source}</a>
        </details>}
        {meta.ai_generated_note && <div className="mt-2 text-[11px] text-muted">{meta.ai_generated_note}</div>}
      </div>

      {depts.length > 0 && (
        <div className="max-w-[92%] rounded-2xl border border-line bg-white p-3.5 shadow-xs" data-testid="recommended-depts-card">
          <div className="mb-2 text-xs font-semibold text-muted">推荐您前往以下科室：</div>
          <div className="divide-y divide-line">
            {depts.map((d) => (
              <div key={d.dept} className="flex items-center justify-between gap-3 py-2.5 first:pt-1 last:pb-1">
                <div>
                  <div className="flex items-center gap-2 font-semibold text-ink text-sm">
                    {d.dept}
                    {d.primary && <span className="chip !py-0 !text-[10px]">首选</span>}
                  </div>
                  <div className="text-xs text-muted mt-0.5">{d.reason}</div>
                </div>
                <button
                  onClick={() => onActionText(d.action_text)}
                  className="btn btn-ghost !py-1.5 !px-3 text-xs text-brand border-brand/30 hover:bg-brand hover:text-white shrink-0"
                  data-testid={`book-dept-${d.dept}`}
                >
                  查医院 <ChevronRight size={14} />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {bookCard && <EmbeddedBookingCard initial={bookCard} onOpenHospital={onOpenHospital} onOpenRecords={onOpenRecords} />}
    </div>
  );
}

function EmbeddedBookingCard({
  initial,
  onOpenHospital,
  onOpenRecords,
}: {
  initial: NonNullable<ChatMessage["meta"]>["booking_card"] & object;
  onOpenHospital: (h: LbsHospital, dept: string) => void;
  onOpenRecords: () => void;
}) {
  const [mode, setMode] = useState<"dept" | "hospital" | "symptom">("dept");
  const [hospitals, setHospitals] = useState<LbsHospital[]>(initial.hospitals);
  const [city, setCity] = useState(initial.city);
  const [provider, setProvider] = useState(initial.provider);
  const [switchError, setSwitchError] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [loading, setLoading] = useState(false);

  async function switchMode(m: "dept" | "hospital" | "symptom") {
    setSwitchError(false);
    setLoading(true);
    try {
      const r = await api.lbsHospitals({
        city,
        lat: initial.lat,
        lon: initial.lon,
        dept: initial.target_dept,
        mode: m,
        limit: 12,
      });
      setHospitals(r.hospitals);
      setCity(r.city);
      setMode(m);
      setProvider(r.provider);
    } catch {
      setSwitchError(true);
    } finally {
      setLoading(false);
    }
  }

  const visible = showAll ? hospitals : hospitals.slice(0, 3);

  return (
    <div className="max-w-[92%] rounded-2xl border border-brand/25 bg-white p-4 shadow-xs" data-testid="embedded-booking-card">
      <div className="flex flex-wrap items-center justify-between gap-2 pb-2.5">
        <div>
          <div className="flex items-center gap-1.5 text-sm font-bold text-ink">
            <Building2 size={16} className="text-brand" />
            查医院 · {city}
          </div>
          <div className="text-xs text-muted">
            <b className="text-brand">{initial.target_dept}</b> · {provider === "local_fallback" ? "本地示例，请勿按示例地址导航" : "地图检索结果"} · 科室与号源未核实，仅可模拟挂号
          </div>
        </div>
        <button onClick={onOpenRecords} className="text-xs font-medium text-brand hover:underline flex items-center gap-0.5" data-testid="card-records-link">
          挂号记录 <ChevronRight size={13} />
        </button>
      </div>

      {provider === "osm_nominatim_mcp" && (
        <a className="mb-2 block text-[11px] text-muted underline" href="https://www.openstreetmap.org/copyright" rel="noreferrer" target="_blank">
          © OpenStreetMap 贡献者
        </a>
      )}
      {provider === "amap_mcp" && <div className="mb-2 text-[11px] text-muted">地图数据来自高德地图</div>}
      <div className="mb-3 grid grid-cols-3 gap-1.5 rounded-xl bg-surface p-1 text-xs">
        {([
          ["dept", "按科室挂号"],
          ["hospital", "按医院挂号"],
          ["symptom", "按症状挂号"],
        ] as const).map(([k, label]) => (
          <button
            key={k}
            disabled={loading} onClick={() => switchMode(k)}
            className={`rounded-lg py-1.5 font-medium transition ${mode === k ? "bg-white text-brand shadow-xs" : "text-muted hover:text-ink"}`}
            data-testid={`booking-mode-${k}`}
          >
            {label}
          </button>
        ))}
      </div>

      {switchError && <p role="alert" className="text-sm text-red-700">更新未成功，已保留上次结果，请重试。</p>}
      {loading ? <div className="py-6 text-center text-xs text-muted">正在更新医院列表…</div> : (
        <div className="divide-y divide-line" data-testid="embedded-hospital-list">
          {visible.map((h) => (
            <button
              key={h.id}
              onClick={() => onOpenHospital(h, h.target_dept || initial.target_dept)}
              className="flex w-full items-center justify-between gap-3 py-3 text-left transition hover:bg-brand-soft/30 px-1.5 rounded-lg"
              data-testid={`lbs-hosp-${h.id}`}
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="truncate font-semibold text-sm text-ink">{h.name}</span>
                  <span className="text-xs text-brand">模拟挂号</span>
                </div>
                <div className="mt-1 truncate text-xs text-muted">
                  {provider === "local_fallback" ? "示例医院" : <><b className="text-ink tabular-nums">距{initial.distance_origin === "gps" ? "定位点" : initial.distance_origin === "city" ? "城市中心" : "查询点"}约 {h.distance_km} km</b> · {h.address}</>}
                </div>
              </div>
              <ChevronRight size={16} className="shrink-0 text-muted" />
            </button>
          ))}
        </div>
      )}

      {hospitals.length > 3 && (
        <button
          onClick={() => setShowAll(!showAll)}
          className="mt-2 w-full border-t border-line pt-2.5 text-center text-xs font-medium text-brand hover:underline"
          data-testid="toggle-more-hospitals"
        >
          {showAll ? "收起医院列表" : `共 ${hospitals.length} 家医院 >`}
        </button>
      )}
    </div>
  );
}
