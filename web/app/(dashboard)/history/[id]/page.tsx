import Link from "next/link";
import { notFound } from "next/navigation";
import { BuyPlan } from "@/components/buy-plan";
import { RecordPage } from "@/components/desk/record-page";
import { RowLights } from "@/components/row-lights";
import { PageHeader, Card, DecisionBadge } from "@/components/ui";
import { createClient } from "@/lib/supabase/server";
import { fmtNum, fmtPct, signClass, snapHM } from "@/lib/format";
import { DIR_COLOR, SIGNAL_META, factorGroupViews, formulaOf, groupsOf, shareText } from "@/lib/interpret";
import { fetchGitHubLedgerText, GitHubFileNotFoundError, LEGACY_ARCHIVE_REF, parseJsonLines } from "@/lib/data-source/github-serving";
import { getDashboardDataSource } from "@/lib/data-source/source";
import { getVnstock6DashboardManifest } from "@/lib/data-source/vnstock6-serving";
import { REVIEW_VERSIONS } from "@/lib/scoring-versions";
import { flatSsiFields } from "@/lib/ssi-flat-row";


export const dynamic = "force-dynamic";

// Nhóm field trong breakdown để hiển thị có cấu trúc. Chỉ render key có mặt.
const FACTOR_SCORES = SIGNAL_META.map((signal) => signal.key);
const RANKS = [
  "rank_fund_grp", "rank_fund_uni", "rank_trend_grp", "rank_ff_grp",
  "rank_cf_grp", "rank_growth_grp",
];

/** Display only: long floats are shown to 4 decimals; the stored value is unchanged. */
function displayValue(value: unknown): string {
  return typeof value === "number" && !Number.isInteger(value) ? String(Number(value.toFixed(4))) : String(value);
}

function KV({ obj, keys }: { obj: Record<string, unknown>; keys: string[] }) {
  const present = keys.filter((k) => obj[k] !== undefined && obj[k] !== null);
  if (!present.length) return <p className="text-xs text-[var(--color-muted)]">—</p>;
  return (
    <div className="grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
      {present.map((k) => (
        // min-w-0 + overflow-wrap:anywhere: a long key or value wraps inside its
        // column instead of widening the page.
        <div key={k} className="flex min-w-0 justify-between gap-2 border-b border-[var(--color-border)] py-1">
          <span className="min-w-0 text-xs text-[var(--color-muted)] [overflow-wrap:anywhere]">{k}</span>
          <span className="tabular min-w-0 text-right font-medium [overflow-wrap:anywhere]">{displayValue(obj[k])}</span>
        </div>
      ))}
    </div>
  );
}

/** Công thức v5: từng nhóm góp bao nhiêu điểm (số của pipeline), và số thô đứng sau điểm của từng chỉ báo. */
function GroupScores({ row }: { row: Record<string, unknown> }) {
  const contributions = (row.factor_contributions ?? {}) as Record<string, unknown>;
  const signed = (value: unknown) => `${Number(value) > 0 ? "+" : ""}${fmtNum(value)}`;
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      {factorGroupViews(row).map((group) => (
        <div key={group.key} className="min-w-0 rounded-md border border-[var(--color-border)] p-3">
          <div className="flex items-baseline justify-between gap-2 text-sm">
            <span className="min-w-0 font-semibold">
              {group.label}
              {group.share ? <span className="tabular ml-1.5 whitespace-nowrap text-xs font-normal text-[var(--color-muted)]">{shareText(group.share)} điểm</span> : null}
            </span>
            <span className="tabular shrink-0 font-semibold" style={{ color: DIR_COLOR[group.dir] }} title="Phần nhóm này góp vào điểm trade">
              {contributions[group.key] == null ? (group.excluded ? "không tính vào điểm" : "không có điểm") : `góp ${signed(contributions[group.key])}`}
            </span>
          </div>
          {group.note ? <p className="mt-1 text-xs text-[var(--color-muted)]">{group.note}</p> : null}
          {group.members.map((member) => (
            <div key={member.key} className="mt-1 flex min-w-0 justify-between gap-2 border-t border-[var(--color-border)] pt-1 text-xs">
              <span className="min-w-0 text-[var(--color-muted)] [overflow-wrap:anywhere]">
                {member.name}{member.raw ? <>: <span className="tabular font-medium text-[var(--color-ink)]">{member.raw}</span></> : null}
              </span>
              <span className="tabular shrink-0 font-medium" style={{ color: DIR_COLOR[member.dir] }}>{signed(member.score)}<span className="font-normal text-[var(--color-muted)]">/±{member.span}</span></span>
            </div>
          ))}
          {group.missing.map((member) => (
            <p key={member.key} className="mt-1 border-t border-[var(--color-border)] pt-1 text-xs text-[var(--color-muted)]">{member.name}: loại khỏi điểm, {member.reason}</p>
          ))}
        </div>
      ))}
    </div>
  );
}

