// Diễn giải kỹ thuật "dễ hiểu" từ điểm số factor trong breakdown (ADR-003: con số chính
// thức từ Python; đây chỉ là diễn giải theo DẤU điểm số để người không chuyên đọc được).
// Quy ước: điểm/norm > 0 → nghiêng MUA; < 0 → nghiêng BÁN; 0 → trung tính.
// LƯU Ý: ledger chỉ lưu ĐIỂM factor, KHÔNG lưu giá trị chỉ báo thô (vd Williams %R = -80),
// nên diễn giải theo điểm + tên chỉ báo, không bịa số thô.

import type { FactorBreakdown } from "@/lib/display-fields";

export type Dir = "buy" | "sell" | "neutral";

export function dirOf(v: number): Dir {
  if (v > 0.001) return "buy";
  if (v < -0.001) return "sell";
  return "neutral";
}
export const DIR_LABEL: Record<Dir, string> = { buy: "nghiêng MUA", sell: "nghiêng BÁN", neutral: "trung tính" };
export const DIR_COLOR: Record<Dir, string> = {
  buy: "var(--color-buy)",
  sell: "var(--color-sell)",
  neutral: "var(--color-muted)",
};

// 6 nhóm factor (supergroup) — đọc từ trade_<key>_norm (−1..1).
export const FACTOR_META: { key: string; label: string; normKey: string }[] = [
  { key: "mean_reversion", label: "Hồi phục (mean reversion)", normKey: "trade_mean_reversion_norm" },
  { key: "breakout", label: "Bứt phá (breakout)", normKey: "trade_breakout_norm" },
  { key: "flow", label: "Dòng tiền (flow)", normKey: "trade_flow_norm" },
  { key: "fundamental", label: "Cơ bản (fundamental)", normKey: "trade_fundamental_norm" },
  { key: "growth", label: "Tăng trưởng (growth)", normKey: "trade_growth_norm" },
  { key: "context", label: "Bối cảnh (context)", normKey: "trade_context_norm" },
];

// Tín hiệu chi tiết (s_*): tên VN + diễn giải theo dấu.
export const SIGNAL_META: {
  key: string; name: string; buy: string; sell: string;
}[] = [
  { key: "s_willr_mr", name: "Williams %R", buy: "vùng quá bán, khả năng bật lên", sell: "vùng quá mua, dễ điều chỉnh" },
  { key: "s_bb_mr", name: "Bollinger Bands", buy: "chạm dải dưới, hồi lên", sell: "chạm dải trên, căng" },
  { key: "s_overext_ema", name: "Độ giãn khỏi EMA200", buy: "giá bị kéo căng xuống → dễ hồi", sell: "giá căng lên xa EMA" },
  { key: "s_rs_reversal", name: "Đảo chiều sức mạnh (RS)", buy: "đang đảo chiều tăng", sell: "đang yếu đi" },
  { key: "s_deep_dd", name: "Gần đáy 52 tuần", buy: "sát đáy dài hạn → vùng gom", sell: "—" },
  { key: "s_dist_52w", name: "Khoảng cách đỉnh 52T", buy: "gần đỉnh → xu hướng mạnh", sell: "còn xa đỉnh" },
  { key: "s_vol_ratio_h", name: "Khối lượng đột biến", buy: "volume tăng ủng hộ đà", sell: "volume yếu" },
  { key: "s_ff_net", name: "Khối ngoại (dòng tiền)", buy: "nước ngoài mua ròng", sell: "nước ngoài bán ròng" },
  { key: "s_of_phasefix", name: "Order flow (áp lực lệnh)", buy: "lệnh mua chủ động", sell: "lệnh bán chủ động" },
  { key: "s_prop_5d", name: "Tự doanh 5 phiên", buy: "tự doanh mua", sell: "tự doanh bán" },
  { key: "s_insider", name: "Giao dịch nội bộ", buy: "nội bộ mua", sell: "nội bộ bán" },
  { key: "s_fund_core", name: "Cơ bản (định giá/lợi nhuận)", buy: "nền tảng tốt", sell: "nền tảng yếu" },
  { key: "s_growth_core", name: "Tăng trưởng", buy: "tăng trưởng tốt", sell: "tăng trưởng kém" },
  { key: "s_mkt_context", name: "Bối cảnh thị trường", buy: "thị trường thuận", sell: "thị trường bất lợi" },
  { key: "s_trend_st", name: "Xu hướng ngắn hạn", buy: "xu hướng tăng", sell: "xu hướng giảm" },
  { key: "s_depth_wall", name: "Tường thanh khoản", buy: "lực đỡ mua mạnh", sell: "áp lực bán dày" },
  { key: "s_cf_core", name: "Dòng tiền doanh nghiệp", buy: "dòng tiền khỏe", sell: "dòng tiền yếu" },
  // Công thức v5 (ADR-058)
  { key: "s_low_vol", name: "Biến động riêng 60 phiên", buy: "giá đi êm, ít giật theo tin riêng của mã", sell: "giá giật mạnh theo tin riêng của mã" },
  { key: "s_zero_return", name: "Tỷ lệ phiên đứng giá", buy: "nhiều phiên đóng cửa đúng giá hôm trước", sell: "hiếm phiên đứng giá" },
  { key: "s_earnings_yield", name: "Lợi nhuận trên giá (E/P)", buy: "rẻ so với lợi nhuận", sell: "đắt so với lợi nhuận hoặc đang lỗ" },
  { key: "s_pb_value", name: "Giá trên vốn chủ (P/B)", buy: "rẻ so với vốn chủ", sell: "đắt so với vốn chủ hoặc vốn chủ âm" },
  { key: "s_adx_level", name: "ADX (độ rõ của xu hướng)", buy: "xu hướng rõ, dù lên hay xuống", sell: "không có xu hướng rõ" },
  { key: "s_choppiness", name: "Choppiness 14 phiên", buy: "giá đi một mạch", sell: "giá giằng co" },
  { key: "s_squeeze", name: "Squeeze (biên giá co hẹp)", buy: "—", sell: "giá đang bị nén trong biên hẹp" },
  { key: "s_linreg_fit", name: "R² đường thẳng 20 phiên", buy: "giá bám sát một đường thẳng", sell: "giá đi lộn xộn" },
  { key: "s_profit_growth", name: "Lợi nhuận quý so với cùng kỳ", buy: "lợi nhuận tăng", sell: "lợi nhuận giảm" },
  { key: "s_pos_52w", name: "Vị trí trong biên 52 tuần", buy: "ở gần đỉnh hoặc sát đáy năm", sell: "ở khoảng giữa biên năm" },
  // Công thức v5, thêm ở ADR-059
  { key: "s_order_size", name: "Cỡ lệnh đặt mua so với đặt bán", buy: "bên mua đặt lệnh to hơn mức thường thấy", sell: "bên mua đặt lệnh nhỏ hơn mức thường thấy" },
  { key: "s_buy_demand", name: "Lượng đặt mua so với lượng khớp", buy: "còn nhiều lệnh mua chưa được khớp", sell: "lệnh mua đặt vào mỏng" },
  { key: "s_foreign_session", name: "Khối ngoại trong phiên", buy: "nước ngoài đang mua ròng", sell: "nước ngoài đang bán ròng" },
  { key: "s_active_buy", name: "Mua chủ động trong phiên", buy: "bên mua chấp nhận giá bán để khớp ngay", sell: "bên bán chấp nhận giá mua để khớp ngay" },
  { key: "s_book_balance", name: "Bid/Ask ba mức giá", buy: "lượng chờ mua dày hơn chờ bán", sell: "lượng chờ bán dày hơn chờ mua" },
];

