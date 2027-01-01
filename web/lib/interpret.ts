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
  // Chỉ so khối lượng, không biết bên nào chủ động. Trong phiên, điểm tính sau khi quy khối lượng ra cả ngày theo giờ chụp.
  { key: "s_of_phasefix", name: "Khối lượng so với 4 phiên trước", buy: "quy ra cả phiên, khớp nhiều hơn hẳn", sell: "quy ra cả phiên, khớp ít hơn hẳn" },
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
  { key: "s_buy_demand", name: "Lượng đặt mua so với lượng khớp", buy: "đặt mua nhiều hơn mức thường thấy, có khi do giao dịch thỏa thuận", sell: "đặt mua ít hơn mức thường thấy" },
  { key: "s_foreign_session", name: "Khối ngoại trong phiên", buy: "nước ngoài đang mua ròng", sell: "nước ngoài đang bán ròng" },
  { key: "s_active_buy", name: "Mua chủ động trong phiên", buy: "bên mua chấp nhận giá bán để khớp ngay", sell: "bên bán chấp nhận giá mua để khớp ngay" },
  { key: "s_book_balance", name: "Bid/Ask ba mức giá", buy: "phần chờ mua cao hơn mức thường của mã", sell: "phần chờ mua thấp hơn mức thường của mã" },
  // Công thức v5, thêm ở ADR-060
  { key: "s_quality_rank", name: "Thứ hạng trong nhóm cùng ngành", buy: "tốt hơn phần lớn công ty cùng nhóm", sell: "kém hơn phần lớn công ty cùng nhóm" },
  { key: "s_fall_60d", name: "Mức giảm 60 phiên so với trung bình", buy: "giảm sâu hơn trung bình các mã", sell: "giảm ít hơn trung bình các mã, hoặc đang tăng" },
  { key: "s_below_high_60d", name: "Khoảng cách tới đỉnh 60 phiên so với trung bình", buy: "xa đỉnh hơn trung bình các mã", sell: "gần đỉnh hơn trung bình các mã" },
  // Công thức v5, thêm ở ADR-064
  { key: "s_floor_hits", name: "Số phiên đóng cửa giá sàn", buy: "không rơi sàn phiên nào", sell: "rơi sàn nhiều phiên" },
  { key: "s_up_days", name: "Tỷ lệ phiên tăng giá", buy: "ít phiên tăng trong một năm", sell: "nhiều phiên tăng trong một năm" },
  { key: "s_hurst", name: "Hurst 126 phiên", buy: "giá hay đi tiếp theo chiều cũ", sell: "giá hay đảo chiều" },
  { key: "s_supertrend_side", name: "Supertrend", buy: "xu hướng đang lên", sell: "xu hướng đang xuống" },
  { key: "s_share_turnover", name: "Vòng quay cổ phiếu", buy: "ít cổ phiếu sang tay hơn các mã khác", sell: "nhiều cổ phiếu sang tay hơn các mã khác" },
  { key: "s_volume_dry", name: "Khối lượng co lại", buy: "khối lượng thấp hơn hẳn mức thường của mã", sell: "khối lượng gần bằng hoặc cao hơn mức thường của mã" },
  { key: "s_insider_net", name: "Giao dịch nội bộ 90 ngày", buy: "mua nhiều lần hơn bán", sell: "bán nhiều lần hơn mua" },
  { key: "s_wall_balance", name: "Tường thanh khoản so với mức thường", buy: "so với mức thường, bên mua dày hơn bên bán", sell: "so với mức thường, bên bán dày hơn bên mua" },
];

