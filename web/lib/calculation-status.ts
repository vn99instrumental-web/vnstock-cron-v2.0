import { fetchGitHubLedgerText } from "@/lib/data-source/github-serving";

export type CalculationEngine = "gen6" | "ssi";

export interface CalculationEngineStatus {
  schema_version: 1 | 2;
  mode?: "independent";
  engine: CalculationEngine;
  status: "success" | "failure";
  input_release_id?: string;
  raw_release_id?: string | null;
  cadence: "intraday" | "daily" | "weekly";
  requested_engine?: "both" | CalculationEngine;
  signal_date?: string;
  run_id: string;
  run_url: string;
  updated_at: string;
  last_success_at: string | null;
  last_success_raw_release_id?: string | null;
  last_success_input_release_id?: string | null;
  failed_step?: string | null;
  error_summary?: string | null;
}

export interface CalculationPairStatus {
  schema_version: 1 | 2;
  mode?: "independent";
  status: "PASS" | "FAIL" | "INCOMPLETE" | "DEGRADED";
  raw_release_id?: string;
  gen6_status?: "success" | "failure";
  ssi_status?: "success" | "failure";
  parity_status?: "success" | "failure" | "skipped";
  comparison_status?: string | null;
  blocking?: boolean;
  run_id: string;
  run_url: string;
  updated_at: string;
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseEngineStatus(value: unknown, engine: CalculationEngine): CalculationEngineStatus | null {
  if (!record(value) || ![1, 2].includes(value.schema_version as number) || value.engine !== engine) return null;
  if (value.status !== "success" && value.status !== "failure") return null;
  if (value.schema_version === 1 && typeof value.raw_release_id !== "string") return null;
  if (value.schema_version === 2 && (value.mode !== "independent" || typeof value.input_release_id !== "string")) return null;
  if (typeof value.updated_at !== "string") return null;
  if (typeof value.run_url !== "string" || !value.run_url.startsWith("https://github.com/")) return null;
  return value as unknown as CalculationEngineStatus;
}

function parsePairStatus(value: unknown): CalculationPairStatus | null {
  if (!record(value) || ![1, 2].includes(value.schema_version as number)) return null;
  if (!(["PASS", "FAIL", "INCOMPLETE", "DEGRADED"] as const).includes(value.status as CalculationPairStatus["status"])) return null;
  if (value.schema_version === 1 && typeof value.raw_release_id !== "string") return null;
  if (value.schema_version === 2 && (value.mode !== "independent" || value.blocking !== false)) return null;
  if (typeof value.updated_at !== "string") return null;
  if (typeof value.run_url !== "string" || !value.run_url.startsWith("https://github.com/")) return null;
  return value as unknown as CalculationPairStatus;
}

export async function getCalculationHealth(engine: CalculationEngine): Promise<{
  engine: CalculationEngineStatus | null;
  pair: CalculationPairStatus | null;
}> {
  const [engineResult, pairResult] = await Promise.allSettled([
    fetchGitHubLedgerText(`output/calculation-status/${engine}.json`),
    fetchGitHubLedgerText("output/calculation-status/pair.json"),
  ]);
  const engineStatus = engineResult.status === "fulfilled"
    ? parseEngineStatus(JSON.parse(engineResult.value) as unknown, engine)
    : null;
  const pairStatus = pairResult.status === "fulfilled"
    ? parsePairStatus(JSON.parse(pairResult.value) as unknown)
    : null;
  return { engine: engineStatus, pair: pairStatus };
}
