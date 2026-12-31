import { createHash } from "node:crypto";
import { gunzipSync } from "node:zlib";

import {
  fetchGitHubLedgerBytes,
  fetchGitHubLedgerText,
  fetchPackedJson,
  type GitHubAnalysisSnapshot,
  type GitHubBuySnapshot,
  type GitHubChartSnapshot,
  type GitHubHistorySnapshot,
  type GitHubMetadata,
  type GitHubTodaySnapshot,
} from "@/lib/data-source/github-serving";
import type { ICDashboardSnapshot } from "@/lib/data-source/ic";
import {
  getSsiIndependentDashboard,
  getSsiProfiles,
  getSsiSnapshot,
  type SsiHistoryRow,
  type SsiLatestRow,
  type SsiProfiles,
  type SsiScoringVersion,
} from "@/lib/ssi-independent";
import { flatSsiFields } from "@/lib/ssi-flat-row";
import { isSsiProfileName } from "@/lib/ssi-profiles";

const SSI_HISTORY_BOOTSTRAP_ROOT = "output/serving/ssi/history-bootstrap";
const SSI_CURRENT_ROOT = "output/serving/ssi/current";
const SSI_HISTORY_BOOTSTRAP_ID = /^serving-history-[0-9]{8}-[0-9a-f]{8}$/;

export interface SsiStabilityRates {
  days: number;
  pairs: number;
  same_decision_rate: number | null;
  intraday_buy: number;
  buy_kept_rate: number | null;
  final_buy: number;
  final_buy_seen_rate: number | null;
  phase_same_rate: number | null;
}

/** ADR-044: intraday runs vs the session's official row, computed by the SSI Python pipeline. */
export interface SsiIntradayStability {
  schema_version: 1;
  generated_at: string;
  primary_version: string;
  window: { recent_days: number; days: number; from: string | null; to: string | null };
  min_days_to_show: number;
  pair_sources: Record<string, number>;
  current: {
    raw_release_id: string | null;
    signal_date: string | null;
    snap_time: string | null;
    cadence: string | null;
    provisional: boolean;
    slot: string | null;
  } | null;
  versions: Record<string, { slots: Record<string, SsiStabilityRates>; all: SsiStabilityRates }>;
}

function isIntradayStability(value: unknown): value is SsiIntradayStability {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<SsiIntradayStability>;
  return candidate.schema_version === 1
    && typeof candidate.min_days_to_show === "number"
    && !!candidate.window && typeof candidate.window === "object"
    && !!candidate.versions && typeof candidate.versions === "object"
    && (candidate.current === null || (typeof candidate.current === "object" && typeof candidate.current?.provisional === "boolean"));
}

/** Same schema check as the Gen 6 IC loader, kept local so the SSI runtime imports no Gen 6 code. */
function isIcSnapshot(value: unknown): value is ICDashboardSnapshot {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Partial<ICDashboardSnapshot>;
  return candidate.schema_version === 1
    && Array.isArray(candidate.metrics)
    && Array.isArray(candidate.indicators)
    && Array.isArray(candidate.marginal)
    && Array.isArray(candidate.industry)
    && !!candidate.industry_errors
    && typeof candidate.industry_errors === "object";
}

/**
 * File của lượt chạy hiện tại, đọc ở đúng commit của bundle: điểm, biểu đồ và IC luôn cùng một lượt.
 * `packed`: đọc bản nén, cho file dài thêm mỗi phiên và sẽ vượt cỡ mà cache nhận (ADR-062).
 */
async function readCurrent(path: string, { packed = false } = {}): Promise<unknown> {
  const snapshot = await getSsiSnapshot();
  if (!snapshot) throw new Error("SSI independent bundle is not available");
  const file = `${SSI_CURRENT_ROOT}/${path}`;
  return packed ? fetchPackedJson(file, snapshot.ref) : JSON.parse(await fetchGitHubLedgerText(file, snapshot.ref));
}

