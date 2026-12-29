import { NextResponse } from "next/server";
import { ssiServing } from "@/lib/data-source/ssi-serving";
import { vnstock6Serving } from "@/lib/data-source/vnstock6-serving";
import { isBuyDecision, ssiGen6View } from "@/lib/data-source/gen6-equivalent";
import { getParityList } from "@/lib/gen6-retirement-gate";
import { compareRows, sameValue } from "@/lib/parity-list";
import { pairSsiWithGen6, type SsiScoringVersion } from "@/lib/ssi-profiles";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
export const revalidate = 0;

// ADR-072: các số được so nằm trong danh sách chung config/gen6_ssi_parity.json. Ở đây chỉ còn những trường của riêng
// màn hình: ngày, giờ chốt số và phần trăm thay đổi mà lớp web tự ghép.
const SCREEN_FIELDS = ["signal_date", "snap_time", "changePct"] as const;
const BUY_SCREEN_FIELDS = ["signal_date", "changePct"] as const;

function record(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? value as Record<string, unknown> : {};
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
    const [gen6Metadata, ssiProfiles, list] = await Promise.all([
      vnstock6Serving.metadata(), ssiServing.profiles(), getParityList(),
    ]);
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
      const displayMismatchByName: Record<string, number> = {};
      const comparedFields = new Set<string>();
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
        const row = compareRows(list, gen6Row, ssiRow, view);
        for (const name of row.compared) comparedFields.add(name);
        for (const name of row.signals) signalMismatchByName[name] = (signalMismatchByName[name] ?? 0) + 1;
        signalMismatches += row.signals.length;
        scoreMismatches += row.scores.length;
        if (row.decision) decisionMismatches += 1;
        for (const name of [...row.numbers, ...SCREEN_FIELDS.filter((field) => !sameValue(gen6Row[field], ssiRow[field]))]) {
          displayMismatches += 1;
          displayMismatchByName[name] = (displayMismatchByName[name] ?? 0) + 1;
        }
      }

      for (const symbol of inputComparable ? buySymbols : []) {
        const gen6Row = gen6Buy.values.get(symbol)!;
        const ssiRow = ssiBuy.values.get(symbol)!;
        const row = compareRows(list, gen6Row, ssiRow, ssiGen6View(ssiRow, gen6Row), { carriedByBoth: true });
        buySignalMismatches += row.signals.length;
        buyScoreMismatches += row.scores.length;
        if (row.decision) buyDecisionMismatches += 1;
        for (const name of [...row.numbers, ...BUY_SCREEN_FIELDS.filter((field) => !sameValue(gen6Row[field], ssiRow[field]))]) {
          buyDisplayMismatches += 1;
          displayMismatchByName[`buy:${name}`] = (displayMismatchByName[`buy:${name}`] ?? 0) + 1;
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
        signal_count: list.signals.length,
        compared_fields: comparedFields.size,
        signal_mismatch_count: signalMismatches,
        signal_mismatch_by_name: signalMismatchByName,
        ssi_comparison_basis: [...bases].sort(),
        ssi_gen6_equivalent_buy_rows: ssiEquivalentBuy.length,
        score_mismatch_count: scoreMismatches,
        decision_mismatch_count: decisionMismatches,
        display_mismatch_count: displayMismatches,
        display_mismatch_by_name: displayMismatchByName,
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