/** Bid/Ask của dòng v5 chấm trước ADR-064 so với mốc 50%, chưa so với mức thường của mã. */
const BOOK_BEFORE_HABIT = { buy: "lượng chờ mua dày hơn chờ bán", sell: "lượng chờ bán dày hơn chờ mua" };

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
  trade_quality_norm: "Nhóm Chất lượng doanh nghiệp (trade)",
  trade_proprietary_norm: "Nhóm Tự doanh (trade)",
  trade_rebound_norm: "Nhóm Rơi sâu, chờ bật lại (trade)",
  trade_liquidity_norm: "Nhóm Thanh khoản (trade)",
  trade_insider_norm: "Nhóm Giao dịch nội bộ (trade)",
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
  of_vol_spike_pct: "KL tới giờ chụp / bình quân 4 phiên trước (%)",
  of_bp_pts: "Điểm order flow (bp)",
  adtv_bil: "GTGD phiên (tỷ)",
  confluence_bonus: "Thưởng đồng thuận",
  score_trade_core: "Điểm lõi (trước điểm cộng)",
  score_trade_base: "Điểm khi chưa tính nhóm Rơi sâu",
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
  buy_demand_ratio_3: "Lượng đặt mua (gồm thỏa thuận) / lượng khớp, 3 phiên trước",
  active_buy_share: "Tỷ trọng mua chủ động trong phiên",
  book_bid_share_3: "Tỷ trọng chờ mua ở ba mức giá",
  book_bid_share_usual: "Tỷ trọng chờ mua thường thấy của mã",
  book_bid_share_gap: "Tỷ trọng chờ mua so với mức thường",
  bid_wall_vs_usual: "Mức giá chờ mua dày nhất / mức thường",
  ask_wall_vs_usual: "Mức giá chờ bán dày nhất / mức thường",
  wall_balance: "Tường mua so với tường bán (log)",
  usual_book_sessions: "Số phiên dùng để tính mức thường của bid/ask",
  floor_hit_ratio_120: "Tỷ lệ phiên đóng cửa giá sàn, 120 phiên",
  up_ratio_252: "Tỷ lệ phiên tăng giá, 252 phiên",
  hurst_rs_126: "Hurst, 126 phiên (số thô)",
  supertrend_gap_pct: "Giá so với đường Supertrend (%)",
  share_turnover_20: "Vòng quay cổ phiếu, 20 phiên trước (%/phiên)",
  share_turnover_median: "Vòng quay của mã đứng giữa (%/phiên)",
  share_turnover_vs_median: "Vòng quay so với mã đứng giữa (lần)",
  volume_20d_prior: "Khối lượng bình quân 20 phiên trước",
  volume_120d_prior: "Khối lượng bình quân 120 phiên trước",
  volume_ratio_20_120: "Khối lượng 20 phiên / 120 phiên trước",
  insider_90d_net_count: "Nội bộ mua trừ bán, 90 ngày (lần)",
  insider_90d_buy_count: "Nội bộ mua, 90 ngày (lần)",
  insider_90d_sell_count: "Nội bộ bán, 90 ngày (lần)",
  insider_window_days: "Số ngày đếm giao dịch nội bộ",
  quality_peer_rank: "Thứ hạng trong nhóm cùng ngành (số thô)",
  quality_peers: "Số mã trong nhóm cùng ngành",
  bank_nim: "Biên lãi thuần của ngân hàng (NIM)",
  ratio_roe: "Lợi nhuận trên vốn chủ (ROE)",
  dso_days: "Số ngày thu tiền khách hàng",
  cash_cycle_days: "Chu kỳ tiền mặt (ngày)",
  proprietary_net_5d: "Tự doanh ròng 5 phiên (VND)",
  proprietary_net_20d: "Tự doanh ròng 20 phiên (VND)",
  proprietary_age_sessions: "Tuổi số liệu tự doanh (phiên)",
  return_60d: "Lợi nhuận 60 phiên (%)",
  average_return_60d: "Lợi nhuận 60 phiên trung bình các mã (%)",
  drawdown_60d_pct: "So với đỉnh 60 phiên (%)",
  average_drawdown_60d_pct: "So với đỉnh 60 phiên, trung bình các mã (%)",
  return_60d_gap: "Mức giảm 60 phiên so với trung bình (số thô)",
  drawdown_60d_gap: "Khoảng cách tới đỉnh 60 phiên so với trung bình (số thô)",
  vnindex_high_60d: "Đỉnh 60 phiên của VN-Index",
  vnindex_drawdown_60d_pct: "VN-Index so với đỉnh 60 phiên (%)",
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
  s_quality_rank: 4, s_fall_60d: 3, s_below_high_60d: 3,
  s_floor_hits: 1, s_up_days: 1, s_hurst: 2, s_supertrend_side: 2, s_share_turnover: 3, s_volume_dry: 3, s_insider_net: 2, s_wall_balance: 1,
};

// Nhóm yếu tố (FACTORS) → chỉ báo thành viên (theo registry pipeline). normKey = điểm
// tổng hợp nhóm đã chuẩn hoá (−1..1) đọc ĐỘNG từ breakdown; membership khá ổn định.
export interface FactorGroupMeta {
  key: string; label: string; normKey: keyof FactorBreakdown; members: (keyof FactorBreakdown)[]; desc: string;
  /** Phần của nhóm trong điểm ở lượt này, do pipeline ghi ở từng dòng. */
  shareKey?: keyof FactorBreakdown;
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
    desc: "Khối ngoại, tự doanh và nội bộ mua hay bán, khối lượng so với 4 phiên trước, tường mua/bán." },
  { key: "fundamental", label: "Cơ bản (fundamental)", normKey: "trade_fundamental_norm",
    members: ["s_fund_core", "s_cf_core"],
    desc: "Định giá, lợi nhuận, dòng tiền hoạt động doanh nghiệp." },
  { key: "growth", label: "Tăng trưởng (growth)", normKey: "trade_growth_norm",
    members: ["s_growth_core"], desc: "Tốc độ tăng trưởng doanh thu/lợi nhuận." },
  { key: "context", label: "Bối cảnh thị trường (context)", normKey: "trade_context_norm",
    members: ["s_mkt_context"], desc: "Trạng thái thị trường chung." },
];

