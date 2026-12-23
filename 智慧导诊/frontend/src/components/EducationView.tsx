import { useEffect, useState } from "react";
import { BookOpen, Building, Search } from "lucide-react";
import { api } from "../api/client";
import type { Dept, DiseaseBrief, Education, Meta } from "../types";
import { EduBody } from "./ReportAndDoctorView";
import { ErrorBox, LevelBadge, Spinner } from "./ui";

const LV_META = {
  1: { label: "Ⅰ级 濒危", zone: "红区", color: "red" as const, wait: "立即", desc: "" },
  2: { label: "Ⅱ级 危重", zone: "橙区", color: "orange" as const, wait: "10-20m", desc: "" },
  3: { label: "Ⅲ级 急症", zone: "黄区", color: "yellow" as const, wait: "30-60m", desc: "" },
  4: { label: "Ⅳ级 非急症", zone: "绿区", color: "green" as const, wait: "常规", desc: "" },
};

export default function EducationView({ hospitalType, meta }: { hospitalType: string; meta: Meta | null }) {
  const [sub, setSub] = useState<"diseases" | "depts">("diseases");
  const [q, setQ] = useState("");
  const [diseases, setDiseases] = useState<DiseaseBrief[]>([]);
  const [selected, setSelected] = useState<Education | null>(null);
  const [depts, setDepts] = useState<Dept[]>([]);
  const [cat, setCat] = useState("");
  const [scopeHospital, setScopeHospital] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    setBusy(true);
    setErr("");
    api.diseases(q || undefined)
      .then((r) => {
        setDiseases(r.items);
        if (r.items[0] && !selected) return api.disease(r.items[0].id).then(setSelected);
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  useEffect(() => {
    if (sub !== "depts") return;
    setBusy(true);
    api.departments(q || undefined, scopeHospital ? hospitalType : undefined, cat || undefined)
      .then((r) => setDepts(r.items))
      .catch((e: Error) => setErr(e.message))
      .finally(() => setBusy(false));
  }, [sub, q, cat, scopeHospital, hospitalType]);

  function openDisease(id: string) {
    api.disease(id).then(setSelected).catch((e: Error) => setErr(e.message));
  }

  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <div className="inline-flex rounded-lg border border-line p-0.5 text-sm">
          <button onClick={() => setSub("diseases")} data-testid="sub-diseases"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 ${sub === "diseases" ? "bg-brand text-white" : "text-muted"}`}>
            <BookOpen size={15} />健康宣教百科
          </button>
          <button onClick={() => setSub("depts")} data-testid="sub-depts"
            className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 ${sub === "depts" ? "bg-brand text-white" : "text-muted"}`}>
            <Building size={15} />{meta?.counts.departments ?? 169} 临床科室目录
          </button>
        </div>
        <div className="relative flex-1 min-w-[220px]">
          <Search size={15} className="absolute left-3 top-2.5 text-muted" />
          <input className="input !pl-9" placeholder={sub === "diseases" ? "搜索疾病名、ICD-10 或症状…" : "搜索科室名称或大类…"}
            value={q} onChange={(e) => setQ(e.target.value)} data-testid="edu-search" />
        </div>
        {sub === "depts" && (
          <>
            <select className="input !w-36" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="科室大类">
              <option value="">全部大类</option>
              {meta?.categories.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <label className="flex items-center gap-1.5 text-sm text-muted">
              <input type="checkbox" checked={scopeHospital} onChange={(e) => setScopeHospital(e.target.checked)} />
              仅看当前医院类型开放科室
            </label>
          </>
        )}
      </div>

      {err && <ErrorBox msg={err} />}

      {sub === "diseases" ? (
        <div className="grid gap-4 lg:grid-cols-[380px_minmax(0,1fr)]">
          <div className="card max-h-[640px] divide-y divide-line overflow-y-auto" data-testid="disease-list">
            {busy && diseases.length === 0 ? <Spinner /> : diseases.map((d) => (
              <button key={d.id} onClick={() => openDisease(d.id)}
                className={`block w-full px-4 py-3 text-left transition hover:bg-surface ${selected?.id === d.id ? "bg-brand-soft/70" : ""}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{d.name}</span>
                  <span className="text-xs text-muted">{d.icd10}</span>
                </div>
                <div className="mt-1 flex items-center justify-between text-xs text-muted">
                  <span>{d.dept}</span>
                  <LevelBadge meta={LV_META[d.level as 1 | 2 | 3 | 4]} />
                </div>
              </button>
            ))}
            {!busy && diseases.length === 0 && <div className="p-6 text-center text-sm text-muted">未找到匹配的疾病</div>}
          </div>
          <div className="card p-5" data-testid="disease-detail">
            {selected ? (
              <>
                <div className="mb-3 flex flex-wrap items-center gap-2 border-b border-line pb-3">
                  <h2 className="text-xl font-bold">{selected.name}</h2>
                  <span className="chip">{selected.icd10}</span>
                  <span className="chip">{selected.dept}</span>
                  <LevelBadge meta={LV_META[selected.level as 1 | 2 | 3 | 4]} />
                </div>
                <EduBody e={selected} />
                {selected.symptoms.length > 0 && (
                  <div className="mt-4">
                    <div className="mb-1.5 text-sm font-semibold text-brand">常见关联症状</div>
                    <div className="flex flex-wrap gap-1.5">
                      {selected.symptoms.map((s) => <span key={s.id} className="chip">{s.name}</span>)}
                    </div>
                  </div>
                )}
              </>
            ) : <Spinner />}
          </div>
        </div>
      ) : (
        <div className="card p-4">
          <div className="mb-3 text-sm text-muted" data-testid="dept-count">共 <b className="text-ink">{depts.length}</b> 个科室</div>
          <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4" data-testid="dept-grid">
            {depts.map((d) => (
              <div key={d.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
                <span className="font-medium">{d.name}</span>
                <span className="text-xs text-muted">{d.category}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
