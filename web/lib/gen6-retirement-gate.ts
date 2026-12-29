import { fetchGitHubLedgerText } from "@/lib/data-source/github-serving";
import { parseParityList, parseParityScope, type ParityList, type ParityScope } from "@/lib/parity-list";

// ADR-022: the Gen 6 workflow writes this summary after every measured run.
// The web only displays it; the rule and the session count come from the file.
const GATE_PATH = "comparison/gen6-retirement-gate.json";
const LIST_PATH = "config/gen6_ssi_parity.json";

export type GateSessionStatus = "clean" | "mismatch" | "no_daily";

export interface GateSession {
  market_signal_date: string;
  status: GateSessionStatus | string;
  measurements: number;
  cadences: string[];
  mismatches: { signal: number; score: number; decision: number; display: number };
  /** Số mục mỗi mã được so ở mọi lần đo của phiên; null ở phiên đo trước khi sổ ghi số này (ADR-072). */
  compared_fields: number | null;
}

export interface Gen6RetirementGate {
  generated_at: string;
  rule: string;
  required_clean_sessions: number;
  consecutive_clean_sessions: number;
  remaining_sessions: number;
  ready: boolean;
  streak_started: string | null;
  session_in_progress: string | null;
  measurement_count: number;
  scope: ParityScope | null;
  sessions: GateSession[];
  decision_owner: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function count(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function text(value: unknown): string | null {
  return typeof value === "string" && value ? value : null;
}

function session(value: unknown): GateSession | null {
  if (!isRecord(value) || typeof value.market_signal_date !== "string" || typeof value.status !== "string") return null;
  const mismatches = isRecord(value.mismatches) ? value.mismatches : {};
  return {
    market_signal_date: value.market_signal_date,
    status: value.status,
    measurements: count(value.measurements),
    cadences: Array.isArray(value.cadences) ? value.cadences.filter((item): item is string => typeof item === "string") : [],
    mismatches: {
      signal: count(mismatches.signal),
      score: count(mismatches.score),
      decision: count(mismatches.decision),
      display: count(mismatches.display),
    },
    compared_fields: count(value.compared_fields) || null,
  };
}

export function parseGen6RetirementGate(value: unknown): Gen6RetirementGate {
  if (!isRecord(value) || value.schema_version !== 1) throw new Error("Cổng bỏ Gen 6 có schema không được hỗ trợ");
  if (typeof value.generated_at !== "string" || typeof value.required_clean_sessions !== "number"
    || typeof value.consecutive_clean_sessions !== "number" || !Array.isArray(value.sessions)) {
    throw new Error("Cổng bỏ Gen 6 thiếu trường bắt buộc");
  }
  return {
    generated_at: value.generated_at,
    rule: text(value.rule) ?? "",
    required_clean_sessions: value.required_clean_sessions,
    consecutive_clean_sessions: value.consecutive_clean_sessions,
    remaining_sessions: count(value.remaining_sessions),
    ready: value.ready === true,
    streak_started: text(value.streak_started),
    session_in_progress: text(value.session_in_progress),
    measurement_count: count(value.measurement_count),
    scope: parseParityScope(value.scope),
    sessions: value.sessions.map(session).filter((item): item is GateSession => item !== null),
    decision_owner: text(value.decision_owner),
  };
}

export async function getGen6RetirementGate(): Promise<Gen6RetirementGate> {
  return parseGen6RetirementGate(JSON.parse(await fetchGitHubLedgerText(GATE_PATH)) as unknown);
}

/** Danh sách số được so giữa hai bộ tính, đọc từ config của pipeline (ADR-072). */
export async function getParityList(): Promise<ParityList> {
  return parseParityList(JSON.parse(await fetchGitHubLedgerText(LIST_PATH)) as unknown);
}