/** Công thức v5 (ADR-058, ADR-059, ADR-060, ADR-064): 12 nhóm, 27 chỉ báo, cùng thứ tự với scripts/ssi_v5_scoring.py. */
const V5_GROUPS: FactorGroupMeta[] = [
  { key: "risk", label: "Rủi ro thấp (risk)", normKey: "trade_risk_norm", shareKey: "share_risk",
    members: ["s_low_vol", "s_zero_return", "s_floor_hits", "s_up_days"],
    desc: "Giá đi êm, hay đứng giá và hiếm khi rơi sàn, thay vì giật mạnh theo tin riêng của mã." },
  { key: "value", label: "Định giá (value)", normKey: "trade_value_norm", shareKey: "share_value",
    members: ["s_earnings_yield", "s_pb_value"],
    desc: "Giá rẻ hay đắt so với lợi nhuận bốn quý và vốn chủ." },
  { key: "trend", label: "Chất lượng xu hướng (trend)", normKey: "trade_trend_norm", shareKey: "share_trend",
    members: ["s_adx_level", "s_choppiness", "s_squeeze", "s_linreg_fit", "s_hurst", "s_supertrend_side"],
    desc: "Giá có đi thành xu hướng rõ, gọn và nối tiếp hay không. Chỉ Supertrend phân biệt lên hay xuống." },
  { key: "earnings", label: "Tăng trưởng lợi nhuận (earnings)", normKey: "trade_earnings_norm", shareKey: "share_earnings",
    members: ["s_profit_growth"], desc: "Lợi nhuận sau thuế quý gần nhất so với cùng kỳ năm trước." },
  { key: "quality", label: "Chất lượng doanh nghiệp (quality)", normKey: "trade_quality_norm", shareKey: "share_quality",
    members: ["s_quality_rank"],
    desc: "Công ty đứng thứ mấy trong nhóm cùng ngành: ngân hàng xét biên lãi thuần, công ty tài chính xét ROE, còn lại xét số ngày thu tiền và chu kỳ tiền mặt." },
  { key: "position", label: "Vị trí giá 52 tuần (position)", normKey: "trade_position_norm", shareKey: "share_position",
    members: ["s_pos_52w"], desc: "Giá đang ở đâu trong biên 52 tuần. Hai đầu được cộng, khoảng giữa bị trừ." },
  { key: "orders", label: "Cung cầu đặt lệnh (orders)", normKey: "trade_orders_norm", shareKey: "share_orders",
    members: ["s_order_size", "s_buy_demand"],
    desc: "Mọi lệnh đặt của các phiên trước, kể cả lệnh chưa khớp và giao dịch thỏa thuận. Số này không đổi giữa các lượt trong ngày." },
  { key: "liquidity", label: "Thanh khoản (liquidity)", normKey: "trade_liquidity_norm", shareKey: "share_liquidity",
    members: ["s_share_turnover", "s_volume_dry"],
    desc: "Số cổ phiếu sang tay ở các phiên trước, so với mã khác và với mức thường của chính mã. Ít người giao dịch được cộng điểm, sôi động bị trừ." },
  { key: "proprietary", label: "Tự doanh (proprietary)", normKey: "trade_proprietary_norm", shareKey: "share_proprietary",
    members: ["s_prop_5d"],
    desc: "Công ty chứng khoán mua bán cho chính mình trong 5 phiên gần nhất có số. Đèn Tự doanh lấy từ nhóm này." },
  { key: "insider", label: "Giao dịch nội bộ (insider)", normKey: "trade_insider_norm", shareKey: "share_insider",
    members: ["s_insider_net"],
    desc: "Số lần mua trừ số lần bán trong 90 ngày của lãnh đạo doanh nghiệp và những người phải công bố giao dịch, kể cả giao dịch mới đăng ký." },
  { key: "session", label: "Dòng tiền trong phiên (session)", normKey: "trade_session_norm", shareKey: "share_session",
    members: ["s_foreign_session", "s_active_buy", "s_book_balance", "s_wall_balance"],
    desc: "Khối ngoại, lệnh mua bán chủ động, bid/ask và tường thanh khoản của phiên này tới giờ chụp. Đèn Nhịp trong phiên lấy từ nhóm này." },
  { key: "rebound", label: "Rơi sâu, chờ bật lại (rebound)", normKey: "trade_rebound_norm", shareKey: "share_rebound",
    members: ["s_fall_60d", "s_below_high_60d"],
    desc: "Mã giảm sâu hơn trung bình thường bật lại sau khi cả thị trường rơi mạnh. Nhóm chỉ vào điểm khi VN-Index đã rơi đủ sâu, rơi càng sâu càng nặng." },
];

/**
 * Hai công thức web biết cách hiện: v4 (17 chỉ báo) và v5 (27 chỉ báo). Mỗi màn hình chọn nhóm, số thô, lớp biểu đồ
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

/**
 * Bộ nhóm của một dòng. Dòng v5 cũ có 5 nhóm (ADR-058), 7 nhóm (ADR-059) hoặc 10 nhóm (ADR-060) và ít chỉ báo hơn trong
 * mỗi nhóm, nên chỉ lấy nhóm và chỉ báo mà dòng thật sự mang. Chỉ báo có mặt mà rỗng là thiếu dữ liệu.
 */
export function groupsOf(b: FactorBreakdown): FactorGroupMeta[] {
  if (formulaOf(b) !== "v5") return V4_GROUPS;
  return V5_GROUPS.filter((group) => b[group.normKey] !== undefined)
    .map((group) => ({ ...group, members: group.members.filter((key) => b[key] !== undefined) }));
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
  /** Các số đứng sau điểm, chỉ có ở công thức v5 (ADR-076). */
  measures?: Measure[];
  /** Số đo ở khoảng nào, tới phiên nào, so với gì. */
  measureNote?: string;
}

