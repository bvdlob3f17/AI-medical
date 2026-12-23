import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CalendarCheck, Download, FileText, Printer, Send, Stethoscope, X } from "lucide-react";
import { api } from "../api/client";
import type { Appointment, Doctor, Education, Report } from "../types";
import { ErrorBox, genderLabel, LevelBadge, Spinner, TIER_LABEL } from "./ui";

function toMarkdown(r: Report) {
  const p = r.record;
  return [
    `# 预问诊导诊单`,
    `- 生成时间：${r.created_at}`,
    `- 患者：${genderLabel(r.patient.gender)} ${r.patient.age ?? "—"} 岁`,
    `- 病情分级：${r.level_meta.label}（${r.level_meta.zone}）`,
    `- 推荐科室：${r.primary_dept}`,
    ``,
    `## 主诉\n${p.chief_complaint}`,
    `## 现病史\n${p.history}`,
    `## AI 印象\n${p.ai_impression}`,
    `## 疑似病情\n${r.candidates.slice(0, 5).map((c) => `- ${c.name}（${c.icd10}）${(c.prob * 100).toFixed(1)}%`).join("\n")}`,
    `## 建议检查\n${p.suggested_exams.map((e) => `- ${e}`).join("\n") || "-"}`,
    ``,
    `> ${r.disclaimer}`,
  ].join("\n");
}

