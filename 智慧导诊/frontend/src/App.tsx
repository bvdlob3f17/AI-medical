import { useState, useEffect, lazy, Suspense } from "react";
import Layout, { type TabId } from "./components/Layout";
import ChatTriageView from "./components/ChatTriageView";
import { api } from "./api/client";
import type { Gender, Meta, SessionState } from "./types";

const BodyMapView = lazy(() => import("./components/BodyMapView"));
const ReportAndDoctorView = lazy(() => import("./components/ReportAndDoctorView"));
const EducationView = lazy(() => import("./components/EducationView"));
const TieredHospitalView = lazy(() => import("./components/TieredHospitalView"));
const OperationsHubView = lazy(() => import("./components/OperationsHubView"));

export interface Profile {
  age: string;
  gender: Gender | "";
}

export default function App() {
  const [tab, setTab] = useState<TabId>(()=>location.hash==="#ops"?"ops":"triage");
  const [meta, setMeta] = useState<Meta | null>(null);
  const [hospitalType, setHospitalType] = useState("general");
  const [profile, setProfile] = useState<Profile>({ age: "", gender: "" });
  const [session, setSession] = useState<SessionState | null>(null);
  const [reportSid, setReportSid] = useState<string | null>(null);
  const [metaErr, setMetaErr] = useState("");

  useEffect(() => {
    api.meta().then(setMeta).catch((e: Error) => setMetaErr(e.message));
  }, []);

  const openReport = (sid: string) => {
    setReportSid(sid);
    setTab("report");
  };

  return (
    <Layout tab={tab} onTab={setTab} meta={meta} hospitalType={hospitalType} onHospitalType={setHospitalType}>
      {metaErr && <div className="mb-3 rounded-lg bg-red-50 p-3 text-sm text-red-700">无法连接后端服务：{metaErr}</div>}
      <div hidden={tab !== "triage"}>
        <ChatTriageView
          meta={meta}
          hospitalType={hospitalType}
          profile={profile}
          onProfile={setProfile}
          session={session}
          onSession={(s) => { setReportSid(null); setSession(s); }}
          onOpenReport={openReport}
        />
      </div>
      <Suspense fallback={<p role="status">正在打开功能…</p>}>
      {tab === "body" && (
        <BodyMapView
          hospitalType={hospitalType}
          profile={profile}
          onProfile={setProfile}
          onStarted={(s) => {
            window.history.replaceState(null, "", window.location.pathname);
            setReportSid(null);
            setSession(s);
            setTab("triage");
          }}
        />
      )}
      {tab === "report" && <ReportAndDoctorView sessionId={reportSid ?? session?.session_id ?? null} onGoTriage={() => setTab("triage")} />}
      {tab === "edu" && <EducationView hospitalType={hospitalType} meta={meta} />}
      {tab === "tier" && <TieredHospitalView sessionId={reportSid ?? session?.session_id ?? null} />}
      {tab === "ops" && <OperationsHubView />}
      </Suspense>
    </Layout>
  );
}