/** Một số đứng sau điểm, màn hình viết thành cặp "P/B = 1,18". Giữ dạng số: màn hình tự thêm dấu phẩy và dấu cộng. */
export interface Measure {
  name: string;
  /** Chữ khi chỉ báo chỉ có trạng thái ("đang nén"). */
  value: number | string;
  /** Mặc định 2 chữ số sau dấu phẩy. */
  digits?: number;
  unit?: string;
  /** Số có chiều tăng giảm hay mua bán: viết cả dấu cộng. */
  sign?: boolean;
  /** Chữ đứng sau số: "1,41 lần" lệnh bán. */
  tail?: string;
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
    case "s_wall_balance":
      if (num(b.book_bid_share_3) == null) return "không có bid/ask cùng phiên";
      return num(b.book_bid_share_usual) == null
        ? "chưa đủ 4 phiên trước có bid/ask để biết mức thường của mã"
        : "chưa đủ 16 trong 20 phiên trước có khối lượng";
    case "s_floor_hits":
      return "chưa đủ 120 phiên giá";
    case "s_hurst":
      return "chưa đủ 126 phiên giá";
    case "s_up_days":
      return "chưa đủ 252 phiên giá";
    case "s_share_turnover":
      return "chưa có số cổ phiếu niêm yết, hoặc chưa đủ 16 trong 20 phiên trước có khối lượng";
    case "s_volume_dry":
      return "chưa đủ 60 trong 120 phiên trước có khối lượng";
    case "s_quality_rank":
      return "công ty chưa có số liệu để xếp hạng, hoặc nhóm cùng ngành còn quá ít mã";
    case "s_fall_60d":
    case "s_below_high_60d":
      return "chưa đủ 60 phiên giá";
    case "s_prop_5d": {
      // Có số mà vẫn bị loại: số mới nhất đã quá cũ để dùng (ADR-060).
      const age = num(b.proprietary_age_sessions);
      if (age != null && num(b.proprietary_net_5d) != null && num(b.proprietary_net_20d) != null)
        return `số tự doanh mới nhất đã cũ ${age} phiên${inBrackets(untilSession(b.proprietary_as_of))}`;
    }
  }
  const statusKey = key === "s_prop_5d" ? "proprietary_flow_status"
    : key === "s_insider" || key === "s_insider_net" ? "insider_deal_status" : undefined;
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
 * khối lượng). Trả null nếu không có field thô cho chỉ báo đó.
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
      // Chỉ dòng v5 mang tuổi của số này, vì đèn Tự doanh cần nói rõ nó tới phiên nào.
      const until = b.proprietary_age_sessions === undefined ? "" : inBrackets(untilSession(b.proprietary_as_of));
      return parts.length ? parts.join(" · ") + until : sourceStatusReason(key, b);
    }
    case "s_insider":
    case "s_insider_net": {
      // ADR-017/022: the score counts deals inside a fixed window. Explain that
      // window, not the all-history counts kept for the legacy comparison.
      const windowStatus = textValue(b.insider_90d_status);
      const days = g("insider_window_days") ?? 90;
      const lastDeal = textValue(b.insider_as_of);
      switch (windowStatus) {
        case "window_scored": {
          const bought = g("insider_90d_buy_count") ?? 0, sold = g("insider_90d_sell_count") ?? 0;
          return key === "s_insider" ? `${days} ngày: B${bought}/S${sold}` : `${bought} lần mua, ${sold} lần bán trong ${days} ngày`;
        }
        case "no_deals_in_window":
          // Công bố gần nhất có thể nằm trong khung ngày mà không phải mua hay bán: đăng ký rồi
          // không giao dịch, chuyển nhượng, cho tặng (ADR-073).
          return `Không có lần mua, bán nội bộ nào trong ${days} ngày${lastDeal ? ` (công bố gần nhất ${lastDeal})` : ""}`;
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
      return ratio != null ? `lệnh mua bằng ${ratio.toFixed(2)} lần lệnh bán${inBrackets(orderSessions(b))}` : undefined;
    }
    case "s_buy_demand": {
      // SSI cộng khối lượng thỏa thuận vào số đặt mua, còn số khớp chỉ tính khớp lệnh trên sàn (ADR-063).
      const ratio = g("buy_demand_ratio_3");
      return ratio != null ? `đặt mua (gồm thỏa thuận) gấp ${ratio.toFixed(2)} lần lượng khớp${inBrackets(orderSessions(b, b.buy_demand_from))}` : undefined;
    }
    case "s_active_buy": {
      const share = g("active_buy_share");
      return share != null ? `${(share * 100).toFixed(1)}% khối lượng khớp chủ động là mua` : undefined;
    }
    case "s_book_balance": {
      const share = g("book_bid_share_3"), usual = g("book_bid_share_usual");
      return share != null
        ? `${bookLabelOf(textValue(b.order_book_observed_source))}, bên mua ${(share * 100).toFixed(1)}% lượng chờ${usual != null ? `, mức thường của mã ${(usual * 100).toFixed(1)}%` : ""}`
        : undefined;
    }
    case "s_wall_balance": {
      const bid = g("bid_wall_vs_usual"), ask = g("ask_wall_vs_usual");
      return bid != null && ask != null ? `mức giá dày nhất bên mua bằng ${bid.toFixed(2)} lần mức thường, bên bán bằng ${ask.toFixed(2)} lần` : undefined;
    }
    case "s_floor_hits": {
      const ratio = g("floor_hit_ratio_120");
      return ratio != null ? `${Math.round(ratio * 120)} trong 120 phiên` : undefined;
    }
    case "s_up_days": {
      const ratio = g("up_ratio_252");
      return ratio != null ? `${(ratio * 100).toFixed(1)}% số phiên trong 252 phiên` : undefined;
    }
    case "s_hurst": {
      const hurst = g("hurst_rs_126");
      return hurst != null ? `Hurst ${hurst.toFixed(2)}` : undefined;
    }
    case "s_supertrend_side": {
      const gap = g("supertrend_gap_pct");
      return gap != null ? `giá ${gap > 0 ? "cao" : "thấp"} hơn đường Supertrend ${Math.abs(gap).toFixed(2)}%` : undefined;
    }
    case "s_share_turnover": {
      const turnover = g("share_turnover_20"), times = g("share_turnover_vs_median");
      return turnover != null && times != null
        ? `mỗi phiên ${turnover.toFixed(turnover < 0.1 ? 3 : 2)}% số cổ phiếu niêm yết sang tay, bằng ${times.toFixed(2)} lần mã đứng giữa`
        : undefined;
    }
    case "s_volume_dry": {
      const ratio = g("volume_ratio_20_120");
      return ratio != null ? `20 phiên trước bằng ${(ratio * 100).toFixed(0)}% mức bình quân 120 phiên` : undefined;
    }
    case "s_quality_rank":
      return qualityText(b);
    case "s_fall_60d": {
      const own = g("return_60d"), average = g("average_return_60d");
      return own != null && average != null ? `mã ${signedPct(own)} trong 60 phiên, trung bình các mã ${signedPct(average)}` : undefined;
    }
    case "s_below_high_60d": {
      const own = g("drawdown_60d_pct"), average = g("average_drawdown_60d_pct");
      return own != null && average != null ? `so với đỉnh 60 phiên: mã ${signedPct(own)}, trung bình các mã ${signedPct(average)}` : undefined;
    }
    case "s_of_phasefix": {
      // Số thô chưa quy ra cả phiên nên phải nói rõ "tới giờ chụp": đầu phiên nó còn rất thấp mà điểm vẫn có thể dương.
      const spike = g("of_vol_spike_pct");
      return spike != null ? `KL tới giờ chụp bằng ${(100 + spike).toFixed(1)}% bình quân 4 phiên trước` : undefined;
    }
    default:
      return undefined;
  }
}

