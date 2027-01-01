// ADR-046, ADR-049: chỉ gửi xuống trình duyệt những trường màn hình thật sự đọc. Trước đây mỗi mã mang theo
// cả dòng gốc (278 trường ở SSI, 259 ở Gen 6, có bản sao lồng nhau và mã nguồn gốc dữ liệu), nên riêng bảng
// Hôm nay nặng 5,4 MB (SSI) và 3,6 MB (Gen 6).
//
// Danh sách dưới đây cũng là kiểu dữ liệu của bảng: đọc một trường chưa khai báo ở đây thì `npm run typecheck`
// báo lỗi, nên không thể quên. Dữ liệu trên máy chủ (API đối chiếu, sổ cái) vẫn giữ đủ trường.
// Không import lúc chạy để test chạy thẳng bằng Node (`npm test`).
import type { SignalResult } from "@/components/analysis-board";
import type { TodaySignal } from "@/components/today-board";

type Fields<Name extends string> = Partial<Record<Name, unknown>>;

/** Các nhóm yếu tố, chỉ báo của mọi công thức và phần giải thích (`lib/interpret.ts`). */
const FACTOR_FIELDS = [
  "trade_mean_reversion_norm", "trade_breakout_norm", "trade_flow_norm",
  "trade_fundamental_norm", "trade_growth_norm", "trade_context_norm",
  "s_willr_mr", "s_bb_mr", "s_overext_ema", "s_rs_reversal", "s_deep_dd", "s_dist_52w", "s_trend_st",
  "s_vol_ratio_h", "s_ff_net", "s_of_phasefix", "s_prop_5d", "s_insider", "s_depth_wall", "s_fund_core",
  "s_cf_core", "s_growth_core", "s_mkt_context",
  // Công thức v5 (ADR-058): nhóm, điểm và số thô đứng sau điểm
  "trade_risk_norm", "trade_value_norm", "trade_trend_norm", "trade_earnings_norm", "trade_position_norm",
  "s_low_vol", "s_zero_return", "s_earnings_yield", "s_pb_value", "s_adx_level", "s_choppiness", "s_squeeze",
  "s_linreg_fit", "s_profit_growth", "s_pos_52w",
  "idio_vol_60", "zero_return_ratio_252", "pe_ttm", "pb", "choppiness_14", "squeeze_on", "linreg_r2_20", "position_52w",
  // Công thức v5, thêm ở ADR-059: đặt lệnh, dòng tiền trong phiên và đèn "Nhịp trong phiên"
  "trade_orders_norm", "trade_session_norm",
  "s_order_size", "s_buy_demand", "s_foreign_session", "s_active_buy", "s_book_balance",
  "order_size_ratio_10", "buy_demand_ratio_3", "buy_demand_from", "placed_orders_as_of", "placed_orders_blank",
  "active_buy_share", "book_bid_share_3", "session_light",
  // Công thức v5, thêm ở ADR-060: chất lượng, tự doanh, rơi sâu và phần thật của từng nhóm trong điểm
  "trade_quality_norm", "trade_proprietary_norm", "trade_rebound_norm",
  "s_quality_rank", "s_fall_60d", "s_below_high_60d",
  "quality_peer_rank", "quality_basis", "quality_peer_group", "quality_peers", "bank_nim", "dso_days", "cash_cycle_days",
  "proprietary_as_of", "proprietary_age_sessions", "proprietary_light",
  "return_60d", "average_return_60d", "drawdown_60d_pct", "average_drawdown_60d_pct", "vnindex_drawdown_60d_pct", "vnindex_as_of",
  "share_risk", "share_value", "share_trend", "share_earnings", "share_quality", "share_position", "share_orders",
  "share_proprietary", "share_session", "share_rebound", "score_trade_base",
  // Công thức v5, thêm ở ADR-064: thanh khoản, nội bộ, phiên sàn, phiên tăng, Hurst, Supertrend và tường thanh khoản
  "trade_liquidity_norm", "trade_insider_norm", "share_liquidity", "share_insider",
  "s_floor_hits", "s_up_days", "s_hurst", "s_supertrend_side", "s_share_turnover", "s_volume_dry", "s_insider_net", "s_wall_balance",
  "floor_hit_ratio_120", "up_ratio_252", "hurst_rs_126", "supertrend_gap_pct", "share_turnover_20", "share_turnover_vs_median",
  "volume_ratio_20_120", "book_bid_share_usual", "bid_wall_vs_usual", "ask_wall_vs_usual",
  // Giá, xu hướng, thanh khoản
  "price", "price_vs_ema200_pct", "ema200", "low_52w", "high_52w", "return_20d", "willr_14", "bb_position",
  "vol_ma_ratio", "adtv_bil", "adx", "supertrend",
  // Thị trường chung
  "market_regime", "regime", "vnindex_close", "vnindex_ema20", "vnindex_ema50", "vnindex_return_20d",
  // Doanh nghiệp
  "ratio_roe", "ratio_roa", "ratio_gross_margin", "ratio_net_margin", "ratio_current", "ratio_debt_equity",
  "growth_revenue_yoy", "growth_profit_yoy", "growth_effective_yoy", "growth_period",
  "cash_flow_operating", "cash_flow_quality",
  // Khối ngoại, tự doanh, nội bộ
  "ff_intra_net", "ff_intra_ratio",
  "proprietary_flow_status", "proprietary_net_5d", "proprietary_net_20d",
  "insider_deal_status", "insider_90d_status", "insider_window_days", "insider_as_of",
  "insider_90d_buy_count", "insider_90d_sell_count", "insider_buy_count", "insider_sell_count",
  // Khối lượng so với 4 phiên trước, tường lệnh
  "of_vol_spike_pct",
  "order_book_observed_source", "order_book_bid_price", "order_book_bid_volume",
  "order_book_ask_price", "order_book_ask_volume",
  "depth_status", "depth_bid_price", "depth_bid_volume", "depth_ask_price", "depth_ask_volume",
  "depth_bid_ask_ratio", "depth_average_trade_size",
  "depth_tape_status", "depth_tape_bid_price", "depth_tape_bid_volume", "depth_tape_ask_price",
  "depth_tape_ask_volume", "depth_tape_average_trade_size", "depth_tape_volume_coverage",
  "depth_tape_min_coverage", "depth_tape_active_trades", "depth_tape_min_active_trades",
  "depth_tape_first_tick_at", "depth_tape_observed_at",
] as const;