async function profiles(): Promise<SsiProfiles> {
  const value = await getSsiProfiles();
  if (!value) throw new Error("SSI profile list failed source/schema validation");
  return value;
}

/** Chỉ nhận profile có trong danh sách pipeline khai báo (tên còn đi vào đường dẫn file). */
async function requireSsiVersion(version: string): Promise<SsiScoringVersion> {
  const { versions } = await profiles();
  if (!isSsiProfileName(version) || !versions.includes(version)) {
    throw new Error("Unsupported SSI scoring version");
  }
  return version;
}

/** Không truyền version thì lấy bản chính pipeline khai báo. */
async function dashboard(requested?: string) {
  const version = requested === undefined ? (await profiles()).primary : await requireSsiVersion(requested);
  const value = await getSsiIndependentDashboard(version);
  if (!value) throw new Error("SSI independent dashboard failed source/schema validation");
  return value;
}

function run(data: Awaited<ReturnType<typeof dashboard>>) {
  return {
    run_id: `${data.signal_date}_1530_${data.version}`,
    started_at: data.generated_at,
    scoring_version: data.version,
    gate_version: "ssi-independent",
    universe_size: data.summary.symbols,
    n_buy: data.summary.buy,
    health: {
      source: "SSI/FHSC",
      independent_calculation: true,
      minimum_signal_coverage: data.summary.minimum_signal_coverage,
    },
  };
}

function breakdown(row: SsiLatestRow): Record<string, unknown> {
  const unit = row.indicator_evidence.price_unit;
  const canonicalPrice = kvndPrice(row.price, unit);
  const canonicalPrevious = kvndPrice(row.previous_close, unit);
  const evidenceDepthStatus = typeof row.indicator_evidence.depth_status === "string"
    ? row.indicator_evidence.depth_status
    : null;
  return {
    ...row,
    ...row.indicator_evidence,
    ...flatSsiFields(row),
    total_score: row.score_trade,
    price: canonicalPrice,
    previous_close: canonicalPrevious,
    entry: kvndPrice(row.indicator_evidence.entry, unit) ?? canonicalPrice,
    stop: kvndPrice(row.indicator_evidence.stop, unit),
    tp1: kvndPrice(row.indicator_evidence.tp1, unit),
    tp2: kvndPrice(row.indicator_evidence.tp2, unit),
    price_unit: "kVND",
    score_hold: row.score_hold,
    missing_data_policy: "exclude_and_renormalize",
    excluded_factors: row.missing_signals,
    calculation_engine: "ssi_independent_python",
    calculation_version: row.calculation_version,
    proprietary_flow_status: row.signals.prop_5d == null ? "not_available" : "available",
    insider_deal_status: (row.signals.insider ?? row.signals.insider_net) == null ? "not_available" : "available",
    depth_status: evidenceDepthStatus ?? (row.signals.depth_wall == null ? "not_available" : "available"),
  };
}

