"use client";

import { useEffect, useMemo, useState } from "react";
import { BuyPlan, WaitingOrder } from "@/components/buy-plan";
import { FactorMemberEvidence } from "@/components/factor-member-evidence";
import { buildCandles, type Candle, type Levels, type PricePoint } from "@/lib/chart";
import { PriceChart, IntradayStrip, CHART_PRESETS, type ChartLayerSelection, type BuyMarker } from "@/components/price-chart";
import { RowLights, RowLightsNote } from "@/components/row-lights";
import { DecisionBadge, InsightStrip } from "@/components/ui";
import type { BuyBreakdown } from "@/lib/display-fields";
import { fmtNum, fmtPct, signClass } from "@/lib/format";
import {
  factorGroupViews, formulaOf, marketFallNote, shareText, signalGuide, CONFIDENCE_LABEL, DIR_COLOR, DIR_LABEL, type FactorGroupView, type Formula,
} from "@/lib/interpret";

export interface BuySignal {
  id: number;
  symbol: string;
  companyName?: string | null;
  decision: string | null;
  score_trade: number | null;
  signal_date: string;
  breakdown: BuyBreakdown | null;
  changePct?: number | null; // % vs giá TC (phiên trước), tính ở server
}

export interface ExpectancyRow {
  decision: string;
  confidence: string;
  n: number;
  avg_ret_1d: number | string | null;
  avg_ret_5d: number | string | null;
  avg_ret_10d: number | string | null;
  avg_mfe: number | string | null;
  avg_mae: number | string | null;
  winrate_5d: number | string | null;
}

// D/E/F — độ vững tín hiệu theo mã (view v4_buy_robustness).
export interface RobustnessRow {
  symbol: string;
  total_days_15d: number | string | null;
  buy_days_15d: number | string | null;
  total_snaps_today: number | string | null;
  buy_snaps_today: number | string | null;
  first_buy_snap_vn: string | null;
  consecutive_buy_days?: number | string | null;
}

type SortKey = "score" | "chg_desc" | "chg_asc" | "adtv_desc" | "persist_desc"
  | "ff_desc" | "ff_asc" | "session_desc" | "prop_desc" | "insider_desc" | "fall_desc" | "quality_desc" | "pe_asc" | "vol_asc"
  | "quiet_asc" | "profit_desc";
const COMMON_SORTS: { key: SortKey; label: string }[] = [
  { key: "score", label: "Score ↓" },
  { key: "persist_desc", label: "Bền tín hiệu ↓" },
  { key: "adtv_desc", label: "Thanh khoản ↓" },
  { key: "chg_desc", label: "% tăng nhiều ↓" },
  { key: "chg_asc", label: "% giảm nhiều ↑" },
  { key: "ff_desc", label: "Khối ngoại MUA ↓" },
  { key: "ff_asc", label: "Khối ngoại BÁN ↑" },
];
/** Ngoài các cách sắp xếp chung, mỗi công thức chỉ cho sắp theo số nó dùng để chấm. */
const SORT_OPTIONS: Record<Formula, { key: SortKey; label: string }[]> = {
  v4: COMMON_SORTS,
  v5: [
    ...COMMON_SORTS,
    { key: "session_desc", label: "Nhịp trong phiên thuận ↓" },
    { key: "prop_desc", label: "Tự doanh MUA ↓" },
    { key: "insider_desc", label: "Nội bộ MUA ↓" },
    { key: "fall_desc", label: "Rơi sâu hơn trung bình ↓" },
    { key: "quality_desc", label: "Chất lượng doanh nghiệp ↓" },
    { key: "pe_asc", label: "P/E thấp ↑" },
    { key: "vol_asc", label: "Biến động riêng thấp ↑" },
    { key: "quiet_asc", label: "Khối lượng co lại ↑" },
    { key: "profit_desc", label: "Lợi nhuận tăng ↓" },
  ],
};

/** P/E chỉ xếp hạng được khi công ty có lãi. */
function positivePe(b: BuyBreakdown): number | null {
  const pe = num(b.pe_ttm);
  return pe != null && pe > 0 ? pe : null;
}

/** Số lần nội bộ mua trừ số lần bán trong khung ngày pipeline đếm. */
function insiderNet(b: BuyBreakdown): number | null {
  const bought = num(b.insider_90d_buy_count), sold = num(b.insider_90d_sell_count);
  return bought == null || sold == null ? null : bought - sold;
}

/** Giá trị giao dịch của phiên/snapshot hiện tại (tỷ VND). */
function adtvOf(s: BuySignal): number | null {
  const v = Number((s.breakdown ?? {}).adtv_bil);
  return Number.isFinite(v) ? v : null;
}

function adtv20Of(s: BuySignal): number | null {
  const v = Number((s.breakdown ?? {}).adtv_20d_bil);
  return Number.isFinite(v) ? v : null;
}

/** Phân loại thanh khoản cho mua ngắn hạn (tỷ VND/phiên). */
function liqTier(adtv: number | null): { label: string; color: string; warn: boolean } | null {
  if (adtv == null) return { label: "KL ?", color: "var(--color-muted)", warn: false };
  if (adtv < 3) return { label: `${adtv.toFixed(2)} tỷ · rất mỏng`, color: "var(--color-sell)", warn: true };
  if (adtv < 10) return { label: `${adtv.toFixed(2)} tỷ · mỏng`, color: "#ca8a04", warn: true };
  return { label: `${adtv.toFixed(2)} tỷ`, color: "var(--color-buy)", warn: false };
}

/** Badge thanh khoản (D). */
function LiqBadge({ adtv, adtv20 }: { adtv: number | null; adtv20: number | null }) {
  const t = liqTier(adtv);
  if (!t) return null;
  return (
    <span
      className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium"
      style={{ color: t.color, borderColor: t.color }}
      title={`GTGD phiên gần nhất: ${adtv?.toFixed(2) ?? "—"} tỷ. TB 20 phiên: ${adtv20?.toFixed(2) ?? "—"} tỷ.`}
    >
      ⚡ {t.label}
    </span>
  );
}

/** Màu theo tỷ lệ giữ BUY: cao = xanh, thấp = xám/vàng. */
function robColor(frac: number): string {
  if (frac >= 0.8) return "var(--color-buy)";
  if (frac >= 0.5) return "#ca8a04";
  return "var(--color-muted)";
}

/** E — độ bền qua phiên. Badge gọn cho list. */
function PersistChip({ r }: { r: RobustnessRow | undefined }) {
  if (!r) return null;
  const bd = Number(r.buy_days_15d) || 0;
  const td = Number(r.total_days_15d) || 0;
  if (!td) return null;
  return (
    <span
      className="tabular text-[10px] font-medium"
      style={{ color: robColor(bd / td) }}
      title={`Giữ tín hiệu BUY ${bd}/${td} phiên gần đây. Càng nhiều phiên liên tục càng bền, ít "nháy 1 lần".`}
    >
      bền {bd}/{td}{td < 5 ? " · mẫu ngắn" : td >= 10 ? " · đủ mẫu" : ""}
    </span>
  );
}

