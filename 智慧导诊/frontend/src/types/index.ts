export type Gender = "male" | "female";

export interface LevelMeta {
  label: string;
  zone: string;
  color: "red" | "orange" | "yellow" | "green";
  wait: string;
  desc: string;
}

export interface RedFlag {
  id: string;
  name: string;
  level: number;
  dept: string;
  advice: string;
}

export interface Candidate {
  disease_id: string;
  name: string;
  icd10: string;
  prob: number;
  dept: string;
  level: number;
  rationale?: string;
}

export interface NextQuestion {
  symptom_id: string;
  text: string;
  gain: number;
}

export interface AgentStep {
  agent: string;
  title: string;
  status: "done" | "alert" | "fallback";
  engine: string;
  duration_ms: number;
  summary: string;
}

export interface OpqrstState {
  onset?: string | null;
  provocation?: string | null;
  quality?: string | null;
  region?: string | null;
  severity?: string | null;
  time?: string | null;
}

export interface RagCitation {
  disease_id: string;
  name: string;
  icd10: string;
  dept: string;
  level: number;
  tier: string;
  score: number;
  overview: string;
  exams: string[];
  matched_symptoms: string[];
  source: string;
}

export interface SoapNote {
  subjective: string;
  objective: string;
  assessment: string;
  plan: string;
}

export interface RecommendedDeptCard {
  dept: string;
  reason: string;
  primary: boolean;
  action_text: string;
}

export interface LbsHospital {
  id: string;
  name: string;
  grade: string;
  tier: string;
  distance_km: number;
  address: string;
  lat: number;
  lon: number;
  city: string;
  source: string;
  recommended_depts: string[];
  target_dept: string;
  supports_target_dept: boolean;
  mock_available_slots: number;
  is_simulated_dept: boolean;
}

export interface BookingCard {
  distance_origin?: "gps" | "city";
  city: string;
  lat: number;
  lon: number;
  target_dept: string;
  provider: string;
  total: number;
  hospitals: LbsHospital[];
}

export interface MessageMeta {
  source?: "consult" | "direct";
  kind?: "triage_analysis" | "booking_hospitals";
  analysis?: {
    summary?: string;
    trace?: AgentStep[];
    opqrst?: OpqrstState;
    rag_citations?: RagCitation[];
  };
  learning?: {title:string; url:string; source:string; revision:number; steps:[string,string][]};
  recommended_depts?: RecommendedDeptCard[];
  booking_card?: BookingCard;
  ai_generated_note?: string;
}

export interface ChatMessage {
  role: "user" | "assistant" | "system";
  content: string;
  meta?: MessageMeta;
  created_at: string;
}

export interface SymptomRef {
  id: string;
  name: string;
}

export interface SessionSummary {
  session_id: string;
  chief: string;
  state: string;
  level: number;
  emergency: boolean;
  primary_dept: string;
  created_at: string;
}

export interface SessionState {
  session_id: string;
  state: "need_info" | "asking" | "ready" | "emergency";
  emergency: boolean;
  level: number;
  level_meta: LevelMeta;
  red_flags: RedFlag[];
  positives: SymptomRef[];
  negatives: SymptomRef[];
  next_question: NextQuestion | null;
  candidates: Candidate[];
  primary_dept: string;
  alt_depts: string[];
  confidence: number;
  rounds: number;
  age: number | null;
  gender: Gender | null;
  hospital_type: string;
  engine_mode?: string;
  model_name?: string;
  opqrst?: OpqrstState;
  clinical_reasoning?: string;
  quick_options?: string[];
  rag_citations?: RagCitation[];
  agent_trace?: AgentStep[];
  messages: ChatMessage[];
}

export interface Hospital {
  id: string;
  name: string;
  tier: string;
  type: string;
  grade: string;
  distance_km: number;
  address: string;
}

export interface TierBlock {
  tier: string;
  label: string;
  note: string;
  recommended: boolean;
  hospitals: Hospital[];
}

export interface Referral {
  level: number;
  level_meta: LevelMeta;
  recommended_tier: string;
  reason: string;
  tiers: TierBlock[];
  policy: string[];
  dept_category: string | null;
}

export interface Education {
  id: string;
  name: string;
  icd10: string;
  dept: string;
  level: number;
  tier: string;
  overview: string;
  care: string;
  medication: string;
  exams: string[];
  source: string;
  prob?: number;
  symptoms: { id: string; name: string; weight: number }[];
}