/** Mã tín hiệu v2/v4 mang giờ chụp ("09:26"), mà Next đưa tham số đường dẫn ở dạng đã mã hóa ("09%3A26"). */
function legacyPredId(id: string): string {
  try {
    return decodeURIComponent(id);
  } catch {
    return id;
  }
}

/** Tín hiệu v2/v4 cũ: sổ của chúng ngừng ghi từ 11/2026 và được đọc ở commit lưu trữ (ADR-053). */
async function findGitHubSignal(predId: string) {
  const date = predId.match(/\d{4}-\d{2}-\d{2}/)?.[0];
  if (!date) return null;
  for (const version of REVIEW_VERSIONS) {
    const directory = version === "v2.3" ? "v2f_predictions" : "v2f_predictions_v4";
    const partition = version === "v2.3" ? date.slice(0, 7) : date;
    try {
      const text = await fetchGitHubLedgerText(`output/history/${directory}/${partition}.jsonl`, LEGACY_ARCHIVE_REF);
      const row = parseJsonLines(text).find((item) => item.pred_id === predId && item.scoring_version === version);
      if (row) return row;
    } catch {
      // A version can legitimately have no partition for this date.
    }
  }
  return null;
}

// Engine ledgers (ADR-028): an SSI or Gen 6 prediction is read from that
// engine's own append-only ledger, by the signal date the row link carries.
const SIGNAL_DATE = /^\d{4}-\d{2}-\d{2}$/;
const ENGINE_PRED_ID = /^(ssi|v6)_[A-Za-z0-9]+$/;

/**
 * Last ledger line for one pred_id (a later line wins); only matching lines are parsed.
 * A missing partition is "not found" (404); a failed download throws, so the page offers
 * a retry instead of claiming the signal does not exist.
 */
async function findLedgerRow(path: string, predId: string): Promise<DetailRow | null> {
  let text: string;
  try {
    text = await fetchGitHubLedgerText(path);
  } catch (error) {
    if (error instanceof GitHubFileNotFoundError) return null;
    throw error;
  }
  const needle = `"${predId}"`;
  let found: DetailRow | null = null;
  for (const line of text.split(/\r?\n/)) {
    if (!line.includes(needle)) continue;
    try {
      const row = JSON.parse(line) as DetailRow;
      if (row.pred_id === predId) found = row;
    } catch {
      // A damaged line is skipped; the ledger validators report it.
    }
  }
  return found;
}

function nextMonth(month: string): string {
  const [year, value] = month.split("-").map(Number);
  return value === 12 ? `${year + 1}-01` : `${year}-${String(value + 1).padStart(2, "0")}`;
}

/** SSI rows keep points in `signals` (no s_ prefix), norms in `factors`, inputs in `indicator_evidence`. */
function flattenSsiRow(row: DetailRow): DetailRow {
  return { ...(row.indicator_evidence ?? {}), ...row, ...flatSsiFields(row) };
}

async function findEngineSignal(predId: string, date: string): Promise<{ engine: "ssi" | "vnstock6"; row: DetailRow; outcome: DetailRow | null } | null> {
  if (predId.startsWith("ssi_")) {
    const row = await findLedgerRow(`output/history/ssi-independent/predictions/${date}.jsonl`, predId);
    if (!row) return null;
    const matured = ["ret_1d", "ret_3d", "ret_5d", "ret_10d"].some((key) => row[key] !== null && row[key] !== undefined);
    return {
      engine: "ssi",
      row: flattenSsiRow(row),
      outcome: matured ? { lens: "trade", eval_date: "nến SSI", ret_1d: row.ret_1d, ret_3d: row.ret_3d, ret_5d: row.ret_5d, ret_10d: row.ret_10d } : null,
    };
  }
  const row = await findLedgerRow(`output/history/vnstock6/predictions/${date}.jsonl`, predId);
  if (!row) return null;
  // Gen 6 outcomes are partitioned by evaluation month: the signal's month or the next.
  const month = date.slice(0, 7);
  // The outcome is an extra on this page: failing to read it must not hide the signal.
  const [first, second] = await Promise.all([
    findLedgerRow(`output/history/vnstock6/outcomes/${month}.jsonl`, predId).catch(() => null),
    findLedgerRow(`output/history/vnstock6/outcomes/${nextMonth(month)}.jsonl`, predId).catch(() => null),
  ]);
  return { engine: "vnstock6", row, outcome: second ?? first };
}