/** VND → "x.x tỷ" / "x triệu". */
function fmtBil(v: number | null): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const b = v / 1e9;
  if (Math.abs(b) >= 0.1) return (b >= 0 ? "+" : "") + b.toFixed(2) + " tỷ";
  return (v >= 0 ? "+" : "") + (v / 1e6).toFixed(2) + " tr";
}

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

function ConfChip({ conf, withLabel = false }: { conf: unknown; withLabel?: boolean }) {
  const key = String(conf ?? "").toUpperCase();
  const c = CONFIDENCE_LABEL[key];
  if (!c) return null;
  return (
    <span
      className="inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium"
      style={{ color: c.color, borderColor: c.color }}
      title="Chất lượng tín hiệu (confidence)"
    >
      <span aria-hidden style={{ width: 6, height: 6, borderRadius: 9, background: c.color }} />
      {withLabel ? "Chất lượng: " : ""}{c.text}
    </span>
  );
}

function agoText(min: number): string {
  if (min < 1) return "vừa xong";
  if (min < 60) return `${min} phút trước`;
  const h = Math.floor(min / 60);
  return h < 24 ? `${h} giờ trước` : `${Math.floor(h / 24)} ngày trước`;
}

function GuideSketch({ kind, indicator }: { kind: "ema" | "momentum" | "reversion" | "breakout" | "flow" | "fundamental" | "trend"; indicator?: string }) {
  const factorPaths: Record<string, string> = {
    ema: "M3 20 C18 19 30 17 44 15 S60 13 69 12",
    trend: "M3 21 L14 20 L24 18 L34 17 L45 14 L57 12 L69 10",
    momentum: "M3 18 H69",
    reversion: "M3 8 C17 5 28 5 37 8 S57 11 69 8 M3 25 C17 28 28 28 37 25 S57 22 69 25",
    breakout: "M3 15 H69",
    flow: "M3 23 L14 21 L25 18 L36 15 L48 11 L59 9 L69 6",
    fundamental: "M3 18 H69",
  };
  const goodPrice: Record<string, string> = {
    ema: "M3 25 C17 23 28 19 40 14 S58 8 69 6",
    trend: "M3 25 L14 23 L24 20 L34 15 L45 12 L57 8 L69 5",
    momentum: "M3 25 C14 24 22 19 31 15 S48 9 69 8",
    reversion: "M3 18 C13 26 22 27 31 21 S49 11 69 8",
    breakout: "M3 24 L22 22 L35 20 L43 14 L54 9 L69 7",
    flow: "M3 26 L14 24 L25 20 L36 16 L48 12 L59 8 L69 6",
    fundamental: "M3 25 L16 23 L28 20 L40 16 L55 11 L69 7",
  };
  const badPrice: Record<string, string> = {
    ema: "M3 8 C17 10 28 14 40 18 S58 24 69 26",
    trend: "M3 7 L14 10 L24 13 L34 17 L45 20 L57 24 L69 26",
    momentum: "M3 8 C14 9 22 13 31 17 S48 24 69 25",
    reversion: "M3 14 C14 20 23 25 33 26 S53 28 69 29",
    breakout: "M3 23 L22 20 L38 12 L48 17 L58 22 L69 25",
    flow: "M3 8 L14 10 L25 13 L36 17 L48 21 L59 24 L69 26",
    fundamental: "M3 8 L16 11 L28 14 L40 18 L55 22 L69 25",
  };
  const factorLabel = indicator ?? ({ ema: "EMA200", trend: "Supertrend", momentum: "Ngưỡng", reversion: "Bollinger / TB", breakout: "Kháng cự", flow: "Flow", fundamental: "Mốc so sánh" } as Record<string, string>)[kind];
  const panel = (good: boolean) => (
    <div className={`rounded border px-1 pt-0.5 ${good ? "border-[var(--color-buy)]/40" : "border-[var(--color-sell)]/40"}`}>
      <div className="text-[9px] font-semibold" style={{ color: good ? "var(--color-buy)" : "var(--color-sell)" }}>{good ? "TỐT" : "XẤU"}</div>
      <svg aria-hidden="true" viewBox="0 0 72 32" className="h-8 w-[72px]">
        <path d={factorPaths[kind]} fill="none" stroke="var(--color-muted)" strokeWidth="1.3" strokeDasharray="3 2" />
        <path d={good ? goodPrice[kind] : badPrice[kind]} fill="none" stroke="#2563eb" strokeWidth="2" strokeLinecap="round" />
      </svg>
    </div>
  );
  return (
    <div className="min-w-[168px]">
      <div className="flex gap-1">{panel(true)}{panel(false)}</div>
      <div className="mt-1 flex flex-wrap gap-x-2 gap-y-0.5 text-[9px] text-[var(--color-muted)]">
        <span><i className="mr-1 inline-block h-0.5 w-3 align-middle bg-blue-600" />Giá</span>
        <span><i className="mr-1 inline-block w-3 border-t border-dashed border-[var(--color-muted)] align-middle" />{factorLabel}</span>
      </div>
    </div>
  );
}
/** Bảng giải nghĩa của công thức v4; công thức v5 dùng `signalGuide`. */
const FACTOR_GUIDE = [
  ["Mean reversion", "Williams %R", "Vị trí giá đóng cửa trong biên cao–thấp 14 phiên.", "< −80 và quay lên: quá bán đang hồi.", "> −20 hoặc tiếp tục giảm dưới −80.", "momentum"],
  ["Mean reversion", "Bollinger %B", "Vị trí giá trong dải Bollinger: 0=dải dưới, 1=dải trên.", "%B < 0 rồi quay vào dải.", "%B > 1 quá nóng hoặc < 0 tiếp tục mở rộng.", "reversion"],
  ["Mean reversion", "Overextension EMA", "Phần trăm giá lệch khỏi EMA200.", "Lệch âm sâu rồi thu hẹp.", "Khoảng cách âm tiếp tục nới rộng.", "ema"],
  ["Mean reversion", "RS reversal", "Sức mạnh tương đối 20 phiên so với VN-Index.", "RS ngừng giảm và quay lên trước giá.", "Mã tiếp tục yếu hơn chỉ số.", "trend"],
  ["Mean reversion", "Deep drawdown", "Mức giảm từ đỉnh/độ gần đáy 52 tuần.", "Gần đáy nhưng ổn định, có flow xác nhận.", "Rơi sâu kèm cơ bản xấu hoặc bán mạnh.", "reversion"],
  ["Breakout", "Distance 52W high", "Khoảng cách giá tới đỉnh 52 tuần.", "Tiệm cận/vượt đỉnh và giữ được vùng vượt.", "Cách đỉnh xa hoặc breakout thất bại.", "breakout"],
  ["Breakout", "Supertrend / ADX", "Hướng trend theo ATR và độ mạnh xu hướng.", "Giá trên Supertrend; ADX ≥25 và tăng.", "Giá dưới Supertrend; ADX cao trong downtrend.", "trend"],
  ["Breakout", "Volume ratio", "Khối lượng hiện tại so với trung bình.", ">1.5× khi vượt kháng cự.", "Tăng giá với volume <1× hoặc bán đột biến.", "breakout"],
  ["Flow", "Foreign flow", "Mua bán ròng khối ngoại theo giá trị/tỷ trọng.", "Mua ròng bền và tỷ trọng tăng.", "Bán ròng lớn, kéo dài.", "flow"],
  ["Flow", "Order-flow pressure", "Chênh lệch mua chủ động và bán chủ động.", "Dương và tăng qua nhiều snapshot.", "Âm sâu hoặc đảo từ dương sang âm.", "flow"],
  ["Flow", "Proprietary 5D", "Mua bán ròng tự doanh trong 5 phiên.", "Mua ròng tích lũy.", "Bán ròng liên tục.", "flow"],
  ["Flow", "Insider activity", "Giao dịch nội bộ gần đây.", "Mua thực, quy mô đáng kể.", "Bán lớn hoặc dồn dập.", "flow"],
  ["Flow", "Depth wall", "Tương quan độ sâu lệnh mua/bán.", "Tường mua dày và duy trì.", "Tường bán dày hoặc tường mua bị rút.", "flow"],
  ["Fundamental", "Fundamental core", "Tổng hợp định giá và chất lượng lợi nhuận.", "Lợi nhuận tốt, định giá hợp lý.", "Lợi nhuận suy yếu, định giá đắt.", "fundamental"],
  ["Fundamental", "Cash-flow core", "Chất lượng dòng tiền hoạt động so với lợi nhuận.", "CFO dương, theo kịp lợi nhuận.", "Lãi tăng nhưng CFO âm.", "fundamental"],
  ["Growth", "Growth core", "Tăng trưởng doanh thu/lợi nhuận qua kỳ.", "Tăng trưởng dương và tăng tốc.", "Âm, giảm tốc hoặc nền thấp bất thường.", "fundamental"],
  ["Context", "Market context", "Regime thị trường và độ rộng VN100.", "Uptrend/breadth tích cực.", "Downtrend/deep-down, số mã giảm áp đảo.", "trend"],
] as const;

