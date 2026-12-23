import { useEffect, useState } from "react";
import { Activity, BookOpen, Building2, ClipboardList, Hospital, ShieldAlert, Stethoscope, UserRound } from "lucide-react";
import type { ReactNode } from "react";
import type { Meta } from "../types";

export type TabId = "triage" | "body" | "report" | "edu" | "tier" | "ops";

const TABS: { id: TabId; label: string; icon: ReactNode }[] = [
  { id: "triage", label: "智慧导诊", icon: <Stethoscope size={16} /> },
  { id: "body", label: "人体导诊", icon: <UserRound size={16} /> },
  { id: "report", label: "自查报告·导医", icon: <ClipboardList size={16} /> },
  { id: "edu", label: "健康宣教", icon: <BookOpen size={16} /> },
  { id: "tier", label: "分级诊疗", icon: <Building2 size={16} /> },
  { id: "ops", label: "运营·HIS", icon: <Activity size={16} /> },
];

interface Props {
  tab: TabId;
  onTab: (t: TabId) => void;
  meta: Meta | null;
  hospitalType: string;
  onHospitalType: (v: string) => void;
  children: ReactNode;
}

export default function Layout({ tab, onTab, meta, hospitalType, onHospitalType, children }: Props) {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(t);
  }, []);
  return (
    <div className="triage-layout flex min-h-full flex-col">
      <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-2.5">
          <div className="flex items-center gap-2.5">
            <div className="grid h-9 w-9 place-items-center rounded-xl bg-brand text-white"><Hospital size={20} /></div>
            <div className="leading-tight">
              <div className="text-base font-bold text-ink">讯医智导</div>
              <div className="text-[11px] text-muted">智能导诊系统 · 用人工智能守护生命健康</div>
            </div>
          </div>
          <nav aria-label="导诊功能" className="flex flex-1 flex-wrap gap-1">
            {TABS.map((t) => (
              <button
                key={t.id}
                onClick={() => onTab(t.id)}
                data-testid={`tab-${t.id}`}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                  tab === t.id ? "bg-brand text-white" : "text-muted hover:bg-brand-soft hover:text-brand"
                }`}
              >
                {t.icon}
                {t.label}
              </button>
            ))}
          </nav>
          <div className="flex items-center gap-2 text-sm">
            <span className="hidden text-muted md:inline">医院场景</span>
            <select
              className="input !w-40 !py-1.5"
              value={hospitalType}
              onChange={(e) => onHospitalType(e.target.value)}
              aria-label="医院场景"
            >
              {meta?.hospital_types.map((h) => <option key={h.id} value={h.id}>{h.label}</option>)}
            </select>
            <span className="hidden text-xs text-muted lg:inline">{now.toLocaleString("zh-CN", { hour12: false })}</span>
          </div>
        </div>
        {meta && (
          <div className="border-t border-line bg-brand-soft/60 px-4 py-1 text-center text-[12px] text-brand">
            分诊覆盖 {meta.counts.departments} 个科室 · {meta.counts.symptoms} 种症状 · {meta.counts.diseases} 种疾病自查 · 适配综合医院及肿瘤、口腔、心血管、精神等专科医院
          </div>
        )}
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-5">{children}</main>
      <footer className="border-t border-line bg-white py-3 text-center text-xs text-muted">
        <ShieldAlert size={13} className="mr-1 inline text-amber-600" />
        导诊结果仅供就医参考，不能代替医生诊断。紧急情况请拨打 120。排班和挂号为模拟数据。
      </footer>
    </div>
  );
}
