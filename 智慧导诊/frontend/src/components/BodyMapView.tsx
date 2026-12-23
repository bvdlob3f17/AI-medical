import { useEffect, useMemo, useState } from "react";
import { Check, Info } from "lucide-react";
import { api } from "../api/client";
import type { BodyZone, SessionState } from "../types";
import type { Profile } from "../App";
import { ErrorBox } from "./ui";

type Figure = "man" | "woman" | "child";
type View = "front" | "back";

interface Props {
  hospitalType: string;
  profile: Profile;
  onProfile: (p: Profile) => void;
  onStarted: (s: SessionState) => void;
}

// 各区域在 SVG 中的形状（左右肢体合并为一个可点击区域）
function zoneShapes(fig: Figure, view: View) {
  const k = fig === "child" ? 0.78 : 1;
  const headR = fig === "child" ? 30 : 24;
  const cy = 200;
  const top = fig === "child" ? 118 : 70;
  const sc = (v: number) => cy + (v - cy) * k + (fig === "child" ? 60 : 0);
  const shoulder = fig === "woman" ? 42 : 52;
  const waist = fig === "woman" ? 32 : 40;
  const hip = fig === "woman" ? 52 : 44;
  return {
    head: <circle cx={150} cy={top + headR} r={headR} />,
    neck: <rect x={141} y={top + headR * 2 - 4} width={18} height={20} rx={4} />,
    chest: <path d={`M${150 - shoulder} ${sc(124)} Q150 ${sc(112)} ${150 + shoulder} ${sc(124)} L${150 + waist + 6} ${sc(200)} L${150 - waist - 6} ${sc(200)} Z`} />,
    abdomen: <path d={`M${150 - waist - 6} ${sc(204)} L${150 + waist + 6} ${sc(204)} L${150 + waist} ${sc(262)} L${150 - waist} ${sc(262)} Z`} />,
    back_waist: <path d={`M${150 - shoulder} ${sc(124)} Q150 ${sc(112)} ${150 + shoulder} ${sc(124)} L${150 + waist} ${sc(262)} L${150 - waist} ${sc(262)} Z`} />,
    pelvis: <path d={`M${150 - waist} ${sc(266)} L${150 + waist} ${sc(266)} L${150 + hip} ${sc(312)} Q150 ${sc(326)} ${150 - hip} ${sc(312)} Z`} />,
    upper_limb: (
      <>
        <path d={`M${150 - shoulder - 4} ${sc(128)} L${150 - shoulder - 26} ${sc(250)} L${150 - shoulder - 8} ${sc(256)} L${150 - shoulder + 8} ${sc(150)} Z`} />
        <path d={`M${150 + shoulder + 4} ${sc(128)} L${150 + shoulder + 26} ${sc(250)} L${150 + shoulder + 8} ${sc(256)} L${150 + shoulder - 8} ${sc(150)} Z`} />
      </>
    ),
    lower_limb: (
      <>
        <path d={`M${150 - hip} ${sc(318)} L${150 - 4} ${sc(318)} L${150 - 12} ${sc(470)} L${150 - 40} ${sc(470)} Z`} />
        <path d={`M${150 + hip} ${sc(318)} L${150 + 4} ${sc(318)} L${150 + 12} ${sc(470)} L${150 + 40} ${sc(470)} Z`} />
      </>
    ),
    _view: view,
  };
}

const EXTRA_ZONES = ["skin", "whole", "mind"];