/** Cách đọc tín hiệu của công thức v4. */
function V4Guide({ groupCount }: { groupCount: number }) {
  return (
    <>
      <div className="overflow-x-auto border-t border-[var(--color-border)]">
        <table className="w-full min-w-[860px] text-xs">
          <thead className="bg-black/[0.03] text-left text-[var(--color-muted)] dark:bg-white/[0.03]">
            <tr>
              <th className="px-3 py-2">Nhóm / vị trí giá</th>
              <th className="px-3 py-2">Tốt / ủng hộ BUY</th>
              <th className="px-3 py-2">Cảnh báo / xấu</th>
              <th className="px-3 py-2">Cách đọc mức độ</th><th className="px-3 py-2">Minh họa</th></tr></thead><tbody className="divide-y divide-[var(--color-border)]">
            <tr><td className="px-3 py-2 font-medium">Giá so với EMA</td><td className="px-3 py-2">Giá trên EMA50 và EMA200; EMA50 dốc lên, EMA50 nằm trên EMA200.</td><td className="px-3 py-2">Giá dưới EMA200 hoặc EMA50 cắt xuống EMA200; giá cách EMA quá xa dễ bị kéo về.</td><td className="px-3 py-2 text-[var(--color-muted)]">Trên cả hai EMA = xu hướng khỏe; chỉ trên EMA50 = hồi phục ngắn hạn; dưới EMA200 = ưu tiên thận trọng.</td><td className="px-3 py-2"><GuideSketch kind="ema" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Xu hướng (trend)</td><td className="px-3 py-2">Higher-high/higher-low, giá giữ trên vùng hỗ trợ động.</td><td className="px-3 py-2">Lower-high/lower-low, phá hỗ trợ và EMA dốc xuống.</td><td className="px-3 py-2 text-[var(--color-muted)]">Tốt khi nhiều chỉ báo cùng xác nhận; một chỉ báo đơn lẻ chỉ là tín hiệu yếu.</td><td className="px-3 py-2"><GuideSketch kind="trend" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Động lượng (momentum)</td><td className="px-3 py-2">RSI/MACD tăng từ vùng thấp, động lượng dương nhưng chưa quá nóng.</td><td className="px-3 py-2">Phân kỳ giảm, RSI quá cao rồi quay đầu, MACD cắt xuống.</td><td className="px-3 py-2 text-[var(--color-muted)]">Tăng vừa phải = tích cực; tăng quá nóng = không nên đuổi giá.</td><td className="px-3 py-2"><GuideSketch kind="momentum" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Mean reversion</td><td className="px-3 py-2">Giá bật lên từ vùng lệch thấp, quay về gần đường trung bình với lực bán giảm.</td><td className="px-3 py-2">Giá tiếp tục rơi dưới dải thấp hoặc chưa có dấu hiệu cân bằng.</td><td className="px-3 py-2 text-[var(--color-muted)]">Tín hiệu tốt nhất khi có điểm bật + nhóm trend/flow xác nhận.</td><td className="px-3 py-2"><GuideSketch kind="reversion" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Breakout / biến động</td><td className="px-3 py-2">Vượt kháng cự với thanh khoản tăng, biên độ xác nhận và giữ được vùng breakout.</td><td className="px-3 py-2">Breakout giả, nến rút chân, biến động tăng nhưng không có thanh khoản.</td><td className="px-3 py-2 text-[var(--color-muted)]">Vượt + giữ + volume xác nhận = mạnh; chỉ vượt trong một snapshot = yếu.</td><td className="px-3 py-2"><GuideSketch kind="breakout" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Dòng tiền (flow)</td><td className="px-3 py-2">Khối lượng/OBV/khối ngoại cùng cải thiện, dòng tiền mua chủ động chiếm ưu thế.</td><td className="px-3 py-2">Giá tăng nhưng dòng tiền giảm, bán chủ động hoặc khối ngoại rút.</td><td className="px-3 py-2 text-[var(--color-muted)]">Flow xác nhận giá thì đáng tin hơn; giá tăng không có flow là cảnh báo.</td><td className="px-3 py-2"><GuideSketch kind="flow" /></td></tr>
            <tr><td className="px-3 py-2 font-medium">Cơ bản / bối cảnh</td><td className="px-3 py-2">Tăng trưởng lợi nhuận, định giá và ngành hỗ trợ; thị trường ở regime thuận lợi.</td><td className="px-3 py-2">Kết quả suy yếu, định giá cao, ngành/market regime bất lợi.</td><td className="px-3 py-2 text-[var(--color-muted)]">Dùng để lọc độ bền của tín hiệu, không dùng thay thế điểm vào.</td><td className="px-3 py-2"><GuideSketch kind="fundamental" /></td></tr>
          </tbody>
        </table>
      </div>
      <div className="border-t border-[var(--color-border)] px-3 py-3">
        <h4 className="mb-2 text-xs font-semibold">Factor trong {groupCount} nhóm và cách diễn giải nhanh</h4>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1080px] text-xs">
            <thead className="bg-black/[0.03] text-left text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2">Nhóm</th><th className="px-3 py-2">Factor / định nghĩa</th><th className="px-3 py-2">Tốt khi</th><th className="px-3 py-2">Xấu khi</th><th className="px-3 py-2">Minh họa + legend</th></tr></thead>
            <tbody className="divide-y divide-[var(--color-border)]">
              {FACTOR_GUIDE.map(([group, factor, meaning, good, bad, sketch]) => (
                <tr key={factor}>
                  <td className="px-3 py-2 font-medium">{group}</td>
                  <td className="px-3 py-2"><b>{factor}</b><p className="mt-0.5 text-[var(--color-muted)]">{meaning}</p></td>
                  <td className="px-3 py-2 text-[var(--color-buy)]">{good}</td>
                  <td className="px-3 py-2 text-[var(--color-sell)]">{bad}</td>
                  <td className="px-3 py-2"><GuideSketch kind={sketch} indicator={factor} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}

/** Cách đọc tín hiệu của công thức v5: đúng các chỉ báo được chấm, theo thứ tự nhóm. */
function V5Guide({ groups, row }: { groups: FactorGroupView[]; row: BuyBreakdown }) {
  return (
    <div className="border-t border-[var(--color-border)] px-3 py-3">
      <p className="mb-2 text-xs text-[var(--color-muted)]">
        Điểm chỉ tính từ các chỉ báo dưới đây. EMA, RSI và MACD không vào điểm của bản này.
      </p>
      <RowLightsNote rows={[row]} className="mb-2" />
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-xs">
          <thead className="bg-black/[0.03] text-left text-[var(--color-muted)] dark:bg-white/[0.03]"><tr><th className="px-3 py-2">Nhóm</th><th className="px-3 py-2">Chỉ báo</th><th className="px-3 py-2">Được cộng khi</th><th className="px-3 py-2">Bị trừ khi</th></tr></thead>
          <tbody className="divide-y divide-[var(--color-border)]">
            {groups.flatMap((group) => signalGuide(group.key).filter(({ key }) => [...group.members, ...group.missing].some((shown) => shown.key === key)).map((signal) => (
              <tr key={signal.key}>
                <td className="px-3 py-2 font-medium">
                  {group.label}
                  {group.share === undefined ? null : <span className="tabular block text-[10px] font-normal text-[var(--color-muted)]">{shareText(group.share)} điểm ở lượt này</span>}
                </td>
                <td className="px-3 py-2 font-semibold">{signal.name}</td>
                <td className="px-3 py-2 text-[var(--color-buy)]">{signal.buy}</td>
                <td className="px-3 py-2 text-[var(--color-sell)]">{signal.sell}</td>
              </tr>
            )))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function BuyBoard({
  signals,
  robustness = [],
  runId,
  runStartedAt = null,
  newestRunId = null,
  industryIC = {},
  currentVersion = "v4.18",
  dataSource = "default",
}: {
  signals: BuySignal[];
  expectancy?: ExpectancyRow[];
  robustness?: RobustnessRow[];
  runId?: string;
  runStartedAt?: string | null;
  newestRunId?: string | null;
  /** IC score↔lợi nhuận 5 phiên theo ngành (Spearman gộp) — badge chất lượng ngành. */
  industryIC?: Record<string, { ic: number | null; n: number }>;
  currentVersion?: string;
  dataSource?: "default" | "ssi";
}) {
  const robMap = useMemo(
    () => new Map(robustness.map((r) => [r.symbol, r])),
    [robustness],
  );
  const [sel, setSel] = useState<BuySignal | null>(signals[0] ?? null);
  const [candles, setCandles] = useState<Candle[]>([]);
  const [markers, setMarkers] = useState<BuyMarker[]>([]);
  // Lượt tải biểu đồ đã xong gần nhất; khác với mã đang chọn nghĩa là đang tải.
  const [loadedFor, setLoadedFor] = useState<{ sel: BuySignal; version: string; source: string } | null>(null);
  const loading = sel != null
    && (loadedFor?.sel !== sel || loadedFor.version !== currentVersion || loadedFor.source !== dataSource);
  const [q, setQ] = useState("");
  // Lớp biểu đồ, cách sắp xếp và chú giải đi theo công thức chấm các mã này (v4 hay v5).
  const formula = formulaOf((sel ?? signals[0])?.breakdown ?? {});
  const chartPreset = CHART_PRESETS[formula];
  // Shared chart display state: controls sit beside Quality; layers apply to PriceChart.
  const [chartMode, setChartMode] = useState<"simple" | "advanced" | "custom">("simple");
  const [chartLayers, setChartLayers] = useState<ChartLayerSelection>(chartPreset.simple);
  const [showIndicatorOptions, setShowIndicatorOptions] = useState(false);
  const allChartLayersSelected = chartPreset.options.every(({ k }) => chartLayers[k]);
  const chooseChartMode = (next: "simple" | "advanced") => {
    setChartMode(next);
    setChartLayers(chartPreset[next]);
  };
  const selectAllChartLayers = (checked: boolean) => {
    setChartMode("custom");
    setChartLayers(Object.fromEntries(chartPreset.options.map(({ k }) => [k, checked])));
  };
  const [chosenSort, setSortKey] = useState<SortKey>("score");
  const sortKey = SORT_OPTIONS[formula].some(({ key }) => key === chosenSort) ? chosenSort : "score";
  // Đổi sang bản dùng công thức khác thì về bộ lớp mặc định của công thức đó.
  const [layersFor, setLayersFor] = useState(formula);
  if (layersFor !== formula) {
    setLayersFor(formula);
    chooseChartMode("simple");
  }
  const [showList, setShowList] = useState(true);
  const [hideThin, setHideThin] = useState(false); // D — ẩn mã thanh khoản < 10 tỷ
  const [byIndustry, setByIndustry] = useState(true); // nhóm danh sách theo ngành
  const [indFilter, setIndFilter] = useState("all"); // lọc theo 1 ngành

  // Danh sách tín hiệu mới (đổi bản hoặc có run mới) thì chọn lại mã đầu và bỏ biểu đồ cũ.
  const [signalsShown, setSignalsShown] = useState(signals);
  if (signalsShown !== signals) {
    setSignalsShown(signals);
    setSel(signals[0] ?? null);
    setCandles([]);
    setMarkers([]);
  }

  // Danh sách ngành có trong tín hiệu (cho dropdown filter), kèm số mã.
  const industryOpts = useMemo(() => {
    const m = new Map<string, number>();
    for (const s of signals) {
      const ind = String((s.breakdown ?? {}).industry ?? "— Khác");
      m.set(ind, (m.get(ind) ?? 0) + 1);
    }
    return [...m.entries()].sort((a, b) => b[1] - a[1]);
  }, [signals]);

  useEffect(() => {
    if (!sel) return;
    let alive = true;
    (async () => {
      try {
        const sourceParam = dataSource === "ssi" ? "&source=ssi" : "";
        const response = await fetch(`/api/chart?version=${encodeURIComponent(currentVersion)}&symbol=${encodeURIComponent(sel.symbol)}${sourceParam}`);
        if (!response.ok) throw new Error("Chart data unavailable");
        const payload = await response.json() as { signals?: Record<string, unknown>[]; ohlc?: Record<string, unknown>[] };
        if (!alive) return;
        const rows = payload.signals ?? [];
        const points: PricePoint[] = rows
          .map((r) => ({ signal_date: String(r.signal_date), snap_time: String(r.snap_time), price: num(r.price) ?? NaN }))
          .filter((p) => Number.isFinite(p.price));
        const snapCandles = buildCandles(points);
        const snapMap = new Map(snapCandles.map((c) => [c.date, c.snaps]));

        const ohlc = payload.ohlc ?? [];
        let finalCandles: Candle[];
        if (ohlc.length) {
          // Nến thật từ v4_ohlc; đính kèm snaps cùng ngày (cho strip intraday).
          finalCandles = ohlc
            .map((r) => {
              const o = num(r.open), h = num(r.high), l = num(r.low), c = num(r.close);
              if (o == null || h == null || l == null || c == null) return null;
              const date = String(r.date);
              return { date, open: o, high: h, low: l, close: c, snaps: snapMap.get(date) ?? [] } as Candle;
            })
            .filter((x): x is Candle => x !== null);
          // Ngày SAU nến OHLC mới nhất (hôm nay chưa đóng cửa / chưa sync) → thêm nến
          // dựng từ giá intraday để vẫn thấy giá hôm nay. Hôm sau OHLC thật sẽ thay.
          const maxOhlc = finalCandles.length ? finalCandles[finalCandles.length - 1].date : "";
          const extra = snapCandles.filter((c) => c.date > maxOhlc);
          if (extra.length) {
            finalCandles = [...finalCandles, ...extra].sort((a, b) => a.date.localeCompare(b.date));
          }
        } else {
          finalCandles = snapCandles; // fallback: nến từ snap
        }
        setCandles(finalCandles);
        setMarkers(
          rows
            .filter((r) => r.decision === "BUY" || r.decision === "STRONG BUY")
            .map((r) => ({ date: String(r.signal_date), price: num(r.price) ?? NaN, strong: r.decision === "STRONG BUY", adjusted: r.adjusted_to_ohlc === true, historical: r.display_source === "ssi_history_bootstrap" }))
            .filter((m) => Number.isFinite(m.price)),
        );
      } catch {
        if (alive) { setCandles([]); setMarkers([]); }
      } finally {
        if (alive) setLoadedFor({ sel, version: currentVersion, source: dataSource });
      }
    })();
    return () => { alive = false; };
  }, [sel, currentVersion, dataSource]);

  const levels: Levels | null = useMemo(() => {
    if (!sel) return null;
    const b = sel.breakdown ?? {};
    return {
      entry: num(b.entry), stop: num(b.stop), tp1: num(b.tp1), tp2: num(b.tp2), signalDate: sel.signal_date,
      high52w: num(b.high_52w), low52w: num(b.low_52w),
    };
  }, [sel]);

  const ffNum = (s: BuySignal): number | null => {
    const breakdown = s.breakdown ?? {};
    const v = Number(breakdown.ff_intra_net ?? breakdown.foreign_net_1d);
    return Number.isFinite(v) ? v : null;
  };
  // E+F gộp thành 1 điểm bền để sort: ưu tiên số phiên giữ BUY, rồi số snap hôm nay.
  const persistScore = (s: BuySignal): number | null => {
    const r = robMap.get(s.symbol);
    if (!r) return null;
    const days = Number(r.buy_days_15d) || 0;
    const snaps = Number(r.buy_snaps_today) || 0;
    return days * 10 + snaps;
  };
  const displayed = useMemo(() => {
    const qq = q.trim().toUpperCase();
    let arr = qq ? signals.filter((s) => s.symbol.includes(qq)) : [...signals];
    if (indFilter !== "all") arr = arr.filter((s) => String((s.breakdown ?? {}).industry ?? "— Khác") === indFilter);
    if (hideThin) arr = arr.filter((s) => { const a = adtvOf(s); return a == null || a >= 10; });
    const cmpNull = (a: number | null, b: number | null, dir: 1 | -1) => {
      if (a == null && b == null) return 0;
      if (a == null) return 1; // null xuống cuối
      if (b == null) return -1;
      return (a - b) * dir;
    };
    arr.sort((a, b) => {
      switch (sortKey) {
        case "chg_desc": return cmpNull(a.changePct ?? null, b.changePct ?? null, -1);
        case "chg_asc": return cmpNull(a.changePct ?? null, b.changePct ?? null, 1);
        case "ff_desc": return cmpNull(ffNum(a), ffNum(b), -1);
        case "ff_asc": return cmpNull(ffNum(a), ffNum(b), 1);
        case "session_desc": return cmpNull(num(a.breakdown?.trade_session_norm), num(b.breakdown?.trade_session_norm), -1);
        case "prop_desc": return cmpNull(num(a.breakdown?.proprietary_net_5d), num(b.breakdown?.proprietary_net_5d), -1);
        case "insider_desc": return cmpNull(insiderNet(a.breakdown ?? {}), insiderNet(b.breakdown ?? {}), -1);
        case "fall_desc": return cmpNull(num(a.breakdown?.trade_rebound_norm), num(b.breakdown?.trade_rebound_norm), -1);
        case "quality_desc": return cmpNull(num(a.breakdown?.quality_peer_rank), num(b.breakdown?.quality_peer_rank), -1);
        case "pe_asc": return cmpNull(positivePe(a.breakdown ?? {}), positivePe(b.breakdown ?? {}), 1);
        case "vol_asc": return cmpNull(num(a.breakdown?.idio_vol_60), num(b.breakdown?.idio_vol_60), 1);
        case "quiet_asc": return cmpNull(num(a.breakdown?.volume_ratio_20_120), num(b.breakdown?.volume_ratio_20_120), 1);
        case "profit_desc": return cmpNull(num(a.breakdown?.growth_profit_yoy), num(b.breakdown?.growth_profit_yoy), -1);
        case "adtv_desc": return cmpNull(adtvOf(a), adtvOf(b), -1);
        case "persist_desc": return cmpNull(persistScore(a), persistScore(b), -1);
        default: return cmpNull(a.score_trade ?? null, b.score_trade ?? null, -1);
      }
    });
    return arr;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signals, q, sortKey, hideThin, indFilter, robMap]);

  const summary = useMemo(() => {
    let strong = 0, durable = 0, shortSample = 0, thin = 0, positiveIndustry = 0;
    for (const signal of signals) {
      if (signal.decision === "STRONG BUY") strong++;
      if ((adtvOf(signal) ?? 999) < 10) thin++;
      const robustnessRow = robMap.get(signal.symbol);
      const buyDays = Number(robustnessRow?.buy_days_15d) || 0;
      const totalDays = Number(robustnessRow?.total_days_15d) || 0;
      if (totalDays < 5) shortSample++;
      if (totalDays >= 5 && buyDays / totalDays >= 0.8) durable++;
      const industry = String((signal.breakdown ?? {}).industry ?? "— Khác");
      const industryRow = industryIC[industry];
      if (industryRow?.ic != null && industryRow.n >= 30 && industryRow.ic > 0.05) positiveIndustry++;
    }
    return { strong, durable, shortSample, thin, positiveIndustry };
  }, [signals, robMap, industryIC]);
  // Nhóm danh sách theo ngành (giữ thứ tự sort trong mỗi ngành; ngành nhiều mã trước).
  const industryGroups = useMemo(() => {
    const m = new Map<string, BuySignal[]>();
    for (const s of displayed) {
      const ind = String((s.breakdown ?? {}).industry ?? "— Khác");
      (m.get(ind) ?? m.set(ind, []).get(ind)!).push(s);
    }
    return [...m.entries()].sort((a, b) => b[1].length - a[1].length);
  }, [displayed]);

  const entryCandle = candles.find((c) => c.date === sel?.signal_date);
  const b = sel?.breakdown ?? {};
  const groups = useMemo(() => factorGroupViews(sel?.breakdown ?? {}), [sel]);
  const fallNote = marketFallNote(b);

  // 1 dòng mã trong danh sách (dùng chung cho chế độ phẳng & nhóm ngành).
  const symbolRow = (s: BuySignal) => {
    const active = sel?.id === s.id;
    const chg = s.changePct;
    const ff = ffNum(s);
    const pe = num(s.breakdown?.pe_ttm), pb = num(s.breakdown?.pb);
    return (
      <li key={s.id}>
        <button
          onClick={() => {
            setSel(s);
            if (typeof window !== "undefined" && window.matchMedia("(max-width: 767px)").matches) {
              setShowList(false);
              window.scrollTo({ top: 0, behavior: "smooth" });
            }
          }}
          className={`flex w-full flex-col gap-0.5 border-b border-[var(--color-border)] px-2.5 py-1.5 text-left ${
            active ? "bg-[var(--color-accent)]/10" : "hover:bg-black/[0.03] dark:hover:bg-white/[0.03]"
          }`}
        >
          <span className="flex min-w-0 items-center gap-1.5 text-xs">
            <span className="font-semibold">{s.symbol}</span>
            <DecisionBadge decision={s.decision} />
            <ConfChip conf={(s.breakdown ?? {}).confidence} />
            <span className="tabular ml-auto text-[10px] text-[var(--color-muted)]">score {fmtNum(s.score_trade)}</span>
          </span>
          <span className="flex items-center gap-2 text-[11px] tabular">
            <span>{fmtNum((s.breakdown ?? {}).price)}</span>
            <span className={signClass(chg)}>{chg == null ? "—" : fmtPct(chg)}</span>
            {formula === "v5" ? (
              <span className="ml-auto text-[var(--color-muted)]" title="Giá so với lợi nhuận bốn quý và so với vốn chủ">
                P/E {fmtNum(pe)} · P/B {fmtNum(pb)}
              </span>
            ) : (
              <span className="ml-auto" title="Khối ngoại ròng phiên (mua−bán)" style={{ color: ff == null ? "var(--color-muted)" : ff >= 0 ? "var(--color-buy)" : "var(--color-sell)" }}>
                KN {fmtBil(ff)}
              </span>
            )}
          </span>
          <span className="flex flex-wrap items-center gap-1.5">
            <LiqBadge adtv={adtvOf(s)} adtv20={adtv20Of(s)} />
            <WaitingOrder row={s.breakdown ?? {}} />
            <RowLights row={s.breakdown ?? {}} />
            <PersistChip r={robMap.get(s.symbol)} />
          </span>
        </button>
      </li>
    );
  };

  // C — độ tươi dữ liệu. The age depends on the clock, so it is computed only in
  // the browser after mount (and every minute); computing it during render made
  // the server and browser text differ and raised React hydration error #418.
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const tick = () => setNow(Date.now());
    const first = window.setTimeout(tick, 0);
    const timer = window.setInterval(tick, 60_000);
    return () => { window.clearTimeout(first); window.clearInterval(timer); };
  }, []);
  const fresh = (() => {
    if (!runStartedAt || now == null) return null;
    const ageMin = Math.max(0, Math.round((now - new Date(runStartedAt).getTime()) / 60000));
    const ict = new Date(now + 7 * 3600e3);
    const dow = ict.getUTCDay();
    const hh = ict.getUTCHours() + ict.getUTCMinutes() / 60;
    const marketOpen = dow >= 1 && dow <= 5 && hh >= 9 && hh <= 15;
    return { ageMin, marketOpen, stale: marketOpen && ageMin > 30 };
  })();
  const runStale = !!newestRunId && !!runId && newestRunId !== runId;

  const insightPanel = (
    <details className="card group overflow-hidden">
      <summary className="touch-target flex cursor-pointer list-none items-center gap-2 px-3 py-2 text-sm font-semibold [&::-webkit-details-marker]:hidden">
        <span aria-hidden="true" className="text-[10px] text-[var(--color-muted)] transition-transform group-open:rotate-90">▶</span>
        <span>Thống kê BUY và insight chất lượng</span>
        <span className="ml-auto text-[11px] font-normal text-[var(--color-muted)]">{signals.length} mã · mở / đóng</span>
      </summary>
      <div className="border-t border-[var(--color-border)] p-2.5">
        <InsightStrip className="mb-0" metrics={[
          { value: signals.length, label: "BUY hiện tại", detail: currentVersion, tone: signals.length ? "positive" : "default" },
          { value: summary.strong, label: "STRONG BUY", tone: summary.strong ? "positive" : "default" },
          { value: summary.durable, label: "Bền ≥80%", detail: "tối thiểu 5 phiên", tone: "positive" },
          { value: summary.positiveIndustry, label: "Ngành IC thuận", detail: "IC 5d > 0,05 · n≥30", tone: "positive" },
          { value: summary.thin, label: "Thanh khoản mỏng", detail: "dưới 10 tỷ/phiên", tone: summary.thin ? "warning" : "default" },
          { value: summary.shortSample, label: "Mẫu độ bền ngắn", detail: "dưới 5 phiên", tone: summary.shortSample ? "warning" : "default" },
        ]} />
      </div>
    </details>
  );

  if (!signals.length) {
    return (
      <div className="flex flex-col gap-1.5">
        {insightPanel}
        <div className="rounded-lg border border-dashed border-[var(--color-border)] px-6 py-12 text-center text-sm text-[var(--color-muted)]">
          Run gần nhất của {currentVersion} chưa có mã BUY/STRONG BUY.
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-1.5">
      {insightPanel}
      {/* C — chỉ hiện dòng cảnh báo khi data trễ / có run mới hơn (bình thường ẩn để tiết kiệm chiều cao) */}
      {(fresh?.stale || runStale) ? (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 rounded-md border border-[var(--color-sell)]/40 bg-[var(--color-surface)] px-2.5 py-1 text-[11px] text-[var(--color-sell)]">
          {fresh?.stale ? <span className="font-medium">⚠ data có thể trễ (cập nhật {agoText(fresh.ageMin)}, phiên đang mở)</span> : null}
          {runStale ? <span>⚠ có run mới hơn ({newestRunId}) chưa đủ BUY — đang xem run có BUY gần nhất</span> : null}
        </div>
      ) : null}

      <div className={showList ? "grid gap-3 md:grid-cols-[300px_1fr]" : "block"}>
      {/* LIST trái */}
      <div className={`card ${showList ? "" : "hidden"}`}>
        <div className="flex items-center gap-1.5 border-b border-[var(--color-border)] p-2">
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Tìm mã…"
            className="touch-target min-h-[30px] w-full rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-2 py-1 text-[13px] uppercase"
          />
          <select
            value={sortKey}
            onChange={(e) => setSortKey(e.target.value as SortKey)}
            className="touch-target min-h-[30px] rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-1.5 py-1 text-[12px]"
            title="Sắp xếp"
          >
            {SORT_OPTIONS[formula].map((o) => (
              <option key={o.key} value={o.key}>{o.label}</option>
            ))}
          </select>
        </div>
        {industryOpts.length > 1 ? (
          <div className="flex items-center gap-1.5 border-b border-[var(--color-border)] px-2 py-1.5">
            <span className="shrink-0 text-[11px] text-[var(--color-muted)]">Ngành</span>
            <select
              value={indFilter}
              onChange={(e) => setIndFilter(e.target.value)}
              className="touch-target min-h-[30px] w-full rounded-md border border-[var(--color-border)] bg-[var(--color-bg)] px-1.5 py-1 text-[12px]"
              title="Lọc theo ngành"
            >
              <option value="all">Tất cả ngành ({signals.length})</option>
              {industryOpts.map(([ind, count]) => (
                <option key={ind} value={ind}>{ind} ({count})</option>
              ))}
            </select>
            {indFilter !== "all" ? (
              <button
                onClick={() => setIndFilter("all")}
                className="shrink-0 rounded-md border border-[var(--color-border)] px-2 py-1 text-[11px] text-[var(--color-muted)] active:bg-black/5 dark:active:bg-white/5"
                title="Bỏ lọc ngành"
              >
                ✕
              </button>
            ) : null}
          </div>
        ) : null}
        <label className="flex min-h-[30px] items-center gap-2 border-b border-[var(--color-border)] px-2.5 py-1 text-[11px] text-[var(--color-muted)] cursor-pointer active:bg-black/5 dark:active:bg-white/5">
          <input type="checkbox" checked={byIndustry} onChange={(e) => setByIndustry(e.target.checked)} className="h-4 w-4" />
          Nhóm theo ngành (kèm IC ngành)
        </label>
        <label className="flex min-h-[30px] items-center gap-2 border-b border-[var(--color-border)] px-2.5 py-1 text-[11px] text-[var(--color-muted)] cursor-pointer active:bg-black/5 dark:active:bg-white/5">
          <input type="checkbox" checked={hideThin} onChange={(e) => setHideThin(e.target.checked)} className="h-4 w-4" />
          Ẩn mã thanh khoản &lt; 10 tỷ/phiên
        </label>
        <ul className="max-h-[70vh] overflow-y-auto">
          {displayed.length === 0 ? (
            <li className="px-2.5 py-4 text-center text-xs text-[var(--color-muted)]">Không có mã khớp “{q}”.</li>
          ) : byIndustry ? (
            industryGroups.map(([ind, syms]) => {
              const icRec = industryIC[ind];
              const ic = icRec?.ic ?? null;
              const icColor = ic == null ? "var(--color-muted)" : ic > 0.05 ? "var(--color-buy)" : ic < -0.05 ? "var(--color-sell)" : "var(--color-muted)";
              return (
                <li key={ind}>
                  <div className="sticky top-0 z-10 flex items-center gap-2 border-b border-[var(--color-border)] bg-[var(--color-surface)]/95 px-2.5 py-1 text-[11px] font-semibold backdrop-blur">
                    <span className="truncate">{ind}</span>
                    <span className="text-[10px] font-normal text-[var(--color-muted)]">{syms.length} mã</span>
                    {ic != null ? (
                      <span
                        className="tabular ml-auto shrink-0 text-[10px]"
                        style={{ color: icColor }}
                        title={`IC score↔lợi nhuận 5 phiên của ngành = ${ic.toFixed(3)} (Spearman gộp, n=${icRec?.n ?? "?"}). ${ic > 0.05 ? "điểm ĐÁNG TIN ở ngành này" : ic < -0.05 ? "điểm ĐANG NGƯỢC ở ngành này" : "trung tính"}`}
                      >
                        IC {ic >= 0 ? "+" : ""}{ic.toFixed(2)}
                      </span>
                    ) : null}
                  </div>
                  <ul>{syms.map(symbolRow)}</ul>
                </li>
              );
            })
          ) : (
            displayed.map(symbolRow)
          )}
        </ul>
      </div>

      {/* DETAIL phải */}
      <div className="card p-2">
        {sel && levels ? (
          <>
            <div className="mb-1.5 flex flex-wrap items-center gap-x-3 gap-y-1">
              <button
                onClick={() => setShowList((v) => !v)}
                title={showList ? "Ẩn danh sách (mở rộng chart)" : "Hiện danh sách"}
                className="inline-flex min-h-[30px] items-center rounded-md border border-[var(--color-border)] px-2.5 py-0.5 text-xs font-medium text-[var(--color-muted)] active:bg-black/5 hover:text-[var(--color-ink)] dark:active:bg-white/5"
              >
                {showList ? "‹ Ẩn DS" : "☰ DS"}
              </button>
              <h2 className="flex min-w-0 items-baseline gap-1.5 text-sm">
                <span className="shrink-0 font-semibold">{sel.symbol}</span>
                {sel.companyName ? (
                  <span
                    className="max-w-[min(36rem,70vw)] truncate font-medium text-[var(--color-muted)]"
                    title={sel.companyName}
                  >
                    &middot; {sel.companyName}
                  </span>
                ) : null}
              </h2>
              <DecisionBadge decision={sel.decision} />
              <ConfChip conf={b.confidence} withLabel />
              <RowLights row={b} />

              {/* Keep controls in a single right-aligned row after the Quality badge. */}
              <div className="ml-auto flex max-w-full min-w-0 items-center justify-end gap-1.5 overflow-x-auto whitespace-nowrap text-[10px]">
                <div className="inline-flex shrink-0 rounded-md border border-[var(--color-border)] p-0.5">
                  <button type="button" onClick={() => chooseChartMode("simple")} aria-pressed={chartMode === "simple"}
                    className={`touch-target rounded px-2 py-1 font-medium ${chartMode === "simple" ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)] hover:bg-black/5 dark:hover:bg-white/5"}`}>
                    Đơn giản
                  </button>
                  <button type="button" onClick={() => chooseChartMode("advanced")} aria-pressed={chartMode === "advanced"}
                    className={`touch-target rounded px-2 py-1 font-medium ${chartMode === "advanced" ? "bg-[var(--color-accent)] text-white" : "text-[var(--color-muted)] hover:bg-black/5 dark:hover:bg-white/5"}`}>
                    Nâng cao
                  </button>
                </div>
                <label className="touch-target inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-md border border-[var(--color-border)] px-2 py-1 font-medium">
                  <input type="checkbox" checked={allChartLayersSelected} onChange={(event) => selectAllChartLayers(event.target.checked)}
                    className="h-3.5 w-3.5" />
                  Chọn tất cả
                </label>
                <button type="button" aria-controls="buy-chart-indicators" aria-expanded={showIndicatorOptions}
                  onClick={() => setShowIndicatorOptions((open) => !open)}
                  className={`touch-target shrink-0 rounded-md border px-2 py-1 font-medium ${showIndicatorOptions ? "border-[var(--color-accent)] text-[var(--color-accent)]" : "border-[var(--color-border)] text-[var(--color-muted)]"}`}>
                  ⚙ {showIndicatorOptions ? "Ẩn chỉ báo" : "Hiện chỉ báo"}
                </button>
              </div>
            </div>
            {showIndicatorOptions ? (
              <div id="buy-chart-indicators" className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-[var(--color-border)] bg-black/[0.02] px-3 py-2 text-[11px] dark:bg-white/[0.02]">
                {chartPreset.options.map((option) => (
                  <label key={option.k} className="inline-flex cursor-pointer items-center gap-1.5 whitespace-nowrap">
                    <input type="checkbox" checked={!!chartLayers[option.k]}
                      onChange={(event) => {
                        setChartMode("custom");
                        setChartLayers((current) => ({ ...current, [option.k]: event.target.checked }));
                      }} className="h-3.5 w-3.5" />
                    {option.lb}
                  </label>
                ))}
              </div>
            ) : null}

            <BuyPlan row={b} className="mb-2" />
            {candles.length ? (
              // Giữ chart cũ MỜ ĐI khi đang tải mã mới (mượt hơn, không nháy trắng).
              <div className="relative">
                <div className={loading ? "pointer-events-none opacity-40 transition-opacity duration-200" : "transition-opacity duration-200"}>
                  <PriceChart candles={candles} levels={levels} buyMarkers={markers} layers={chartLayers} formula={formula} />
                  <div className="mt-1.5">
                    <IntradayStrip candle={entryCandle} />
                  </div>
                </div>
                {loading ? (
                  <div className="absolute inset-0 grid place-items-center">
                    <span className="inline-block h-6 w-6 animate-spin rounded-full border-2 border-[var(--color-border)] border-t-[var(--color-accent)]" />
                  </div>
                ) : null}
              </div>
            ) : loading ? (
              <div className="flex h-[220px] items-center justify-center gap-2 rounded-md bg-black/[0.02] text-xs text-[var(--color-muted)] dark:bg-white/[0.03]">
                <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-[var(--color-border)] border-t-[var(--color-accent)]" />
                Đang tải giá…
              </div>
            ) : (
              <p className="grid h-[120px] place-items-center rounded-md border border-amber-500/50 bg-amber-500/10 px-3 text-center text-xs font-medium text-amber-800 dark:text-amber-200">
                Chưa có dữ liệu OHLC độc lập để vẽ biểu đồ.
              </p>
            )}

            {/* CÁC NHÓM YẾU TỐ — từ breakdown, hiện NGAY (không chờ tải giá) */}
            <div className="mt-2 border-t border-[var(--color-border)] pt-1.5">
                  <h3 className="mb-1.5 text-xs font-semibold">{groups.length} nhóm yếu tố — chỉ báo, điểm & lý do
                    <span className="ml-1 font-normal text-[10px] text-[var(--color-muted)]">· giá trị thô ({formula === "v5" ? "P/E, ADX, biên 52 tuần…" : "thanh khoản, khối ngoại…"}) cập nhật theo snapshot ra tín hiệu</span>
                  </h3>
                  {fallNote ? <p className="mb-1.5 text-[11px] text-[var(--color-muted)]">{fallNote}</p> : null}
                  <div className="grid gap-1.5 lg:grid-cols-2">
                    {groups.map((g) => (
                      <div key={g.key} className="rounded-md border border-[var(--color-border)] p-1.5">
                        {/* header nhóm: tên + tổng điểm + thanh nghiêng + nhãn MUA/BÁN */}
                        <div className="flex items-center gap-2">
                          <span className="text-[11px] font-semibold">
                            {g.label}
                            {g.share ? <span className="tabular ml-1.5 whitespace-nowrap text-[10px] font-normal text-[var(--color-muted)]" title="Phần của nhóm trong điểm lượt này">{shareText(g.share)} điểm</span> : null}
                          </span>
                          <span className="tabular shrink-0 text-[10px] font-semibold" style={{ color: DIR_COLOR[g.dir] }} title="Tổng điểm các chỉ báo trong nhóm / tổng span tối đa">
                            {g.rawTotal > 0 ? "+" : ""}{g.rawTotal.toFixed(2)}<span className="font-normal text-[var(--color-muted)]">/±{g.spanTotal}</span>
                          </span>
                          <div className="relative ml-auto h-2 min-w-6 max-w-20 flex-1 rounded bg-black/5 dark:bg-white/10">
                            <div className="absolute top-0 h-2 rounded" style={{ backgroundColor: DIR_COLOR[g.dir], left: g.norm >= 0 ? "50%" : `${50 + g.norm * 50}%`, width: `${Math.min(50, Math.abs(g.norm) * 50)}%` }} />
                            <div className="absolute left-1/2 top-0 h-2 w-px bg-[var(--color-border)]" />
                          </div>
                          <span className="tabular min-w-16 shrink-0 whitespace-nowrap text-right text-[10px] font-medium" style={{ color: DIR_COLOR[g.dir] }}>{g.excluded ? "không tính vào điểm" : DIR_LABEL[g.dir]}</span>
                        </div>
                        {/* chỉ báo thành viên */}
                        {g.members.length ? (
                          <ul className="mt-1 flex flex-col gap-0.5">
                            {g.members.map((m) => (
                              <li key={m.key} className="text-[11px] leading-tight">
                                <div className="flex items-start gap-1.5">
                                  <span className="tabular min-w-[3.75rem] shrink-0 whitespace-nowrap text-right font-semibold" style={{ color: DIR_COLOR[m.dir] }}>
                                    {m.score > 0 ? "+" : ""}{m.score.toFixed(2)}<span className="font-normal text-[var(--color-muted)]">/±{m.span}</span>
                                  </span>
                                  <span className="min-w-0 text-[var(--color-muted)]">
                                    <span className="font-medium text-[var(--color-ink)]">{m.name}</span>
                                    {" — "}{m.text}
                                    {m.raw ? (
                                      <span className="font-medium tabular text-[var(--color-ink)]" title="Giá trị thô, cập nhật theo snapshot ra tín hiệu">
                                        {": "}{m.raw}
                                      </span>
                                    ) : null}
                                  </span>
                                </div>
                                <FactorMemberEvidence member={m} />
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="mt-1 text-[10px] italic text-[var(--color-muted)]">Nhóm này không có chỉ báo nổi bật.</p>
                        )}
                        {g.missing.length ? (
                          <ul className="mt-1 rounded border border-amber-500/40 bg-amber-500/10 px-2 py-1">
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
                </div>
          </>
) : null}
      </div>
      </div>

      <details className="card mt-3 overflow-hidden">
        <summary className="cursor-pointer select-none px-3 py-2 text-sm font-semibold text-[var(--color-ink)]">
          Cách đọc tín hiệu Buy: {formula === "v4" ? "giá, EMA và " : ""}{groups.length} nhóm yếu tố
          <span className="ml-2 text-[10px] font-normal text-[var(--color-muted)]">(mở để xem hướng dẫn)</span>
        </summary>
        {formula === "v5" ? <V5Guide groups={groups} row={b} /> : <V4Guide groupCount={groups.length} />}
      </details>
    </div>
  );
}