/** Kế hoạch mua (`buyPlan` trong `lib/interpret.ts`): chỉ dòng BUY của công thức v5 mang đủ (ADR-060). */
const PLAN_FIELDS = [
  "entry", "stop", "tp1", "tp2", "plan_action", "plan_reason", "plan_wait_atr", "plan_market_down_pct",
  "plan_stop_atr", "plan_tp1_atr", "plan_tp2_atr", "plan_max_sessions",
] as const;

/** Số điểm từng nhóm của công thức v5 góp vào điểm, pipeline ghi ở mỗi dòng; cộng lại là điểm của dòng. */
const POINT_FIELDS = [
  "points_risk", "points_value", "points_trend", "points_earnings", "points_quality", "points_position", "points_orders",
  "points_liquidity", "points_proprietary", "points_insider", "points_session", "points_rebound",
] as const;

/** Bảng Hôm nay (`components/today-board.tsx`), kể cả phần mở rộng của từng mã. */
const TODAY_FIELDS = [
  ...FACTOR_FIELDS,
  "calculation_engine", "decision", "total_score", "signal_definitions",
  // Cấu thành điểm và điểm chạy thử
  "score_trade_core", "points_rebound", "confluence_bonus", "ff_intra_flag_pts", "of_bp_pts", "of_buy_ratio", "extras_guard",
  "score_trade_lowvol", "decision_lowvol", "low_vol_points",
  // Chỉ báo tự tính
  "rsi_14", "atr_14", "atr_pct", "macd", "macd_signal", "macd_histogram", "stoch_k", "cmf",
  "adtv_20d_bil", "obv",
  // Định giá, báo cáo tài chính
  "market_cap_bil", "eps_ttm", "foreign_room_remaining_pct", "foreign_room_as_of",
  "revenue_ttm", "net_profit_ttm", "total_assets_latest", "equity_parent_latest",
] as const;

/** Lớp ngoài của mỗi dòng bảng Hôm nay: đúng các trường của `TodaySignal`, thiếu hay thừa đều báo lỗi. */
const TODAY_SIGNAL_FIELDS: Record<keyof TodaySignal, true> = {
  symbol: true, scoring_version: true, signal_date: true, decision: true, score_trade: true, snap_time: true,
  price: true, confidence: true, ff_intra_net: true, ff_intra_ratio: true, n_aligned: true, ff_score: true,
  fundamental_score: true, entry: true, stop: true, tp1: true, breakdown: true,
};

/** Bảng Mua (`components/buy-board.tsx`), và tab Mua của công thức v5 (`components/desk/buy-desk.tsx`). */
const BUY_FIELDS = [
  ...FACTOR_FIELDS, ...PLAN_FIELDS, ...POINT_FIELDS,
  "industry", "confidence", "adtv_20d_bil", "foreign_net_1d",
  // Chart theo nhóm điểm (ADR-077): khối lượng bình quân các phiên trước
  "volume_20d_prior", "volume_120d_prior",
] as const;