export interface PreRecord {
  chief_complaint: string;
  history: string;
  positives: string[];
  negatives: string[];
  ai_impression: string;
  suggested_exams: string[];
  triage_level: string;
  dept: string;
  soap?: SoapNote;
}

export interface Report {
  session_id: string;
  created_at: string;
  patient: { age: number | null; gender: Gender | null; hospital_type: string };
  state: string;
  emergency: boolean;
  level: number;
  level_meta: LevelMeta;
  red_flags: RedFlag[];
  candidates: Candidate[];
  primary_dept: string;
  alt_depts: string[];
  dept_note: string | null;
  dept_scores: { dept: string; prob: number }[];
  referral: Referral;
  exams: string[];
  confidence: number;
  record: PreRecord;
  soap_note?: SoapNote;
  education: Education[];
  rag_citations?: RagCitation[];
  clinical_reasoning?: string;
  care_advice?: string;
  opqrst?: OpqrstState;
  agent_trace?: AgentStep[];
  positive_names: string[];
  disclaimer: string;
  summary: string;
  engine: "builtin" | "llm";
  engine_mode?: string;
  model_name?: string;
  his_status?: "none" | "synced" | "accepted";
}

export interface Slot {
  slot: string;
  label: string;
  remaining: number;
}

export interface Doctor {
  id: string;
  name: string;
  title: string;
  dept: string;
  hospital_id: string;
  hospital_name: string;
  hospital_tier?: string;
  specialties: string[];
  intro?: string;
  fee: number;
  remaining_slots: number;
  match_percent?: number;
  reasons?: string[];
  slots: Slot[];
  is_simulated?: boolean;
}

export interface Appointment {
  appointment_id: string;
  session_id?: string | null;
  doctor_id?: string;
  queue_no?: number;
  patient_name: string;
  phone: string;
  doctor: string;
  title: string;
  dept: string;
  hospital: string;
  address?: string;
  slot: string;
  slot_label: string;
  fee: number;
  status?: string;
  channel?: string;
  created_at?: string;
  tips?: string;
}

export interface MiniProgramHandoff {
  ticket: string;
  expires_at: string;
  mode: string;
  app_id: string;
  hospital_name: string;
  dept_name: string;
  env_version: string;
  path: string;
  query: string;
  url_link: string;
  wx_navigate_params: {
    appId: string;
    path: string;
    extraData: Record<string, string>;
    envVersion: string;
  };
  h5_fallback_url: string;
  security_note: string;
  webhook_callback_spec: {
    endpoint: string;
    method: string;
    body_schema: Record<string, string>;
  };
}

export interface McpToolInfo {
  name: string;
  description: string;
  server: string;
}

export interface Dept {
  id: string;
  name: string;
  category: string;
}

export interface DiseaseBrief {
  id: string;
  name: string;
  icd10: string;
  dept: string;
  level: number;
  tier: string;
}

export interface BodyZone {
  id: string;
  label: string;
  views: ("front" | "back")[];
  symptoms: SymptomRef[];
}

export interface Meta {
  hospital_types: { id: string; label: string }[];
  categories: string[];
  counts: Record<string, number>;
  quick_complaints: string[];
  common_symptoms: string[];
}

export interface Stats {
  totals: {
    sessions: number;
    reports: number;
    emergency: number;
    appointments: number;
    avg_rounds: number;
    booking_rate: number;
    emergency_rate: number;
  };
  levels: { level: number; label: string; color: string; count: number }[];
  tiers: { tier: string; label: string; count: number }[];
  top_depts: { dept: string; count: number }[];
  trend: { date: string; count: number }[];
  his: { synced: number; accepted: number };
  smart_service: { ai_guide_usage: number; closed_loop_rate: number };
}

export interface HisItem {
  session_id: string;
  status: "synced" | "accepted";
  created_at: string;
  dept: string;
  level: number;
  level_label: string;
  patient: { age: number | null; gender: Gender | null };
  record: PreRecord;
  emergency: boolean;
  top: Candidate | null;
}

export interface LlmTestResult {
  ok: boolean;
  mode: string;
  model: string;
  api_base: string;
  source: string;
  latency_ms: number;
  reply_preview: string;
  error: string | null;
}