/** Ngày và tháng của một phiên: "2026-12-30" là 30/12. */
function dayMonth(date: unknown): string | undefined {
  const [, month, day] = textValue(date)?.split("-") ?? [];
  return day && `${day}/${month}`;
}

/** Phiên cuối cùng có số lệnh đặt hoặc số tự doanh: nguồn chỉ chốt các số này vào sáng hôm sau. */
function untilSession(date: unknown): string | undefined {
  const last = dayMonth(date);
  return last && `tới phiên ${last}`;
}

/** Số lệnh đặt tới phiên nào, và kể từ `from` thiếu phiên nào: có phiên nguồn không đếm lệnh, điểm khi đó tính bằng các phiên còn lại (ADR-079). */
function orderSessions(b: FactorBreakdown, from?: unknown): string | undefined {
  const blank = (textValue(b.placed_orders_blank)?.split("+") ?? []).filter((date) => date >= (textValue(from) ?? ""));
  const missing = blank.length > 2 ? `thiếu ${blank.length} phiên` : blank.length && `thiếu phiên ${blank.map(dayMonth).join(" và ")}`;
  return [untilSession(b.placed_orders_as_of), missing].filter(Boolean).join(", ") || undefined;
}

const inBrackets = (text: string | undefined) => (text ? ` (${text})` : "");

function signedPct(value: number): string {
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}

/** Tên nhóm cùng ngành mà pipeline ghi ở `quality_peer_group`. */
const PEER_GROUP_NAME: Record<string, string> = {
  bank: "ngân hàng", finance: "chứng khoán, bảo hiểm, tài chính", real_estate: "bất động sản", construction: "xây dựng, vật liệu xây dựng",
  materials: "thép, hóa chất, nhựa", food: "thực phẩm", energy: "điện, nước, dầu khí", transport: "vận tải, kho bãi", other: "các ngành còn lại",
};
/** Tỷ số đứng sau thứ hạng (`quality_basis`), viết kèm số của chính công ty: thành câu, và thành cặp tên và số. */
const QUALITY_BASIS: Record<string, { text: (value: number) => string; read: Read }> = {
  bank_nim: { text: (value) => `NIM ${(value * 100).toFixed(2)}%`, read: ["bank_nim", (ratio) => ({ name: "NIM", value: ratio * 100, unit: "%" })] },
  ratio_roe: { text: (value) => `ROE ${(value * 100).toFixed(2)}%`, read: ["ratio_roe", (ratio) => ({ name: "ROE", value: ratio * 100, unit: "%" })] },
  dso_days: { text: (value) => `thu tiền sau ${value.toFixed(0)} ngày`, read: ["dso_days", (value) => ({ name: "Thu tiền sau", value, digits: 0, unit: " ngày" })] },
  cash_cycle_days: { text: (value) => `chu kỳ tiền mặt ${value.toFixed(0)} ngày`, read: ["cash_cycle_days", (value) => ({ name: "Chu kỳ tiền mặt", value, digits: 0, unit: " ngày" })] },
};
const qualityBasis = (b: FactorBreakdown) => (textValue(b.quality_basis)?.split("+") ?? []).flatMap((name) => QUALITY_BASIS[name] ?? []);

/** Thứ hạng pipeline ghi từ −1 (kém nhất nhóm) đến +1 (tốt nhất); ở đây đọc thành "hơn bao nhiêu % số mã". */
const betterThan = (rank: number) => (rank + 1) * 50;
const QUALITY_RANK: Read = ["quality_peer_rank", (rank) => ({ name: "Tốt hơn", value: betterThan(rank), digits: 0, unit: "%", tail: "số mã cùng nhóm" })];

function qualityText(b: FactorBreakdown): string | undefined {
  const rank = num(b.quality_peer_rank), peers = num(b.quality_peers);
  if (rank == null) return undefined;
  const ratios = qualityBasis(b).flatMap(({ text, read: [field] }) => {
    const value = num(b[field]);
    return value == null ? [] : [text(value)];
  });
  const group = PEER_GROUP_NAME[textValue(b.quality_peer_group) ?? ""];
  return [...ratios, `tốt hơn khoảng ${betterThan(rank).toFixed(0)}% số mã trong nhóm${group ? ` ${group}` : ""}${peers != null ? ` (${peers} mã)` : ""}`].join(", ");
}