export default function BodyMapView({ hospitalType, profile, onProfile, onStarted }: Props) {
  const [zones, setZones] = useState<BodyZone[]>([]);
  const [fig, setFig] = useState<Figure>("man");
  const [view, setView] = useState<View>("front");
  const [zone, setZone] = useState<string>("chest");
  const [picked, setPicked] = useState<Record<string, string>>({}); // id -> name
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    api.bodyParts().then(setZones).catch((e: Error) => setErr(e.message));
  }, []);

  const byId = useMemo(() => Object.fromEntries(zones.map((z) => [z.id, z])), [zones]);
  const shapes = useMemo(() => zoneShapes(fig, view), [fig, view]);
  const current = byId[zone];

  function changeFig(f: Figure) {
    setFig(f);
    if (f === "man") onProfile({ ...profile, gender: "male" });
    if (f === "woman") onProfile({ ...profile, gender: "female" });
    if (f === "child" && (!profile.age || Number(profile.age) > 14)) onProfile({ ...profile, age: "6" });
  }

  function changeView(v: View) {
    setView(v);
    if (v === "back" && (zone === "chest" || zone === "abdomen")) setZone("back_waist");
    if (v === "front" && zone === "back_waist") setZone("chest");
  }

  function toggle(id: string, name: string) {
    setPicked((p) => {
      const n = { ...p };
      if (n[id]) delete n[id];
      else n[id] = name;
      return n;
    });
  }

  async function submit() {
    setBusy(true);
    setErr("");
    try {
      const s = await api.createSession({
        age: profile.age ? Number(profile.age) : null,
        gender: profile.gender || null,
        hospital_type: hospitalType,
        symptoms: Object.keys(picked),
      });
      onStarted(s);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const clickable = (id: string) => byId[id]?.views.includes(view);
  const zoneEl = (id: keyof typeof shapes, label: string) => {
    if (id === "_view") return null;
    const ok = clickable(id);
    return (
      <g
        key={id}
        className={`zone ${zone === id ? "active" : ""} ${ok ? "" : "disabled"}`}
        onClick={() => ok && setZone(id)}
        role="button"
        aria-label={label}
        data-testid={`zone-${id}`}
        tabIndex={ok ? 0 : -1}
        onKeyDown={(e) => { if (ok && (e.key === "Enter" || e.key === " ")) setZone(id); }}
      >
        <title>{label}</title>
        {shapes[id]}
      </g>
    );
  };

  const ids: (keyof typeof shapes)[] = view === "front"
    ? ["head", "neck", "chest", "abdomen", "pelvis", "upper_limb", "lower_limb"]
    : ["head", "neck", "back_waist", "pelvis", "upper_limb", "lower_limb"];

  return (
    <div className="grid gap-4 lg:grid-cols-[420px_minmax(0,1fr)]">
      <section className="card p-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-line p-0.5 text-sm">
            {([["man", "成年男"], ["woman", "成年女"], ["child", "儿童"]] as const).map(([k, l]) => (
              <button key={k} onClick={() => changeFig(k)} className={`rounded-md px-3 py-1 ${fig === k ? "bg-brand text-white" : "text-muted"}`}>{l}</button>
            ))}
          </div>
          <div className="inline-flex rounded-lg border border-line p-0.5 text-sm">
            {([["front", "正面"], ["back", "背面"]] as const).map(([k, l]) => (
              <button key={k} onClick={() => changeView(k)} className={`rounded-md px-3 py-1 ${view === k ? "bg-brand text-white" : "text-muted"}`} data-testid={`view-${k}`}>{l}</button>
            ))}
          </div>
          <input className="input !w-20 !py-1.5" type="number" min={0} max={120} placeholder="年龄" aria-label="年龄"
            value={profile.age} onChange={(e) => onProfile({ ...profile, age: e.target.value })} />
        </div>
        <svg viewBox="0 0 300 520" className="mx-auto h-[470px] w-full max-w-[320px]" role="img" aria-label="人体示意图">
          {ids.map((id) => zoneEl(id, byId[id]?.label ?? String(id)))}
          <text x="150" y="505" textAnchor="middle" fontSize="12" fill="#5b6b80">{view === "front" ? "正面" : "背面"} · 点击部位选择症状</text>
        </svg>
        <div className="mt-2 flex flex-wrap justify-center gap-2">
          {EXTRA_ZONES.map((z) => (
            <button key={z} className={`btn ${zone === z ? "btn-primary" : "btn-ghost"} !py-1`} onClick={() => setZone(z)} data-testid={`zone-${z}`}>
              {byId[z]?.label}
            </button>
          ))}
        </div>
      </section>

      <section className="card flex flex-col p-4">
        <div className="flex items-center gap-2">
          <h2 className="text-lg font-semibold">{current?.label ?? "请选择部位"}常见症状</h2>
          <span className="text-xs text-muted">（可多选，覆盖 {zones.reduce((n, z) => n + z.symptoms.length, 0)} 条部位-症状映射）</span>
        </div>
        <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3" data-testid="zone-symptoms">
          {current?.symptoms.map((s) => {
            const on = !!picked[s.id];
            return (
              <button key={s.id} onClick={() => toggle(s.id, s.name)}
                className={`flex items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition ${on ? "border-brand bg-brand-soft text-brand" : "border-line hover:border-brand/50"}`}
                data-testid={`sym-${s.id}`}>
                {s.name}{on && <Check size={14} />}
              </button>
            );
          })}
        </div>
        <div className="mt-auto pt-5">
          <div className="mb-2 flex items-start gap-1.5 text-xs text-muted"><Info size={14} className="mt-0.5 shrink-0" />选好症状后点击“开始智能分诊”，系统将自动进入多轮追问，并结合年龄性别修正推理。</div>
          <div className="mb-3 flex min-h-8 flex-wrap gap-1.5" data-testid="picked-list">
            {Object.entries(picked).map(([id, n]) => (
              <button key={id} className="chip" onClick={() => toggle(id, n)} title="点击移除">{n} ×</button>
            ))}
            {Object.keys(picked).length === 0 && <span className="text-sm text-muted">尚未选择症状</span>}
          </div>
          {err && <ErrorBox msg={err} />}
          <button className="btn btn-primary w-full !py-2.5" disabled={busy || Object.keys(picked).length === 0} onClick={submit} data-testid="body-submit">
            {busy ? "分析中…" : `开始智能分诊（已选 ${Object.keys(picked).length} 项）`}
          </button>
        </div>
      </section>
    </div>
  );
}
