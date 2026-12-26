"use client";

import { useRouter } from "next/navigation";
import { Fragment, useMemo, useState } from "react";
import { BuyPlan, WaitingOrder } from "@/components/buy-plan";
import { FactorMemberEvidence } from "@/components/factor-member-evidence";
import { MissingDataValue } from "@/components/missing-data";
import { RowLight, RowLights, RowLightsNote } from "@/components/row-lights";
import { TrialBadge } from "@/components/ssi-trial-notice";
import { DecisionBadge, InsightStrip } from "@/components/ui";
import type { TodayBreakdown } from "@/lib/display-fields";
import { fmtNum, fmtPct, hmVN, signClass, fmtBil } from "@/lib/format";
import { DIR_COLOR, DIR_LABEL, factorGroupViews, formulaOf, marketFallNote, shareText, type Formula } from "@/lib/interpret";
import { versionLabel } from "@/lib/scoring-versions";

export interface TodayPriceStat {
  price: number;
  changePct: number | null;
}

export interface TodaySignal {
  symbol: string;
  scoring_version: string;
  signal_date: string;
  decision: string | null;
  score_trade: number | string | null;
  snap_time: string | null;
  price: string | number | null;
  confidence: string | null;
  ff_intra_net: string | number | null;
  ff_intra_ratio: string | number | null;
  n_aligned: string | number | null;
  ff_score: string | number | null;
  fundamental_score: string | number | null;
  entry: string | number | null;
  stop: string | number | null;
  tp1: string | number | null;
  breakdown: TodayBreakdown | null;
}

const QUAL_FF = 5;
const QUAL_FUND = 5;

function SignalQualityStar({ ff, fund }: { ff: number | null; fund: number | null }) {
  if (ff == null || fund == null || ff < QUAL_FF || fund < QUAL_FUND) return null;
  return (
    <span
      className="inline-flex items-center rounded border border-[var(--color-buy)] px-1.5 py-0.5 text-[10px] font-semibold text-[var(--color-buy)]"
      title={`Signal quality: khối ngoại mạnh (FF ${ff}≥${QUAL_FF}) và cơ bản tốt (Fund ${fund}≥${QUAL_FUND})`}
      aria-label="Signal quality"
    >
      ⭐ Quality
    </span>
  );
}

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}
const isBuy = (d: string | null | undefined) => {
  const decision = String(d ?? "").trim().toUpperCase().replace(/[_-]+/g, " ");
  return decision === "BUY" || decision === "STRONG BUY";
};

interface Snap {
  snap_time: string | null; decision: string | null; score: number | null;
  price: number | null; confidence: string | null;
  ffNet: number | null; ffRatio: number | null; nAlign: number | null;
  ffScore: number | null; fundScore: number | null;
  entry: number | null; stop: number | null; tp1: number | null;
  breakdown: TodayBreakdown;
}
interface Group {
  symbol: string; snaps: Snap[]; latest: Snap;
  nSnap: number; nBuy: number; scoreFirst: number | null; scoreLast: number | null;
  priceLow: number | null; priceHigh: number | null;
}

type SortKey = "score" | "buy" | "delta" | "price_desc" | "price_asc" | "decline_1d";
type SignalMode = "both" | "strong" | "buy" | "all";

/** Match the latest decision for each version, never historical BUY snapshots. */
function matchesSignalMode(decision: string | null | undefined, mode: SignalMode): boolean {
  if (mode === "all") return true;
  const normalized = String(decision ?? "").trim().toUpperCase().replace(/[_-]+/g, " ");
  if (mode === "both") return isBuy(normalized);
  return normalized === (mode === "strong" ? "STRONG BUY" : "BUY");
}

/** Khối số thô dưới các ô nhóm. v5 đã hiện số thô ngay ở từng chỉ báo, nên chỉ còn số không nằm trong ô nào. */
const RAW_METRICS: Record<Formula, { title: string; items: Array<[keyof TodayBreakdown, string, string?]> }> = {
  v4: {
    title: "Chỉ báo tự tính",
    items: [
      ["rsi_14", "RSI 14"], ["atr_14", "ATR 14"], ["atr_pct", "ATR %", "%"],
      ["macd", "MACD"], ["macd_signal", "MACD signal"], ["macd_histogram", "MACD hist"],
      ["willr_14", "Williams %R"], ["stoch_k", "Stochastic %K"], ["cmf", "CMF"],
      ["bb_position", "Bollinger %B"], ["vol_ma_ratio", "Volume/TB", "x"],
      ["adtv_bil", "GTGD phiên", " tỷ"], ["adtv_20d_bil", "GTGD TB20", " tỷ"], ["obv", "OBV"],
      ["ratio_roe", "ROE"], ["ratio_roa", "ROA"],
      ["ratio_gross_margin", "Gross margin"], ["ratio_net_margin", "Net margin"],
      ["ratio_current", "Current ratio"], ["ratio_debt_equity", "D/E"],
    ],
  },
  v5: {
    title: "Giá trị giao dịch, ATR và biên giá 52 tuần",
    items: [
      ["adtv_bil", "GTGD phiên", " tỷ"], ["adtv_20d_bil", "GTGD TB20", " tỷ"],
      ["atr_14", "ATR 14"], ["atr_pct", "ATR %", "%"],
      ["high_52w", "Đỉnh 52 tuần"], ["low_52w", "Đáy 52 tuần"],
    ],
  },
};