// ── Số đứng sau điểm của công thức v5 (ADR-076) ──
// Vẫn là những số `rawAnnot` viết thành câu cho bảng Hôm nay, tách thành từng cặp tên và số để màn hình v5 in "P/B = 1,18".
// Test đối chiếu hai bên trên mọi mã của lượt mới nhất, nên không thể lệch nhau.

/** Trường của dòng dữ liệu, và cách đọc số trong đó thành một cặp tên và số. */
type Read = readonly [field: keyof FactorBreakdown, measure: (value: number) => Measure];

const share = (field: keyof FactorBreakdown, name: string, tail?: string): Read =>
  [field, (ratio) => ({ name, value: ratio * 100, digits: 1, unit: "%", tail })];
const change = (field: keyof FactorBreakdown, name: string): Read => [field, (value) => ({ name, value, unit: "%", sign: true })];
const times = (field: keyof FactorBreakdown, name: string, tail?: string): Read => [field, (value) => ({ name, value, unit: " lần", tail })];
/** Tiền mua trừ tiền bán, tính bằng đồng: nói thẳng là mua ròng hay bán ròng thay vì để người đọc nhìn dấu. */
const net = (field: keyof FactorBreakdown, span = ""): Read => [field, (vnd) => {
  const name = `${vnd < 0 ? "Bán" : "Mua"} ròng${span}`, size = Math.abs(vnd);
  if (size >= 1e9) return { name, value: size / 1e9, unit: " tỷ" };
  return size >= 1e6 ? { name, value: size / 1e6, unit: " triệu" } : { name, value: size, digits: 0, unit: " đồng" };
}];

const V5_MEASURES: Record<string, Read[]> = {
  s_low_vol: [["idio_vol_60", (value) => ({ name: "Biến động", value, unit: "%/phiên" })]],
  s_zero_return: [share("zero_return_ratio_252", "Đứng giá", "số phiên")],
  s_floor_hits: [["floor_hit_ratio_120", (ratio) => ({ name: "Giá sàn", value: ratio * 120, digits: 0, unit: "/120", tail: "phiên" })]],
  s_up_days: [share("up_ratio_252", "Tăng giá", "số phiên")],
  s_earnings_yield: [["pe_ttm", (value) => ({ name: "P/E", value })], ["pe_ttm", (value) => ({ name: "E/P", value: 100 / value, unit: "%" })]],
  s_pb_value: [["pb", (value) => ({ name: "P/B", value })]],
  s_adx_level: [["adx", (value) => ({ name: "ADX", value })]],
  s_choppiness: [["choppiness_14", (value) => ({ name: "Choppiness", value })]],
  s_squeeze: [["squeeze_on", (on) => ({ name: "Squeeze", value: on >= 0.5 ? "đang nén" : "không nén" })]],
  s_linreg_fit: [["linreg_r2_20", (value) => ({ name: "R²", value })]],
  s_hurst: [["hurst_rs_126", (value) => ({ name: "Hurst", value })]],
  s_supertrend_side: [["supertrend", (value) => ({ name: "Đường Supertrend", value })], change("supertrend_gap_pct", "Giá so với đường")],
  s_profit_growth: [["growth_profit_yoy", (ratio) => ({ name: "Lợi nhuận", value: ratio * 100, unit: "%", sign: true, tail: "so với cùng kỳ" })]],
  s_pos_52w: [["position_52w", (ratio) => ({ name: "Vị trí", value: ratio * 100, digits: 0, unit: "%" })]],
  s_order_size: [times("order_size_ratio_10", "Lệnh mua", "lệnh bán")],
  s_buy_demand: [times("buy_demand_ratio_3", "Đặt mua", "lượng khớp")],
  s_share_turnover: [
    ["share_turnover_20", (value) => ({ name: "Sang tay", value, digits: value < 0.1 ? 3 : 2, unit: "%/phiên", tail: "số cổ phiếu niêm yết" })],
    times("share_turnover_vs_median", "So với mã đứng giữa"),
  ],
  s_volume_dry: [["volume_ratio_20_120", (ratio) => ({ name: "Khối lượng 20 phiên", value: ratio * 100, digits: 0, unit: "%", tail: "mức 120 phiên" })]],
  s_prop_5d: [net("proprietary_net_5d", " 5 phiên"), net("proprietary_net_20d", " 20 phiên")],
  s_insider_net: [
    ["insider_90d_buy_count", (value) => ({ name: "Mua", value, digits: 0, unit: " lần" })],
    ["insider_90d_sell_count", (value) => ({ name: "Bán", value, digits: 0, unit: " lần" })],
  ],
  s_foreign_session: [net("ff_intra_net"), ["ff_intra_ratio", (ratio) => ({ name: "Tỷ lệ", value: Math.abs(ratio) * 100, unit: "%", tail: "giá trị khớp" })]],
  s_active_buy: [share("active_buy_share", "Mua chủ động", "khối lượng khớp chủ động")],
  s_book_balance: [share("book_bid_share_3", "Bên mua", "lượng chờ"), share("book_bid_share_usual", "Mức thường của mã")],
  s_wall_balance: [times("bid_wall_vs_usual", "Tường mua"), times("ask_wall_vs_usual", "Tường bán")],
  s_fall_60d: [change("return_60d", "Mã này"), change("average_return_60d", "Trung bình các mã")],
  s_below_high_60d: [change("drawdown_60d_pct", "Mã này"), change("average_drawdown_60d_pct", "Trung bình các mã")],
};