export default function ReportAndDoctorView({ sessionId, onGoTriage }: { sessionId: string | null; onGoTriage: () => void }) {
  const [report, setReport] = useState<Report | null>(null);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState("");
  const [booking, setBooking] = useState<Doctor | null>(null);
  const [done, setDone] = useState<Appointment | null>(null);
  const [edu, setEdu] = useState<Education | null>(null);
  const [syncing, setSyncing] = useState(false);

  const load = useCallback(async () => {
    if (!sessionId) return;
    setLoading(true);
    setErr("");
    try {
      const r = await api.report(sessionId);
      setReport(r);
      const d = await api.doctors({ session_id: sessionId });
      setDoctors(d.items);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => { load(); }, [load]);

  if (!sessionId) {
    return (
      <div className="card p-10 text-center">
        <FileText className="mx-auto mb-3 text-muted" size={36} />
        <p className="text-muted">还没有导诊记录。请先在“智能分诊”或“人体导诊”中完成一次导诊。</p>
        <button className="btn btn-primary mt-4" onClick={onGoTriage}>去分诊</button>
      </div>
    );
  }
  if (loading && !report) return <Spinner text="正在生成导诊报告…" />;
  if (err) return <ErrorBox msg={err} />;
  if (!report) return null;

  async function sync() {
    setSyncing(true);
    try {
      await api.hisSync(report!.session_id);
      setReport({ ...report!, his_status: "synced" });
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setSyncing(false);
    }
  }

  function download() {
    const blob = new Blob([toMarkdown(report!)], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `预问诊导诊单-${report!.session_id}.md`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const his = report.his_status ?? "none";
  const max = Math.max(...report.candidates.map((c) => c.prob), 0.01);

  return (
    <div className="space-y-4" data-testid="report-view">
      {report.emergency && (
        <div className="alert-pulse rounded-xl border-2 border-red-500 bg-red-50 p-4" role="alert">
          <div className="flex items-center gap-2 text-lg font-bold text-red-700"><AlertTriangle />检测到急症信号 · {report.level_meta.label}</div>
          {report.red_flags.map((f) => <p key={f.id} className="mt-1 text-sm text-red-800"><b>{f.name}：</b>{f.advice}</p>)}
          {report.red_flags.length === 0 && <p className="mt-1 text-sm text-red-800">根据症状推断病情危重，请尽快前往三级医院急诊，必要时拨打 120。</p>}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="card p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center gap-3">
            <h2 className="text-lg font-semibold">AI 辅助自查报告</h2>
            <LevelBadge meta={report.level_meta} />
            <span className="chip">
              {report.engine === "llm" ? `AI Multi-Agent（${report.model_name || "LLM"}）` : "内置医学认知引擎"}
            </span>
            <div className="ml-auto flex gap-2 no-print">
              <button className="btn btn-ghost" onClick={download}><Download size={15} />导出</button>
              <button className="btn btn-ghost" onClick={() => window.print()}><Printer size={15} />打印</button>
            </div>
          </div>
          <p className="mt-3 rounded-lg bg-brand-soft p-3 text-sm text-brand" data-testid="report-summary">{report.summary}</p>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <div className="text-sm text-muted">首选科室</div>
              <div className="text-2xl font-bold text-brand" data-testid="primary-dept">{report.primary_dept}</div>
              {report.alt_depts.length > 0 && <div className="mt-1 text-sm text-muted">备选：{report.alt_depts.join("、")}</div>}
              {report.dept_note && <div className="mt-2 rounded bg-amber-50 p-2 text-xs text-amber-800">{report.dept_note}</div>}
            </div>
            <div>
              <div className="text-sm text-muted">建议处置</div>
              <div className="font-medium">{report.level_meta.wait}（{report.level_meta.desc}）</div>
              <div className="mt-1 text-sm text-muted">推荐就诊层级：<b className="text-ink">{TIER_LABEL[report.referral.recommended_tier]}</b></div>
            </div>
          </div>

          {report.clinical_reasoning && (
            <div className="mt-3 rounded-lg border border-line bg-surface p-3 text-xs leading-relaxed text-ink">
              <b className="text-brand">AI 临床推理思路：</b>{report.clinical_reasoning}
            </div>
          )}
          {report.care_advice && (
            <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50/70 p-2.5 text-xs text-amber-900">
              <b>就诊前注意与急诊警示：</b>{report.care_advice}
            </div>
          )}

          <h3 className="mb-2 mt-5 text-sm font-semibold">疑似病情（AI + 贝叶斯循证排序，仅供参考）</h3>
          <div className="space-y-2.5" data-testid="report-candidates">
            {report.candidates.slice(0, 5).map((c) => (
              <button key={c.disease_id} className="block w-full text-left" onClick={() => setEdu(report.education.find((e) => e.id === c.disease_id) ?? null)}>
                <div className="flex justify-between text-sm">
                  <span>{c.name} <span className="text-xs text-muted">ICD-10 {c.icd10} · {c.dept}</span></span>
                  <span className="tabular-nums font-medium">{(c.prob * 100).toFixed(1)}%</span>
                </div>
                <div className="mt-1 h-2 overflow-hidden rounded bg-line"><div className="h-full rounded bg-gradient-to-r from-brand to-accent" style={{ width: `${(c.prob / max) * 100}%` }} /></div>
              </button>
            ))}
          </div>

          {report.exams.length > 0 && (
            <>
              <h3 className="mb-2 mt-5 text-sm font-semibold">建议检查</h3>
              <div className="flex flex-wrap gap-1.5">{report.exams.map((e) => <span key={e} className="chip">{e}</span>)}</div>
            </>
          )}

          {report.rag_citations && report.rag_citations.length > 0 && (
            <div className="mt-5" data-testid="rag-citations">
              <h3 className="mb-2 text-sm font-semibold">RAG 循证医学指南依据</h3>
              <div className="grid gap-2 sm:grid-cols-2">
                {report.rag_citations.slice(0, 4).map((c) => (
                  <div key={c.disease_id} className="rounded-xl border border-line bg-surface/60 p-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2 font-semibold text-ink">
                      <span>{c.name}（{c.icd10}）</span>
                      <span className="text-brand tabular-nums">相关度 {Math.round(c.score * 100)}%</span>
                    </div>
                    <div className="mt-1 text-[11px] text-muted line-clamp-2">{c.overview}</div>
                    <div className="mt-1 text-[10px] text-brand">{c.source}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        <section className="card p-5">
          <h3 className="flex items-center gap-2 font-semibold"><FileText size={16} className="text-brand" />结构化预问诊病历（SOAP）</h3>
          {report.soap_note ? (
            <dl className="mt-3 space-y-2 text-xs leading-relaxed">
              <div className="rounded-lg bg-surface p-2"><dt className="font-semibold text-brand">S · 主观资料</dt><dd className="mt-0.5">{report.soap_note.subjective}</dd></div>
              <div className="rounded-lg bg-surface p-2"><dt className="font-semibold text-brand">O · 客观与体征</dt><dd className="mt-0.5">{report.soap_note.objective}</dd></div>
              <div className="rounded-lg bg-surface p-2"><dt className="font-semibold text-brand">A · 分诊评估</dt><dd className="mt-0.5">{report.soap_note.assessment}</dd></div>
              <div className="rounded-lg bg-surface p-2"><dt className="font-semibold text-brand">P · 就诊计划</dt><dd className="mt-0.5">{report.soap_note.plan}</dd></div>
            </dl>
          ) : (
            <dl className="mt-3 space-y-2.5 text-sm">
              <div><dt className="text-muted">主诉</dt><dd>{report.record.chief_complaint}</dd></div>
              <div><dt className="text-muted">现病史</dt><dd>{report.record.history}</dd></div>
              <div><dt className="text-muted">AI 印象</dt><dd>{report.record.ai_impression}</dd></div>
            </dl>
          )}
          <button className="btn btn-primary mt-4 w-full no-print" disabled={his !== "none" || syncing} onClick={sync} data-testid="his-sync">
            <Send size={15} />{his === "none" ? (syncing ? "同步中…" : "同步至 HIS 医生工作站") : his === "synced" ? "已同步至 HIS，待接诊" : "医生已接诊"}
          </button>
        </section>
      </div>

      <section className="card p-5">
        <div className="mb-3 flex items-center gap-2"><Stethoscope className="text-brand" size={18} /><h2 className="font-semibold">精准导医 · 推荐医生</h2>
          <span className="text-xs text-muted">按科室匹配、擅长病种、职称、号源、医院层级综合排序</span></div>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid="doctor-list">
          {doctors.slice(0, 6).map((d) => (
            <div key={d.id} className="rounded-xl border border-line p-4 hover:border-brand/50">
              <div className="flex items-start justify-between">
                <div>
                  <div className="font-semibold">{d.name} <span className="text-sm font-normal text-muted">{d.title}</span></div>
                  <div className="text-xs text-muted">{d.hospital_name} · {d.dept}</div>
                </div>
                <div className="text-right"><div className="text-lg font-bold text-brand">{d.match_percent}%</div><div className="text-[11px] text-muted">匹配度</div></div>
              </div>
              <p className="mt-2 text-xs text-muted">擅长：{d.specialties.join("、")}</p>
              <div className="mt-2 flex flex-wrap gap-1">{(d.reasons ?? []).slice(0, 3).map((r) => <span key={r} className="chip !text-[11px]">{r}</span>)}</div>
              <button className="btn btn-primary mt-3 w-full no-print" onClick={() => setBooking(d)} disabled={d.remaining_slots === 0} data-testid={`book-${d.id}`}>
                <CalendarCheck size={15} />{d.remaining_slots ? `预约挂号 · ¥${d.fee}` : "号源已满"}
              </button>
            </div>
          ))}
        </div>
      </section>

      <p className="text-center text-xs text-muted">{report.disclaimer}</p>

      {booking && <BookingModal doctor={booking} sessionId={report.session_id} onClose={() => setBooking(null)}
        onDone={(a) => { setBooking(null); setDone(a); load(); }} />}
      {done && <Voucher a={done} onClose={() => setDone(null)} />}
      {edu && <EduModal e={edu} onClose={() => setEdu(null)} />}
    </div>
  );
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/40 p-4" role="dialog" aria-modal="true" aria-label={title}>
      <div className="fade-up max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
        <div className="mb-3 flex items-center justify-between"><h3 className="text-lg font-semibold">{title}</h3>
          <button onClick={onClose} aria-label="关闭" className="rounded p-1 hover:bg-surface"><X size={18} /></button></div>
        {children}
      </div>
    </div>
  );
}

function BookingModal({ doctor, sessionId, onClose, onDone }: { doctor: Doctor; sessionId: string; onClose: () => void; onDone: (a: Appointment) => void }) {
  const [slot, setSlot] = useState(doctor.slots.find((s) => s.remaining > 0)?.slot ?? "");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function submit() {
    setBusy(true);
    setErr("");
    try {
      onDone(await api.book({ session_id: sessionId, doctor_id: doctor.id, patient_name: name.trim(), phone: phone.trim(), slot }));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={`预约 ${doctor.name} ${doctor.title}`} onClose={onClose}>
      <p className="mb-3 text-sm text-muted">{doctor.hospital_name} · {doctor.dept} · 挂号费 ¥{doctor.fee}</p>
      <div className="mb-3 grid grid-cols-2 gap-2">
        {doctor.slots.map((s) => (
          <button key={s.slot} disabled={s.remaining === 0} onClick={() => setSlot(s.slot)}
            className={`rounded-lg border px-3 py-2 text-sm ${slot === s.slot ? "border-brand bg-brand-soft text-brand" : "border-line"} disabled:opacity-40`} data-testid={`slot-${s.slot}`}>
            {s.label}<span className="ml-1 text-xs text-muted">余 {s.remaining}</span>
          </button>
        ))}
      </div>
      <div className="space-y-2">
        <input className="input" placeholder="就诊人姓名" value={name} onChange={(e) => setName(e.target.value)} maxLength={20} data-testid="patient-name" />
        <input className="input" placeholder="手机号（11 位）" value={phone} onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 11))} data-testid="patient-phone" />
      </div>
      {err && <div className="mt-2"><ErrorBox msg={err} /></div>}
      <button className="btn btn-primary mt-4 w-full" disabled={busy || !name.trim() || phone.length !== 11 || !slot} onClick={submit} data-testid="confirm-book">
        {busy ? "提交中…" : "确认预约"}
      </button>
    </Modal>
  );
}

function Voucher({ a, onClose }: { a: Appointment; onClose: () => void }) {
  return (
    <Modal title="预约成功 · 电子挂号凭证" onClose={onClose}>
      <div className="rounded-xl border-2 border-dashed border-brand/40 bg-brand-soft/50 p-4 text-sm" data-testid="voucher">
        <div className="mb-2 text-center text-2xl font-bold text-brand">{a.appointment_id}</div>
        <dl className="grid grid-cols-[80px_1fr] gap-y-1.5">
          <dt className="text-muted">就诊人</dt><dd>{a.patient_name}（{a.phone}）</dd>
          <dt className="text-muted">医生</dt><dd>{a.doctor} {a.title}</dd>
          <dt className="text-muted">科室</dt><dd>{a.dept}</dd>
          <dt className="text-muted">医院</dt><dd>{a.hospital}（{a.address}）</dd>
          <dt className="text-muted">时间</dt><dd>{a.slot_label}</dd>
          <dt className="text-muted">排队序号</dt><dd>第 {a.queue_no} 位</dd>
          <dt className="text-muted">挂号费</dt><dd>¥{a.fee}</dd>
        </dl>
      </div>
      <p className="mt-3 text-xs text-muted">{a.tips}</p>
      <button className="btn btn-primary mt-3 w-full" onClick={onClose}>完成</button>
    </Modal>
  );
}

export function EduModal({ e, onClose }: { e: Education; onClose: () => void }) {
  return (
    <Modal title={`${e.name}（${e.icd10}）`} onClose={onClose}>
      <EduBody e={e} />
    </Modal>
  );
}

export function EduBody({ e }: { e: Education }) {
  const rows: [string, string][] = [["概述", e.overview], ["护理与预防", e.care], ["用药安全", e.medication]];
  return (
    <div className="space-y-3 text-sm">
      {rows.map(([k, v]) => (
        <div key={k}><div className="mb-0.5 font-semibold text-brand">{k}</div><p className="leading-relaxed">{v}</p></div>
      ))}
      {e.exams?.length > 0 && <div><div className="mb-0.5 font-semibold text-brand">建议检查</div><p>{e.exams.join("、")}</p></div>}
      <div className="rounded bg-surface p-2 text-xs text-muted">参考来源：{e.source}。以上为健康科普，不能替代医生诊断。</div>
    </div>
  );
}
