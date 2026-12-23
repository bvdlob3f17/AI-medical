import { useEffect, useState } from "react";
import { Building2, CheckCircle2, LocateFixed, MapPin, ShieldCheck } from "lucide-react";
import { api } from "../api/client";
import type { Hospital, LbsHospital, Report } from "../types";
import HospitalBookingModal from "./HospitalBookingModal";
import { ErrorBox, LevelBadge, Spinner, TIER_LABEL } from "./ui";

const POLICY = [
  "基层首诊：常见病、多发病、慢性病优先到社区卫生服务中心就诊。",
  "急慢分治：急危重症直达三级医院，病情稳定后下转基层康复管理。",
  "双向转诊：基层无法明确诊治时，可经转诊通道转至上级医院。",
  "上下联动：三级医院与基层机构共享检查检验结果，减少重复检查。",
];

const CITIES = ["南昌市", "北京市", "上海市", "广州市", "杭州市", "合肥市", "武汉市", "成都市"];

export default function TieredHospitalView({ sessionId }: { sessionId: string | null }) {
  const [tiers, setTiers] = useState<{ id: string; label: string; note: string; order: number }[]>([]);
  const [policyHospitals, setPolicyHospitals] = useState<Hospital[]>([]);
  const [liveHospitals, setLiveHospitals] = useState<LbsHospital[]>([]);
  const [city, setCity] = useState("南昌市");
  const [provider, setProvider] = useState("");
  const [filter, setFilter] = useState("");
  const [sourceMode, setSourceMode] = useState<"live_mcp" | "policy_demo">("live_mcp");
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState("");
  const [booking, setBooking] = useState<LbsHospital | null>(null);

  useEffect(() => {
    setLoading(true);
    Promise.all([
      api.hospitals(),
      sessionId ? api.report(sessionId).catch(() => null) : Promise.resolve(null),
      api.lbsHospitals({ limit: 12 }),
    ])
      .then(([h, r, lbs]) => {
        setTiers(h.tiers.sort((a, b) => a.order - b.order));
        setPolicyHospitals(h.items);
        setReport(r);
        if (r) setFilter(r.referral.recommended_tier);
        setLiveHospitals(lbs.hospitals);
        setCity(lbs.city);
        setProvider(lbs.provider);
      })
      .catch((e: Error) => setErr(e.message))
      .finally(() => setLoading(false));
  }, [sessionId]);

  async function changeCity(c: string) {
    setCity(c);
    setLoading(true);
    try {
      const lbs = await api.lbsHospitals({ city: c, dept: report?.primary_dept, limit: 12 });
      setLiveHospitals(lbs.hospitals);
      setProvider(lbs.provider);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  if (loading && liveHospitals.length === 0) return <Spinner />;
  if (err) return <ErrorBox msg={err} />;

  const recTier = report?.referral.recommended_tier;
  const list = sourceMode === "live_mcp"
    ? (filter ? liveHospitals.filter((h) => h.tier === filter) : liveHospitals)
    : (filter ? policyHospitals.filter((h) => h.tier === filter) : policyHospitals);

  return (
    <div className="space-y-4" data-testid="tier-view">
      {report && (
        <section className="card border-brand/40 bg-brand-soft/40 p-5">
          <div className="flex flex-wrap items-center gap-3">
            <CheckCircle2 className="text-brand" />
            <h2 className="text-lg font-semibold">本次导诊分级诊疗建议：推荐前往「{TIER_LABEL[recTier!]}」</h2>
            <LevelBadge meta={report.level_meta} />
          </div>
          <p className="mt-2 text-sm text-ink">{report.referral.reason}</p>
        </section>
      )}

      <section className="card p-4">
        <div className="mb-2 flex items-center gap-2 text-sm font-semibold"><ShieldCheck size={16} className="text-brand" />国家分级诊疗政策原则</div>
        <div className="grid gap-2 md:grid-cols-2">
          {POLICY.map((p) => <div key={p} className="rounded-lg bg-surface px-3 py-2 text-xs text-muted">{p}</div>)}
        </div>
      </section>

      <div className="card flex flex-wrap items-center gap-3 p-3.5">
        <div className="inline-flex rounded-lg border border-line p-0.5 text-sm">
          <button onClick={() => setSourceMode("live_mcp")} className={`rounded-md px-3 py-1 ${sourceMode === "live_mcp" ? "bg-brand text-white" : "text-muted"}`}>
            实时地图 MCP 周边医院
          </button>
          <button onClick={() => setSourceMode("policy_demo")} className={`rounded-md px-3 py-1 ${sourceMode === "policy_demo" ? "bg-brand text-white" : "text-muted"}`}>
            四级医联体示范架构
          </button>
        </div>

        {sourceMode === "live_mcp" && (
          <div className="flex items-center gap-2 text-sm">
            <LocateFixed size={15} className="text-brand" />
            <select className="input !w-32 !py-1" value={city} onChange={(e) => changeCity(e.target.value)} aria-label="切换查询城市">
              {!CITIES.includes(city) && <option value={city}>{city}</option>}
              {CITIES.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
            <span className="text-xs text-muted">数据源：{provider}（点击医院可用模拟科室/小程序挂号）</span>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        <button onClick={() => setFilter("")} className={`btn ${!filter ? "btn-primary" : "btn-ghost"}`}>全部机构（{list.length}）</button>
        {tiers.map((t) => (
          <button key={t.id} onClick={() => setFilter(t.id)} className={`btn ${filter === t.id ? "btn-primary" : "btn-ghost"}`}>
            {t.label}{recTier === t.id && " · 推荐"}
          </button>
        ))}
      </div>

      <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3" data-testid="hospital-list">
        {sourceMode === "live_mcp"
          ? (list as LbsHospital[]).map((h) => (
              <button
                key={h.id}
                onClick={() => setBooking(h)}
                className={`card p-4 text-left transition hover:border-brand/60 ${recTier === h.tier ? "border-brand/60 ring-1 ring-brand/20" : ""}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold"><Building2 size={16} className="text-brand shrink-0" />{h.name}</div>
                  <span className="chip shrink-0">{h.grade}</span>
                </div>
                <div className="mt-1 text-xs text-muted">{TIER_LABEL[h.tier] || h.tier} · 模拟开放：{h.recommended_depts.slice(0, 3).join("、")}</div>
                <div className="mt-2 flex items-center gap-1 text-xs text-muted"><MapPin size={13} />{h.address} · 约 {h.distance_km} km</div>
              </button>
            ))
          : (list as Hospital[]).map((h) => (
              <div key={h.id} className={`card p-4 ${recTier === h.tier ? "border-brand/60 ring-1 ring-brand/20" : ""}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 font-semibold"><Building2 size={16} className="text-brand" />{h.name}</div>
                  {recTier === h.tier && <span className="chip">推荐层级</span>}
                </div>
                <div className="mt-1 text-xs text-muted">{h.grade} · {TIER_LABEL[h.tier]}</div>
                <div className="mt-2 flex items-center gap-1 text-xs text-muted"><MapPin size={13} />{h.address} · 距您约 {h.distance_km} km</div>
              </div>
            ))}
      </div>

      {booking && (
        <HospitalBookingModal
          hospital={booking}
          initialDept={report?.primary_dept || booking.target_dept}
          sessionId={sessionId}
          onClose={() => setBooking(null)}
          onBooked={() => {}}
        />
      )}
    </div>
  );
}