export const SIGNAL_NAME: Record<string, string> = Object.fromEntries(
  SIGNAL_META.map((s) => [s.key, s.name]),
);
/** Tên tiếng Việt của biến s_* (fallback: chính key). */
export function signalName(key: string): string {
  return SIGNAL_NAME[key] ?? key;
}

// Tên tiếng Việt cho MỌI biến số trong breakdown (dùng ở trang Phân tích tương quan).
export const VAR_NAME: Record<string, string> = {
  ...SIGNAL_NAME,
  adx: "ADX (14)",
  supertrend: "Supertrend (10,3)",
  cash_flow_operating: "Operating cash flow",
  cash_flow_quality: "Operating cash flow / net profit",
  cash_flow_score: "Cash-flow score",
  trade_mean_reversion_norm: "Nhóm Hồi phục (trade)",
  trade_breakout_norm: "Nhóm Bứt phá (trade)",
  trade_flow_norm: "Nhóm Dòng tiền (trade)",
  trade_fundamental_norm: "Nhóm Cơ bản (trade)",
  trade_growth_norm: "Nhóm Tăng trưởng (trade)",
  trade_context_norm: "Nhóm Bối cảnh (trade)",
  trade_risk_norm: "Nhóm Rủi ro thấp (trade)",
  trade_value_norm: "Nhóm Định giá (trade)",
  trade_trend_norm: "Nhóm Chất lượng xu hướng (trade)",
  trade_earnings_norm: "Nhóm Tăng trưởng lợi nhuận (trade)",
  trade_position_norm: "Nhóm Vị trí giá 52 tuần (trade)",
  trade_orders_norm: "Nhóm Cung cầu đặt lệnh (trade)",
  trade_session_norm: "Nhóm Dòng tiền trong phiên (trade)",
  hold_mean_reversion_norm: "Nhóm Hồi phục (hold)",
  hold_breakout_norm: "Nhóm Bứt phá (hold)",
  hold_flow_norm: "Nhóm Dòng tiền (hold)",
  hold_fundamental_norm: "Nhóm Cơ bản (hold)",
  hold_growth_norm: "Nhóm Tăng trưởng (hold)",
  hold_context_norm: "Nhóm Bối cảnh (hold)",
  rank_trend_grp: "Xếp hạng xu hướng (ngành)",
  rank_ff_grp: "Xếp hạng khối ngoại (ngành)",
  rank_fund_grp: "Xếp hạng cơ bản (ngành)",
  rank_fund_uni: "Xếp hạng cơ bản (toàn TT)",
  rank_growth_grp: "Xếp hạng tăng trưởng (ngành)",
  rank_cf_grp: "Xếp hạng dòng tiền DN (ngành)",
  ff_intra_net: "Khối ngoại ròng (VND)",
  ff_intra_frac: "Tỷ trọng khối ngoại",
  ff_intra_ratio: "Tỷ lệ khối ngoại/GT",
  ff_intra_pts: "Điểm khối ngoại",
  ff_intra_flag_pts: "Cờ khối ngoại",
  of_bp_pts: "Điểm order flow (bp)",
  adtv_bil: "GTGD phiên (tỷ)",
  confluence_bonus: "Thưởng đồng thuận",
  score_trade_core: "Điểm lõi (trước điểm cộng)",
  trade_extras_points: "Điểm cộng ngoài nhóm",
  of_buy_ratio: "Tỷ lệ lệnh mua chủ động",
  foreign_trend_20d: "Xu hướng khối ngoại 20 phiên (tỷ/phiên)",
  foreign_accel_5v20: "Gia tốc khối ngoại 5 vs 20 phiên (tỷ)",
  adtv_20d_bil: "GTGD trung bình 20 phiên (tỷ)",
  idio_vol_60: "Biến động riêng 60 phiên (%/phiên)",
  zero_return_ratio_252: "Tỷ lệ phiên đứng giá, 252 phiên",
  choppiness_14: "Choppiness (14)",
  squeeze_on: "Squeeze (1 là đang nén)",
  linreg_r2_20: "R² đường thẳng 20 phiên (số thô)",
  growth_profit_yoy: "LNST quý so với cùng kỳ",
  position_52w: "Vị trí trong biên 52 tuần (số thô)",
  order_size_ratio_10: "Cỡ lệnh đặt mua / đặt bán, 10 phiên trước",
  buy_demand_ratio_3: "Lượng đặt mua / lượng khớp, 3 phiên trước",
  active_buy_share: "Tỷ trọng mua chủ động trong phiên",
  book_bid_share_3: "Tỷ trọng chờ mua ở ba mức giá",
  market_cap_bil: "Vốn hóa (tỷ)",
  pe_ttm: "P/E (4 quý)",
  pb: "P/B",
  eps_ttm: "EPS (4 quý)",
  foreign_room_remaining_pct: "Room ngoại còn (%)",
  n_supergroups_aligned: "Số nhóm đồng thuận",
  total_score: "Điểm tổng (trade)",
  score_hold: "Điểm nắm giữ (hold)",
};
/** Tên tiếng Việt cho mọi biến breakdown (fallback: chính key). */
export function varName(key: string): string {
  return VAR_NAME[key] ?? key;
}