async function findGitHubOutcome(predId: string, version: string, signalDate: string) {
  const directory = version === "v2.3" ? "v2f_outcomes" : "v2f_outcomes_v4";
  try {
    const text = await fetchGitHubLedgerText(`output/history/${directory}/${signalDate.slice(0, 7)}.jsonl`, LEGACY_ARCHIVE_REF);
    return parseJsonLines(text).find((item) => item.pred_id === predId && (item.lens ?? "trade") === "trade") ?? null;
  } catch {
    return null;
  }
}

// Supabase generated types and Git ledger rows share this serving projection.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type DetailRow = Record<string, any>;


export default async function SignalDetailPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ date?: string }>;
}) {
  const { id } = await params;
  const { date } = await searchParams;
  const source = await getDashboardDataSource();
  const supabase = await createClient();
  let sig: DetailRow | null = null;
  let engineOutcome: DetailRow | null | undefined;
  let historyRoute = "/history";
  if (ENGINE_PRED_ID.test(id) && date && SIGNAL_DATE.test(date)) {
    const found = await findEngineSignal(id, date);
    if (found && found.engine === "vnstock6") {
      const manifest = await getVnstock6DashboardManifest();
      if (!manifest.symbols.includes(String(found.row.symbol).toUpperCase())) notFound();
    }
    // ADR-067: tín hiệu chấm theo công thức v5 có giao diện riêng.
    if (found?.engine === "ssi" && formulaOf(found.row) === "v5") return <RecordPage row={found.row} />;
    if (found) {
      historyRoute = found.engine === "ssi" ? "/ssi/history" : "/history";
      engineOutcome = found.outcome;
      sig = {
        id,
        symbol: found.row.symbol,
        signal_date: found.row.signal_date,
        snap_time: found.row.snap_time,
        scoring_version: found.row.scoring_version,
        gate_version: found.row.gate_version,
        decision: found.row.decision,
        score_trade: found.row.score_trade ?? found.row.total_score,
        regime: found.row.regime,
        breakdown: found.row,
      };
    }
  } else if (source !== "supabase") {
    const predId = legacyPredId(id);
    let prediction = await findGitHubSignal(predId);
    if (prediction && source === "vnstock6") {
      const manifest = await getVnstock6DashboardManifest();
      if (!manifest.symbols.includes(String(prediction.symbol).toUpperCase())) prediction = null;
    }
    if (prediction) sig = {
      id: predId,
      symbol: prediction.symbol,
      signal_date: prediction.signal_date,
      snap_time: prediction.snap_time,
      scoring_version: prediction.scoring_version,
      gate_version: prediction.gate_version,
      decision: prediction.decision,
      score_trade: prediction.score_trade ?? prediction.total_score,
      regime: prediction.regime,
      breakdown: prediction,
    };
  } else {
    const numId = parseInt(id, 10);
    if (!Number.isFinite(numId)) notFound();
    const response = await supabase.from("v4_signals").select("*").eq("id", numId).maybeSingle();
    if (response.error) throw response.error;
    sig = response.data;
  }
  if (!sig) notFound();
  const b: Record<string, unknown> = sig.breakdown ?? {};

  // Outcome (nếu đã chín): match theo symbol + signal_date + snap_time(text từ breakdown).
  let outcome: DetailRow | null = null;
  if (engineOutcome !== undefined) {
    outcome = engineOutcome;
  } else if (source !== "supabase") {
    outcome = await findGitHubOutcome(String(sig.id), String(sig.scoring_version), String(sig.signal_date));
  } else {
    const response = await supabase
      .from("v4_outcomes")
      .select("ret_1d, ret_3d, ret_5d, ret_10d, mfe_pct, mae_pct, eval_date, n_bars, lens")
      .eq("symbol", sig.symbol)
      .eq("signal_date", sig.signal_date)
      .eq("snap_time", String(b.snap_time ?? ""))
      .eq("scoring_version", sig.scoring_version)
      .maybeSingle();
    if (response.error) throw response.error;
    outcome = response.data;
  }

  const gates = (b.gates ?? {}) as Record<string, unknown>;
  const norms = groupsOf(b).map((group) => group.normKey);

  return (
    <>
      <Link href={`${historyRoute}?version=${encodeURIComponent(sig.scoring_version ?? "")}`} className="mb-3 inline-block text-xs text-[var(--color-accent)] hover:underline">
        ← Lịch sử
      </Link>
      <PageHeader
        title={`${sig.symbol} · ${sig.signal_date} ${snapHM(sig.snap_time)}`}
        desc={`scoring ${sig.scoring_version ?? "—"} · gate ${sig.gate_version ?? "—"} · ${b.industry ?? ""}`}
      />

      {/* Tổng quan */}
      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Card>
          <div className="text-xs text-[var(--color-muted)]">Quyết định</div>
          <div className="mt-1 flex flex-wrap items-center gap-1.5"><DecisionBadge decision={sig.decision} /><RowLights row={b} /></div>
        </Card>
        <Card>
          <div className="text-xs text-[var(--color-muted)]">Score trade</div>
          <div className="tabular mt-1 text-lg font-semibold">{fmtNum(sig.score_trade)}</div>
        </Card>
        <Card>
          <div className="text-xs text-[var(--color-muted)]">Regime</div>
          <div className="mt-1 text-sm font-medium">{sig.regime ?? "—"}</div>
        </Card>
        <Card>
          <div className="text-xs text-[var(--color-muted)]">Confidence</div>
          <div className="mt-1 text-sm font-medium">{String(b.confidence ?? "—")}</div>
        </Card>
      </div>

      {/* Outcome */}
      {outcome ? (
        <Section title={`Kết quả forward (${outcome.lens}, eval ${outcome.eval_date})`}>
          <div className="grid grid-cols-3 gap-x-4 gap-y-1 text-sm sm:grid-cols-6">
            {(["ret_1d", "ret_3d", "ret_5d", "ret_10d", "mfe_pct", "mae_pct"] as const).map((k) => (
              <div key={k} className="flex flex-col border-b border-[var(--color-border)] py-1">
                <span className="text-xs text-[var(--color-muted)]">{k}</span>
                <span className={`tabular font-medium ${signClass(outcome[k])}`}>{fmtPct(outcome[k])}</span>
              </div>
            ))}
          </div>
        </Section>
      ) : (
        <Section title="Kết quả forward">
          <p className="text-xs text-[var(--color-muted)]">Chưa chín (PENDING) hoặc chưa sync outcome.</p>
        </Section>
      )}

      {/* Trade levels */}
      <Section title="Mức giao dịch">
        <BuyPlan row={b} className="mb-3" />
        <KV obj={b} keys={["price", "entry", "stop", "tp1", "tp2", "adtv_bil", "size_band", "exchange"]} />
      </Section>

      {formulaOf(b) === "v5" ? (
        <Section title={`Điểm theo ${norms.length} nhóm và chỉ báo`}>
          <GroupScores row={b} />
        </Section>
      ) : (
        <>
          {/* Gates */}
          <Section title="Gate theo regime (hệ số nhân)">
            <KV obj={gates} keys={Object.keys(gates)} />
          </Section>

          {/* Factor scores */}
          <Section title="Điểm factor (s_*)">
            <KV obj={b} keys={FACTOR_SCORES} />
          </Section>

          {/* Supergroup norms */}
          <Section title={`Điểm chuẩn hoá ${norms.length} nhóm (trade)`}>
            <KV obj={b} keys={norms} />
          </Section>

          {/* Ranks */}
          <Section title="Xếp hạng (rank)">
            <KV obj={b} keys={RANKS} />
          </Section>

          {/* Shadow */}
          <Section title="Shadow (đối chứng)">
            <KV
              obj={b}
              keys={[
                "score_trade_nomr", "decision_nomr", "_nomr_delta",
                "score_trade_altfund", "decision_altfund", "_altfund_delta",
                "score_trade_rank", "decision_rank", "_rank_delta",
                "score_trade_gate1", "decision_gate1", "_gate1_delta",
              ]}
            />
          </Section>
        </>
      )}
    </>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mb-5 card p-4">
      <h2 className="mb-3 text-sm font-semibold">{title}</h2>
      {children}
    </div>
  );
}
