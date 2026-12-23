// Version-agnostic (golden rule #2): đọc bản chấm điểm chính ĐỘNG từ output pipeline đang phục vụ dashboard.
// Thế hệ 6: config/vnstock6.json `scoring_version` + `gate_version` của run đó trong serving metadata.
// SSI độc lập: `primary_version` trong serving metadata SSI (SSI không ghi gate).
// File đọc từ GitHub, ghim theo commit đang deploy. KHÔNG hardcode. Thiếu/lỗi → "—".
// Trước đây badge đọc Supabase v4_runs; bảng này dừng ghi từ 10/11/2026 nên hiện sai bản.
import { EngineVersionBadge, type EngineVersion } from "@/components/engine-version-badge";
import { fetchGitHubLedgerText } from "@/lib/data-source/github-serving";

function record(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function text(value: unknown): string | null {
  if (typeof value === "string" && value.trim()) return value.trim();
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return null;
}

async function readJson(path: string): Promise<unknown> {
  return JSON.parse(await fetchGitHubLedgerText(path)) as unknown;
}

async function gen6Version(): Promise<EngineVersion | null> {
  try {
    const [config, metadata] = await Promise.all([
      readJson("config/vnstock6.json"),
      readJson("output/serving/vnstock6/current/metadata.json"),
    ]);
    const scoring = text(record(config)?.scoring_version);
    if (!scoring) return null;
    const run = record(record(record(metadata)?.runs)?.[scoring]);
    return { scoring, gate: text(run?.gate_version) };
  } catch {
    return null;
  }
}

async function ssiVersion(): Promise<EngineVersion | null> {
  try {
    const scoring = text(record(await readJson("output/serving/ssi/current/metadata.json"))?.primary_version);
    return scoring ? { scoring, gate: null } : null;
  } catch {
    return null;
  }
}

export async function VersionBadge() {
  const [gen6, ssi] = await Promise.all([gen6Version(), ssiVersion()]);
  return <EngineVersionBadge gen6={gen6} ssi={ssi} />;
}