// Nhóm biến (khớp cột grp của view v4_hit_factor_corr).
export const GROUP_LABEL: Record<string, string> = {
  signal: "Tín hiệu chi tiết (s_*)",
  factor_trade: "Nhóm yếu tố — lệnh trade",
  factor_hold: "Nhóm yếu tố — nắm giữ",
  rank: "Xếp hạng tương đối (rank)",
  flow: "Dòng tiền / khối ngoại",
  other: "Khác",
};
export const GROUP_ORDER = ["signal", "factor_trade", "factor_hold", "rank", "flow", "other"];

// Span (điểm tối đa ±) mỗi chỉ báo — theo utils/v2f_registry.py (SIGNALS + V4_EXTRA) và
// scripts/ssi_v5_scoring.py (SIGNALS).
// Chỉ dùng để diễn giải "điểm X / ±span"; KHÔNG phải trọng số/gate (không hardcode weight).
export const SIGNAL_SPAN: Record<string, number> = {
  s_willr_mr: 6, s_bb_mr: 5, s_overext_ema: 3, s_rs_reversal: 4, s_deep_dd: 4,
  s_dist_52w: 4, s_trend_st: 4, s_vol_ratio_h: 3,
  s_ff_net: 6, s_of_phasefix: 4, s_prop_5d: 3, s_insider: 2, s_depth_wall: 3,
  s_fund_core: 8, s_cf_core: 3, s_growth_core: 5, s_mkt_context: 2,
  s_low_vol: 4, s_zero_return: 4, s_earnings_yield: 5, s_pb_value: 3,
  s_adx_level: 4, s_choppiness: 2, s_squeeze: 2, s_linreg_fit: 2,
  s_profit_growth: 5, s_pos_52w: 4,
  s_order_size: 5, s_buy_demand: 3, s_foreign_session: 3, s_active_buy: 2, s_book_balance: 1,
};

// Nhóm yếu tố (FACTORS) → chỉ báo thành viên (theo registry pipeline). normKey = điểm
// tổng hợp nhóm đã chuẩn hoá (−1..1) đọc ĐỘNG từ breakdown; membership khá ổn định.
export interface FactorGroupMeta {
  key: string; label: string; normKey: keyof FactorBreakdown; members: (keyof FactorBreakdown)[]; desc: string;
}

/** Công thức v4: 6 nhóm, 17 chỉ báo. */
const V4_GROUPS: FactorGroupMeta[] = [
  { key: "mean_reversion", label: "Hồi phục (mean reversion)", normKey: "trade_mean_reversion_norm",
    members: ["s_willr_mr", "s_bb_mr", "s_overext_ema", "s_rs_reversal", "s_deep_dd"],
    desc: "Giá bị bán quá đà kỳ vọng bật lại — nhóm mạnh nhất cho lệnh ngắn hạn." },
  { key: "breakout", label: "Bứt phá / xu hướng (breakout)", normKey: "trade_breakout_norm",
    members: ["s_dist_52w", "s_trend_st", "s_vol_ratio_h"],
    desc: "Sức mạnh xu hướng, khoảng cách đỉnh 52 tuần, volume xác nhận đà." },
  { key: "flow", label: "Dòng tiền (flow)", normKey: "trade_flow_norm",
    members: ["s_ff_net", "s_of_phasefix", "s_prop_5d", "s_insider", "s_depth_wall"],
    desc: "Khối ngoại, tự doanh, order flow, tường mua/bán — tiền thực đang vào/ra." },
  { key: "fundamental", label: "Cơ bản (fundamental)", normKey: "trade_fundamental_norm",
    members: ["s_fund_core", "s_cf_core"],
    desc: "Định giá, lợi nhuận, dòng tiền hoạt động doanh nghiệp." },
  { key: "growth", label: "Tăng trưởng (growth)", normKey: "trade_growth_norm",
    members: ["s_growth_core"], desc: "Tốc độ tăng trưởng doanh thu/lợi nhuận." },
  { key: "context", label: "Bối cảnh thị trường (context)", normKey: "trade_context_norm",
    members: ["s_mkt_context"], desc: "Trạng thái thị trường chung." },
];