/** Chi tiết một mã của công thức v5 (`components/desk/signal-detail.tsx`): như tab Mua, thêm số doanh nghiệp. */
const DETAIL_FIELDS = [
  ...BUY_FIELDS,
  "atr_14", "atr_pct", "market_cap_bil", "eps_ttm", "foreign_room_remaining_pct", "foreign_room_as_of",
  "revenue_ttm", "net_profit_ttm", "total_assets_latest", "equity_parent_latest",
] as const;

/** Tab Phân tích (`components/analysis-board.tsx`): đúng các trường của `SignalResult`, thiếu hay thừa đều báo lỗi. */
const ANALYSIS_FIELDS: Record<keyof SignalResult, true> = {
  pred_id: true, symbol: true, signal_date: true, snap_time: true, decision: true, score_trade: true,
  confidence: true, t0_close: true, ret_3d: true, ret_5d: true, mfe_pct: true, mae_pct: true,
  std_outcome: true, std_days: true, std3_outcome: true, own_outcome: true,
};

/** Các mức giá của kế hoạch mua lúc phát tín hiệu. Tab Phân tích của công thức v5 hiện chúng cho tới khi có kết quả. */
const WATCHED_FIELDS = ["own_entry", "own_stop", "own_tp1", "own_tp2"] as const;

/** Định nghĩa bảng cần đọc: P/E, P/B nằm trong điểm Cơ bản (v4) hay là hai chỉ báo riêng (v5). */
const VALUATION_DEFINITIONS = ["fund_core", "earnings_yield", "pb_value"] as const;

export type FactorBreakdown = Fields<(typeof FACTOR_FIELDS)[number] | (typeof PLAN_FIELDS)[number]>;
export type TodayBreakdown = Fields<Exclude<(typeof TODAY_FIELDS)[number] | (typeof PLAN_FIELDS)[number], "signal_definitions">>
  & { signal_definitions?: Fields<(typeof VALUATION_DEFINITIONS)[number]> | null };
export type BuyBreakdown = Fields<(typeof BUY_FIELDS)[number]>;
export type DetailBreakdown = Fields<(typeof DETAIL_FIELDS)[number]>;
/** Một dòng của tab Phân tích, công thức v5 (`components/desk/analysis-desk.tsx`). */
export type WatchedSignal = SignalResult & Fields<(typeof WATCHED_FIELDS)[number]>;

type Row = Readonly<Record<string, unknown>>;

/** Giữ nguyên giá trị, kể cả null: bảng phân biệt "null" với "không có trường". */
function pick<Name extends string>(row: Row, names: readonly Name[]): Fields<Name> {
  const kept: Fields<Name> = {};
  for (const name of names) {
    if (row[name] !== undefined) kept[name] = row[name];
  }
  return kept;
}

export function todayBreakdown(row: Row): TodayBreakdown {
  // Dòng không có kế hoạch mua thì bảng này không đọc các mức giá của nó, khỏi gửi.
  const { signal_definitions: definitions, ...kept } = pick(row, row.plan_action === undefined ? TODAY_FIELDS : [...TODAY_FIELDS, ...PLAN_FIELDS]);
  if (!definitions || typeof definitions !== "object") return kept;
  // Bảng chỉ hỏi P/E, P/B có vào điểm không, không cần định nghĩa của các chỉ báo còn lại.
  return { ...kept, signal_definitions: pick(definitions as Row, VALUATION_DEFINITIONS) };
}

export function todaySignal(row: TodaySignal): TodaySignal {
  const kept = pick({ ...row }, Object.keys(TODAY_SIGNAL_FIELDS) as Array<keyof TodaySignal>) as TodaySignal;
  return { ...kept, breakdown: row.breakdown && todayBreakdown(row.breakdown) };
}

export function buyBreakdown(row: Row): BuyBreakdown {
  return pick(row, BUY_FIELDS);
}

export function detailBreakdown(row: Row): DetailBreakdown {
  return pick(row, DETAIL_FIELDS);
}

export function analysisResult(row: Row): Fields<keyof SignalResult> {
  return pick(row, Object.keys(ANALYSIS_FIELDS) as Array<keyof SignalResult>);
}

/** Như `analysisResult`; dòng chưa có kết quả thì kèm các mức giá của kế hoạch mua. */
export function watchedSignal(row: Row): WatchedSignal {
  return { ...analysisResult(row), ...(row.std_outcome == null ? pick(row, WATCHED_FIELDS) : {}) } as WatchedSignal;
}
