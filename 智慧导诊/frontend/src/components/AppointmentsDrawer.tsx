import { useCallback, useEffect, useState } from "react";
import { CalendarX, ClipboardList, Smartphone, X } from "lucide-react";
import { api } from "../api/client";
import type { Appointment } from "../types";
import { ErrorBox, Spinner } from "./ui";

export default function AppointmentsDrawer({ onClose }: { onClose: () => void }) {
  const [items, setItems] = useState<Appointment[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [busyId, setBusyId] = useState("");

  const load = useCallback(() => {
    setLoading(true);
    setErr("");
    api.appointments()
      .then((r) => setItems(r.items))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  async function cancel(id: string) {
    setBusyId(id);
    setErr("");
    try {
      await api.cancelAppointment(id);
      load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusyId("");
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40" role="dialog" aria-modal="true" data-testid="appointments-drawer">
      <div className="flex h-full w-full max-w-md flex-col bg-white shadow-2xl">
        <div className="flex items-center justify-between border-b border-line px-5 py-4">
          <div className="flex items-center gap-2 font-bold text-ink">
            <ClipboardList size={18} className="text-brand" />我的挂号记录（{items.length}）
          </div>
          <button onClick={onClose} aria-label="关闭" className="rounded-lg p-1 hover:bg-surface"><X size={18} /></button>
        </div>

        <div className="flex-1 space-y-3 overflow-y-auto p-4">
          {err && <ErrorBox msg={err} />}
          {loading ? <Spinner text="正在加载挂号记录…" /> : items.length === 0 ? (
            <div className="py-12 text-center text-sm text-muted">暂无挂号记录</div>
          ) : items.map((a) => {
            const cancelled = a.status === "cancelled";
            return (
              <div key={a.appointment_id} className={`rounded-xl border p-3.5 text-sm ${cancelled ? "border-line bg-surface/60 opacity-70" : "border-line bg-white"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-brand">{a.appointment_id}</span>
                  <div className="flex items-center gap-1.5">
                    {a.channel === "miniprogram" && (
                      <span className="chip !text-[11px]"><Smartphone size={11} />小程序</span>
                    )}
                    <span className={`chip !text-[11px] ${cancelled ? "!bg-slate-200 !text-slate-600" : "!bg-emerald-50 !text-emerald-700"}`}>
                      {cancelled ? "已退号" : "已预约"}
                    </span>
                  </div>
                </div>
                <div className="mt-1.5 font-semibold text-ink">{a.hospital} · {a.dept}</div>
                <div className="mt-0.5 text-xs text-muted">医生：{a.doctor} {a.title} · ¥{a.fee}</div>
                <div className="mt-0.5 text-xs text-muted">就诊人：{a.patient_name}（{a.phone}）· {a.slot_label}</div>
                {!cancelled && (
                  <div className="mt-2.5 flex justify-end">
                    <button
                      className="btn btn-ghost !py-1 !px-2.5 text-xs text-red-600 hover:!border-red-300"
                      disabled={busyId === a.appointment_id}
                      onClick={() => cancel(a.appointment_id)}
                      data-testid={`cancel-${a.appointment_id}`}
                    >
                      <CalendarX size={13} />{busyId === a.appointment_id ? "退号中…" : "退号取消"}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
