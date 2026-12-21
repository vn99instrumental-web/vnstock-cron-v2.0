/**
 * SSI values expressed under Gen 6's signal definitions (ADR-017 / ADR-018).
 *
 * SSI production scores insider and depth_wall with newer definitions on
 * purpose, while Gen 6 keeps the old ones as the benchmark. A same-observation
 * comparison therefore reads SSI's published legacy counterfactual, which the
 * Python pipeline calculates. Nothing here recalculates a score: it only picks
 * which already-published SSI value to compare.
 */

type Row = Record<string, unknown>;

export type SsiGen6View = {
  basis: "ssi_production" | "ssi_legacy_definitions";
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

/** `row` is a dashboard SSI row; its `breakdown` carries the pipeline row. */
export function ssiGen6View(row: Row): SsiGen6View {
  const detail = record(row.breakdown);
  const production = {
    score_trade: row.score_trade,
    score_hold: detail.score_hold,
    decision: row.decision,
    confidence: row.confidence,
    n_aligned: row.n_aligned,
  };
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
