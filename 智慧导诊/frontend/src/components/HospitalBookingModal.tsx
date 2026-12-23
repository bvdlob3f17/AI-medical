import { useEffect, useState } from "react";
import { Building2, CalendarCheck, CheckCircle2, Copy, ExternalLink, MapPin, ShieldCheck, Smartphone, X } from "lucide-react";
import { api } from "../api/client";
import type { Appointment, Doctor, LbsHospital, MiniProgramHandoff } from "../types";
import { ErrorBox, Spinner } from "./ui";

interface Props {
  hospital: LbsHospital;
  initialDept: string;
  sessionId?: string | null;
  onClose: () => void;
  onBooked: (a: Appointment) => void;
}

export default function HospitalBookingModal({ hospital, initialDept, sessionId, onClose, onBooked }: Props) {
  const [dept, setDept] = useState(initialDept || hospital.target_dept || hospital.recommended_depts[0] || "全科医学科");
  const [tab, setTab] = useState<"in_app" | "miniprogram">("in_app");
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedDoc, setSelectedDoc] = useState<Doctor | null>(null);
  const [slot, setSlot] = useState("");
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [voucher, setVoucher] = useState<Appointment | null>(null);
  const [handoff, setHandoff] = useState<MiniProgramHandoff | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    setLoading(true);
    setErr("");
    setHandoff(null);
    api.lbsHospitalSlots(hospital.id, hospital.name, dept)
      .then((r) => {
        setDoctors(r.doctors);
        const first = r.doctors[0] || null;
        setSelectedDoc(first);
        setSlot(first?.slots.find((s) => s.remaining > 0)?.slot ?? "");
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setLoading(false));
  }, [hospital.id, hospital.name, dept]);

  async function submitInApp() {
    if (!selectedDoc || !slot) return;
    setBusy(true);
    setErr("");
    try {
      const a = await api.book({
        session_id: sessionId,
        doctor_id: selectedDoc.id,
        patient_name: name.trim(),
        phone: phone.trim(),
        slot,
        hospital_name: hospital.name,
        dept_name: dept,
        doctor_name: selectedDoc.name,
        fee: selectedDoc.fee,
        channel: "in_app",
      });
      setVoucher(a);
      onBooked(a);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function issueHandoff() {
    setBusy(true);
    setErr("");
    try {
      const h = await api.miniprogramHandoff({
        session_id: sessionId,
        hospital_id: hospital.id,
        hospital_name: hospital.name,
        dept_name: dept,
        doctor_id: selectedDoc?.id || "",
        doctor_name: selectedDoc?.name || "",
        slot,
        fee: selectedDoc?.fee || 50,
      });
      setHandoff(h);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function simulateCallback() {
    if (!handoff) return;
    setBusy(true);
    setErr("");
    try {
      const a = await api.miniprogramCallback({
        ticket: handoff.ticket,
        patient_name: name.trim(),
        phone: phone.trim(),
        slot: slot || undefined,
      });
      setVoucher(a);
      onBooked(a);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function copyJson() {
    if (!handoff) return;
    navigator.clipboard?.writeText(JSON.stringify(handoff.wx_navigate_params, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-black/45 p-4" role="dialog" aria-modal="true" data-testid="hospital-booking-modal">
      <div className="fade-up max-h-[92vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
        <div className="flex items-start justify-between gap-3 border-b border-line pb-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Building2 size={18} className="text-brand" />
              <h3 className="text-lg font-bold text-ink">{hospital.name}</h3>
              <span className="chip">模拟挂号</span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-xs text-muted">
              <MapPin size={12} />{hospital.source === "local_fallback" ? "本地示例，请勿按此就医" : hospital.address}
              <span className="text-brand">科室、医生及号源为模拟数据，不能用于实际就诊。</span>
            </div>
          </div>
          <button onClick={onClose} aria-label="关闭" className="rounded-lg p-1 hover:bg-surface"><X size={18} /></button>
        </div>

        {voucher ? (
          <div className="mt-4 space-y-4" data-testid="hospital-voucher">
            <div className="rounded-xl border-2 border-dashed border-brand/40 bg-brand-soft/50 p-4 text-sm">
              <div className="mb-1 flex items-center justify-center gap-1.5 text-emerald-700 font-semibold">
                <CheckCircle2 size={18} />模拟预约完成（{voucher.channel === "miniprogram" ? "医院小程序通道" : "院内模拟挂号"}）
              </div>
              <div className="mb-3 text-center text-2xl font-bold text-brand">{voucher.appointment_id}</div>
              <dl className="grid grid-cols-[88px_1fr] gap-y-1.5">
                <dt className="text-muted">就诊医院</dt><dd>{voucher.hospital}</dd>
                <dt className="text-muted">就诊科室</dt><dd>{voucher.dept}</dd>
                <dt className="text-muted">接诊专家</dt><dd>{voucher.doctor} {voucher.title}</dd>
                <dt className="text-muted">就诊时段</dt><dd>{voucher.slot_label}</dd>
                <dt className="text-muted">就诊人</dt><dd>{voucher.patient_name}（{voucher.phone}）</dd>
                <dt className="text-muted">挂号费</dt><dd>¥{voucher.fee}</dd>
              </dl>
            </div>
            <button className="btn btn-primary w-full" onClick={onClose}>完成</button>
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <div>
              <div className="mb-1.5 text-xs font-medium text-muted">选择推荐就诊科室（模拟接入医院科室目录）</div>
              <div className="flex flex-wrap gap-1.5">
                {hospital.recommended_depts.map((d) => (
                  <button
                    key={d}
                    onClick={() => setDept(d)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                      dept === d ? "border-brand bg-brand text-white" : "border-line bg-surface text-ink hover:border-brand/50"
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>

            <div className="inline-flex rounded-xl border border-line bg-surface p-1 text-sm">
              <button
                onClick={() => setTab("in_app")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${tab === "in_app" ? "bg-white text-brand shadow-xs" : "text-muted"}`}
                data-testid="tab-in-app-book"
              >
                <CalendarCheck size={15} />院内模拟科室挂号
              </button>
              <button
                onClick={() => setTab("miniprogram")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium ${tab === "miniprogram" ? "bg-white text-brand shadow-xs" : "text-muted"}`}
                data-testid="tab-miniprogram-book"
              >
                <Smartphone size={15} />跳转医院小程序预约
              </button>
            </div>

            {loading ? <Spinner text="正在加载医院模拟排班…" /> : (
              <>
                <div className="grid gap-2 sm:grid-cols-3">
                  {doctors.map((d) => (
                    <button
                      key={d.id}
                      onClick={() => { setSelectedDoc(d); setSlot(d.slots.find((s) => s.remaining > 0)?.slot ?? ""); }}
                      className={`rounded-xl border p-3 text-left transition ${selectedDoc?.id === d.id ? "border-brand bg-brand-soft/60" : "border-line hover:border-brand/40"}`}
                    >
                      <div className="font-semibold text-sm">{d.name}</div>
                      <div className="text-xs text-muted">{d.title} · ¥{d.fee}</div>
                      <div className="mt-1 text-[11px] text-brand">模拟余号 {d.remaining_slots}</div>
                    </button>
                  ))}
                </div>

                {selectedDoc && (
                  <div className="grid grid-cols-3 gap-2">
                    {selectedDoc.slots.slice(0, 6).map((s) => (
                      <button
                        key={s.slot}
                        disabled={s.remaining === 0}
                        onClick={() => setSlot(s.slot)}
                        className={`rounded-lg border px-2 py-1.5 text-xs ${slot === s.slot ? "border-brand bg-brand-soft text-brand font-medium" : "border-line"} disabled:opacity-40`}
                      >
                        <div>{s.label}</div>
                        <div className="text-[10px] text-muted">余 {s.remaining}</div>
                      </button>
                    ))}
                  </div>
                )}

                {tab === "in_app" ? (
                  <div className="space-y-2.5 rounded-xl border border-line bg-surface/60 p-3.5">
                    <div className="grid gap-2 sm:grid-cols-2">
                      <input className="input" placeholder="就诊人姓名" value={name} onChange={(e) => setName(e.target.value)} data-testid="hosp-patient-name" />
                      <input className="input" placeholder="手机号（11 位）" value={phone} onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 11))} data-testid="hosp-patient-phone" />
                    </div>
                    {err && <ErrorBox msg={err} />}
                    <button
                      className="btn btn-primary w-full"
                      disabled={busy || !name.trim() || phone.length !== 11 || !slot || !selectedDoc}
                      onClick={submitInApp}
                      data-testid="hosp-confirm-book"
                    >
                      {busy ? "预约中…" : `确认模拟挂号（${dept} · ¥${selectedDoc?.fee ?? 50}）`}
                    </button>
                  </div>
                ) : (
                  <div className="space-y-3 rounded-xl border border-brand/30 bg-brand-soft/30 p-3.5" data-testid="miniprogram-panel">
                    <div className="flex items-start gap-2 text-xs text-ink">
                      <ShieldCheck size={16} className="mt-0.5 shrink-0 text-brand" />
                      <div>
                        <b>标准微信小程序挂号对接协议：</b>通过一次性短期授权票据（<code>ticket</code>）实现跨端/跨小程序跳转，
                        支持 <code>wx.navigateToMiniProgram</code> 与服务端 <code>urllink.generate</code>，严禁 URL 明文传输敏感医疗信息。
                      </div>
                    </div>

                    {!handoff ? (
                      <button className="btn btn-primary w-full" onClick={issueHandoff} disabled={busy} data-testid="issue-handoff-btn">
                        <ExternalLink size={15} />{busy ? "生成中…" : "生成医院小程序安全跳转凭证"}
                      </button>
                    ) : (
                      <div className="space-y-3" data-testid="handoff-result">
                        <div className="rounded-lg border border-line bg-white p-3 text-xs space-y-1">
                          <div><b>一次性 Ticket：</b><code className="text-brand">{handoff.ticket}</code>（有效期至 {handoff.expires_at}）</div>
                          <div><b>模式：</b>{handoff.mode === "wechat_live" ? "微信正式 URL Link" : "标准沙箱协议（配置 WECHAT_MINIAPP_APPID 可直出正式短链）"}</div>
                          <div><b>URL Link：</b><span className="break-all text-brand">{handoff.url_link}</span></div>
                          <div className="pt-1 flex items-center justify-between">
                            <b>wx.navigateToMiniProgram 参数：</b>
                            <button className="btn btn-ghost !py-0.5 !px-2 text-[11px]" onClick={copyJson}>
                              <Copy size={11} />{copied ? "已复制" : "复制 JSON"}
                            </button>
                          </div>
                          <pre className="overflow-x-auto rounded bg-surface p-2 text-[11px] text-ink">
                            {JSON.stringify(handoff.wx_navigate_params, null, 2)}
                          </pre>
                        </div>

                        <div className="rounded-lg border border-line bg-white p-3 space-y-2">
                          <div className="text-xs font-semibold text-ink">模拟医院小程序端确认完成预约（核销一次性 Ticket 回调）</div>
                          <div className="grid gap-2 sm:grid-cols-2">
                            <input className="input" placeholder="就诊人姓名" value={name} onChange={(e) => setName(e.target.value)} data-testid="mp-patient-name" />
                            <input className="input" placeholder="手机号（11 位）" value={phone} onChange={(e) => setPhone(e.target.value.replace(/\D/g, "").slice(0, 11))} data-testid="mp-patient-phone" />
                          </div>
                          <button
                            className="btn btn-primary w-full"
                            disabled={busy || !name.trim() || phone.length !== 11}
                            onClick={simulateCallback}
                            data-testid="mp-callback-btn"
                          >
                            {busy ? "核销中…" : "模拟小程序回调完成预约"}
                          </button>
                        </div>
                      </div>
                    )}
                    {err && <ErrorBox msg={err} />}
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
