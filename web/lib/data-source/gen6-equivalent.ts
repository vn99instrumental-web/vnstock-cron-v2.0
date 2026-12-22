/**
 * SSI values expressed under Gen 6's signal definitions (ADR-017/018/022).
 *
 * Both engines publish which insider/depth_wall definitions their production
 * score uses (`signal_definitions`). When Gen 6 declares the same definitions
 * as SSI (ADR-022), SSI production is the comparable value. Otherwise SSI's
 * published legacy counterfactual is. Nothing here recalculates a score: it
 * only picks which already-published SSI value to compare.
 */

type Row = Record<string, unknown>;

export type SsiGen6View = {
  basis: "ssi_production" | "ssi_legacy_definitions" | "production";
  signal: (name: string) => unknown;
  score_trade: unknown;
  score_hold: unknown;
  decision: unknown;
  confidence: unknown;
  n_aligned: unknown;
};

function record(value: unknown): Row {
  return value && typeof value === "object" && !Array.isArray(value) ? value as Row : {};
}

function pick(source: Row, key: string, fallback: unknown): unknown {
  return Object.prototype.hasOwnProperty.call(source, key) ? source[key] : fallback;
}

/** Same definition names, ignoring key order; both must be declared. */
export function sameDefinitions(left: unknown, right: unknown): boolean {
  const a = record(left);
  const b = record(right);
  const keys = Object.keys(a);
  return keys.length > 0
    && keys.length === Object.keys(b).length
    && keys.every((key) => typeof a[key] === "string" && a[key] === b[key]);
}

/**
 * `row` is a dashboard SSI row; its `breakdown` carries the pipeline row.
 * `gen6Row`, when given, is the Gen 6 row it is compared with.
 */
export function ssiGen6View(row: Row, gen6Row?: Row): SsiGen6View {
  const detail = record(row.breakdown);
  const production = {
    score_trade: row.score_trade,
    score_hold: detail.score_hold,
    decision: row.decision,
    confidence: row.confidence,
    n_aligned: row.n_aligned,
  };
  if (gen6Row && sameDefinitions(record(gen6Row.breakdown).signal_definitions, detail.signal_definitions)) {
    return {
      basis: "production",
      signal: (name) => detail[`s_${name}`],
      ...production,
    };
  }
  if (!detail.legacy_contract) {
    return {
      basis: "ssi_production",
      signal: (name) => detail[`s_${name}`],
      ...production,
    };
  }
  const legacySignals = record(detail.legacy_signals);
  return {
    basis: "ssi_legacy_definitions",
    signal: (name) => pick(legacySignals, name, detail[`s_${name}`]),
    score_trade: pick(detail, "score_trade_legacy", production.score_trade),
    score_hold: pick(detail, "score_hold_legacy", production.score_hold),
    decision: pick(detail, "decision_legacy", production.decision),
    confidence: pick(detail, "confidence_legacy", production.confidence),
    n_aligned: pick(detail, "n_supergroups_aligned_legacy", production.n_aligned),
  };
}

export function isBuyDecision(value: unknown): boolean {
  return value === "BUY" || value === "STRONG BUY";
}