/** Công thức v5 (ADR-058, ADR-059): 7 nhóm, 15 chỉ báo. */
const V5_GROUPS: FactorGroupMeta[] = [
  { key: "risk", label: "Rủi ro thấp (risk)", normKey: "trade_risk_norm",
    members: ["s_low_vol", "s_zero_return"],
    desc: "Giá đi êm và hay đứng giá, thay vì giật mạnh theo tin riêng của mã." },
  { key: "value", label: "Định giá (value)", normKey: "trade_value_norm",
    members: ["s_earnings_yield", "s_pb_value"],
    desc: "Giá rẻ hay đắt so với lợi nhuận bốn quý và vốn chủ." },
  { key: "trend", label: "Chất lượng xu hướng (trend)", normKey: "trade_trend_norm",
    members: ["s_adx_level", "s_choppiness", "s_squeeze", "s_linreg_fit"],
    desc: "Giá có đi thành xu hướng rõ, gọn hay không. Không phân biệt lên hay xuống." },
  { key: "earnings", label: "Tăng trưởng lợi nhuận (earnings)", normKey: "trade_earnings_norm",
    members: ["s_profit_growth"], desc: "Lợi nhuận sau thuế quý gần nhất so với cùng kỳ năm trước." },
  { key: "position", label: "Vị trí giá 52 tuần (position)", normKey: "trade_position_norm",
    members: ["s_pos_52w"], desc: "Giá đang ở đâu trong biên 52 tuần. Hai đầu được cộng, khoảng giữa bị trừ." },
  { key: "orders", label: "Cung cầu đặt lệnh (orders)", normKey: "trade_orders_norm",
    members: ["s_order_size", "s_buy_demand"],
    desc: "Mọi lệnh đặt của các phiên trước, kể cả lệnh chưa khớp. Số này không đổi giữa các lượt trong ngày." },
  { key: "session", label: "Dòng tiền trong phiên (session)", normKey: "trade_session_norm",
    members: ["s_foreign_session", "s_active_buy", "s_book_balance"],
    desc: "Khối ngoại, lệnh mua bán chủ động và bid/ask của phiên này tới giờ chụp. Đèn Nhịp trong phiên lấy từ nhóm này." },
];

/**
 * Hai công thức web biết cách hiện: v4 (17 chỉ báo) và v5 (15 chỉ báo). Mỗi màn hình chọn nhóm, số thô, lớp biểu đồ
 * và chú giải theo khóa này. Bản nào dùng công thức nào thì đọc từ nhóm mà dòng dữ liệu mang, không hỏi tên bản.
 */
export type Formula = "v4" | "v5";
export const GROUPS_BY_FORMULA: Record<Formula, FactorGroupMeta[]> = { v4: V4_GROUPS, v5: V5_GROUPS };
const FORMULAS = Object.keys(GROUPS_BY_FORMULA) as Formula[];

/** Mọi nhóm của mọi công thức. */
export const FACTOR_GROUPS: FactorGroupMeta[] = FORMULAS.flatMap((formula) => GROUPS_BY_FORMULA[formula]);

/** Công thức chấm một dòng. Dòng trống coi như v4, như trước khi có v5. */
export function formulaOf(b: FactorBreakdown): Formula {
  return FORMULAS.find((formula) => GROUPS_BY_FORMULA[formula].some((group) => b[group.normKey] !== undefined)) ?? "v4";
}

/** Như `formulaOf`, cho dòng SSI chưa làm phẳng: đọc từ khóa của `factors`. */
export function formulaOfGroups(keys: readonly string[]): Formula {
  return FORMULAS.find((formula) => GROUPS_BY_FORMULA[formula].some((group) => keys.includes(group.key))) ?? "v4";
}

/** Bộ nhóm của một dòng. Dòng v5 chấm trước ADR-059 chỉ có 5 nhóm, nên chỉ lấy nhóm mà dòng thật sự mang. */
export function groupsOf(b: FactorBreakdown): FactorGroupMeta[] {
  return formulaOf(b) === "v5" ? V5_GROUPS.filter((group) => b[group.normKey] !== undefined) : V4_GROUPS;
}

/** Tên và cách đọc các chỉ báo của một nhóm, theo thứ tự trong nhóm. */
export function signalGuide(group: string): (typeof SIGNAL_META)[number][] {
  const members: readonly string[] = FACTOR_GROUPS.find((g) => g.key === group)?.members ?? [];
  return members.flatMap((key) => SIGNAL_META.filter((signal) => signal.key === key));
}

export interface IndicatorDetailView {
  label: string;
  signal: string;
  value: string;
  dir: Dir;
  available: boolean;
}

export interface GroupMemberView {
  key: string;
  name: string;
  score: number;
  span: number;
  dir: Dir;
  text: string;
  raw?: string;
  details?: IndicatorDetailView[];
  method?: string;
  evidenceNote?: string;
}

/** Định dạng VND gọn: tỷ / triệu, kèm dấu. */
function vndShort(v: number): string {
  const a = Math.abs(v);
  const s = v >= 0 ? "+" : "−";
  if (a >= 1e9) return `${s}${(a / 1e9).toFixed(2)} tỷ`;
  if (a >= 1e6) return `${s}${(a / 1e6).toFixed(2)} triệu`;
  return `${s}${a.toFixed(2)}`;
}