function SnapshotFactors({ breakdown }: { breakdown: TodayBreakdown }) {
  const groups = factorGroupViews(breakdown);
  const isSsiIndependent = String(breakdown.calculation_engine ?? "").startsWith("ssi_independent");
  const indicatorSource = isSsiIndependent ? "SSI independent / OHLCV" : "vnstock_quant / OHLCV";
  const metrics = RAW_METRICS[formulaOf(breakdown)];
  // ADR-025: định giá & BCTC tuyệt đối của feed SSI. ADR-026: P/E, P/B vào fund_core khi định nghĩa của dòng nói vậy.
  const bn = (v: number) => `${(v / 1_000_000_000).toLocaleString("vi-VN", { maximumFractionDigits: 0 })} tỷ`;
  const fixed = (digits: number, suffix = "") => (v: number) => `${v.toLocaleString("vi-VN", { maximumFractionDigits: digits })}${suffix}`;
  const valuation: Array<[keyof TodayBreakdown, string, (v: number) => string]> = [
    ["market_cap_bil", "Vốn hóa", fixed(0, " tỷ")], ["pe_ttm", "P/E (4 quý)", fixed(2)],
    ["pb", "P/B", fixed(2)], ["eps_ttm", "EPS (4 quý)", fixed(0, " đ")],
    ["foreign_room_remaining_pct", "Room ngoại còn", fixed(1, "%")],
    ["revenue_ttm", "Doanh thu 4 quý", bn], ["net_profit_ttm", "LNST cty mẹ 4 quý", bn],
    ["total_assets_latest", "Tổng tài sản", bn], ["equity_parent_latest", "Vốn chủ cty mẹ", bn],
  ];
  const showValuation = isSsiIndependent && valuation.some(([key]) => num(breakdown[key]) != null);
  const roomAsOf = typeof breakdown.foreign_room_as_of === "string" ? breakdown.foreign_room_as_of : null;
  // ADR-026, ADR-058: whether P/E and P/B count in the score is read from the row's own definitions, never assumed.
  const definitions = breakdown.signal_definitions;
  const valuationGroup = typeof definitions?.fund_core === "string" && definitions.fund_core.includes("pe_pb") ? "Cơ bản"
    : definitions?.earnings_yield && definitions.pb_value ? "Định giá" : null;
  const core = num(breakdown.score_trade_core);
  // ADR-060: điểm của các nhóm thường và số điểm nhóm Rơi sâu góp vào, đều do pipeline ghi ở từng dòng.
  const base = num(breakdown.score_trade_base), fallShare = num(breakdown.share_rebound);
  const fallPoints = num(breakdown.points_rebound), fallNote = marketFallNote(breakdown);
  const extras: Array<[string, number | null]> = [
    ["Đồng thuận", num(breakdown.confluence_bonus)],
    ["Cờ khối ngoại gom/xả trong phiên", num(breakdown.ff_intra_flag_pts)],
    ["Áp lực mua theo số lệnh khớp", num(breakdown.of_bp_pts)],
  ];
  // Null ở cả ba: công thức của dòng này không có điểm cộng ngoài nhóm (ADR-058), khác với được 0 điểm.
  const hasExtras = extras.some(([, points]) => points != null);
  const signed = (v: number | null) => (v == null ? "—" : `${v > 0 ? "+" : ""}${v.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}`);
  const guard = typeof breakdown.extras_guard === "string" ? breakdown.extras_guard : null;
  // ADR-030: điểm thử biến động thấp do pipeline Python ghi; web chỉ hiển thị, không tự tính.
  const shadowScore = num(breakdown.score_trade_lowvol);
  const idioVol = num(breakdown.idio_vol_60);
  const shadowDecision = typeof breakdown.decision_lowvol === "string" ? breakdown.decision_lowvol : null;
  return (
    <div className="space-y-2 py-2">
      {/* Bảng rộng hơn màn hình hẹp: khối này bám mép trái khi kéo ngang, để luôn đọc được đủ bốn mức giá. */}
      <BuyPlan row={breakdown} className="sticky left-3 max-w-[calc(100vw-4rem)] lg:static lg:max-w-none" />
      {core != null ? (
        <section className="rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] p-2 text-[11px]" aria-label="Điểm cộng ngoài nhóm">
          <p className="mb-1 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--color-muted)]">Cấu thành điểm trade</p>
          <p className="tabular leading-relaxed">
            {base != null && fallShare && fallPoints != null ? (
              <>{groups.length - 1} nhóm thường <b>{signed(base)}</b> × {shareText(1 - fallShare)} · nhóm Rơi sâu, chờ bật lại góp <b>{signed(fallPoints)}</b></>
            ) : (
              <>Điểm lõi ({groups.length} nhóm) <b>{signed(core)}</b></>
            )}
            {hasExtras
              ? extras.map(([label, points]) => <Fragment key={label}>{" · "}{label} <b>{signed(points)}</b></Fragment>)
              : " · không có điểm cộng ngoài nhóm"}
            {hasExtras && num(breakdown.of_buy_ratio) != null ? <span className="text-[var(--color-muted)]"> (lệnh mua chủ động {(num(breakdown.of_buy_ratio)! * 100).toFixed(1)}%)</span> : null}
            {" → "}Điểm trade <b>{signed(num(breakdown.total_score))}</b>
          </p>
          {fallNote ? <p className="mt-1 text-[10px] text-[var(--color-muted)]">{fallNote}</p> : null}
          {guard ? (
            <p className="mt-1 text-[10px] text-amber-800 dark:text-amber-200">
              Chốt chặn bản cũ: điểm cộng không được tự tạo khuyến nghị mua khi điểm lõi chưa đủ ngưỡng ({guard}).
            </p>
          ) : null}
          {shadowScore != null ? (
            <p
              className="mt-1 text-[10px] leading-relaxed text-[var(--color-muted)]"
              title="Biến động riêng = mức dao động mỗi phiên của riêng mã sau khi trừ phần đi theo VNINDEX, tính trên 60 phiên trước hôm nay. ≤1,5% được +4, >2% bị −4. Đang chạy thử, chưa tính vào điểm và khuyến nghị."
            >
              Chạy thử, chưa tính vào điểm (ADR-030): biến động riêng 60 phiên{" "}
              <b className="tabular text-[var(--color-ink)]">{idioVol == null ? "—" : `${idioVol.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}%/phiên`}</b>
              {" → "}<b className="tabular text-[var(--color-ink)]">{signed(num(breakdown.low_vol_points))}</b>
              {" → "}điểm thử <b className="tabular text-[var(--color-ink)]">{signed(shadowScore)}</b>
              {shadowDecision && shadowDecision !== String(breakdown.decision ?? "") ? <> · khuyến nghị thử <b className="text-[var(--color-ink)]">{shadowDecision}</b></> : null}
            </p>
          ) : null}
        </section>
      ) : null}
      <div className="grid gap-1.5 lg:grid-cols-2">
        {groups.map((g) => (
          <div key={g.key} className="rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] p-2">
            <div className="flex items-center gap-2">
              <span className="text-[11px] font-semibold">{g.label}</span>
              <span className="tabular text-[10px] font-semibold" style={{ color: DIR_COLOR[g.dir] }}>
                {g.rawTotal > 0 ? "+" : ""}{g.rawTotal.toFixed(2)}<span className="font-normal text-[var(--color-muted)]">/±{g.spanTotal}</span>
              </span>
              {g.share ? <span className="tabular text-[10px] text-[var(--color-muted)]" title="Phần của nhóm trong điểm lượt này">{shareText(g.share)} điểm</span> : null}
              <span className="ml-auto shrink-0 text-[10px] font-medium" style={{ color: DIR_COLOR[g.dir] }}>{g.excluded ? "không tính vào điểm" : DIR_LABEL[g.dir]}</span>
            </div>
            {g.members.length ? (
              <ul className="mt-1 space-y-1">
                {g.members.map((m) => (
                  <li key={m.key} className="text-[11px] leading-tight">
                    <div className="flex items-start gap-x-1.5">
                      <span className="tabular min-w-[3.75rem] shrink-0 whitespace-nowrap text-right font-semibold" style={{ color: DIR_COLOR[m.dir] }}>{m.score > 0 ? "+" : ""}{m.score.toFixed(2)}<span className="font-normal text-[var(--color-muted)]">/±{m.span}</span></span>
                      <span className="min-w-0 text-[var(--color-muted)]">
                        <span className="font-medium text-[var(--color-ink)]">{m.name}</span>
                        {" — "}{m.text}
                        {m.raw ? <span className="font-medium tabular text-[var(--color-ink)]" title="Giá trị thô, cập nhật theo snapshot ra tín hiệu">{": "}{m.raw}</span> : null}
                      </span>
                    </div>
                    <FactorMemberEvidence member={m} />
                  </li>
                ))}
              </ul>
            ) : <p className="mt-1 text-[10px] italic text-[var(--color-muted)]">Không có chỉ báo khả dụng ở snapshot này.</p>}
            {g.missing.length ? (
              <ul className="mt-1 space-y-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1">
                {g.missing.map((m) => (
                  <li key={m.key} className="text-[10px] leading-tight text-amber-800 dark:text-amber-200">
                    <span className="font-medium text-[var(--color-ink)]">{m.name}</span> · loại khỏi điểm: {m.reason}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ))}
      </div>
      <section className="rounded-md border border-[var(--color-border)] bg-black/[0.015] p-2 dark:bg-white/[0.02]" aria-label={metrics.title}>
        <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--color-muted)]">{metrics.title} · {indicatorSource}</p>
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-4 lg:grid-cols-6">
          {metrics.items.map(([key, label, suffix]) => {
            const value = num(breakdown[key]);
            return <div key={key} className="flex min-w-0 items-baseline justify-between gap-2 border-b border-[var(--color-border)]/50 py-1 text-[10px]"><dt className="truncate text-[var(--color-muted)]">{label}</dt><dd className="shrink-0 font-mono tabular font-semibold">{value == null ? (isSsiIndependent ? <MissingDataValue label="Thiếu" title={`${label}: chưa có dữ liệu SSI độc lập`} /> : "—") : `${value.toLocaleString("vi-VN", { maximumFractionDigits: 3 })}${suffix ?? ""}`}</dd></div>;
          })}
        </dl>
      </section>
      {showValuation ? (
        <section className="rounded-md border border-[var(--color-border)] bg-black/[0.015] p-2 dark:bg-white/[0.02]" aria-label="Định giá và BCTC">
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-[var(--color-muted)]">
            Định giá &amp; BCTC · {valuationGroup ? `P/E, P/B vào điểm ${valuationGroup}; số còn lại để tham khảo` : "chỉ để tham khảo, không vào điểm"}{roomAsOf ? ` · room ngoại ngày ${roomAsOf}` : ""}
          </p>
          <dl className="grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-3 lg:grid-cols-5">
            {valuation.map(([key, label, format]) => {
              const value = num(breakdown[key]);
              return <div key={key} className="flex min-w-0 items-baseline justify-between gap-2 border-b border-[var(--color-border)]/50 py-1 text-[10px]"><dt className="truncate text-[var(--color-muted)]">{label}</dt><dd className="shrink-0 font-mono tabular font-semibold">{value == null ? <MissingDataValue label="Thiếu" title={`${label}: chưa có dữ liệu`} /> : format(value)}</dd></div>;
            })}
          </dl>
        </section>
      ) : null}
    </div>
  );
}
type TodayCompareVersion = string;

type VersionGroup = Group & { version: TodayCompareVersion };
type CompareRow = { symbol: string; byVersion: Partial<Record<TodayCompareVersion, VersionGroup>> };

function latestScore(group: VersionGroup | undefined): number {
  return group?.scoreLast ?? -999;
}

function cellTone(decision: string | null | undefined): string {
  if (decision === "STRONG BUY") return "border-[var(--color-strong-buy)]/50 bg-[var(--color-strong-buy)]/[0.08]";
  if (decision === "BUY") return "border-[var(--color-buy)]/40 bg-[var(--color-buy)]/[0.06]";
  if (decision === "SELL" || decision === "STRONG SELL") return "border-[var(--color-sell)]/30 bg-[var(--color-sell)]/[0.04]";
  return "border-[var(--color-border)] bg-[var(--color-bg)]";
}

const NONE: readonly string[] = [];
/** Danh sách tính trên mọi bản đang dùng (mặc định), hoặc trên đúng một bản được chọn. */
const IN_USE = "in-use";

export function TodayBoard({ signals, versions, versionDates, priceStats, trialVersions = NONE, deskVersions = NONE, initialVersion }: {
  signals: TodaySignal[]; versions: readonly string[]; versionDates: Record<string, string>; priceStats: Record<string, TodayPriceStat>;
  /** Bản chạy thử do pipeline khai báo. */
  trialVersions?: readonly string[];
  /** Bản có giao diện riêng (ADR-067): chọn "Theo" bản đó thì mở giao diện ấy. */
  deskVersions?: readonly string[];
  /** Bản lọc sẵn khi mở trang; bỏ trống là mọi bản đang dùng. */
  initialVersion?: string;
}) {
  const router = useRouter();
  const [sortKey, setSortKey] = useState<SortKey>("score");
  const [signalMode, setSignalMode] = useState<SignalMode>("both");
  const [hideThin, setHideThin] = useState(false);
  const [liquidityThreshold, setLiquidityThreshold] = useState("10");
  const [commonOnly, setCommonOnly] = useState(false);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [openSnap, setOpenSnap] = useState<string | null>(null);
  const [q, setQ] = useState("");

  // ADR-058: bản chạy thử có cột riêng, nhưng mặc định không quyết định mã nào hiện, mã nào đứng trước hay mã nào
  // được đếm là đồng thuận. Muốn xem mã bản đó chọn thì chọn "Theo bản": lọc và sắp xếp chỉ còn tính trên bản ấy.
  const inUse = useMemo(() => versions.filter((version) => !trialVersions.includes(version)), [versions, trialVersions]);
  const [viewBy, setViewBy] = useState<string>(initialVersion ?? IN_USE);
  const chooseView = (next: string) => {
    if (deskVersions.includes(next)) router.push(`/ssi/today?version=${encodeURIComponent(next)}`);
    else setViewBy(next);
  };
  const single = versions.includes(viewBy) ? viewBy : null;
  const ranked = useMemo(() => (single ? [single] : inUse), [single, inUse]);
  // Cột của bản đang xem đứng ngay cạnh mã, các bản khác vẫn ở lại để so.
  const columns = single ? [single, ...versions.filter((version) => version !== single)] : versions;

  const groups = useMemo<VersionGroup[]>(() => {
    const by = new Map<string, Snap[]>();
    for (const signal of signals) {
      if (!versions.includes(signal.scoring_version as TodayCompareVersion)) continue;
      const key = `${signal.scoring_version}:${signal.symbol}`;
      const snaps = by.get(key) ?? [];
      snaps.push({
        snap_time: signal.snap_time,
        decision: signal.decision,
        score: num(signal.score_trade),
        price: num(signal.price),
        confidence: signal.confidence,
        ffNet: num(signal.ff_intra_net),
        ffRatio: num(signal.ff_intra_ratio),
        nAlign: num(signal.n_aligned),
        ffScore: num(signal.ff_score),
        fundScore: num(signal.fundamental_score),
        entry: num(signal.entry),
        stop: num(signal.stop),
        tp1: num(signal.tp1),
        breakdown: signal.breakdown ?? {},
      });
      by.set(key, snaps);
    }

    const result: VersionGroup[] = [];
    for (const [key, snaps] of by) {
      const split = key.indexOf(":");
      const version = key.slice(0, split) as TodayCompareVersion;
      const symbol = key.slice(split + 1);
      snaps.sort((a, b) => String(a.snap_time).localeCompare(String(b.snap_time)));
      const latest = snaps[snaps.length - 1];
      const prices = snaps.map((snap) => snap.price).filter((price): price is number => price != null);
      result.push({
        version,
        symbol,
        snaps,
        latest,
        nSnap: snaps.length,
        nBuy: snaps.filter((snap) => isBuy(snap.decision)).length,
        scoreFirst: snaps[0].score,
        scoreLast: latest.score,
        priceLow: prices.length ? Math.min(...prices) : null,
        priceHigh: prices.length ? Math.max(...prices) : null,
      });
    }
    return result;
  }, [signals, versions]);

  // Use the newest snapshot carrying a valid ADTV across every version shown.
  // At identical timestamps prefer the version listed first (the pipeline's order).
  const liquidityBySymbol = useMemo(() => {
    const latest = new Map<string, { adtv: number; time: string; versionOrder: number }>();
    for (const group of groups) {
      const versionOrder = versions.indexOf(group.version);
      for (const snap of group.snaps) {
        const adtv = num(snap.breakdown.adtv_bil);
        if (adtv == null || adtv < 0) continue;
        const time = snap.snap_time ?? "";
        const prior = latest.get(group.symbol);
        if (!prior || time > prior.time || (time === prior.time && versionOrder < prior.versionOrder)) {
          latest.set(group.symbol, { adtv, time, versionOrder });
        }
      }
    }
    return new Map([...latest.entries()].map(([symbol, value]) => [symbol, value.adtv]));
  }, [groups, versions]);
  const parsedThreshold = Number(liquidityThreshold);
  const minLiquidity = liquidityThreshold.trim() !== "" && Number.isFinite(parsedThreshold) && parsedThreshold >= 0
    ? parsedThreshold : 10;

  const rows = useMemo<CompareRow[]>(() => {
    const bySymbol = new Map<string, CompareRow>();
    for (const group of groups) {
      const row = bySymbol.get(group.symbol) ?? { symbol: group.symbol, byVersion: {} };
      row.byVersion[group.version] = group;
      bySymbol.set(group.symbol, row);
    }
    const query = q.trim().toUpperCase();
    const result = [...bySymbol.values()].filter((row) => {
      if (query && !row.symbol.includes(query)) return false;
      const hasAllVersions = ranked.every((version) => row.byVersion[version]);
      if (commonOnly && !hasAllVersions) return false;
      if (signalMode !== "all") {
        const matches = (version: TodayCompareVersion) => matchesSignalMode(row.byVersion[version]?.latest.decision, signalMode);
        if (commonOnly ? !ranked.every(matches) : !ranked.some(matches)) return false;
      }
      const adtv = liquidityBySymbol.get(row.symbol);
      if (hideThin && adtv != null && adtv < minLiquidity) return false;
      return true;
    });
    const scoreDelta = (group: VersionGroup | undefined) => group ? (group.scoreLast ?? 0) - (group.scoreFirst ?? 0) : -999;
    const compareNumber = (a: number | null, b: number | null, ascending: boolean): number => {
      if (a == null) return b == null ? 0 : 1;
      if (b == null) return -1;
      return ascending ? a - b : b - a;
    };
    result.sort((a, b) => {
      if (sortKey === "price_desc" || sortKey === "price_asc") {
        const comparison = compareNumber(priceStats[a.symbol]?.price ?? null, priceStats[b.symbol]?.price ?? null, sortKey === "price_asc");
        return comparison || a.symbol.localeCompare(b.symbol);
      }
      if (sortKey === "decline_1d") {
        // Most negative 1D change first; missing prior-close data always sorts last.
        const comparison = compareNumber(priceStats[a.symbol]?.changePct ?? null, priceStats[b.symbol]?.changePct ?? null, true);
        return comparison || a.symbol.localeCompare(b.symbol);
      }
      if (sortKey === "buy") {
        const aBuy = ranked.reduce((sum, version) => sum + (a.byVersion[version]?.nBuy ?? 0), 0);
        const bBuy = ranked.reduce((sum, version) => sum + (b.byVersion[version]?.nBuy ?? 0), 0);
        return bBuy - aBuy || Math.max(...ranked.map((version) => latestScore(b.byVersion[version]))) - Math.max(...ranked.map((version) => latestScore(a.byVersion[version])));
      }
      if (sortKey === "delta") {
        return Math.max(...ranked.map((version) => scoreDelta(b.byVersion[version]))) - Math.max(...ranked.map((version) => scoreDelta(a.byVersion[version])));
      }
      return Math.max(...ranked.map((version) => latestScore(b.byVersion[version]))) - Math.max(...ranked.map((version) => latestScore(a.byVersion[version])));
    });
    return result;
  }, [groups, q, commonOnly, signalMode, hideThin, minLiquidity, liquidityBySymbol, priceStats, sortKey, ranked]);

  const totalSymbols = new Set(groups.map((group) => group.symbol)).size;
  const commonSymbols = useMemo(() => {
    const versionsBySymbol = new Map<string, Set<string>>();
    for (const group of groups) {
      if (!inUse.includes(group.version)) continue;
      const versions = versionsBySymbol.get(group.symbol) ?? new Set<string>();
      versions.add(group.version);
      versionsBySymbol.set(group.symbol, versions);
    }
    return [...versionsBySymbol.values()].filter((symbolVersions) => symbolVersions.size === inUse.length).length;
  }, [groups, inUse]);
  const sameDecision = useMemo(() => rows.filter((row) => {
    const decisions = inUse.map((version) => row.byVersion[version]?.latest.decision);
    return decisions.every(Boolean) && new Set(decisions).size === 1;
  }).length, [rows, inUse]);
  const versionStats = versions.map((version) => {
    const versionGroups = groups.filter((group) => group.version === version);
    return {
      version,
      symbols: versionGroups.length,
      currentBuy: versionGroups.filter((group) => isBuy(group.latest.decision)).length,
      snapshots: Math.max(0, ...versionGroups.map((group) => group.nSnap)),
    };
  });

  const expanded = openKey ? (() => {
    const separator = openKey.indexOf(":");
    const symbol = openKey.slice(0, separator);
    const version = openKey.slice(separator + 1) as TodayCompareVersion;
    return rows.find((row) => row.symbol === symbol)?.byVersion[version] ?? null;
  })() : null;
  // Dòng mang đèn "Nhịp trong phiên" thì bảng snapshot có thêm một cột. Đèn Tự doanh không đổi trong ngày nên không cần cột.
  const showLight = expanded != null && expanded.latest.breakdown.session_light !== undefined;
  const latestRows = useMemo(() => groups.map((group) => group.latest.breakdown), [groups]);
  // Mức rơi của VN-Index là một cho mọi mã trong lượt, nên câu này lấy từ dòng đầu tiên mang nó.
  const fallen = useMemo(() => groups.find((group) => marketFallNote(group.latest.breakdown)), [groups]);

  const renderVersionCell = (row: CompareRow, version: TodayCompareVersion) => {
    const group = row.byVersion[version];
    if (!group) return <div className="grid min-h-20 place-items-center rounded-md border border-dashed border-[var(--color-border)] px-2 text-xs text-[var(--color-muted)]">Chưa có dữ liệu</div>;
    const key = `${row.symbol}:${version}`;
    const delta = (group.scoreLast ?? 0) - (group.scoreFirst ?? 0);
    return (
      <button
        type="button"
        onClick={() => { setOpenKey(openKey === key ? null : key); setOpenSnap(null); }}
        aria-expanded={openKey === key}
        className={`min-h-20 w-full rounded-md border p-2 text-left transition-colors hover:border-[var(--color-accent)] ${cellTone(group.latest.decision)}`}
      >
        <div className="flex items-center gap-1.5">
          <DecisionBadge decision={group.latest.decision} />
          <SignalQualityStar ff={group.latest.ffScore} fund={group.latest.fundScore} />
          <span className="ml-auto tabular text-base font-semibold">{fmtNum(group.scoreLast)}</span>
          {group.nSnap > 1 && Math.abs(delta) >= 0.01 ? <span className={`tabular text-[10px] ${signClass(delta)}`}>{delta > 0 ? "▲" : "▼"}{Math.abs(delta).toFixed(1)}</span> : null}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px] text-[var(--color-muted)]">
          <span className="tabular">BUY {group.nBuy}/{group.nSnap}</span>
          <span className="tabular">{hmVN(group.latest.snap_time)}</span>
          <span className="tabular">giá {fmtNum(group.latest.price)}</span>
          <WaitingOrder row={group.latest.breakdown} />
          <RowLights row={group.latest.breakdown} />
        </div>
      </button>
    );
  };

  return (
    <div className="flex flex-col gap-2">
      <details className="card group overflow-hidden">
        <summary className="touch-target flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-2 text-xs [&::-webkit-details-marker]:hidden">
          <span aria-hidden className="text-[var(--color-muted)] transition-transform group-open:rotate-90">▸</span>
          <span className="font-semibold">Thống kê nguồn đang chọn</span>
          <span className="text-[10px] text-[var(--color-muted)]">mặc định đóng</span>
          <span className="ml-auto text-[10px] text-[var(--color-muted)]">mở / đóng</span>
        </summary>
        <div className="border-t border-[var(--color-border)] p-2.5">
          <InsightStrip metrics={[
            ...versionStats.map((stat) => ({ value: `${stat.currentBuy}/${stat.symbols}`, label: `${versionLabel(stat.version)} BUY`, detail: `${stat.snapshots} snapshot`, tone: stat.currentBuy ? "positive" as const : "default" as const })),
            { value: commonSymbols, label: `Có ở đủ ${inUse.length}`, detail: `${totalSymbols} mã hợp nhất` },
            { value: sameDecision, label: `Đồng thuận ${inUse.length} version`, detail: "trên tập đang lọc" },
          ]} />
        </div>
      </details>

      <div className="card flex flex-wrap items-center gap-2 p-2">
        <input value={q} onChange={(event) => setQ(event.target.value)} placeholder="Tìm mã…" className="touch-target min-h-[32px] w-32 flex-1 rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-[13px] uppercase sm:max-w-[200px]" />
        <select value={sortKey} onChange={(event) => setSortKey(event.target.value as SortKey)} className="touch-target min-h-[32px] rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-xs">
          <option value="score">Score cao nhất ↓</option>
          <option value="buy">Số lần BUY ↓</option>
          <option value="delta">Score tăng mạnh ↓</option>
          <option value="price_desc">Giá cổ phiếu cao nhất ↓</option>
          <option value="price_asc">Giá cổ phiếu thấp nhất ↑</option>
          <option value="decline_1d">Giá giảm nhiều nhất 1D (%)</option>
        </select>
        <select
          aria-label="Lọc theo tín hiệu mới nhất"
          title="Lọc theo quyết định mới nhất của mỗi version"
          value={signalMode}
          onChange={(event) => setSignalMode(event.target.value as SignalMode)}
          className="touch-target min-h-[32px] rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-xs"
        >
          <option value="both">BUY + STRONG BUY</option>
          <option value="strong">Chỉ STRONG BUY</option>
          <option value="buy">Chỉ BUY</option>
          <option value="all">Tất cả tín hiệu</option>
        </select>
        {trialVersions.length ? (
          <select
            aria-label="Lọc và sắp xếp theo bản nào"
            title="Mặc định tính trên các bản đang dùng. Chọn một bản để chỉ xem mã bản đó chọn, xếp theo điểm của nó."
            value={single ?? IN_USE}
            onChange={(event) => chooseView(event.target.value)}
            className="touch-target min-h-[32px] max-w-full rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-xs"
          >
            <option value={IN_USE}>Theo {inUse.length} bản đang dùng</option>
            {versions.map((version) => <option key={version} value={version}>Theo {versionLabel(version)}{trialVersions.includes(version) ? " (chạy thử)" : ""}</option>)}
          </select>
        ) : null}
        {single ? null : <label title={`Khi bật, cả ${ranked.length} version đều phải có tín hiệu đúng với bộ lọc đã chọn.`} className="flex min-h-[32px] cursor-pointer items-center gap-1.5 text-xs font-medium text-[var(--color-ink)]"><input type="checkbox" checked={commonOnly} onChange={(event) => setCommonOnly(event.target.checked)} className="h-4 w-4" />{`Có ở cả ${ranked.length}`}</label>}
        <label className="flex min-h-[32px] cursor-pointer items-center gap-1.5 text-xs text-[var(--color-muted)]">
          <input type="checkbox" checked={hideThin} onChange={(event) => setHideThin(event.target.checked)} className="h-4 w-4" />
          Ẩn thanh khoản thấp
        </label>
        <label className="flex min-h-[32px] items-center gap-1 text-xs text-[var(--color-muted)]">
          Dưới
          <input
            aria-label="Ngưỡng thanh khoản tối thiểu (tỷ đồng mỗi phiên)"
            type="number"
            min="0"
            step="0.5"
            value={liquidityThreshold}
            onChange={(event) => setLiquidityThreshold(event.target.value)}
            className="touch-target min-h-[32px] w-[66px] rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-right text-xs tabular"
          />
          tỷ/phiên
        </label>
        <span className="ml-auto text-[11px] text-[var(--color-muted)]">{rows.length} mã</span>
        <RowLightsNote rows={latestRows} className="w-full" />
        {fallen ? (
          <p className="w-full text-[11px] leading-relaxed text-[var(--color-muted)]">
            <strong className="text-[var(--color-ink)]">Điểm {versionLabel(fallen.version)}:</strong> {marketFallNote(fallen.latest.breakdown)}
          </p>
        ) : null}
      </div>

      {rows.length === 0 ? <div className="card px-3 py-8 text-center text-sm text-[var(--color-muted)]">Không có mã khớp bộ lọc hiện tại.</div> : (
        <div className="card overflow-x-auto">
          <table className="w-full min-w-[860px] table-fixed text-xs">
            <thead className="sticky top-0 z-10 bg-[var(--color-surface)] text-left">
              <tr className="border-b border-[var(--color-border)] text-[var(--color-muted)]">
                <th className="w-20 px-3 py-2 font-medium">Mã</th>
                {columns.map((version) => <th key={version} className="px-2 py-2 font-medium"><span className="font-mono font-semibold text-[var(--color-ink)]">{versionLabel(version)}</span>{trialVersions.includes(version) ? <TrialBadge /> : null}<span className="ml-2 text-[10px]">{versionDates[version] ?? "chưa có run"}</span></th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const isExpanded = expanded?.symbol === row.symbol;
                return (
                  <Fragment key={row.symbol}>
                    <tr className="border-b border-[var(--color-border)]/70 align-top">
                      <td className="px-3 py-3">
                        <span className="sticky left-0 text-sm font-semibold">{row.symbol}</span>
                        <div title={`Giá snapshot gần nhất trên ${versions.length} version; % 1D so với đóng cửa phiên giao dịch trước`} className="mt-1 text-[10px] tabular text-[var(--color-muted)]">
                          <span>Giá {priceStats[row.symbol] ? fmtNum(priceStats[row.symbol].price) : "—"}</span>
                          <span className={`ml-1 ${signClass(priceStats[row.symbol]?.changePct)}`}>
                            1D {priceStats[row.symbol]?.changePct != null ? fmtPct(priceStats[row.symbol].changePct, 1) : "—"}
                          </span>
                        </div>
                        <div title="GTGD lũy kế đúng tại snapshot mới nhất; xem GTGD TB20 trong chi tiết" className="mt-1 text-[10px] tabular text-[var(--color-muted)]">
                          ⚡ {liquidityBySymbol.get(row.symbol) == null
                            ? "Chưa có TK"
                            : liquidityBySymbol.get(row.symbol)!.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " tỷ"}
                        </div>
                      </td>
                      {columns.map((version) => <td key={version} className="px-2 py-2">{renderVersionCell(row, version)}</td>)}
                    </tr>
                    {isExpanded && expanded ? (
                      <tr className="border-b border-[var(--color-border)] bg-black/[0.015] dark:bg-white/[0.025]">
                        <td colSpan={versions.length + 1} className="px-3 py-3">
                          <div className="mb-2 flex flex-wrap items-center gap-2"><span className="font-semibold">{expanded.symbol} · {versionLabel(expanded.version)}</span><span className="text-[var(--color-muted)]">{expanded.nSnap} snapshot trong ngày</span><button type="button" onClick={() => setOpenKey(null)} className="ml-auto text-[11px] text-[var(--color-accent)]">Đóng</button></div>
                          <div>
                            <table className="w-full min-w-[720px] text-xs">
                              <thead className="text-left text-[11px] text-[var(--color-muted)]"><tr><th className="py-1">Giờ</th><th className="py-1">Quyết định</th><th className="py-1 text-right">Score</th><th className="py-1 text-right">Giá</th><th className="py-1 text-right">Entry/SL/TP</th><th className="py-1 text-right">NN lũy kế</th>{showLight ? <th className="py-1 text-right">Nhịp trong phiên</th> : null}</tr></thead>
                              <tbody>{expanded.snaps.map((snap, index) => {
                                const snapKey = `${expanded.symbol}:${expanded.version}:${snap.snap_time ?? index}`;
                                const snapOpen = openSnap === snapKey;
                                const ffClass = snap.ffNet == null ? "text-[var(--color-muted)]" : snap.ffNet > 0 ? "text-[var(--color-buy)]" : "text-[var(--color-sell)]";
                                return <Fragment key={snapKey}><tr tabIndex={0} role="button" aria-expanded={snapOpen} onClick={() => setOpenSnap(snapOpen ? null : snapKey)} onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") setOpenSnap(snapOpen ? null : snapKey); }} className="cursor-pointer border-t border-[var(--color-border)]/60 hover:bg-black/[0.025] dark:hover:bg-white/[0.025]"><td className="py-1.5 tabular">{snapOpen ? "▴" : "▾"} {hmVN(snap.snap_time)}</td><td className="py-1.5"><DecisionBadge decision={snap.decision} /></td><td className="py-1.5 text-right tabular">{fmtNum(snap.score)}</td><td className="py-1.5 text-right tabular">{fmtNum(snap.price)}</td><td className="py-1.5 text-right tabular">{isBuy(snap.decision) && snap.entry != null ? <span><span className="text-[var(--color-accent)]">{fmtNum(snap.entry)}</span>/<span className="text-[var(--color-sell)]">{fmtNum(snap.stop)}</span>/<span className="text-[var(--color-buy)]">{fmtNum(snap.tp1)}</span></span> : "—"}</td><td className={`py-1.5 text-right tabular ${ffClass}`}>{fmtBil(snap.ffNet)}</td>{showLight ? <td className="py-1.5 text-right"><RowLight name="session_light" value={snap.breakdown.session_light} /></td> : null}</tr>{snapOpen ? <tr><td colSpan={showLight ? 7 : 6}><SnapshotFactors breakdown={snap.breakdown} /></td></tr> : null}</Fragment>;
                              })}</tbody>
                            </table>
                          </div>
                        </td>
                      </tr>
                    ) : null}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}