/** Số đo ở khoảng nào, tới phiên nào, so với gì: chỉ ghi khi tên chỉ báo chưa nói. */
const V5_MEASURE_NOTE: Record<string, (b: FactorBreakdown) => string | undefined> = {
  s_zero_return: () => "252 phiên gần nhất",
  s_up_days: () => "252 phiên gần nhất",
  s_quality_rank: (b) => {
    const group = PEER_GROUP_NAME[textValue(b.quality_peer_group) ?? ""], peers = num(b.quality_peers);
    return [group && `nhóm ${group}`, peers != null && `${peers} mã`].filter(Boolean).join(", ");
  },
  s_profit_growth: (b) => textValue(b.growth_period)?.replace(/^(\d{4})-Q(\d)$/, "quý $2/$1"),
  s_pos_52w: () => "0% là đáy, 100% là đỉnh",
  s_order_size: (b) => orderSessions(b),
  s_buy_demand: (b) => ["gồm thỏa thuận", orderSessions(b, b.buy_demand_from)].filter(Boolean).join(", "),
  s_prop_5d: (b) => untilSession(b.proprietary_as_of),
  s_insider_net: (b) => `trong ${num(b.insider_window_days) ?? 90} ngày`,
  s_book_balance: (b) => (SESSION_CACHE_BOOK.has(textValue(b.order_book_observed_source) ?? "") ? "bid/ask chụp ở lượt trước, cùng phiên" : "bid/ask của lượt này"),
  s_wall_balance: () => "so với mức thường của mã",
  s_fall_60d: () => "lãi, lỗ sau 60 phiên",
  s_below_high_60d: () => "so với đỉnh 60 phiên",
};

/** Các số đứng sau điểm của một chỉ báo v5; không có số nào để tách thì màn hình dùng câu của `rawAnnot`. */
function v5Measures(key: string, b: FactorBreakdown): Pick<GroupMemberView, "measures" | "measureNote"> {
  // Trong khung ngày không có lần mua, bán nào: câu của `rawAnnot` nói rõ vì sao, "0 lần" thì không.
  if (key === "s_insider_net" && textValue(b.insider_90d_status) !== "window_scored") return {};
  const reads = key === "s_quality_rank" ? [...qualityBasis(b).map((basis) => basis.read), QUALITY_RANK] : V5_MEASURES[key] ?? [];
  const measures = reads.flatMap(([field, measure]) => {
    const value = num(b[field]);
    return value == null ? [] : [measure(value)];
  });
  if (!measures.length) return {};
  const measureNote = V5_MEASURE_NOTE[key]?.(b);
  return { measures, ...(measureNote ? { measureNote } : {}) };
}

export interface MissingGroupMemberView { key: string; name: string; reason: string }
export interface FactorGroupView {
  key: string; label: string; desc: string; norm: number; dir: Dir;
  /** Có chỉ báo nhưng pipeline không tính nhóm này vào điểm: thiếu phần dữ liệu chính, hoặc chưa tới lúc tính. */
  excluded: boolean;
  /** Phần của nhóm trong điểm lượt này (0–1); dòng chấm trước ADR-060 không có. */
  share?: number;
  /** Câu riêng của nhóm về lượt này. */
  note?: string;
  rawTotal: number; spanTotal: number; members: GroupMemberView[]; missing: MissingGroupMemberView[];
}

/** Diễn giải các nhóm yếu tố + chỉ báo thành viên (điểm, hướng, lý do) từ breakdown. */
export function factorGroupViews(b: FactorBreakdown): FactorGroupView[] {
  const v5 = formulaOf(b) === "v5";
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
      const reading = k === "s_book_balance" && b.book_bid_share_usual === undefined ? BOOK_BEFORE_HABIT : meta;
      const dir = dirOf(score);
      const span = SIGNAL_SPAN[k] ?? 0;
      rawTotal += score;
      spanTotal += span;
      members.push({
        key: k, name: meta?.name ?? k, score, span, dir,
        text: dir === "buy" ? (reading?.buy ?? "") : dir === "sell" ? (reading?.sell ?? "") : "trung tính",
        raw: k === "s_growth_core" ? undefined : rawAnnot(k, b),
        ...memberDetails(k, b, score),
        ...(v5 ? v5Measures(k, b) : {}),
      });
    }
    members.sort((a, z) => Math.abs(z.score) - Math.abs(a.score));
    const share = g.shareKey ? num(b[g.shareKey]) ?? undefined : undefined;
    const excluded = members.length > 0 && (b[g.normKey] === null || share === 0);
    return {
      key: g.key, label: g.label, desc: g.desc, norm, dir: dirOf(norm), excluded, rawTotal, spanTotal, members, missing,
      ...(share === undefined ? {} : { share }), ...(g.key === "rebound" ? { note: marketFallNote(b) } : {}),
    };
  });
}

/** Phần của một nhóm trong điểm, 0,128 → "12,8%". */
export function shareText(share: number): string {
  return `${(share * 100).toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`;
}

/** Mức VN-Index đang thấp hơn đỉnh 60 phiên, đọc từ dòng v5; undefined khi dòng không mang số này. */
export function marketFallText(b: FactorBreakdown): string | undefined {
  const fall = num(b.vnindex_drawdown_60d_pct);
  if (fall == null) return undefined;
  const pct = Math.abs(fall).toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `VN-Index ${pct === "0,0" ? "đang ở đỉnh 60 phiên" : `đang thấp hơn đỉnh 60 phiên ${pct}%`}${inBrackets(untilSession(b.vnindex_as_of))}`;
}

/**
 * Nhóm Rơi sâu nặng bao nhiêu ở lượt này và vì sao (ADR-060). Pipeline quyết định theo mức rơi của VN-Index; dòng chấm
 * trước đó, hoặc mã chưa đủ giá để đo nhóm này, không có câu nào.
 */
