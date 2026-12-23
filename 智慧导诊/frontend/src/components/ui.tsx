import type { LevelMeta } from "../types";

export const TIER_LABEL: Record<string, string> = {
  community: "基层医疗机构",
  secondary: "二级医院",
  tertiary: "三级综合医院",
  specialty: "三级专科医院",
};

export function LevelBadge({ meta, big }: { meta: LevelMeta; big?: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border font-semibold lv-${meta.color} ${big ? "px-4 py-1.5 text-base" : "px-2.5 py-0.5 text-xs"}`}>
      {meta.label} · {meta.zone}
    </span>
  );
}

export function levelColorOf(level: number): LevelMeta["color"] {
  return ({ 1: "red", 2: "orange", 3: "yellow", 4: "green" } as const)[level as 1 | 2 | 3 | 4] ?? "green";
}

export function genderLabel(g: string | null | undefined) {
  return g === "male" ? "男" : g === "female" ? "女" : "未知";
}

export function Spinner({ text }: { text?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-muted">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-brand border-t-transparent" />
      {text ?? "加载中…"}
    </div>
  );
}

export function ErrorBox({ msg }: { msg: string }) {
  return <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">{msg}</div>;
}
