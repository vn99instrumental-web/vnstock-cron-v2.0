import { NextResponse } from "next/server";
import { ssiServing } from "@/lib/data-source/ssi-serving";
import { vnstock6Serving } from "@/lib/data-source/vnstock6-serving";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const revalidate = 0;

const PROFILES = [
  ["v6.4.17", "ssi-v4.17-independent"],
  ["v6.4.18", "ssi-v4.18-independent"],
  ["v6.4.19-shadow", "ssi-v4.19-shadow-independent"],
] as const;

const SIGNALS = [
  "willr_mr", "bb_mr", "overext_ema", "rs_reversal", "deep_dd", "dist_52w",
  "trend_st", "vol_ratio_h", "ff_net", "of_phasefix", "prop_5d", "insider",
  "depth_wall", "fund_core", "cf_core", "growth_core", "mkt_context",
] as const;

const DISPLAY_METRICS = [
  "rsi_14", "atr_14", "atr_pct", "macd", "macd_signal", "macd_histogram",
  "willr_14", "stoch_k", "cmf", "bb_position", "vol_ma_ratio", "adtv_bil",
  "adtv_20d_bil", "obv", "ratio_roe", "ratio_roa", "ratio_gross_margin",
  "ratio_net_margin", "ratio_current", "ratio_debt_equity",
  "cash_flow_operating", "cash_flow_quality", "cash_flow_period",
  "insider_buy_count", "insider_sell_count", "insider_unclassified_count", "insider_as_of",
  "order_book_bid_price", "order_book_bid_volume", "order_book_ask_price", "order_book_ask_volume",
  "order_book_observed_source", "depth_bid_price", "depth_bid_volume", "depth_ask_price",
  "depth_ask_volume", "depth_bid_ask_ratio", "depth_average_trade_size",
  "depth_bid_multiple", "depth_ask_multiple", "depth_status",
] as const;

const DISPLAY_FIELDS = [
  "signal_date", "snap_time", "decision", "score_trade", "price", "previous_close",
  "confidence", "ff_intra_net", "ff_intra_ratio", "n_aligned", "ff_score",
  "fundamental_score", "changePct",
] as const;

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? value as Record<string, unknown> : {};
}

function sameValue(left: unknown, right: unknown, tolerance = 1e-6): boolean {
  if (left == null || right == null) return left == null && right == null;
  if (typeof left === "number" && typeof right === "number") {
    return Number.isFinite(left) && Number.isFinite(right) && Math.abs(left - right) <= tolerance;
  }
  return left === right;
}

function rowsBySymbol(rows: Array<Record<string, unknown>>) {
  const values = new Map<string, Record<string, unknown>>();
  const duplicates: string[] = [];
  for (const row of rows) {
    const symbol = typeof row.symbol === "string" ? row.symbol.toUpperCase() : "";
    if (!/^[A-Z0-9]{2,12}$/.test(symbol) || values.has(symbol)) {
      duplicates.push(symbol || "<empty>");
      continue;
    }
    values.set(symbol, row);
  }
  return { values, duplicates };
}

function observations(rows: Map<string, Record<string, unknown>>): string[] {
  return [...new Set([...rows.values()].map((row) => {
    const breakdown = record(row.breakdown);
    const day = String(row.signal_date ?? "");
    const snap = String(breakdown.snap_time || row.snap_time || "");
    return day && snap ? `${day}T${snap}` : "<missing>";
  }))].sort();
}

