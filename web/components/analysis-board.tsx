"use client";

import { useMemo, useState } from "react";
import { DecisionBadge, InsightStrip } from "@/components/ui";
import { fmtNum, fmtPct, signClass } from "@/lib/format";
import { varName, GROUP_LABEL, GROUP_ORDER, CONFIDENCE_LABEL } from "@/lib/interpret";
import { CorrHeatmap, type FactorPair } from "@/components/corr-heatmap";
import { SignalTimeline } from "@/components/signal-timeline";
import {
  dailySignals, fiveDayReturns, matrixFactors, nearDuplicates, rankedFactors, scoreBuckets, signalCoverage, splitBuckets,
  strongestLink, tallyOutcomes, type CorrMetric, type OutcomeTarget, type SplitDimension,
} from "@/lib/signal-results";
import { PlanOutcomesCard, PlanTradeTable } from "@/components/plan-outcomes";
import type { PlanOutcomes } from "@/lib/plan-outcomes";

export type { FactorPair };

/** Đúng các trường bảng này đọc; `lib/display-fields.ts` lọc dữ liệu SSI theo danh sách này. */
export interface SignalResult {
  pred_id: string;
  symbol: string;
  signal_date: string;
  snap_time: string | null;
  decision: string | null;
  score_trade: number | string | null;
  confidence: string | null;
  t0_close: number | string | null;
  ret_3d: number | string | null;
  ret_5d: number | string | null;
  mfe_pct: number | string | null;
  mae_pct: number | string | null;
  std_outcome: string | null;   // +6% / −4%
  std_days: number | string | null;
  std3_outcome: string | null;  // +3% / −3%
  own_outcome: string | null;   // tp1 / tp2 / sl / open (null trước T9)
}

export interface FactorCorr {
  factor: string;
  n: number;
  corr_ret5: number | string | null;
  corr_win: number | string | null;
  grp: string | null;
}

export interface FactorCorrSplit {
  dim: string;      // "confidence" | "regime"
  bucket: string;
  factor: string;
  n: number;
  corr_ret5: number | string | null;
  corr_win: number | string | null;
  grp: string | null;
}

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

const BUY = "var(--color-buy)";
const SELL = "var(--color-sell)";
const MUTED = "var(--color-muted)";

/** Nhãn + màu cho một kết quả: tp/tp1/tp2, sl, open, hoặc null (chờ chín). */
function outcomeMeta(o: string | null): { label: string; color: string; kind: "tp" | "sl" | "open" | "wait" } {
  if (o == null) return { label: "chờ chín", color: MUTED, kind: "wait" };
  if (o.startsWith("tp")) return { label: o === "tp2" ? "chạm TP2" : o === "tp1" ? "chạm TP1" : "chạm TP", color: BUY, kind: "tp" };
  if (o === "sl") return { label: "chạm SL", color: SELL, kind: "sl" };
  return { label: "chưa chạm", color: MUTED, kind: "open" };
}

function OutcomeDot({ o, title }: { o: string | null; title?: string }) {
  const m = outcomeMeta(o);
  return (
    <span
      title={title}
      aria-label={m.label}
      style={{ background: m.color }}
      className="inline-block h-2.5 w-2.5 shrink-0 rounded-full"
    />
  );
}

function ConfMini({ conf }: { conf: string | null }) {
  const c = CONFIDENCE_LABEL[String(conf ?? "").toUpperCase()];
  if (!c) return <span className="text-[var(--color-muted)]">—</span>;
  return <span style={{ color: c.color }}>{c.text}</span>;
}

const TARGETS: { key: OutcomeTarget; label: string }[] = [
  { key: "std3_outcome", label: "Mục tiêu +3% / cắt −3%" },
  { key: "std_outcome", label: "Mục tiêu +6% / cắt −4%" },
];