export function marketFallNote(b: FactorBreakdown): string | undefined {
  const share = num(b.share_rebound);
  if (share == null || num(b.trade_rebound_norm) == null) return undefined;
  const market = marketFallText(b) ?? "Chưa có mức rơi của VN-Index";
  return share > 0
    ? `${market}: nhóm Rơi sâu, chờ bật lại chiếm ${shareText(share)} điểm.`
    : `${market}: nhóm Rơi sâu, chờ bật lại chưa tính vào điểm.`;
}

// ── Kế hoạch mua (ADR-060) ──
// Mỗi dòng BUY của công thức v5 mang sẵn kế hoạch do pipeline quyết định: mua ngay hay đặt lệnh chờ, vì sao, và các mức cắt
// lỗ, chốt lời. Web chỉ đổi thành câu chữ; mọi con số đọc từ dòng dữ liệu, không ghi cứng ở đây.

export interface PlanLevel {
  label: string;
  tone: "entry" | "stop" | "target";
  price: number | null;
  /** So với giá mua, tính bằng phần trăm. */
  change: number | null;
  /** Mức này cách giá mua bao nhiêu ATR. */
  hint?: string;
}
export interface BuyPlanView {
  /** Đặt lệnh chờ giá thấp hơn, hay mua ngay ở giá hiện tại. */
  wait: boolean;
  levels: PlanLevel[];
  /** Vì sao mua ở giá này. */
  reason?: string;
  /** Giữ và bán thế nào. */
  holding: string;
  /** Mua bao nhiêu để khoản lỗ khi bị cắt nằm trong tầm chịu được. */
  sizing?: string;
}

const amount = (value: unknown, digits = 2, least = 0) =>
  num(value)?.toLocaleString("vi-VN", { minimumFractionDigits: least, maximumFractionDigits: digits }) ?? "—";

/** Một câu cho mỗi lý do trong PLAN_REASONS của scripts/ssi_v5_scoring.py; `npm test` giữ hai bên khớp nhau. */
const PLAN_REASON: Record<string, (b: FactorBreakdown) => string> = {
  first_buy: (b) => `Mã vừa lên BUY ở lượt chốt phiên: đặt lệnh thấp hơn giá đóng cửa ${amount(b.plan_wait_atr)} lần ATR (biên dao động trung bình một phiên), chỉ cho phiên kế tiếp. `
    + "Không khớp thì mua ở giá đóng cửa của phiên đó, kể cả khi nhãn lúc ấy đã đổi.",
  order_open: () => "Lệnh đặt từ lượt chốt phiên trước; giá ở lượt này còn cao hơn mức đặt. Hết phiên vẫn chưa khớp thì mua ở giá đóng cửa, kể cả khi nhãn lúc ấy đã đổi.",
  order_reached: () => "Giá đã chạm lệnh đặt từ lượt chốt phiên trước: mua ở giá hiện tại.",
  market_down: (b) => `${marketFallText(b) ?? "VN-Index đang rơi sâu"}. Khi mức này từ ${amount(b.plan_market_down_pct)}% trở lên, chờ giá thấp hơn không lợi, nên mua ở giá hiện tại.`,
  still_buy: () => "Mã đã là BUY từ phiên trước: chờ giá thấp hơn không lợi, nên mua ở giá hiện tại.",
  in_session: () => "Nhãn BUY mới có trong phiên này: chờ giá thấp hơn không lợi, nên mua ở giá hiện tại.",
  strong_buy: () => "Mã lên thẳng STRONG BUY: chờ giá thấp hơn dễ lỡ nhịp, nên mua ở giá hiện tại.",
  unknown: () => "Chưa đủ dữ liệu để tính giá đặt chờ (cần phiên trước chấm cùng công thức, ATR và VN-Index), nên lấy giá hiện tại.",
};

/** Kế hoạch mua của một dòng; null khi dòng không mang kế hoạch (không phải BUY, hoặc chấm theo công thức khác). */
export function buyPlan(b: FactorBreakdown): BuyPlanView | null {
  const entry = num(b.entry);
  if (textValue(b.plan_action) === undefined || entry == null || entry <= 0) return null;
  const wait = b.plan_action === "wait";
  const level = (label: string, tone: PlanLevel["tone"], value: unknown, atr: unknown): PlanLevel => {
    const price = num(value);
    return { label, tone, price, change: price == null ? null : (price / entry - 1) * 100, hint: `Cách giá mua ${amount(atr)} ATR` };
  };
  const stop = level("Cắt lỗ", "stop", b.stop, b.plan_stop_atr);
  return {
    wait,
    levels: [
      { label: wait ? "Đặt mua" : "Giá mua", tone: "entry", price: entry, change: null },
      stop,
      level("Chốt nửa đầu", "target", b.tp1, b.plan_tp1_atr),
      level("Chốt nửa còn lại", "target", b.tp2, b.plan_tp2_atr),
    ],
    reason: PLAN_REASON[String(b.plan_reason)]?.(b),
    holding: `Bán nửa ở mức chốt đầu, rồi dời cắt lỗ của phần còn lại lên giá mua. Giữ tối đa ${amount(b.plan_max_sessions, 0)} phiên.`,
    ...(stop.change != null && stop.change < 0
      ? { sizing: `Cắt lỗ cách giá mua ${amount(-stop.change, 1, 1)}%: muốn mỗi lần cắt lỗ mất tối đa 1 triệu thì mua khoảng ${amount(-100 / stop.change, 1, 1)} triệu.` }
      : {}),
  };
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
