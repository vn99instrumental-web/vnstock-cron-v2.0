import { NextResponse } from "next/server";
import { ssiServing } from "@/lib/data-source/ssi-serving";
import { vnstock6Serving } from "@/lib/data-source/vnstock6-serving";
import { isBuyDecision, ssiGen6View } from "@/lib/data-source/gen6-equivalent";
import { pairSsiWithGen6, type SsiScoringVersion } from "@/lib/ssi-profiles";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const revalidate = 0;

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

// ADR-022: evidence behind the production insider/depth_wall definitions,
// compared only when both engines declare those definitions.
const WINDOWED_DISPLAY_METRICS = [
  "insider_90d_buy_count", "insider_90d_sell_count", "insider_90d_net_shares", "insider_90d_status",
  "depth_tape_status", "depth_tape_quality", "depth_tape_wall_score", "depth_tape_average_trade_size",
  "depth_tape_bid_price", "depth_tape_bid_volume", "depth_tape_ask_price", "depth_tape_ask_volume",
  "depth_tape_bid_multiple", "depth_tape_ask_multiple", "depth_tape_active_trades",
  "depth_tape_volume_coverage", "depth_tape_observed_at", "depth_tape_snapshot_sha256",
] as const;

const DISPLAY_FIELDS = [
  "signal_date", "snap_time", "price", "previous_close",
  "ff_intra_net", "ff_intra_ratio", "ff_score",
  "fundamental_score", "changePct",
] as const;

// Fields whose SSI value depends on the insider/depth_wall definitions. They
// are compared through the Gen 6-equivalent SSI view (ADR-017/ADR-018).
const DEFINITION_FIELDS = ["decision", "score_trade", "confidence", "n_aligned"] as const;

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

function sharedReleases(rows: Map<string, Record<string, unknown>>): string[] {
  return [...new Set([...rows.values()]
    .map((row) => String(record(row.breakdown).raw_release_id ?? ""))
    .filter(Boolean))].sort();
}

