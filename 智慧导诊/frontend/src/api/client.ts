import type {
  Appointment, BodyZone, Dept, DiseaseBrief, Doctor, Education, Gender, Hospital, HisItem,
  LbsHospital, LlmTestResult, McpToolInfo, Meta, MiniProgramHandoff, Report, SessionState, SessionSummary, Stats,
} from "../types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch("/api" + path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`;
    try {
      const j = await res.json();
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d: { msg: string }) => d.msg).join("；");
    } catch { /* ignore */ }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

const post = <T,>(p: string, body?: unknown) =>
  req<T>(p, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  meta: () => req<Meta>("/knowledge/meta"),
  sessions: () => req<{ total: number; items: SessionSummary[] }>("/triage/sessions"),
  getSession: (sid: string) => req<SessionState>(`/triage/sessions/${sid}`, { signal: AbortSignal.timeout(6000), cache: "no-store" }),
  createSession: (b: {
    age?: number | null;
    gender?: Gender | null;
    hospital_type: string;
    text?: string;
    symptoms?: string[];
    city?: string | null;
    lat?: number | null;
    lon?: number | null;
  }) => post<SessionState>("/triage/sessions", b),
  sendMessage: (sid: string, text: string, loc?: { city?: string | null; lat?: number | null; lon?: number | null }) =>
    post<SessionState>(`/triage/sessions/${sid}/messages`, { text, ...loc }),
  answer: (sid: string, symptom_id: string, answer: "yes" | "no" | "unknown") =>
    post<SessionState>(`/triage/sessions/${sid}/answer`, { symptom_id, answer }),
  finish: (sid: string) => post<Report>(`/triage/sessions/${sid}/finish`),
  report: (sid: string) => req<Report>(`/triage/sessions/${sid}/report`),
  hisSync: (sid: string) => post<{ his_status: string }>(`/triage/sessions/${sid}/his-sync`),

  departments: (q?: string, hospital_type?: string, category?: string) => {
    const p = new URLSearchParams();
    if (q) p.set("q", q);
    if (hospital_type) p.set("hospital_type", hospital_type);
    if (category) p.set("category", category);
    return req<{ total: number; items: Dept[] }>(`/knowledge/departments?${p}`);
  },
  bodyParts: () => req<BodyZone[]>("/knowledge/body-parts"),
  diseases: (q?: string, dept?: string) => {
    const p = new URLSearchParams({ limit: "200" });
    if (q) p.set("q", q);
    if (dept) p.set("dept", dept);
    return req<{ total: number; items: DiseaseBrief[] }>(`/knowledge/diseases?${p}`);
  },
  disease: (id: string) => req<Education>(`/knowledge/diseases/${id}`),

  doctors: (params: { session_id?: string; dept?: string }) => {
    const p = new URLSearchParams(params as Record<string, string>);
    return req<{ total: number; items: Doctor[] }>(`/guidance/doctors?${p}`);
  },
  appointments: (session_id?: string) => {
    const p = new URLSearchParams();
    if (session_id) p.set("session_id", session_id);
    return req<{ total: number; items: Appointment[] }>(`/guidance/appointments?${p}`);
  },
  cancelAppointment: (id: string) => req<{ appointment_id: string; status: string }>(`/guidance/appointments/${id}`, { method: "DELETE" }),
  book: (b: {
    session_id?: string | null;
    doctor_id: string;
    patient_name: string;
    phone: string;
    slot: string;
    hospital_name?: string;
    dept_name?: string;
    doctor_name?: string;
    fee?: number;
    channel?: "in_app" | "miniprogram";
  }) => post<Appointment>("/guidance/appointments", b),
  hospitals: () => req<{ tiers: { id: string; label: string; note: string; order: number }[]; items: Hospital[] }>("/guidance/hospitals"),

  // Map MCP & LBS
  lbsTools: () => req<{ server: string; count: number; tools: McpToolInfo[] }>("/lbs/tools"),
  lbsLocate: (params?: { city?: string; lat?: number; lon?: number }) => {
    const p = new URLSearchParams();
    if (params?.city) p.set("city", params.city);
    if (params?.lat !== undefined) p.set("lat", String(params.lat));
    if (params?.lon !== undefined) p.set("lon", String(params.lon));
    return req<{ ip?: string; province?: string; city: string; lat: number; lon: number; provider: string }>(`/lbs/locate?${p}`);
  },
  lbsHospitals: (params: { city?: string; lat?: number; lon?: number; dept?: string; mode?: "dept" | "hospital" | "symptom"; q?: string; limit?: number }) => {
    const p = new URLSearchParams();
    if (params.city) p.set("city", params.city);
    if (params.lat !== undefined) p.set("lat", String(params.lat));
    if (params.lon !== undefined) p.set("lon", String(params.lon));
    if (params.dept) p.set("dept", params.dept);
    if (params.mode) p.set("mode", params.mode);
    if (params.q) p.set("q", params.q);
    if (params.limit) p.set("limit", String(params.limit));
    return req<{ city: string; center: { lat: number; lon: number }; provider: string; mcp_tool: string; mode: string; target_dept: string | null; total: number; hospitals: LbsHospital[] }>(`/lbs/hospitals?${p}`);
  },
  lbsHospitalSlots: (hospital_id: string, hospital_name: string, dept: string) => {
    const p = new URLSearchParams({ hospital_id, hospital_name, dept });
    return req<{ hospital_id: string; hospital_name: string; dept: string; doctors: Doctor[] }>(`/lbs/hospital-slots?${p}`);
  },

  // 医院微信小程序对接
  miniprogramHandoff: (b: {
    session_id?: string | null;
    hospital_id: string;
    hospital_name: string;
    dept_name: string;
    doctor_id?: string;
    doctor_name?: string;
    slot?: string;
    fee?: number;
  }) => post<MiniProgramHandoff>("/miniprogram/handoff", b),
  miniprogramCallback: (b: { ticket: string; patient_name: string; phone: string; slot?: string }) =>
    post<Appointment>("/miniprogram/callback", b),

  stats: () => req<Stats>("/admin/stats"),
  hisQueue: () => req<{ total: number; items: HisItem[] }>("/admin/his/queue"),
  hisAccept: (sid: string) => post<{ status: string }>(`/admin/his/${sid}/accept`),
  getLlm: () => req<{ api_base: string; model: string; has_key: boolean; mode: string; source?: string; env_file?: string | null }>("/admin/settings/llm"),
  setLlm: (b: { api_base: string; api_key: string; model: string }) =>
    req<{ ok: boolean; mode: string; source?: string }>("/admin/settings/llm", { method: "PUT", body: JSON.stringify(b) }),
  testLlm: () => post<LlmTestResult>("/admin/settings/llm/test"),
  audit: () => req<{ action: string; detail: string; created_at: string }[]>("/admin/audit"),
};