function textValue(value: unknown): string | undefined {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

const TAPE_SCORED = new Set(["tape_scored", "tape_partial_scored"]);
// An order book reused from an earlier release of the same session: the
// native Gen 6 path names it FHSC_SESSION_CACHE, the shared-raw Gen 6 adapter
// and SSI name it FHSC_RAW_SESSION_CACHE.
const SESSION_CACHE_BOOK = new Set(["FHSC_SESSION_CACHE", "FHSC_RAW_SESSION_CACHE"]);

function bookLabelOf(source: string | undefined): string {
  return source && SESSION_CACHE_BOOK.has(source) ? "Bid/Ask cache cùng phiên" : "Bid/Ask hiện tại";
}

function percent(value: number | null): string {
  return value == null ? "—" : `${(value * 100).toLocaleString("vi-VN", { maximumFractionDigits: 0 })}%`;
}

function clockOf(value: unknown): string | undefined {
  const text = textValue(value);
  const match = text?.match(/T(\d{2}:\d{2})/);
  return match ? match[1] : undefined;
}

/** Vì sao băng giao dịch của phiên không dùng được (ADR-020); undefined khi băng dùng được. */
function tapeGap(b: FactorBreakdown): string | undefined {
  const coverage = num(b.depth_tape_volume_coverage);
  const minCoverage = num(b.depth_tape_min_coverage);
  const firstTick = clockOf(b.depth_tape_first_tick_at);
  switch (textValue(b.depth_tape_status)) {
    case "tape_incomplete":
      // No tick at all before the snapshot (e.g. SIP 22/12 09:21, first trade
      // in the 09:20 bar): there is no coverage to report, say so directly.
      if (firstTick == null && coverage == null && (num(b.depth_tape_active_trades) ?? 0) === 0) {
        const snapshot = clockOf(b.depth_tape_observed_at);
        return `băng giao dịch chưa ghi lệnh khớp nào của mã${snapshot ? ` tới lúc chụp ${snapshot}` : ""}`;
      }
      return `băng giao dịch chỉ ghi ${percent(coverage)} khối lượng phiên`
        + `${firstTick ? ` (bắt đầu ${firstTick})` : ""}${minCoverage != null ? `, cần ≥ ${percent(minCoverage)}` : ""}`;
    case "tape_missing":
      return "chưa có băng giao dịch của phiên";
    case "tape_other_session":
      return "băng giao dịch không cùng phiên";
    default:
      return undefined;
  }
}

// SSI depth_wall uses the same-session trade tape as its average-trade-size
// denominator (ADR-017/020). Explain the actual tape reason, not the legacy one.
function tapeExclusionReason(b: FactorBreakdown): string | undefined {
  const status = textValue(b.depth_tape_status);
  if (!status || TAPE_SCORED.has(status)) return undefined;
  const gap = tapeGap(b);
  if (gap) return `thiếu cỡ lệnh trung bình: ${gap}`;
  const active = num(b.depth_tape_active_trades), minActive = num(b.depth_tape_min_active_trades);
  switch (status) {
    case "tape_thin":
      return `thiếu cỡ lệnh trung bình: băng giao dịch có ${active ?? 0} lệnh khớp chủ động${minActive != null ? `, cần ≥ ${minActive}` : ""}`;
    case "missing_order_book":
      return "không có bid/ask cùng phiên";
    default:
      return `băng giao dịch: ${status}`;
  }
}

function sourceStatusReason(key: string, b: FactorBreakdown): string | undefined {
  if (key === "s_depth_wall") {
    const status = textValue(b.depth_status);
    const bidPrice = num(b.order_book_bid_price), bidVolume = num(b.order_book_bid_volume);
    const askPrice = num(b.order_book_ask_price), askVolume = num(b.order_book_ask_volume);
    const volume = (value: number | null) => value == null ? "—" : value.toLocaleString("vi-VN", { maximumFractionDigits: 0 });
    const price = (value: number | null) => value == null ? "—" : value.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const bookLabel = bookLabelOf(textValue(b.order_book_observed_source));
    const book = bidVolume != null || askVolume != null
      ? `${bookLabel} B ${volume(bidVolume)} cp @${price(bidPrice)} / A ${volume(askVolume)} cp @${price(askPrice)}`
      : undefined;
    const tapeReason = tapeExclusionReason(b);
    if (tapeReason)
      return `${book ? `${book} · ` : ""}${tapeReason}; đã loại khỏi điểm`;
    if (status === "missing_trade_size")
      return `${book ? `${book} · ` : ""}thiếu cỡ lệnh trung bình; đã loại khỏi điểm`;
    if (status === "missing_order_book")
      return "Không có bid/ask cùng phiên; đã loại khỏi điểm";
    return book ? `${book} · chưa đủ bundle để chấm` : "Chưa có dữ liệu depth đủ để chấm";
  }
  switch (key) {
    case "s_order_size":
      return "chưa đủ 8 trong 10 phiên trước có số lệnh đặt";
    case "s_buy_demand":
      return "chưa đủ 3 phiên trước có số lệnh đặt";
    case "s_foreign_session": {
      // Số ròng gồm cả thỏa thuận, giá trị phiên chỉ gồm khớp lệnh: ròng lớn hơn phiên thì tỷ lệ không còn nghĩa.
      const net = num(b.ff_intra_net), turnover = num(b.adtv_bil);
      return net != null && turnover != null && Math.abs(net) > turnover * 1e9
        ? `KN ròng ${vndShort(net)} gồm cả thỏa thuận, lớn hơn giá trị khớp của phiên (${turnover.toFixed(2)} tỷ)`
        : undefined;
    }
    case "s_active_buy":
      return tapeGap(b) ?? "chưa có lệnh khớp chủ động nào tới giờ chụp";
    case "s_book_balance":
      return "không có bid/ask cùng phiên";
  }
  const statusKey = key === "s_prop_5d" ? "proprietary_flow_status"
    : key === "s_insider" ? "insider_deal_status" : undefined;
  if (!statusKey) return undefined;
  const status = textValue(b[statusKey]);
  switch (status) {
    case "empty_response_unverified":
      return "Ngu\u1ed3n tr\u1ea3 v\u1ec1 r\u1ed7ng; ch\u01b0a x\u00e1c nh\u1eadn l\u00e0 0 giao d\u1ecbch";
    case "unclassified_response":
      return "Ngu\u1ed3n c\u00f3 b\u1ea3n ghi nh\u01b0ng ch\u01b0a ph\u00e2n lo\u1ea1i \u0111\u01b0\u1ee3c";
    case "source_error":
      return "L\u1ed7i ngu\u1ed3n; kh\u00f4ng g\u00e1n gi\u00e1 tr\u1ecb 0";
    case "not_available":
      return "Ch\u01b0a c\u00f3 d\u1eef li\u1ec7u ngu\u1ed3n";
    default:
      return status ? `Tr\u1ea1ng th\u00e1i ngu\u1ed3n: ${status}` : undefined;
  }
}

function growthDetail(label: string, value: number | null): IndicatorDetailView {
  if (value == null) {
    return { label, signal: "chờ dữ liệu", value: "—", dir: "neutral", available: false };
  }
  const dir = dirOf(value);
  return {
    label,
    signal: dir === "buy" ? "tăng" : dir === "sell" ? "giảm" : "đi ngang",
    value: `${value > 0 ? "+" : ""}${(value * 100).toFixed(2)}%`,
    dir,
    available: true,
  };
}

function memberDetails(key: string, b: FactorBreakdown, score: number): Pick<GroupMemberView, "details" | "method" | "evidenceNote"> {
  if (key !== "s_growth_core") return {};
  const revenue = num(b.growth_revenue_yoy);
  const profit = num(b.growth_profit_yoy);
  const hasRawGrowth = revenue != null || profit != null;
  const effective = num(b.growth_effective_yoy) ?? (score / 5) * 0.25;
  const effectiveDetail = growthDetail("Tăng trưởng YoY dùng chấm (sau giới hạn)", effective);
  const period = textValue(b.growth_period);
  return {
    details: hasRawGrowth
      ? [growthDetail("Doanh thu YoY", revenue), growthDetail("LNST YoY", profit)]
      : [effectiveDetail],
    method: `${effectiveDetail.value} ÷ 25,00% × 5 = ${score > 0 ? "+" : ""}${score.toFixed(2)} điểm`,
    evidenceNote: hasRawGrowth
      ? `Số liệu tăng trưởng thô${period ? ` kỳ ${period}` : ""} trong snapshot.`
      : "Snapshot cũ: mức YoY sau giới hạn được quy đổi chính xác từ điểm đã lưu; không đại diện riêng doanh thu hay LNST.",
  };
}

/**
 * Giá trị THÔ cập nhật đến snapshot ra tín hiệu, gắn kèm 1 số chỉ báo con.
 * Ledger chủ yếu lưu ĐIỂM; chỉ vài field thô có sẵn (thanh khoản, khối ngoại,
 * order flow). Trả null nếu không có field thô cho chỉ báo đó.
 */
function rawAnnot(key: string, b: FactorBreakdown): string | undefined {
  const g = (k: keyof FactorBreakdown) => num(b[k]);
  const price = g("price");
  switch (key) {
    // ── Mean reversion ──
    case "s_willr_mr": {
      const wr = g("willr_14");
      return wr != null ? `Williams %R ${wr.toFixed(2)}` : undefined;
    }
    case "s_bb_mr": {
      const bb = g("bb_position");
      return bb != null ? `%B Bollinger ${bb.toFixed(2)}` : undefined;
    }
    case "s_overext_ema": {
      let d = g("price_vs_ema200_pct");
      const ema = g("ema200");
      if (d == null && price != null && ema != null && ema !== 0) d = ((price - ema) / ema) * 100;
      return d != null ? `Giãn EMA200 ${d >= 0 ? "+" : ""}${d.toFixed(2)}%` : undefined;
    }
    case "s_rs_reversal": {
      const sr = g("return_20d"), vr = g("vnindex_return_20d");
      if (sr == null) return undefined;
      if (vr != null) {
        const rs = (1 + sr / 100) / (1 + vr / 100);
        return `RS 20 phiên ${rs.toFixed(2)} (mã ${sr >= 0 ? "+" : ""}${sr.toFixed(2)}% vs VNI ${vr >= 0 ? "+" : ""}${vr.toFixed(2)}%)`;
      }
      return `Lợi nhuận 20 phiên ${sr >= 0 ? "+" : ""}${sr.toFixed(2)}%`;
    }
    case "s_deep_dd": {
      const lo = g("low_52w");
      return price != null && lo != null && lo !== 0 ? `Trên đáy 52T +${(((price - lo) / lo) * 100).toFixed(2)}%` : undefined;
    }
    // ── Breakout ──
    case "s_dist_52w": {
      const hi = g("high_52w");
      return price != null && hi != null && hi !== 0 ? `Cách đỉnh 52T ${(((price - hi) / hi) * 100).toFixed(2)}%` : undefined;
    }
    case "s_vol_ratio_h": {
      const vr = g("vol_ma_ratio"), adtv = g("adtv_bil");
      const parts: string[] = [];
      if (vr != null) parts.push(`KL ${vr.toFixed(2)}× TB`);
      if (adtv != null) parts.push(`TK ${adtv.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} tỷ`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    // ── Flow ──
    case "s_trend_st": {
      const adx = g("adx"), supertrend = g("supertrend");
      const parts: string[] = [];
      if (adx != null) parts.push(`ADX ${adx.toFixed(2)}`);
      if (supertrend != null) parts.push(`Supertrend ${supertrend.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    case "s_fund_core": {
      const roe = g("ratio_roe"), roa = g("ratio_roa");
      const gross = g("ratio_gross_margin"), net = g("ratio_net_margin");
      const current = g("ratio_current"), debtEquity = g("ratio_debt_equity");
      const parts: string[] = [];
      if (roe != null) parts.push(`ROE ${(roe * 100).toFixed(2)}%`);
      if (roa != null) parts.push(`ROA ${(roa * 100).toFixed(2)}%`);
      if (gross != null) parts.push(`Biên gộp ${(gross * 100).toFixed(2)}%`);
      if (net != null) parts.push(`Biên ròng ${(net * 100).toFixed(2)}%`);
      if (current != null) parts.push(`Current ${current.toFixed(2)}x`);
      if (debtEquity != null) parts.push(`D/E ${debtEquity.toFixed(2)}x`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    case "s_growth_core": {
      const revenue = g("growth_revenue_yoy"), profit = g("growth_profit_yoy");
      const parts: string[] = [];
      if (revenue != null) parts.push(`DT YoY ${revenue >= 0 ? "+" : ""}${(revenue * 100).toFixed(2)}%`);
      if (profit != null) parts.push(`LNST YoY ${profit >= 0 ? "+" : ""}${(profit * 100).toFixed(2)}%`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    case "s_mkt_context": {
      const regime = textValue(b.market_regime) ?? textValue(b.regime);
      const close = g("vnindex_close"), ema20 = g("vnindex_ema20"), ema50 = g("vnindex_ema50");
      const ret20 = g("vnindex_return_20d");
      const parts: string[] = [];
      if (regime) parts.push(regime);
      if (close != null) parts.push(`VN-Index ${close.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}`);
      if (ema20 != null) parts.push(`EMA20 ${ema20.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}`);
      if (ema50 != null) parts.push(`EMA50 ${ema50.toLocaleString("vi-VN", { maximumFractionDigits: 2 })}`);
      if (ret20 != null) parts.push(`20P ${ret20 >= 0 ? "+" : ""}${ret20.toFixed(2)}%`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    case "s_cf_core": {
      const cfo = g("cash_flow_operating"), quality = g("cash_flow_quality");
      const parts: string[] = [];
      if (cfo != null) parts.push(`CFO ${vndShort(cfo)}`);
      if (quality != null) parts.push(`CFO/LNST ${quality.toFixed(2)}x`);
      return parts.length ? parts.join(" · ") : undefined;
    }
    case "s_ff_net":
    case "s_foreign_session": {
      const net = g("ff_intra_net"), ratio = g("ff_intra_ratio");
      if (net == null) return undefined;
      return `KN ròng ${vndShort(net)}${ratio != null ? ` (${(ratio * 100).toFixed(2)}% GT)` : ""}`;
    }
    case "s_prop_5d": {
      const net5 = g("proprietary_net_5d"), net20 = g("proprietary_net_20d");
      const parts: string[] = [];
      if (net5 != null) parts.push(`TD 5P ${vndShort(net5)}`);
      if (net20 != null) parts.push(`20P ${vndShort(net20)}`);
      return parts.length ? parts.join(" · ") : sourceStatusReason(key, b);
    }
    case "s_insider": {
      // ADR-017/022: the score counts deals inside a fixed window. Explain that
      // window, not the all-history counts kept for the legacy comparison.
      const windowStatus = textValue(b.insider_90d_status);
      const days = g("insider_window_days") ?? 90;
      const lastDeal = textValue(b.insider_as_of);
      switch (windowStatus) {
        case "window_scored":
          return `${days} ngày: B${g("insider_90d_buy_count") ?? 0}/S${g("insider_90d_sell_count") ?? 0}`;
        case "no_deals_in_window":
          return `Không có giao dịch nội bộ trong ${days} ngày${lastDeal ? ` (gần nhất ${lastDeal})` : ""}`;
        case "verified_empty":
          return "Nguồn xác nhận không có công bố giao dịch nội bộ";
        case "missing":
          return sourceStatusReason(key, b) ?? "Chưa có dữ liệu nguồn";
      }
      const buy = g("insider_buy_count"), sell = g("insider_sell_count");
      return buy != null || sell != null ? `B${buy ?? 0}/S${sell ?? 0}` : sourceStatusReason(key, b);
    }
    case "s_depth_wall": {
      const currentBidVolume = g("order_book_bid_volume"), currentAskVolume = g("order_book_ask_volume");
      const currentBidPrice = g("order_book_bid_price"), currentAskPrice = g("order_book_ask_price");
      const observedSource = textValue(b.order_book_observed_source);
      const tapeStatus = textValue(b.depth_tape_status);
      const tapeScored = tapeStatus != null && TAPE_SCORED.has(tapeStatus);
      const wallKey = (field: "bid_volume" | "ask_volume" | "bid_price" | "ask_price") =>
        tapeScored ? `depth_tape_${field}` as const : `depth_${field}` as const;
      const wallBidVolume = g(wallKey("bid_volume")), wallAskVolume = g(wallKey("ask_volume"));
      const wallBidPrice = g(wallKey("bid_price")), wallAskPrice = g(wallKey("ask_price"));
      const ratio = tapeScored ? null : g("depth_bid_ask_ratio");
      const averageTrade = tapeScored ? g("depth_tape_average_trade_size") : g("depth_average_trade_size");
      if (currentBidVolume == null && currentAskVolume == null && wallBidVolume == null && wallAskVolume == null)
        return sourceStatusReason(key, b);
      const volume = (value: number | null) => value == null ? "—" : value.toLocaleString("vi-VN", { maximumFractionDigits: 0 });
      const priceAt = (value: number | null) => value == null ? "" : ` @${value.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
      const parts: string[] = [];
      if (currentBidVolume != null || currentAskVolume != null)
        parts.push(`${bookLabelOf(observedSource)} B ${volume(currentBidVolume)} cp${priceAt(currentBidPrice)} / A ${volume(currentAskVolume)} cp${priceAt(currentAskPrice)}`);
      if (wallBidVolume != null || wallAskVolume != null)
        parts.push(`Tường dùng chấm B ${volume(wallBidVolume)} cp${priceAt(wallBidPrice)} / A ${volume(wallAskVolume)} cp${priceAt(wallAskPrice)}${ratio != null ? ` · B/A ${ratio.toFixed(2)}x` : ""}`);
      if (averageTrade != null) {
        const partial = tapeStatus === "tape_partial_scored";
        const coverage = g("depth_tape_volume_coverage");
        parts.push(`Cỡ lệnh TB ${volume(averageTrade)} cp${tapeScored
          ? (partial ? ` (băng giao dịch một phần, phủ ${percent(coverage)} KL phiên)` : " (băng giao dịch đủ phiên)")
          : ""}`);
      }
      return parts.join(" · ");
    }
    // ── Công thức v5 (ADR-058) ──
    case "s_low_vol": {
      const vol = g("idio_vol_60");
      return vol != null ? `${vol.toFixed(2)}%/phiên` : undefined;
    }
    case "s_zero_return": {
      const ratio = g("zero_return_ratio_252");
      return ratio != null ? `${(ratio * 100).toFixed(1)}% số phiên trong 252 phiên` : undefined;
    }
    case "s_earnings_yield": {
      const pe = g("pe_ttm");
      return pe != null && pe !== 0 ? `P/E ${pe.toFixed(2)} (lợi nhuận bằng ${(100 / pe).toFixed(2)}% giá)` : undefined;
    }
    case "s_pb_value": {
      const pb = g("pb");
      return pb != null ? `P/B ${pb.toFixed(2)}` : undefined;
    }
    case "s_adx_level": {
      const adx = g("adx");
      return adx != null ? `ADX ${adx.toFixed(2)}` : undefined;
    }
    case "s_choppiness": {
      const chop = g("choppiness_14");
      return chop != null ? `Choppiness ${chop.toFixed(2)}` : undefined;
    }
    case "s_squeeze": {
      const on = g("squeeze_on");
      return on != null ? (on >= 0.5 ? "đang nén" : "không nén") : undefined;
    }
    case "s_linreg_fit": {
      const fit = g("linreg_r2_20");
      return fit != null ? `R² ${fit.toFixed(2)}` : undefined;
    }
    case "s_profit_growth": {
      const profit = g("growth_profit_yoy"), period = textValue(b.growth_period);
      return profit != null
        ? `LNST YoY ${profit >= 0 ? "+" : ""}${(profit * 100).toFixed(2)}%${period ? ` (kỳ ${period})` : ""}`
        : undefined;
    }
    case "s_pos_52w": {
      const position = g("position_52w");
      return position != null ? `${(position * 100).toFixed(0)}% biên 52T (0% là đáy, 100% là đỉnh)` : undefined;
    }
    case "s_order_size": {
      const ratio = g("order_size_ratio_10");
      return ratio != null ? `lệnh mua bằng ${ratio.toFixed(2)} lần lệnh bán${ordersUntil(b)}` : undefined;
    }
    case "s_buy_demand": {
      const ratio = g("buy_demand_ratio_3");
      return ratio != null ? `đặt mua gấp ${ratio.toFixed(2)} lần lượng khớp${ordersUntil(b)}` : undefined;
    }
    case "s_active_buy": {
      const share = g("active_buy_share");
      return share != null ? `${(share * 100).toFixed(1)}% khối lượng khớp chủ động là mua` : undefined;
    }
    case "s_book_balance": {
      const share = g("book_bid_share_3");
      return share != null ? `${bookLabelOf(textValue(b.order_book_observed_source))}, bên mua ${(share * 100).toFixed(1)}% lượng chờ` : undefined;
    }
    case "s_of_phasefix": {
      const spike = g("of_vol_spike_pct");
      if (spike != null)
        return `KL theo pha ${spike >= 0 ? "+" : ""}${spike.toFixed(2)}%`;
      const bp = g("of_bp_pts");
      return bp != null && bp !== 0 ? `Áp lực lệnh ${bp > 0 ? "+" : ""}${bp}` : undefined;
    }
    default:
      return undefined;
  }
}

/** Phiên cuối cùng có số lệnh đặt: nguồn chỉ chốt số này vào sáng hôm sau. */
function ordersUntil(b: FactorBreakdown): string {
  const [, month, day] = textValue(b.placed_orders_as_of)?.split("-") ?? [];
  return day ? ` (tới phiên ${day}/${month})` : "";
}

export interface MissingGroupMemberView { key: string; name: string; reason: string }
export interface FactorGroupView {
  key: string; label: string; desc: string; norm: number; dir: Dir;
  /** Có chỉ báo nhưng pipeline không tính nhóm này vào điểm, vì thiếu phần dữ liệu chính. */
  excluded: boolean;
  rawTotal: number; spanTotal: number; members: GroupMemberView[]; missing: MissingGroupMemberView[];
}

/** Diễn giải các nhóm yếu tố + chỉ báo thành viên (điểm, hướng, lý do) từ breakdown. */
export function factorGroupViews(b: FactorBreakdown): FactorGroupView[] {
  return groupsOf(b).map((g) => {
    const norm = num(b[g.normKey]) ?? 0;
    const members: GroupMemberView[] = [];
    const missing: MissingGroupMemberView[] = [];
    let rawTotal = 0, spanTotal = 0;
    for (const k of g.members) {
      const score = num(b[k]);
      if (score == null) {
        const meta = SIGNAL_META.find((s) => s.key === k);
        const reason = sourceStatusReason(k, b) ?? "Chưa có dữ liệu nguồn; đã loại khỏi điểm";
        if (reason) missing.push({ key: k, name: meta?.name ?? k, reason });
        continue;
      }
      const meta = SIGNAL_META.find((s) => s.key === k);
      const dir = dirOf(score);
      const span = SIGNAL_SPAN[k] ?? 0;
      rawTotal += score;
      spanTotal += span;
      members.push({
        key: k, name: meta?.name ?? k, score, span, dir,
        text: dir === "buy" ? (meta?.buy ?? "") : dir === "sell" ? (meta?.sell ?? "") : "trung tính",
        raw: k === "s_growth_core" ? undefined : rawAnnot(k, b),
        ...memberDetails(k, b, score),
      });
    }
    members.sort((a, z) => Math.abs(z.score) - Math.abs(a.score));
    const excluded = b[g.normKey] === null && members.length > 0;
    return { key: g.key, label: g.label, desc: g.desc, norm, dir: dirOf(norm), excluded, rawTotal, spanTotal, members, missing };
  });
}

export const CONFIDENCE_LABEL: Record<string, { text: string; color: string }> = {
  HIGH: { text: "Cao", color: "var(--color-buy)" },
  MEDIUM: { text: "Trung bình", color: "#ca8a04" },
  LOW: { text: "Thấp", color: "var(--color-muted)" },
};

function num(v: unknown): number | null {
  if (v == null || v === "") return null;
  const n = typeof v === "number" ? v : parseFloat(String(v));
  return Number.isFinite(n) ? n : null;
}

export interface FactorView { label: string; norm: number; dir: Dir }
export interface SignalView { name: string; score: number; dir: Dir; text: string }

/** Diễn giải 6 nhóm từ breakdown. */
export function factorViews(b: Record<string, unknown>): FactorView[] {
  return FACTOR_META.map((f) => {
    const norm = num(b[f.normKey]) ?? 0;
    return { label: f.label, norm, dir: dirOf(norm) };
  });
}

/** Diễn giải tín hiệu chi tiết có điểm ≠ 0, sắp theo |điểm| giảm dần. */
export function signalViews(b: Record<string, unknown>): SignalView[] {
  const out: SignalView[] = [];
  for (const s of SIGNAL_META) {
    const score = num(b[s.key]);
    if (score == null || score === 0) continue;
    const dir = dirOf(score);
    out.push({ name: s.name, score, dir, text: dir === "buy" ? s.buy : s.sell });
  }
  return out.sort((a, b2) => Math.abs(b2.score) - Math.abs(a.score));
}