export async function GET() {
  const failures: string[] = [];
  const profiles: Record<string, unknown> = {};

  try {
    const gen6Metadata = await vnstock6Serving.metadata();
    const gen6ServingRelease = String(gen6Metadata.release_id ?? "");
    for (const [gen6Version, ssiVersion] of PROFILES) {
      const [gen6Snapshot, ssiSnapshot, gen6BuySnapshot, ssiBuySnapshot] = await Promise.all([
        vnstock6Serving.today(gen6Version),
        ssiServing.today(ssiVersion),
        vnstock6Serving.buy(gen6Version),
        ssiServing.buy(ssiVersion),
      ]);
      const gen6 = rowsBySymbol(gen6Snapshot.signals);
      const ssi = rowsBySymbol(ssiSnapshot.signals);
      const gen6Buy = rowsBySymbol(gen6BuySnapshot.signals);
      const ssiBuy = rowsBySymbol(ssiBuySnapshot.signals);
      const gen6Observations = observations(gen6.values);
      const ssiObservations = observations(ssi.values);
      const inputComparable = gen6Observations.length === 1 && ssiObservations.length === 1
        && gen6Observations[0] !== "<missing>" && gen6Observations[0] === ssiObservations[0];
      const symbols = [...gen6.values.keys()].filter((symbol) => ssi.values.has(symbol)).sort();
      const buySymbols = [...gen6Buy.values.keys()].filter((symbol) => ssiBuy.values.has(symbol)).sort();
      const profileFailures: string[] = [];
      let signalMismatches = 0;
      let scoreMismatches = 0;
      let decisionMismatches = 0;
      let displayMismatches = 0;
      let buySignalMismatches = 0;
      let buyScoreMismatches = 0;
      let buyDecisionMismatches = 0;
      let buyDisplayMismatches = 0;
      const gen6ReleaseIds = new Set<string>();
      const ssiReleaseIds = new Set<string>();

      if (gen6.duplicates.length || ssi.duplicates.length) profileFailures.push("duplicate_or_empty_symbol");
      if (gen6.values.size !== ssi.values.size || symbols.length !== gen6.values.size) {
        profileFailures.push("symbol_set_mismatch");
      }
      if (gen6Buy.duplicates.length || ssiBuy.duplicates.length) profileFailures.push("buy_duplicate_or_empty_symbol");
      if (!inputComparable) profileFailures.push("input_observation_mismatch");
      if (inputComparable && (gen6Buy.values.size !== ssiBuy.values.size || buySymbols.length !== gen6Buy.values.size)) {
        profileFailures.push("buy_symbol_set_mismatch");
      }

      for (const symbol of symbols) {
        const gen6Row = gen6.values.get(symbol)!;
        const ssiRow = ssi.values.get(symbol)!;
        const gen6Breakdown = record(gen6Row.breakdown);
        const ssiBreakdown = record(ssiRow.breakdown);
        const gen6Release = String(gen6Breakdown.raw_release_id ?? "");
        const ssiRelease = String(ssiBreakdown.raw_release_id ?? "");
        if (gen6Release) gen6ReleaseIds.add(gen6Release);
        if (ssiRelease) ssiReleaseIds.add(ssiRelease);

        if (!inputComparable) continue;

        for (const signal of SIGNALS) {
          if (!sameValue(gen6Breakdown[`s_${signal}`], ssiBreakdown[`s_${signal}`])) {
            signalMismatches += 1;
          }
        }
        for (const score of ["score_trade", "score_hold"] as const) {
          const gen6Value = score === "score_trade" ? gen6Row[score] : gen6Breakdown[score];
          const ssiValue = score === "score_trade" ? ssiRow[score] : ssiBreakdown[score];
          if (!sameValue(gen6Value, ssiValue)) scoreMismatches += 1;
        }
        if (gen6Row.decision !== ssiRow.decision) decisionMismatches += 1;

        for (const field of DISPLAY_FIELDS) {
          if (!sameValue(gen6Row[field], ssiRow[field])) displayMismatches += 1;
        }
        if (gen6Row.decision === "BUY" || gen6Row.decision === "STRONG BUY") {
          for (const field of ["entry", "stop", "tp1"] as const) {
            if (!sameValue(gen6Row[field], ssiRow[field])) displayMismatches += 1;
          }
        }
        for (const field of DISPLAY_METRICS) {
          if (!sameValue(gen6Breakdown[field], ssiBreakdown[field])) displayMismatches += 1;
        }
      }

      for (const symbol of inputComparable ? buySymbols : []) {
        const gen6Row = gen6Buy.values.get(symbol)!;
        const ssiRow = ssiBuy.values.get(symbol)!;
        const gen6Breakdown = record(gen6Row.breakdown);
        const ssiBreakdown = record(ssiRow.breakdown);
        for (const signal of SIGNALS) {
          if (!sameValue(gen6Breakdown[`s_${signal}`], ssiBreakdown[`s_${signal}`])) {
            buySignalMismatches += 1;
          }
        }
        for (const score of ["score_trade", "score_hold"] as const) {
          const gen6Value = score === "score_trade" ? gen6Row[score] : gen6Breakdown[score];
          const ssiValue = score === "score_trade" ? ssiRow[score] : ssiBreakdown[score];
          if (!sameValue(gen6Value, ssiValue)) buyScoreMismatches += 1;
        }
        if (gen6Row.decision !== ssiRow.decision) buyDecisionMismatches += 1;
        for (const field of ["signal_date", "changePct"] as const) {
          if (!sameValue(gen6Row[field], ssiRow[field])) buyDisplayMismatches += 1;
        }
        for (const field of ["entry", "stop", "tp1", "ff_intra_net", "ff_intra_ratio", ...DISPLAY_METRICS]) {
          if (!sameValue(gen6Breakdown[field], ssiBreakdown[field])) buyDisplayMismatches += 1;
        }
      }

      if (signalMismatches) profileFailures.push(`signals:${signalMismatches}`);
      if (scoreMismatches) profileFailures.push(`scores:${scoreMismatches}`);
      if (decisionMismatches) profileFailures.push(`decisions:${decisionMismatches}`);
      if (displayMismatches) profileFailures.push(`display:${displayMismatches}`);
      if (buySignalMismatches) profileFailures.push(`buy_signals:${buySignalMismatches}`);
      if (buyScoreMismatches) profileFailures.push(`buy_scores:${buyScoreMismatches}`);
      if (buyDecisionMismatches) profileFailures.push(`buy_decisions:${buyDecisionMismatches}`);
      if (buyDisplayMismatches) profileFailures.push(`buy_display:${buyDisplayMismatches}`);
      if (gen6ReleaseIds.size > 1) profileFailures.push(`gen6_release_count:${gen6ReleaseIds.size}`);
      if (ssiReleaseIds.size !== 1) profileFailures.push(`ssi_release_count:${ssiReleaseIds.size}`);
      failures.push(...profileFailures.map((failure) => `${gen6Version}:${failure}`));
      profiles[gen6Version] = {
        ssi_version: ssiVersion,
        gen6_rows: gen6.values.size,
        ssi_rows: ssi.values.size,
        compared_symbols: inputComparable ? symbols.length : 0,
        gen6_buy_rows: gen6Buy.values.size,
        ssi_buy_rows: ssiBuy.values.size,
        compared_buy_symbols: inputComparable ? buySymbols.length : 0,
        input_comparable: inputComparable,
        gen6_observations: gen6Observations,
        ssi_observations: ssiObservations,
        calculation_comparison_status: inputComparable ? "COMPARED" : "SKIPPED_INPUT_DRIFT",
        gen6_release_id: gen6ReleaseIds.size === 1 ? [...gen6ReleaseIds][0] : gen6ServingRelease || null,
        ssi_raw_release_id: ssiReleaseIds.size === 1 ? [...ssiReleaseIds][0] : null,
        signal_count: SIGNALS.length,
        signal_mismatch_count: signalMismatches,
        score_mismatch_count: scoreMismatches,
        decision_mismatch_count: decisionMismatches,
        display_mismatch_count: displayMismatches,
        buy_signal_mismatch_count: buySignalMismatches,
        buy_score_mismatch_count: buyScoreMismatches,
        buy_decision_mismatch_count: buyDecisionMismatches,
        buy_display_mismatch_count: buyDisplayMismatches,
        status: !inputComparable ? "INPUT_DRIFT" : profileFailures.length ? "FAIL" : "PASS",
      };
    }
  } catch (error) {
    failures.push(`runtime:${error instanceof Error ? error.message : "unknown"}`);
  }

  const payload = {
    schema_version: 3,
    checked_at: new Date().toISOString(),
    status: failures.length ? "FAIL" : "PASS",
    contract: "vercel-dashboard-independent-sources-v3",
    profiles,
    failure_count: failures.length,
    failures: failures.slice(0, 20),
  };
  return NextResponse.json(payload, {
    status: failures.length ? 409 : 200,
    headers: { "Cache-Control": "no-store, max-age=0" },
  });
}