/** Thanh xếp chồng tỷ lệ TP / chưa chạm / SL. */
function HitBar({ tp, open, sl, pending }: { tp: number; open: number; sl: number; pending: number }) {
  const total = tp + open + sl + pending || 1;
  const seg = (n: number, color: string, label: string) =>
    n > 0 ? (
      <div style={{ width: `${(100 * n) / total}%`, background: color }} className="h-full" title={`${label}: ${n} (${((100 * n) / total).toFixed(0)}%)`} />
    ) : null;
  return (
    <div className="flex h-4 w-full overflow-hidden rounded border border-[var(--color-border)]">
      {seg(tp, BUY, "chạm TP")}
      {seg(open, "var(--color-border)", "chưa chạm")}
      {seg(sl, SELL, "chạm SL")}
      {seg(pending, "var(--color-muted)", "chờ đủ phiên")}
    </div>
  );
}

function TabButton({ active, onClick, label }: { active: boolean; onClick: () => void; label: string }) {
  return (
    <button
      onClick={onClick}
      className={`rounded-md px-3 py-1.5 text-sm font-medium ${
        active ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)] hover:bg-black/5 dark:hover:bg-white/5"
      }`}
    >
      {label}
    </button>
  );
}

export function AnalysisBoard({
  results, corr, pairs = [], split = [], planSessions, planOutcomes = null,
}: {
  results: SignalResult[];
  corr: FactorCorr[];
  pairs?: FactorPair[];
  split?: FactorCorrSplit[];
  /** Kế hoạch mua của bản đang xem giữ tối đa bao nhiêu phiên; bỏ trống khi bản không có kế hoạch riêng. */
  planSessions?: number;
  /** ADR-074: kế hoạch mua chạy trên lượt BUY thật, do pipeline tính; chỉ SSI có. */
  planOutcomes?: PlanOutcomes | null;
}) {
  const [tab, setTab] = useState<"overall" | "symbol">("overall");
  const [target, setTarget] = useState<OutcomeTarget>("std3_outcome");
  const [corrMetric, setCorrMetric] = useState<CorrMetric>("corr_win");
  const [grpFilter, setGrpFilter] = useState<string>("all");
  const [splitDim, setSplitDim] = useState<"none" | SplitDimension>("none");
  const [bucket, setBucket] = useState<string>("");
  const [showAllCorr, setShowAllCorr] = useState(false);
  const [symbolQuery, setSymbolQuery] = useState("");

  // GỘP THEO NGÀY: outcome forward tính 1 lần/ngày nên mọi snap cùng ngày giống hệt.
  // Giữ 1 dòng/(mã, ngày) — snap MUỘN nhất trong ngày — để không lặp & thấy khác biệt qua ngày.
  const dailyResults = useMemo(() => dailySignals(results), [results]);

  const symbols = useMemo(
    () => [...new Set(dailyResults.map((r) => r.symbol))].sort(),
    [dailyResults],
  );
  const filteredSymbols = useMemo(() => {
    const q = symbolQuery.trim().toUpperCase();
    return q ? symbols.filter((s) => s.toUpperCase().includes(q)) : symbols;
  }, [symbols, symbolQuery]);
  const [sym, setSym] = useState<string>(symbols[0] ?? "");
  const activeSym = filteredSymbols.includes(sym) ? sym : (filteredSymbols[0] ?? sym ?? symbols[0] ?? "");
  const searchSymbol = (value: string) => {
    const query = value.toUpperCase();
    setSymbolQuery(query);
    setTab("symbol");
    const firstMatch = symbols.find((symbol) => symbol.toUpperCase().includes(query.trim()));
    if (firstMatch) setSym(firstMatch);
  };
  const selectSymbol = (value: string) => {
    setSym(value);
    setSymbolQuery(value);
    setTab("symbol");
  };

  // Khung dữ liệu (độ tươi, phạm vi).
  const meta = useMemo(() => signalCoverage(dailyResults), [dailyResults]);
  const hasOwn = useMemo(() => dailyResults.some((r) => r.own_outcome != null), [dailyResults]);
  const performance = useMemo(() => fiveDayReturns(dailyResults), [dailyResults]);
  const calibration = useMemo(() => scoreBuckets(dailyResults), [dailyResults]);
  // Đếm kết quả cho target đang chọn (tổng + theo quyết định) — theo NGÀY.
  const agg = useMemo(() => ({
    all: tallyOutcomes(dailyResults, target),
    buy: tallyOutcomes(dailyResults.filter((r) => r.decision === "BUY"), target),
    sbuy: tallyOutcomes(dailyResults.filter((r) => r.decision === "STRONG BUY"), target),
  }), [dailyResults, target]);

  const grpsPresent = useMemo(
    () => GROUP_ORDER.filter((g) => corr.some((c) => c.grp === g)),
    [corr],
  );

  // Buckets cho split đang chọn (confidence: HIGH/MEDIUM/LOW; regime: theo n giảm dần).
  const buckets = useMemo(() => (splitDim === "none" ? [] : splitBuckets(split, splitDim)), [split, splitDim]);
  const activeBucket = buckets.some((b) => b.bucket === bucket) ? bucket : (buckets[0]?.bucket ?? "");

  // Nguồn corr đang hiển thị: toàn cục hoặc theo bucket.
  const activeCorr = useMemo<(FactorCorr | FactorCorrSplit)[]>(
    () => (splitDim === "none" ? corr : split.filter((s) => s.dim === splitDim && s.bucket === activeBucket)),
    [splitDim, corr, split, activeBucket],
  );
  const corrSorted = useMemo(() => rankedFactors(activeCorr, corrMetric, grpFilter), [activeCorr, corrMetric, grpFilter]);
  const corrMax = useMemo(() => strongestLink(activeCorr, corrMetric), [activeCorr, corrMetric]);

  // Tập biến cho heatmap: theo nhóm đang chọn; nếu "tất cả" → 10 biến mạnh nhất (đọc dễ).
  const heatFactors = useMemo(() => matrixFactors(corr, grpFilter), [corr, grpFilter]);

  // Cặp biến gần trùng — quét TOÀN BỘ biến (đa cộng tuyến), để cảnh báo luôn nổi.
  const nearDup = useMemo(() => nearDuplicates(pairs), [pairs]);

  const symRows = useMemo(
    () => dailyResults.filter((r) => r.symbol === activeSym).sort((a, b) => a.signal_date.localeCompare(b.signal_date)),
    [dailyResults, activeSym],
  );
  const symPlanTrades = useMemo(
    () => planOutcomes?.trades.filter((trade) => trade.symbol === activeSym) ?? [],
    [planOutcomes, activeSym],
  );

  return (
    <div className="flex flex-col gap-3">
      <InsightStrip metrics={[
        { value: meta.n.toLocaleString("vi-VN"), label: "Tín hiệu-ngày", detail: `${meta.symbols} mã` },
        { value: meta.mature.toLocaleString("vi-VN"), label: "Đã đủ outcome", tone: "positive" },
        { value: meta.pending.toLocaleString("vi-VN"), label: "Đang chờ đủ phiên", tone: meta.pending ? "warning" : "default" },
        { value: performance.winRate == null ? "—" : `${performance.winRate.toFixed(1)}%`, label: "Win 5 phiên", detail: `n=${performance.n}` },
        { value: performance.median == null ? "—" : fmtPct(performance.median), label: "Median 5 phiên", tone: performance.median != null && performance.median >= 0 ? "positive" : "negative" },
        { value: performance.mean == null ? "—" : fmtPct(performance.mean), label: "Trung bình 5 phiên", tone: performance.mean != null && performance.mean >= 0 ? "positive" : "negative" },
        { value: performance.mfe == null ? "—" : fmtPct(performance.mfe), label: "MFE trung bình", tone: "positive" },
        { value: performance.mae == null ? "—" : fmtPct(performance.mae), label: "MAE trung bình", tone: "negative", detail: `${meta.from ?? "?"} → ${meta.to ?? "?"}` },
      ]} />

      {/* Cách đọc & giới hạn — thu gọn, không lấn nội dung */}
      <details className="rounded-md border border-[var(--color-border)] bg-black/[0.015] px-3 py-1.5 text-[11px] text-[var(--color-muted)] dark:bg-white/[0.03]">
        <summary className="cursor-pointer select-none font-medium text-[var(--color-ink)]">ℹ️ Cách đọc &amp; giới hạn dữ liệu</summary>
        <div className="mt-1.5 flex flex-col gap-1">
          <p>• Kết quả “chạm TP/SL” xác định bằng <b className="text-[var(--color-ink)]">đường giá nến thật</b> — chạm cái nào trước, theo ngày.</p>
          <p>• Tương quan biến là <b className="text-[var(--color-ink)]">khám phá</b> (mẫu 1 tháng), <i>không phải IC chính thức</i> — IC chuẩn ở tab Chất lượng (IC).</p>
          {!hasOwn ? (
            <p className="text-[var(--color-sell)]">• TP/SL <b>riêng</b> của model chỉ lưu từ T9/2026 → chưa mã nào đủ chín; tạm dùng mục tiêu chuẩn ±%. Cột “own” sẽ tự đầy từ cuối T9.</p>
          ) : null}
        </div>
      </details>

      {/* Thanh điều khiển chung: một hàng gọn trên desktop, nhóm tự xuống dòng khi hẹp */}
      <div className="card flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2 text-xs xl:flex-nowrap xl:gap-x-5">
        <div className="flex min-w-0 flex-wrap items-center gap-2 xl:flex-nowrap">
          <span className="shrink-0 whitespace-nowrap font-medium text-[var(--color-muted)]">Tìm mã</span>
          <input
            value={symbolQuery}
            onChange={(e) => searchSymbol(e.target.value)}
            placeholder="VD: FPT"
            aria-label="Tìm mã cổ phiếu"
            className="min-h-8 w-24 rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-sm uppercase"
          />
          <select
            value={activeSym}
            onChange={(e) => selectSymbol(e.target.value)}
            aria-label="Chọn mã cổ phiếu"
            className="min-h-8 max-w-28 rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-sm"
            disabled={!filteredSymbols.length}
          >
            {filteredSymbols.length ? filteredSymbols.map((s) => <option key={s} value={s}>{s}</option>) : <option value={activeSym}>Không tìm thấy mã</option>}
          </select>
          <span className="shrink-0 whitespace-nowrap text-[10px] text-[var(--color-muted)]">{symbols.length} mã</span>
        </div>

        <div aria-hidden="true" className="hidden h-6 w-px shrink-0 bg-[var(--color-border)] xl:block" />
        <div className="inline-flex shrink-0 items-center rounded-md border border-[var(--color-border)] bg-[var(--color-surface)] p-0.5">
          <TabButton active={tab === "overall"} onClick={() => setTab("overall")} label="Góc tổng thể" />
          <TabButton active={tab === "symbol"} onClick={() => setTab("symbol")} label="Từng mã" />
        </div>

        <div aria-hidden="true" className="hidden h-6 w-px shrink-0 bg-[var(--color-border)] xl:block" />
        <div className="flex min-w-0 flex-wrap items-center gap-2 xl:ml-auto xl:flex-nowrap">
          <span className="shrink-0 whitespace-nowrap font-medium text-[var(--color-muted)]">Mục tiêu chốt/cắt</span>
          <div className="inline-flex shrink-0 items-center gap-0.5 rounded-md border border-[var(--color-border)] bg-[var(--color-surface)] p-0.5">
            {TARGETS.map((t) => (
              <button
                key={t.key}
                type="button"
                title={t.label}
                aria-label={t.label}
                aria-pressed={target === t.key}
                onClick={() => setTarget(t.key)}
                className={`rounded px-2.5 py-1.5 font-medium whitespace-nowrap transition-colors ${target === t.key ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)] hover:bg-black/5 dark:hover:bg-white/5"}`}
              >
                {t.key === "std3_outcome" ? "+3% / −3%" : "+6% / −4%"}
              </button>
            ))}
          </div>
        </div>
      </div>

      {tab === "overall" ? (
        <div className="flex flex-col gap-4">
          {planOutcomes ? <PlanOutcomesCard data={planOutcomes} /> : null}
          {/* Tỷ lệ chạm TP/SL — tổng + theo quyết định */}
          <div className="card p-3">
            <h3 className="mb-2 text-sm font-semibold">Tỷ lệ chạm mục tiêu (đi theo nến thật, cửa sổ ~10 phiên)</h3>
            <div className="flex flex-col gap-2.5">
              {[
                { label: "Tất cả BUY", a: agg.all },
                { label: "BUY", a: agg.buy },
                { label: "STRONG BUY", a: agg.sbuy },
              ].filter((r) => r.a.n > 0 || r.a.pending > 0).map((r) => {
                const denominator = r.a.n + r.a.pending;
                const pct = (x: number) => (denominator ? Math.round((100 * x) / denominator) : 0);
                return (
                  <div key={r.label} className="flex items-center gap-3">
                    <span className="w-24 shrink-0 text-xs font-medium">{r.label} <span className="text-[10px] text-[var(--color-muted)]">n={r.a.n}{r.a.pending ? ` · chờ ${r.a.pending}` : ""}</span></span>
                    <div className="flex-1"><HitBar tp={r.a.tp} open={r.a.open} sl={r.a.sl} pending={r.a.pending} /></div>
                    <span className="tabular w-40 shrink-0 text-right text-[11px]">
                      <b style={{ color: BUY }}>TP {pct(r.a.tp)}%</b> · <span style={{ color: MUTED }}>chưa chạm {pct(r.a.open)}%</span> · <b style={{ color: SELL }}>SL {pct(r.a.sl)}%</b> · <span className="text-[var(--color-muted)]">chờ {pct(r.a.pending)}%</span>
                    </span>
                  </div>
                );
              })}
            </div>
            <p className="mt-2 text-[10px] italic text-[var(--color-muted)]">
              Tỷ lệ chỉ tính trên tín hiệu đã đủ outcome; tín hiệu mới được tách riêng ở “chờ”. Quy ước bảo thủ: nếu 1 ngày vừa chạm TP vừa chạm SL (không rõ thứ tự trong phiên) → tính SL trước.
            </p>
          </div>

          <div className="card p-3">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-sm font-semibold">Calibration điểm số → kết quả 5 phiên</h3>
              <span className="text-[10px] text-[var(--color-muted)]">Q1 = nhóm điểm thấp · Q5 = nhóm điểm cao</span>
            </div>
            <div className="grid grid-cols-5 gap-1.5">
              {calibration.map((bucket) => (
                <div key={bucket.rank} className="rounded-md border border-[var(--color-border)] px-2 py-2 text-center">
                  <div className="text-[11px] font-semibold">Q{bucket.rank}</div>
                  <div className={`tabular text-sm font-semibold ${signClass(bucket.avgRet)}`}>{bucket.avgRet == null ? "—" : fmtPct(bucket.avgRet)}</div>
                  <div className="text-[10px] text-[var(--color-muted)]">win {bucket.winRate?.toFixed(0) ?? "—"}% · n={bucket.n}</div>
                </div>
              ))}
            </div>
            <p className="mt-2 text-[10px] text-[var(--color-muted)]">Đọc từ trái sang phải: nếu điểm có khả năng phân loại tốt, lợi nhuận/win rate thường cải thiện dần về Q5. Đây là thống kê mô tả, không thay đổi scoring.</p>
          </div>
          {/* Tương quan chỉ báo ↔ chạm TP/SL */}
          <div className="card p-3">
            <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1">
              <h3 className="text-sm font-semibold">Chỉ báo nào dẫn tới chạm TP hay SL?</h3>
              <div className="ml-auto inline-flex rounded-md border border-[var(--color-border)] p-0.5 text-[11px]">
                {([["corr_win", "→ Chạm TP"], ["corr_ret5", "→ Lãi 5 phiên"]] as const).map(([k, lb]) => (
                  <button key={k} onClick={() => setCorrMetric(k)} className={`rounded px-2.5 py-1.5 ${corrMetric === k ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)]"}`}>{lb}</button>
                ))}
              </div>
            </div>
            <p className="mb-2 text-[10px] text-[var(--color-muted)]">
              Trên {corr[0]?.n ?? "—"} tín hiệu BUY/STRONG BUY đã chín · {corr.length} chỉ báo (đã loại biến rò rỉ/ID).
              {" "}<span style={{ color: BUY }}>Xanh</span> = chỉ báo càng cao càng hay {corrMetric === "corr_win" ? "chạm TP (thắng)" : "lãi tốt"}; <span style={{ color: SELL }}>đỏ</span> = càng cao càng {corrMetric === "corr_win" ? "hay hụt TP / chạm SL" : "lãi kém"}.
            </p>
            {/* Toolbar: nhóm biến */}
            <div className="mb-1.5 flex flex-wrap items-center gap-1 text-[10px]">
              <span className="mr-0.5 text-[var(--color-muted)]">Nhóm:</span>
              <button onClick={() => setGrpFilter("all")} className={`rounded-full border px-2.5 py-1.5 ${grpFilter === "all" ? "border-[var(--color-accent)] bg-[var(--color-accent)]/10 text-[var(--color-accent)]" : "border-[var(--color-border)] text-[var(--color-muted)]"}`}>Tất cả</button>
              {grpsPresent.map((g) => (
                <button key={g} onClick={() => setGrpFilter(g)} className={`rounded-full border px-2.5 py-1.5 ${grpFilter === g ? "border-[var(--color-accent)] bg-[var(--color-accent)]/10 text-[var(--color-accent)]" : "border-[var(--color-border)] text-[var(--color-muted)]"}`}>{GROUP_LABEL[g] ?? g}</button>
              ))}
            </div>
            {/* Toolbar: tách theo bối cảnh */}
            <div className="mb-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[10px]">
              <span className="text-[var(--color-muted)]">Tách theo:</span>
              <div className="inline-flex rounded-md border border-[var(--color-border)] p-0.5">
                {([["none", "Không tách"], ["confidence", "Chất lượng"], ["regime", "Trạng thái TT"]] as const).map(([k, lb]) => (
                  <button key={k} onClick={() => setSplitDim(k)} className={`rounded px-2.5 py-1.5 ${splitDim === k ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)]"}`}>{lb}</button>
                ))}
              </div>
              {splitDim !== "none" ? (
                <span className="flex flex-wrap items-center gap-1">
                  {buckets.map((b) => (
                    <button key={b.bucket} onClick={() => setBucket(b.bucket)} className={`rounded-full border px-2.5 py-1.5 ${activeBucket === b.bucket ? "border-[var(--color-accent)] bg-[var(--color-accent)]/10 text-[var(--color-accent)]" : "border-[var(--color-border)] text-[var(--color-muted)]"}`} title={b.n < 40 ? "Mẫu nhỏ — đọc dè dặt" : ""}>
                      {b.bucket} <span className="opacity-70">{b.n}{b.n < 40 ? "⚠" : ""}</span>
                    </button>
                  ))}
                </span>
              ) : null}
            </div>
            <div className="flex flex-col gap-1.5">
              {(showAllCorr ? corrSorted : corrSorted.slice(0, 12)).map((c) => {
                const v = c.value;
                const w = Math.min(50, (Math.abs(v) / corrMax) * 50);
                const color = v >= 0 ? BUY : SELL;
                return (
                  <div key={c.factor} className="flex items-center gap-2 text-[11px]">
                    <span className="w-28 shrink-0 truncate sm:w-44" title={`${c.factor} · n=${c.n}`}>{varName(c.factor)}</span>
                    <div className="relative h-3.5 flex-1 rounded bg-black/[0.06] dark:bg-white/10">
                      <div className="absolute left-1/2 top-0 h-3.5 w-px bg-[var(--color-border)]" />
                      <div className="absolute top-0 h-3.5 rounded" style={{ backgroundColor: color, left: v >= 0 ? "50%" : `${50 - w}%`, width: `${w}%` }} />
                    </div>
                    <span className="tabular w-11 shrink-0 text-right font-medium" style={{ color }}>{v >= 0 ? "+" : ""}{v.toFixed(2)}</span>
                  </div>
                );
              })}
              {corrSorted.length === 0 ? <div className="py-3 text-center text-[11px] text-[var(--color-muted)]">Không có biến trong nhóm này.</div> : null}
            </div>
            {corrSorted.length > 12 ? (
              <button onClick={() => setShowAllCorr((v) => !v)} className="mt-2 text-[11px] font-medium text-[var(--color-accent)] hover:underline">
                {showAllCorr ? "▴ Thu gọn" : `▾ Xem tất cả ${corrSorted.length} biến`}
              </button>
            ) : null}
            <p className="mt-2 border-t border-[var(--color-border)] pt-2 text-[10px] italic text-[var(--color-muted)]">
              Độ dài thanh = độ mạnh liên quan (|hệ số|).
              {splitDim !== "none" ? <> Đang tách theo <b>{splitDim === "confidence" ? "chất lượng" : "trạng thái TT"}</b> — nhiều chỉ báo đổi dấu giữa các bucket.</> : null}
              {" "}Gợi ý soi trọng số, <b>không</b> phải nhân quả (mẫu 1 tháng, khám phá — IC chính thức ở tab Chất lượng).
            </p>
          </div>

          {/* Ma trận tương quan biến×biến (bắt biến trùng / đa cộng tuyến) */}
          <div className="card p-3">
            <h3 className="mb-2 text-sm font-semibold">
              Biến nào trùng nhau?
              <span className="ml-1 text-[11px] font-normal text-[var(--color-muted)]">(phát hiện đa cộng tuyến để bớt biến thừa)</span>
            </h3>
            {nearDup.length ? (
              <div className="mb-3 rounded-md border-l-2 border-amber-500 bg-amber-500/10 px-3 py-2 text-[11px]">
                <div className="mb-1 font-medium text-amber-700 dark:text-amber-400">⚠ {nearDup.length} cặp biến gần như trùng nhau — nên gộp/bỏ bớt 1 khi chỉnh trọng số:</div>
                <div className="flex flex-col gap-0.5">
                  {nearDup.map((p) => (
                    <div key={`${p.fa}|${p.fb}`} className="flex items-center gap-2">
                      <span className="tabular w-10 shrink-0 font-semibold" style={{ color: p.value >= 0 ? BUY : SELL }}>{p.value >= 0 ? "+" : ""}{p.value.toFixed(2)}</span>
                      <span>{varName(p.fa)} <span className="text-[var(--color-muted)]">≈</span> {varName(p.fb)}</span>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
            <details>
              <summary className="cursor-pointer select-none text-[11px] font-medium text-[var(--color-muted)] hover:text-[var(--color-ink)]">
                🔬 Xem ma trận đầy đủ — {grpFilter === "all" ? "10 biến mạnh nhất" : GROUP_LABEL[grpFilter] ?? grpFilter}
              </summary>
              <div className="mt-2">
                <CorrHeatmap pairs={pairs} factors={heatFactors} />
              </div>
            </details>
          </div>
        </div>
      ) : (
        /* ===== TỪNG MÃ ===== */
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="text-[var(--color-muted)]">Mã đang xem:</span>
            <span className="rounded border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-sm font-semibold">{activeSym}</span>
            <span className="text-[var(--color-muted)]">{symRows.length} ngày có tín hiệu</span>
            <span className="ml-auto flex items-center gap-2 text-[10px] text-[var(--color-muted)]">
              <OutcomeDot o="tp" /> chạm TP <OutcomeDot o="sl" /> chạm SL <OutcomeDot o="open" /> chưa chạm
            </span>
          </div>

          {/* Timeline trực quan: cột = lãi 5 phiên, màu = kết quả */}
          <div className="card p-3">
            <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-1">
              <h3 className="text-sm font-semibold">Diễn biến tín hiệu {activeSym} theo thời gian</h3>
              <span className="text-[10px] text-[var(--color-muted)]">cột = lãi 5 phiên · màu = kết quả</span>
            </div>
            <SignalTimeline rows={symRows} target={target} />
          </div>

          {/* Bảng chi tiết */}
          <div className="overflow-x-auto card">
            <table className="w-full text-[11px]">
              <thead>
                <tr className="border-b border-[var(--color-border)] text-left text-[var(--color-muted)]">
                  <th className="px-2 py-1.5 font-medium">Ngày</th>
                  <th className="px-2 py-1.5 font-medium">QĐ</th>
                  <th className="px-2 py-1.5 font-medium">Chất lượng</th>
                  <th className="px-2 py-1.5 font-medium">Giá t0</th>
                  <th className="px-2 py-1.5 font-medium">Kết quả ±3%</th>
                  <th className="px-2 py-1.5 font-medium">Kết quả +6/−4</th>
                  <th className="px-2 py-1.5 font-medium">TP/SL model</th>
                  <th className="px-2 py-1.5 text-right font-medium">Lãi 5 phiên</th>
                  <th className="px-2 py-1.5 text-right font-medium">Lãi 3 phiên</th>
                  <th className="px-2 py-1.5 text-right font-medium">Đỉnh/Đáy (MFE/MAE)</th>
                </tr>
              </thead>
              <tbody>
                {symRows.slice().reverse().map((r) => {
                  const o3 = outcomeMeta(r.std3_outcome);
                  const o6 = outcomeMeta(r.std_outcome);
                  const oOwn = outcomeMeta(r.own_outcome);
                  const ret5 = num(r.ret_5d);
                  const ret3 = num(r.ret_3d);
                  return (
                    <tr key={r.pred_id} className="border-b border-[var(--color-border)] last:border-0">
                      <td className="px-2 py-1.5 tabular">{r.signal_date}</td>
                      <td className="px-2 py-1.5"><DecisionBadge decision={r.decision} /></td>
                      <td className="px-2 py-1.5"><ConfMini conf={r.confidence} /></td>
                      <td className="px-2 py-1.5 tabular">{fmtNum(r.t0_close)}</td>
                      <td className="px-2 py-1.5"><span className="inline-flex items-center gap-1"><OutcomeDot o={r.std3_outcome} /><span style={{ color: o3.color }}>{o3.label}</span></span></td>
                      <td className="px-2 py-1.5"><span className="inline-flex items-center gap-1"><OutcomeDot o={r.std_outcome} /><span style={{ color: o6.color }}>{o6.label}{r.std_outcome === "tp" || r.std_outcome === "sl" ? ` · ${num(r.std_days) ?? "?"}n` : ""}</span></span></td>
                      <td className="px-2 py-1.5" style={{ color: oOwn.color }}>{r.own_outcome == null ? "—" : oOwn.label}</td>
                      <td className="px-2 py-1.5 text-right tabular"><span className={signClass(ret5)}>{ret5 != null ? fmtPct(ret5) : "—"}</span></td>
                      <td className="px-2 py-1.5 text-right tabular"><span className={signClass(ret3)}>{ret3 != null ? fmtPct(ret3) : "—"}</span></td>
                      <td className="px-2 py-1.5 text-right tabular"><span style={{ color: BUY }}>{num(r.mfe_pct) != null ? "+" + num(r.mfe_pct)!.toFixed(1) : "—"}</span> / <span style={{ color: SELL }}>{num(r.mae_pct) != null ? num(r.mae_pct)!.toFixed(1) : "—"}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {planOutcomes ? (
            <div className="card p-3">
              <h3 className="mb-1 text-sm font-semibold">Kế hoạch mua của {activeSym} trên lượt thật</h3>
              {symPlanTrades.length ? (
                <PlanTradeTable trades={symPlanTrades} policies={planOutcomes.policies} />
              ) : (
                <p className="text-[11px] text-[var(--color-muted)]">Chưa có lượt BUY nào của {activeSym} trong {planOutcomes.trades.length.toLocaleString("vi-VN")} lượt mới nhất được công bố.</p>
              )}
            </div>
          ) : null}
          <p className="text-[10px] italic text-[var(--color-muted)]">
            “Kết quả” = giá chạm mục tiêu chốt hay mức cắt trước, tính theo nến thật trong ~10 phiên sau tín hiệu.
            “TP/SL model” = TP/SL riêng model đặt lúc đó (chỉ có từ T9/2026). MFE/MAE = mức lãi/lỗ tối đa trong cửa sổ.
            {planSessions ? ` Kế hoạch mua của bản này giữ tới ${planSessions} phiên, dài hơn cửa sổ trên, nên “chưa chạm” ở cột TP/SL model chưa phải kết quả cuối; bảng kế hoạch mua phía trên đi đủ ${planSessions} phiên.` : null}
          </p>
        </div>
      )}
    </div>
  );
}