function numeric(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string" && value.trim()) {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}

function kvndPrice(value: unknown, declaredUnit?: unknown): number | null {
  const amount = numeric(value);
  if (amount == null) return null;
  if (declaredUnit === "kVND") return amount;
  if (declaredUnit === "VND" || amount >= 1000) return amount / 1000;
  return amount;
}

function normalizedPriceSnapshot(row: SsiLatestRow) {
  const unit = row.indicator_evidence.price_unit;
  const previousClose = kvndPrice(row.previous_close ?? row.indicator_evidence.previous_close, unit);
  const price = kvndPrice(row.price, unit);
  return {
    price,
    previousClose,
    changePct: price != null && previousClose ? (price / previousClose - 1) * 100 : null,
  };
}

function todaySignal(row: SsiLatestRow, version: SsiScoringVersion): Record<string, unknown> {
  const detail = breakdown(row);
  const evidence = row.indicator_evidence;
  const unit = evidence.price_unit;
  const { previousClose, price, changePct } = normalizedPriceSnapshot(row);
  return {
    symbol: row.symbol,
    scoring_version: version,
    pipeline_generation: "SSI_INDEPENDENT_2",
    market_source: "SSI",
    signal_date: row.signal_date,
    decision: row.decision,
    score_trade: row.score_trade,
    snap_time: row.snap_time,
    price,
    confidence: row.confidence,
    ff_intra_net: numeric(evidence.ff_intra_net),
    ff_intra_ratio: numeric(evidence.ff_intra_ratio),
    n_aligned: row.n_supergroups_aligned,
    // Công thức v5 không có hai chỉ báo này (ADR-058).
    ff_score: row.signals.ff_net ?? null,
    fundamental_score: row.signals.fund_core ?? null,
    entry: kvndPrice(evidence.entry, unit) ?? price,
    stop: kvndPrice(evidence.stop, unit),
    tp1: kvndPrice(evidence.tp1, unit),
    previous_close: previousClose,
    changePct,
    breakdown: detail,
  };
}

function historyBreakdown(row: SsiHistoryRow): Record<string, unknown> {
  return {
    pred_id: row.pred_id,
    price: row.price,
    confidence: row.confidence,
    signal_coverage: row.signal_coverage,
    calculation_engine: "ssi_independent_python",
    display_source: "ssi_native",
    is_ssi_native: true,
  };
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function rowKey(row: Record<string, unknown>): string | null {
  const symbol = typeof row.symbol === "string" ? row.symbol.toUpperCase() : "";
  const signalDate = typeof row.signal_date === "string" ? row.signal_date : "";
  return /^[A-Z0-9]{2,12}$/.test(symbol) && /^\d{4}-\d{2}-\d{2}$/.test(signalDate)
    ? `${signalDate}|${symbol}`
    : null;
}

async function ssiHistoryBootstrap(nativeKeys: Set<string>, version: SsiScoringVersion): Promise<Array<Record<string, unknown>>> {
  try {
    const pointerValue: unknown = JSON.parse(await fetchGitHubLedgerText(SSI_HISTORY_BOOTSTRAP_ROOT + "/current.json"));
    if (!isRecord(pointerValue)) return [];
    const bootstrapId = String(pointerValue.bootstrap_id ?? "");
    const cutoffDate = String(pointerValue.cutoff_date ?? "");
    const manifestPath = String(pointerValue.path ?? "");
    if (!SSI_HISTORY_BOOTSTRAP_ID.test(bootstrapId)
      || !/^\d{4}-\d{2}-\d{2}$/.test(cutoffDate)
      || manifestPath !== bootstrapId + "/manifest.json") return [];

    const manifestValue: unknown = JSON.parse(await fetchGitHubLedgerText(
      SSI_HISTORY_BOOTSTRAP_ROOT + "/" + manifestPath,
    ));
    if (!isRecord(manifestValue)
      || manifestValue.namespace !== "ssi-independent-serving-history-bootstrap"
      || manifestValue.bootstrap_id !== bootstrapId
      || manifestValue.cutoff_date !== cutoffDate
      || manifestValue.historical_only !== true
      || manifestValue.immutable !== true
      || manifestValue.runtime_gen6_dependency !== false
      || !Array.isArray(manifestValue.datasets)) return [];

    const dataset = manifestValue.datasets.find((candidate) => isRecord(candidate) && candidate.version === version);
    if (!isRecord(dataset)) return [];
    const datasetPath = String(dataset.path ?? "");
    const expectedHash = String(dataset.sha256 ?? "");
    const expectedBytes = Number(dataset.bytes);
    const expectedRows = Number(dataset.rows);
    if (datasetPath !== version + ".json.gz"
      || !/^[0-9a-f]{64}$/.test(expectedHash)
      || !Number.isSafeInteger(expectedBytes)
      || expectedBytes <= 0 || expectedBytes > 10_000_000
      || !Number.isSafeInteger(expectedRows)
      || expectedRows <= 0 || expectedRows > 1_000_000) return [];

    const compressed = await fetchGitHubLedgerBytes(
      SSI_HISTORY_BOOTSTRAP_ROOT + "/" + bootstrapId + "/" + datasetPath,
    );
    if (compressed.byteLength !== expectedBytes
      || createHash("sha256").update(compressed).digest("hex") !== expectedHash) return [];
    const payloadValue: unknown = JSON.parse(gunzipSync(compressed, { maxOutputLength: 50_000_000 }).toString("utf8"));
    if (!isRecord(payloadValue)
      || payloadValue.namespace !== "ssi-independent-serving-history-bootstrap"
      || payloadValue.bootstrap_id !== bootstrapId
      || payloadValue.cutoff_date !== cutoffDate
      || payloadValue.version !== version
      || payloadValue.historical_only !== true
      || payloadValue.immutable !== true
      || payloadValue.runtime_gen6_dependency !== false
      || !Array.isArray(payloadValue.rows)
      || payloadValue.rows.length !== expectedRows) return [];

    const latestBySymbolDate = new Map<string, Record<string, unknown>>();
    for (const candidate of payloadValue.rows) {
      if (!isRecord(candidate)) continue;
      const key = rowKey(candidate);
      if (!key || nativeKeys.has(key) || String(candidate.signal_date) >= cutoffDate) continue;
      const previous = latestBySymbolDate.get(key);
      if (!previous || String(candidate.snap_time ?? "") >= String(previous.snap_time ?? "")) {
        latestBySymbolDate.set(key, candidate);
      }
    }

    return [...latestBySymbolDate.values()].map((row) => {
      const sourceBreakdown = isRecord(row.breakdown) ? row.breakdown : {};
      return {
        ...row,
        scoring_version: version,
        breakdown: {
          ...sourceBreakdown,
          display_source: "ssi_history_bootstrap",
          historical_only: true,
          runtime_gen6_dependency: false,
          is_ssi_native: false,
        },
      };
    });
  } catch {
    // SSI-native history remains available when its immutable bootstrap is unavailable.
    return [];
  }
}

export const ssiServing = {
  /** Danh sách profile, bản chính và bản Gen 6 tương ứng, do pipeline SSI khai báo (ADR-039). */
  profiles,
  async metadata(): Promise<GitHubMetadata> {
    const { primary: primaryVersion, versions } = await profiles();
    const dataByVersion = await Promise.all(versions.map((version) => dashboard(version)));
    const runs: GitHubMetadata["runs"] = {};
    const coverage: NonNullable<GitHubMetadata["coverage"]> = {};
    for (const data of dataByVersion) {
      const dates = data.history.map((row) => row.signal_date).filter(Boolean).sort();
      runs[data.version] = run(data);
      coverage[data.version] = {
        min: dates[0] ?? data.signal_date,
        max: dates.at(-1) ?? data.signal_date,
      };
    }
    const primary = dataByVersion.find((data) => data.version === primaryVersion) ?? dataByVersion[0];
    return {
      schema_version: 2,
      release_id: "ssi-" + primary.generated_at,
      generated_at: primary.generated_at,
      runs,
      coverage,
    };
  },
  async today(requested: string): Promise<GitHubTodaySnapshot> {
    const version = await requireSsiVersion(requested);
    const data = await dashboard(version);
    return {
      version,
      signal_date: data.signal_date,
      run: run(data),
      signals: data.latest.map((row) => todaySignal(row, version)),
      status: { ohlc: data.ohlc_status ?? null, outcome: null, ic: null },
    };
  },
  async buy(requested: string): Promise<GitHubBuySnapshot> {
    const version = await requireSsiVersion(requested);
    const data = await dashboard(version);
    const selected = data.latest.filter((row) => row.decision === "BUY" || row.decision === "STRONG BUY");
    const currentRun = run(data);
    return {
      version,
      latestBuy: selected.length ? { run_id: currentRun.run_id, signal_date: data.signal_date, snap_time: selected[0].snap_time } : null,
      newestRun: { run_id: currentRun.run_id },
      signals: selected.map((row) => ({
        id: row.pred_id,
        symbol: row.symbol,
        decision: row.decision,
        score_trade: row.score_trade,
        signal_date: row.signal_date,
        breakdown: breakdown(row),
        changePct: normalizedPriceSnapshot(row).changePct,
      })),
      runRow: { started_at: data.generated_at },
      expectancy: data.expectancy ?? [],
      robustness: data.robustness ?? [],
      industryIC: data.industry_ic ?? {},
    };
  },
  async history(requested: string): Promise<GitHubHistorySnapshot> {
    const version = await requireSsiVersion(requested);
    const data = await dashboard(version);
    const nativeRows: Array<Record<string, unknown>> = data.history.map((row) => ({
      id: row.pred_id,
      symbol: row.symbol,
      decision: row.decision,
      score_trade: row.score_trade,
      regime: row.regime ?? null,
      signal_date: row.signal_date,
      snap_time: row.snap_time,
      scoring_version: version,
      breakdown: historyBreakdown(row),
      outcome: {
        pred_id: row.pred_id,
        ret_3d: row.ret_3d,
        ret_5d: row.ret_5d,
        ret_10d: row.ret_10d,
        mfe_pct: null,
        mae_pct: null,
      },
    }));
    const nativeKeys = new Set(nativeRows.flatMap((row) => {
      const key = rowKey(row);
      return key ? [key] : [];
    }));
    const bootstrapRows = await ssiHistoryBootstrap(nativeKeys, version);
    const rows = [...nativeRows, ...bootstrapRows].sort((left, right) => {
      const leftKey = String(left.signal_date ?? "") + "|" + String(left.snap_time ?? "");
      const rightKey = String(right.signal_date ?? "") + "|" + String(right.snap_time ?? "");
      return rightKey.localeCompare(leftKey);
    });
    return {
      version,
      rows,
      count: rows.length,
      source_counts: { ssi_native: nativeRows.length, ssi_history_bootstrap: bootstrapRows.length },
    };
  },
  async analysis(requested: string): Promise<GitHubAnalysisSnapshot> {
    const version = await requireSsiVersion(requested);
    // ADR-033: TP/SL, MFE/MAE and correlations are computed by the SSI Python
    // pipeline on SSI bars; the web only displays the published snapshot.
    try {
      const value = await readCurrent(`analysis/${version}.json`, { packed: true });
      if (isRecord(value)
        && value.version === version
        && value.source === "ssi"
        && Array.isArray(value.results)
        && Array.isArray(value.corr)
        && Array.isArray(value.pairs)
        && Array.isArray(value.split)) {
        return {
          version,
          results: value.results.filter(isRecord),
          corr: value.corr.filter(isRecord),
          pairs: value.pairs.filter(isRecord),
          split: value.split.filter(isRecord),
          definition: isRecord(value.definition) ? value.definition : undefined,
          plan_outcomes: value.plan_outcomes,
        };
      }
    } catch {
      // Older deployments fall back to the returns-only view below.
    }
    const data = await dashboard(version);
    const results = data.history
      .filter((row) => row.decision === "BUY" || row.decision === "STRONG BUY")
      .map((row) => ({
        pred_id: row.pred_id,
        scoring_version: version,
        symbol: row.symbol,
        signal_date: row.signal_date,
        snap_time: row.snap_time,
        decision: row.decision,
        score_trade: row.score_trade,
        confidence: row.confidence,
        t0_close: row.price,
        ret_1d: null,
        ret_3d: row.ret_3d,
        ret_5d: row.ret_5d,
        ret_10d: row.ret_10d,
        mfe_pct: null,
        mae_pct: null,
        own_entry: row.price,
        own_tp1: null,
        own_tp2: null,
        own_stop: null,
        std_outcome: null,
        std_days: null,
        std3_outcome: null,
        own_outcome: null,
        own_days: null,
      }));
    return { version, results, corr: [], pairs: [], split: [] };
  },
  async chart(requested: string, symbol: string): Promise<GitHubChartSnapshot> {
    const version = await requireSsiVersion(requested);
    const normalized = symbol.toUpperCase();
    if (!/^[A-Z0-9]{2,12}$/.test(normalized)) throw new Error("Invalid SSI symbol");
    const data = await dashboard(version);
    const signals: Array<Record<string, unknown>> = data.history.filter((row) => row.symbol === normalized).map((row) => {
      const adjustedClose = numeric(row.outcome_base_close);
      const originalPrice = numeric(row.price);
      const adjustedToOhlc = row.signal_date < data.signal_date && adjustedClose != null
        && originalPrice != null && originalPrice > 0
        && Math.abs(adjustedClose / originalPrice - 1) > 0.15;
      return {
        signal_date: row.signal_date,
        snap_time: row.snap_time,
        decision: row.decision,
        price: adjustedToOhlc ? adjustedClose : row.price,
        original_price: adjustedToOhlc ? row.price : undefined,
        adjusted_to_ohlc: adjustedToOhlc,
        display_source: "ssi_native",
      };
    });
    let ohlc: Array<Record<string, unknown>> = [], series: unknown;
    try {
      const chart = await readCurrent(`charts/${normalized}.json`);
      if (isRecord(chart)
        && chart.source === "SSI"
        && chart.symbol === normalized
        && chart.raw_release_id === data.source_provenance.raw_release_id
        && Array.isArray(chart.ohlc)) {
        ohlc = chart.ohlc.filter((row): row is Record<string, unknown> =>
          isRecord(row) && typeof row.date === "string" && row.date <= data.signal_date
          && ["open", "high", "low", "close"].every((key) => numeric(row[key]) != null));
        series = chart.series;
      }
    } catch {
      // Older deployments still show SSI-native signal points until a chart snapshot is published.
    }
    // Past-only display history (immutable SSI-namespace copy of Gen 6 rows before the
    // bootstrap cutoff) fills only (date, symbol) cells that SSI-native history lacks.
    // It is never used for scoring, IC or the current decision.
    const nativeKeys = new Set(data.history.flatMap((row) => {
      const key = rowKey(row as unknown as Record<string, unknown>);
      return key ? [key] : [];
    }));
    const closeByDate = new Map(ohlc.map((row) => [String(row.date), numeric(row.close)]));
    const bootstrap = (await ssiHistoryBootstrap(nativeKeys, version))
      .filter((row) => String(row.symbol ?? "").toUpperCase() === normalized);
    for (const row of bootstrap) {
      const rowBreakdown = isRecord(row.breakdown) ? row.breakdown : {};
      const originalPrice = numeric(row.price ?? rowBreakdown.price);
      const close = closeByDate.get(String(row.signal_date)) ?? null;
      const adjustedToOhlc = close != null && originalPrice != null && originalPrice > 0
        && Math.abs(close / originalPrice - 1) > 0.15;
      signals.push({
        signal_date: row.signal_date,
        snap_time: row.snap_time,
        decision: row.decision,
        price: adjustedToOhlc ? close : originalPrice,
        original_price: adjustedToOhlc ? originalPrice : undefined,
        adjusted_to_ohlc: adjustedToOhlc,
        display_source: "ssi_history_bootstrap",
        historical_only: true,
      });
    }
    signals.sort((left, right) => (String(left.signal_date) + "|" + String(left.snap_time ?? ""))
      .localeCompare(String(right.signal_date) + "|" + String(right.snap_time ?? "")));
    return { ohlc, signals, series };
  },
  /** ADR-044: how often an intraday recommendation matched the official one. Null when not published yet. */
  async intradayStability(): Promise<SsiIntradayStability | null> {
    try {
      const value = await readCurrent("intraday-stability.json");
      return isIntradayStability(value) ? value : null;
    } catch {
      return null;
    }
  },
  /** ADR-028: SSI forward IC computed by the SSI Python pipeline from SSI rows only. */
  async ic(): Promise<ICDashboardSnapshot | null> {
    try {
      const value = await readCurrent("ic.json");
      return isIcSnapshot(value) ? { ...value, source: "ssi" } : null;
    } catch {
      return null;
    }
  },
};