export async function GET() {
  const failures: string[] = [];
  const profiles: Record<string, unknown> = {};
  let unpairedSsiProfiles: SsiScoringVersion[] = [];

  try {
    const [gen6Metadata, ssiProfiles] = await Promise.all([vnstock6Serving.metadata(), ssiServing.profiles()]);
    const gen6ServingRelease = String(gen6Metadata.release_id ?? "");
    // ADR-039: cặp so sánh lấy từ `reference_profile` pipeline SSI ghi cho từng profile, chỉ ghép khi
    // Gen 6 có bản đó. Profile SSI chưa có bản Gen 6 được liệt kê riêng, không tính là lệch.
    const pairing = pairSsiWithGen6(ssiProfiles.versions, ssiProfiles.referenceProfiles, Object.keys(gen6Metadata.runs));
    unpairedSsiProfiles = pairing.unpaired;
    if (pairing.pairs.length === 0) failures.push("profiles:no_gen6_ssi_pair");
    for (const [gen6Version, ssiVersion] of pairing.pairs) {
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
      // Every daily run is labelled 15:00, so a daily re-run on a later SSI
      // raw release has the same label as the earlier one. When both sides
      // name shared releases, they must name the same one; until Gen 6 has
      // published on SSI's newest release the pair is input drift, not a
      // calculation mismatch.
      const gen6Shared = sharedReleases(gen6.values);
      const ssiShared = sharedReleases(ssi.values);
      const sameRelease = gen6Shared.length === 0 || ssiShared.length === 0
        || (gen6Shared.length === 1 && ssiShared.length === 1 && gen6Shared[0] === ssiShared[0]);
      const inputComparable = gen6Observations.length === 1 && ssiObservations.length === 1
        && gen6Observations[0] !== "<missing>" && gen6Observations[0] === ssiObservations[0]
        && sameRelease;
      const symbols = [...gen6.values.keys()].filter((symbol) => ssi.values.has(symbol)).sort();
      const buySymbols = [...gen6Buy.values.keys()].filter((symbol) => ssiBuy.values.has(symbol)).sort();
      // SSI's buy list follows its production decision. Under Gen 6's
      // definitions the comparable SSI buy set is the decision set of the view
      // that matches Gen 6's declared definitions.
      const ssiEquivalentBuy = [...ssi.values.entries()]
        .filter(([symbol, row]) => isBuyDecision(ssiGen6View(row, gen6.values.get(symbol)).decision))
        .map(([symbol]) => symbol)
        .sort();
      const bases = new Set<string>();
      const profileFailures: string[] = [];
      let signalMismatches = 0;
      let scoreMismatches = 0;
      let decisionMismatches = 0;
      let displayMismatches = 0;
      let buySignalMismatches = 0;
      let buyScoreMismatches = 0;
      let buyDecisionMismatches = 0;
      let buyDisplayMismatches = 0;
      const signalMismatchByName: Record<string, number> = {};
      const gen6ReleaseIds = new Set<string>();
      const ssiReleaseIds = new Set<string>();

      if (gen6.duplicates.length || ssi.duplicates.length) profileFailures.push("duplicate_or_empty_symbol");
      if (gen6.values.size !== ssi.values.size || symbols.length !== gen6.values.size) {
        profileFailures.push("symbol_set_mismatch");
      }
      if (gen6Buy.duplicates.length || ssiBuy.duplicates.length) profileFailures.push("buy_duplicate_or_empty_symbol");
      if (!inputComparable) profileFailures.push("input_observation_mismatch");
      if (inputComparable) {
        const gen6BuySet = [...gen6Buy.values.keys()].sort();
        if (gen6BuySet.length !== ssiEquivalentBuy.length || gen6BuySet.some((symbol, index) => symbol !== ssiEquivalentBuy[index])) {
          profileFailures.push("buy_symbol_set_mismatch");
        }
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

        const view = ssiGen6View(ssiRow, gen6Row);
        bases.add(view.basis);
        for (const signal of SIGNALS) {
          if (!sameValue(gen6Breakdown[`s_${signal}`], view.signal(signal))) {
            signalMismatches += 1;
            signalMismatchByName[signal] = (signalMismatchByName[signal] ?? 0) + 1;
          }
        }
        if (!sameValue(gen6Row.score_trade, view.score_trade)) scoreMismatches += 1;
        if (!sameValue(gen6Breakdown.score_hold, view.score_hold)) scoreMismatches += 1;
        if (gen6Row.decision !== view.decision) decisionMismatches += 1;

        for (const field of DISPLAY_FIELDS) {
          if (!sameValue(gen6Row[field], ssiRow[field])) displayMismatches += 1;
        }
        for (const field of DEFINITION_FIELDS) {
          if (!sameValue(gen6Row[field], view[field])) displayMismatches += 1;
        }
        if (gen6Row.decision === "BUY" || gen6Row.decision === "STRONG BUY") {
          for (const field of ["entry", "stop", "tp1"] as const) {
            if (!sameValue(gen6Row[field], ssiRow[field])) displayMismatches += 1;
          }
        }
        for (const field of DISPLAY_METRICS) {
          if (!sameValue(gen6Breakdown[field], ssiBreakdown[field])) displayMismatches += 1;
        }
        if (view.basis === "production") {
          for (const field of WINDOWED_DISPLAY_METRICS) {
            if (!sameValue(gen6Breakdown[field], ssiBreakdown[field])) displayMismatches += 1;
          }
        }
      }

      for (const symbol of inputComparable ? buySymbols : []) {
        const gen6Row = gen6Buy.values.get(symbol)!;
        const ssiRow = ssiBuy.values.get(symbol)!;
        const gen6Breakdown = record(gen6Row.breakdown);
        const ssiBreakdown = record(ssiRow.breakdown);
        const view = ssiGen6View(ssiRow, gen6Row);
        for (const signal of SIGNALS) {
          if (!sameValue(gen6Breakdown[`s_${signal}`], view.signal(signal))) {
            buySignalMismatches += 1;
          }
        }
        if (!sameValue(gen6Row.score_trade, view.score_trade)) buyScoreMismatches += 1;
        if (!sameValue(gen6Breakdown.score_hold, view.score_hold)) buyScoreMismatches += 1;
        if (gen6Row.decision !== view.decision) buyDecisionMismatches += 1;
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
        signal_mismatch_by_name: signalMismatchByName,
        ssi_comparison_basis: [...bases].sort(),
        ssi_gen6_equivalent_buy_rows: ssiEquivalentBuy.length,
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
    unpaired_ssi_profiles: unpairedSsiProfiles,
    failure_count: failures.length,
    failures: failures.slice(0, 20),
  };
  return NextResponse.json(payload, {
    status: failures.length ? 409 : 200,
    headers: { "Cache-Control": "no-store, max-age=0" },
  });
}
