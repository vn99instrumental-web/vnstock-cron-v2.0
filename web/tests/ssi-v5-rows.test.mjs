// ADR-058, ADR-059, ADR-060, ADR-064: web nhận cả hai công thức, 17 chỉ báo trong 6 nhóm (v4) và 27 chỉ báo trong 12 nhóm (v5),
// mà không hỏi tên bản: số chỉ báo và bộ nhóm đọc từ chính dòng dữ liệu. Dòng v5 cũ có 10 chỉ báo trong 5 nhóm (trước ADR-059),
// 15 chỉ báo trong 7 nhóm (trước ADR-060) hoặc 19 chỉ báo trong 10 nhóm (trước ADR-064). Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { localText, measureValue } from "../components/desk/text.ts";
import { buyBreakdown, todayBreakdown } from "../lib/display-fields.ts";
import {
  FACTOR_GROUPS, GROUPS_BY_FORMULA, SIGNAL_META, SIGNAL_SPAN, buyPlan, factorGroupViews, formulaOf, formulaOfGroups, groupsOf, marketFallNote,
  signalGuide, varName,
} from "../lib/interpret.ts";
import { flatSsiFields } from "../lib/ssi-flat-row.ts";
import { validLatestRows } from "../lib/ssi-latest-rows.ts";
import { readScreen } from "./screens.mjs";

const bundle = readScreen("ssi/current/dashboard.json");
const v4Rows = bundle.versions[bundle.primary_version].latest;
const VERSION = "ssi-v5.0-shadow-independent";

// Bảng điểm đọc thẳng từ bộ tính của pipeline: nhóm → chỉ báo → điểm tối đa. Đổi bên đó mà quên web thì test này báo.
const scorer = readFileSync(new URL("../../scripts/ssi_v5_scoring.py", import.meta.url), "utf8");
const V5 = {};
for (const [, signal, group, span] of scorer.matchAll(/^ {4}Signal\("(\w+)", "(\w+)", (\d+),/gm)) (V5[group] ??= {})[signal] = Number(span);
const PLAN_REASONS = [...scorer.split("# Why this buy price")[1].split("PLAN_REASONS")[0].matchAll(/"(\w+)"/g)].map(([, reason]) => reason);

// Dòng MSB lượt chốt 25/12/2026 do bộ tính v5 chấm. Kế hoạch mua là ví dụ: điểm 22,74 chưa tới BUY nên dòng thật không có.
const signals = {
  low_vol: 3.378, zero_return: 4, floor_hits: 0.5, up_days: -0.4444, earnings_yield: 3.5578, pb_value: 1.3339, adx_level: -0.5643,
  choppiness: 1.4119, squeeze: 0, linreg_fit: 2, hurst: -0.6848, supertrend_side: 2, profit_growth: 5, quality_rank: 2, pos_52w: 4,
  order_size: 5, buy_demand: 3, share_turnover: -0.277, volume_dry: -0.4053, prop_5d: -1, insider_net: 0, foreign_session: -3,
  active_buy: -1.21, book_balance: 1, wall_balance: 0.711, fall_60d: -3, below_high_60d: -3,
};
const factors = {
  risk: 0.74336, value: 0.6114625, trend: 0.29734285714285713, earnings: 1, quality: 0.5, position: 1, orders: 1,
  liquidity: -0.11371666666666667, proprietary: -0.3333333333333333, insider: 0, session: -0.35700000000000004, rebound: -1,
};
const factor_shares = {
  risk: 0.112, value: 0.096, trend: 0.104, earnings: 0.048, quality: 0.032, position: 0.064, orders: 0.136, liquidity: 0.072,
  proprietary: 0.032, insider: 0.024, session: 0.08, rebound: 0.2,
};
const factor_contributions = {
  risk: 9.9907584, value: 7.044048, trend: 3.710838857142857, earnings: 5.76, quality: 1.92, position: 7.68, orders: 16.32,
  liquidity: -0.9825119999999999, proprietary: -1.2799999999999998, insider: 0, session: -3.427200000000001, rebound: -24,
};
const trade_plan = { action: "now", reason: "market_down", wait_atr: 0.5, market_down_pct: 8, stop_atr: 3, tp1_atr: 5, tp2_atr: 8, max_sessions: 20 };
const evidence = {
  idio_vol_60: 1.193295, zero_return_ratio_252: 0.17857142857142858, pe_ttm: 9.471636835037064, pb: 1.266456303422463,
  adx: 22.307019098333193, choppiness_14: 40.940493550380815, squeeze_on: 0, linreg_r2_20: 0.7536568304778826,
  growth_profit_yoy: 0.2943239618233202, growth_period: "2026-Q3", position_52w: 0.974086997464283,
  bank_nim: 0.03196254825391513, dso_days: null, cash_cycle_days: null, ratio_roe: 0.14037665060331733,
  quality_peer_rank: 0.5, quality_basis: "bank_nim", quality_peer_group: "bank", quality_peers: 18,
  order_size_ratio_10: 1.409388, buy_demand_ratio_3: 6.162197, buy_demand_from: "2026-12-22", placed_orders_as_of: "2026-12-24", placed_orders_blank: null,
  proprietary_net_5d: -1448480000, proprietary_net_20d: 160464057000, proprietary_as_of: "2026-12-24", proprietary_age_sessions: 1,
  ff_intra_net: -57027525000, ff_intra_ratio: -0.46603441882605795, active_buy_share: 0.379004, book_bid_share_3: 0.686981,
  order_book_observed_source: "FHSC",
  floor_hit_ratio_120: 0, up_ratio_252: 0.4722222222222222, hurst_rs_126: 0.3889126334341055, supertrend_gap_pct: 5.173166,
  share_turnover_20: 0.200274, share_turnover_median: 0.176216, share_turnover_vs_median: 1.136529,
  volume_20d_prior: 7498245, volume_120d_prior: 7818819.17, volume_ratio_20_120: 0.959,
  insider_90d_status: "window_scored", insider_90d_buy_count: 8, insider_90d_sell_count: 8, insider_90d_net_count: 0, insider_window_days: 90,
  book_bid_share_usual: 0.328512, book_bid_share_gap: 0.358469, bid_wall_vs_usual: 1.413307, ask_wall_vs_usual: 0.602146,
  wall_balance: 0.853188, usual_book_sessions: 10,
  return_60d: 20.565692708856286, average_return_60d: -11.526176, drawdown_60d_pct: -0.9375000000000022, average_drawdown_60d_pct: -17.524005,
  vnindex_high_60d: 1774.15, vnindex_drawdown_60d_pct: -11.444353634134663, vnindex_as_of: "2026-12-24",
  entry: 15.85, stop: 15, tp1: 17.25, tp2: 18.1,
};
const v5Rows = v4Rows.map((row) => ({
  ...row, scoring_version: VERSION, signals, factors, factor_shares, factor_contributions, trade_plan, score_trade: 22.74, score_trade_base: 58.42,
  session_light: "adverse", proprietary_light: "adverse", signal_count: 27, signal_coverage: 27,
  signal_definitions: Object.fromEntries(Object.keys(signals).map((key) => [key, "…"])),
  indicator_evidence: { ...row.indicator_evidence, ...evidence },
}));
/** Dòng phẳng như lớp serving SSI dựng trên máy chủ. */
const flat = (row) => ({ ...row, ...row.indicator_evidence, ...flatSsiFields(row) });
const without = (values, names) => Object.fromEntries(Object.entries(values).filter(([key]) => !names.includes(key)));
const groupOf = (row, key) => factorGroupViews(row).find((group) => group.key === key);

test("cổng kiểm bundle nhận 17 hay 27 chỉ báo, vẫn chặn số khai sai", () => {
  const changed = (rows, index, change) => rows.map((row, i) => (i === index ? { ...row, ...change } : row));
  assert.ok(validLatestRows(v4Rows, bundle.primary_version));
  assert.ok(validLatestRows(v5Rows, VERSION));
  assert.ok(validLatestRows(changed(v5Rows, 7, { signal_coverage: 26 }), VERSION), "thiếu một chỉ báo vẫn hợp lệ");
  for (const [name, change] of Object.entries({
    "phủ vượt số chỉ báo": { signal_coverage: 28 }, "phủ âm": { signal_coverage: -1 }, "không khai độ phủ": { signal_coverage: undefined },
    "khai khác các dòng còn lại": { signal_count: 17 }, "không khai số chỉ báo": { signal_count: undefined },
    "sai bản": { scoring_version: bundle.primary_version }, "điểm không phải số": { score_trade: null },
  })) {
    assert.ok(!validLatestRows(changed(v5Rows, 7, change), VERSION), name);
  }
  assert.ok(!validLatestRows(v5Rows.map((row) => ({ ...row, signal_count: 0, signal_coverage: 0 })), VERSION));
  assert.ok(!validLatestRows(v5Rows.slice(0, 79), VERSION));
});

test("dòng v5 hiện 12 nhóm, đủ 27 chỉ báo với điểm, số thô và phần của nhóm trong điểm; dòng v4 và dòng trống vẫn 6 nhóm", () => {
  const row = flat(v5Rows[0]);
  const views = factorGroupViews(row);
  assert.equal(Object.keys(V5).length, 12);
  assert.equal(views.flatMap((group) => group.members).length, 27);
  assert.deepEqual(views.map((group) => group.key), Object.keys(V5));
  for (const group of views) {
    assert.equal(group.norm, factors[group.key]);
    assert.equal(group.share, factor_shares[group.key]);
    assert.deepEqual(group.missing, []);
    assert.deepEqual(Object.fromEntries(group.members.map((member) => [member.key.slice(2), member.span])), V5[group.key]);
    for (const member of group.members) {
      assert.equal(member.score, signals[member.key.slice(2)]);
      assert.ok(member.raw, `${member.key} thiếu số thô`);
      assert.notEqual(member.name, member.key);
    }
  }
  const text = views.flatMap((group) => group.members.map((member) => member.raw)).join(" | ");
  for (const part of [
    "1.19%/phiên", "17.9% số phiên", "P/E 9.47", "P/B 1.27", "ADX 22.31", "Choppiness 40.94", "không nén", "R² 0.75", "+29.43% (kỳ 2026-Q3)", "97% biên 52T",
    "NIM 3.20%, tốt hơn khoảng 75% số mã trong nhóm ngân hàng (18 mã)",
    "lệnh mua bằng 1.41 lần lệnh bán (tới phiên 24/12)", "đặt mua (gồm thỏa thuận) gấp 6.16 lần lượng khớp (tới phiên 24/12)",
    "TD 5P −1.45 tỷ · 20P +160.46 tỷ (tới phiên 24/12)",
    "KN ròng −57.03 tỷ (-46.60% GT)", "37.9% khối lượng khớp chủ động là mua",
    "Bid/Ask hiện tại, bên mua 68.7% lượng chờ, mức thường của mã 32.9%",
    "mức giá dày nhất bên mua bằng 1.41 lần mức thường, bên bán bằng 0.60 lần",
    "0 trong 120 phiên", "47.2% số phiên trong 252 phiên", "Hurst 0.39", "giá cao hơn đường Supertrend 5.17%",
    "mỗi phiên 0.20% số cổ phiếu niêm yết sang tay, bằng 1.14 lần mã đứng giữa", "20 phiên trước bằng 96% mức bình quân 120 phiên",
    "8 lần mua, 8 lần bán trong 90 ngày",
    "mã +20.57% trong 60 phiên, trung bình các mã -11.53%", "so với đỉnh 60 phiên: mã -0.94%, trung bình các mã -17.52%",
  ]) {
    assert.ok(text.includes(part), `${part} không có trong: ${text}`);
  }
  assert.ok(views.every((group) => !group.excluded));
  assert.equal(views.flatMap((group) => group.members).find((member) => member.key === "s_book_balance").text, "phần chờ mua cao hơn mức thường của mã");
  assert.deepEqual(factorGroupViews(flat(v4Rows[0])).map((group) => group.key), groupsOf({}).map((group) => group.key));
  assert.ok(factorGroupViews(flat(v4Rows[0])).every((group) => !("share" in group) && !("note" in group)));
  assert.equal(groupsOf({}).length, 6);
});

/** "P/B = 1,27 · …" của từng chỉ báo, đúng như màn hình v5 in ra. */
const measured = (row) => Object.fromEntries(factorGroupViews(row).flatMap((group) => group.members).map(({ key, measures, measureNote }) => [
  key.slice(2),
  measures && [...measures.map((measure) => `${measure.name} = ${measureValue(measure)}${measure.tail ? ` ${measure.tail}` : ""}`), measureNote].filter(Boolean).join(" · "),
]));

test("ADR-076: đủ 27 chỉ báo v5 có số đo viết thành cặp tên và số; dòng v4 không có", () => {
  const { supertrend_side: side, ...rest } = measured(flat(v5Rows[0]));
  assert.match(side, /^Đường Supertrend = [\d.,]+ · Giá so với đường = \+5,17%$/);
  assert.deepEqual(rest, {
    low_vol: "Biến động = 1,19%/phiên",
    zero_return: "Đứng giá = 17,9% số phiên · 252 phiên gần nhất",
    floor_hits: "Giá sàn = 0/120 phiên",
    up_days: "Tăng giá = 47,2% số phiên · 252 phiên gần nhất",
    earnings_yield: "P/E = 9,47 · E/P = 10,56%",
    pb_value: "P/B = 1,27",
    adx_level: "ADX = 22,31",
    choppiness: "Choppiness = 40,94",
    squeeze: "Squeeze = không nén",
    linreg_fit: "R² = 0,75",
    hurst: "Hurst = 0,39",
    profit_growth: "Lợi nhuận = +29,43% so với cùng kỳ · quý 3/2026",
    quality_rank: "NIM = 3,20% · Tốt hơn = 75% số mã cùng nhóm · nhóm ngân hàng, 18 mã",
    pos_52w: "Vị trí = 97% · 0% là đáy, 100% là đỉnh",
    order_size: "Lệnh mua = 1,41 lần lệnh bán · tới phiên 24/12",
    buy_demand: "Đặt mua = 6,16 lần lượng khớp · gồm thỏa thuận, tới phiên 24/12",
    share_turnover: "Sang tay = 0,20%/phiên số cổ phiếu niêm yết · So với mã đứng giữa = 1,14 lần",
    volume_dry: "Khối lượng 20 phiên = 96% mức 120 phiên",
    prop_5d: "Bán ròng 5 phiên = 1,45 tỷ · Mua ròng 20 phiên = 160,46 tỷ · tới phiên 24/12",
    insider_net: "Mua = 8 lần · Bán = 8 lần · trong 90 ngày",
    foreign_session: "Bán ròng = 57,03 tỷ · Tỷ lệ = 46,60% giá trị khớp",
    active_buy: "Mua chủ động = 37,9% khối lượng khớp chủ động",
    book_balance: "Bên mua = 68,7% lượng chờ · Mức thường của mã = 32,9% · bid/ask của lượt này",
    wall_balance: "Tường mua = 1,41 lần · Tường bán = 0,60 lần · so với mức thường của mã",
    fall_60d: "Mã này = +20,57% · Trung bình các mã = −11,53% · lãi, lỗ sau 60 phiên",
    below_high_60d: "Mã này = −0,94% · Trung bình các mã = −17,52% · so với đỉnh 60 phiên",
  });
  assert.ok(Object.values(measured(flat(v4Rows[0]))).every((text) => text === undefined));

  const changed = (key, change) => measured(flat({ ...v5Rows[0], indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change } }))[key];
  // Tiền nhỏ viết bằng triệu, như câu của bảng Hôm nay: PVT 30/12/2026 mua ròng 4,4 triệu, viết bằng tỷ thì thành 0,00.
  assert.equal(changed("prop_5d", { proprietary_net_5d: 4417000, proprietary_net_20d: 0 }), "Mua ròng 5 phiên = 4,42 triệu · Mua ròng 20 phiên = 0 đồng · tới phiên 24/12");
  assert.equal(changed("prop_5d", { proprietary_net_5d: -77000 }).split(" · ")[0], "Bán ròng 5 phiên = 77.000 đồng");
  assert.equal(changed("foreign_session", { ff_intra_ratio: null }), "Bán ròng = 57,03 tỷ");
  assert.equal(changed("share_turnover", { share_turnover_20: 0.0331 }), "Sang tay = 0,033%/phiên số cổ phiếu niêm yết · So với mã đứng giữa = 1,14 lần");
  assert.equal(changed("quality_rank", { quality_basis: "dso_days+cash_cycle_days", quality_peer_group: "other", quality_peers: 7, dso_days: 67.562, cash_cycle_days: -60.896 }),
    "Thu tiền sau = 68 ngày · Chu kỳ tiền mặt = −61 ngày · Tốt hơn = 75% số mã cùng nhóm · nhóm các ngành còn lại, 7 mã");
  assert.match(changed("book_balance", { order_book_observed_source: "FHSC_RAW_SESSION_CACHE" }), /bid\/ask chụp ở lượt trước, cùng phiên$/);
  // ADR-079: gọi tên phiên nguồn không đếm lệnh. Lượng đặt mua chỉ nói phiên nằm trong khoảng nó xét.
  const holes = { buy_demand_from: "2026-12-22", placed_orders_blank: "2026-12-17+2026-12-23" };
  assert.equal(changed("order_size", holes), "Lệnh mua = 1,41 lần lệnh bán · tới phiên 24/12, thiếu phiên 17/12 và 23/12");
  assert.equal(changed("buy_demand", holes), "Đặt mua = 6,16 lần lượng khớp · gồm thỏa thuận, tới phiên 24/12, thiếu phiên 23/12");
  assert.match(changed("order_size", { placed_orders_blank: "2026-12-17+2026-12-18+2026-12-23" }), / · tới phiên 24\/12, thiếu 3 phiên$/);
  const sentences = groupOf(flat({ ...v5Rows[0], indicator_evidence: { ...v5Rows[0].indicator_evidence, ...holes } }), "orders").members.map(({ raw }) => raw);
  assert.deepEqual(sentences, [
    "lệnh mua bằng 1.41 lần lệnh bán (tới phiên 24/12, thiếu phiên 17/12 và 23/12)",
    "đặt mua (gồm thỏa thuận) gấp 6.16 lần lượng khớp (tới phiên 24/12, thiếu phiên 23/12)",
  ]);
  // Không có lần mua, bán nào thì giữ câu nói rõ lý do, không viết "0 lần".
  assert.equal(changed("insider_net", { insider_90d_status: "no_deals_in_window", insider_90d_buy_count: 0, insider_90d_sell_count: 0 }), undefined);
});

test("ADR-076: trên mọi mã của lượt mới nhất, số đo đúng bằng số trong câu của bảng Hôm nay và giống nhau ở mọi tab", () => {
  const rows = Object.values(bundle.versions).flatMap(({ latest }) => latest).filter((row) => formulaOfGroups(Object.keys(row.factors)) === "v5");
  assert.ok(rows.length >= 80, "không thấy bản nào chấm theo công thức v5");
  const numbers = (text) => text.match(/\d+(?:,\d+)?/g) ?? [];
  // Hai nơi làm tròn khác nhau khi số nằm đúng giữa hai nấc (560,015 triệu thành 560,01 và 560,02): cho lệch 1 ở chữ số cuối.
  const same = (one, other) => {
    const [digits, others] = [one, other].map((text) => (text.split(",")[1] ?? "").length);
    return digits === others && Math.abs(one.replace(",", ".") - other.replace(",", ".")) < 1.01 * 10 ** -digits;
  };
  for (const row of rows.map(flat)) {
    for (const { key, raw, measures } of factorGroupViews(row).flatMap((group) => group.members)) {
      const where = `${row.symbol} ${key}: ${raw}`;
      if (!measures) {
        assert.ok(key === "s_insider_net" && row.insider_90d_status !== "window_scored" && raw, where);
        continue;
      }
      const written = numbers(localText(raw));
      for (const measure of measures) {
        const text = measureValue(measure);
        if (typeof measure.value === "string") assert.equal(raw, text, where);
        // Câu của bảng Hôm nay chỉ nói khoảng cách tới đường Supertrend, không nói đường ở đâu.
        else if (measure.name === "Đường Supertrend") assert.equal(measure.value, row.supertrend, where);
        // Dưới 1 triệu thì câu viết trần cả số lẻ: PVT 31/12/2026 bán ròng 77.000 đồng là "−77000.00".
        else if (measure.unit === " đồng") assert.match(raw, new RegExp(`[+−]${measure.value.toFixed(2).replace(".", "\\.")}(?!\\d)`), where);
        else for (const number of numbers(text.replace(/\./g, ""))) assert.ok(written.some((other) => same(number, other)), `${where} không có ${measure.name} = ${text}`);
      }
    }
    assert.deepEqual(measured(todayBreakdown(row)), measured(row));
    assert.deepEqual(measured(buyBreakdown(row)), measured(row));
  }
});

test("nhóm Rơi sâu: nói thị trường đã rơi bao nhiêu và nhóm chiếm bao nhiêu điểm, kể cả khi chưa được tính", () => {
  const fallen = flat(v5Rows[0]);
  assert.equal(marketFallNote(fallen), "VN-Index đang thấp hơn đỉnh 60 phiên 11,4% (tới phiên 24/12): nhóm Rơi sâu, chờ bật lại chiếm 20% điểm.");
  assert.equal(groupOf(fallen, "rebound").note, marketFallNote(fallen));
  // VN-Index chỉ thấp hơn đỉnh 3,2%: nhóm vẫn được đo nhưng pipeline không cho vào điểm.
  const calm = flat({
    ...v5Rows[0], factor_shares: without(factor_shares, ["rebound"]),
    indicator_evidence: { ...v5Rows[0].indicator_evidence, vnindex_drawdown_60d_pct: -3.21 },
  });
  assert.equal(marketFallNote(calm), "VN-Index đang thấp hơn đỉnh 60 phiên 3,2% (tới phiên 24/12): nhóm Rơi sâu, chờ bật lại chưa tính vào điểm.");
  const group = groupOf(calm, "rebound");
  assert.equal(group.share, 0);
  assert.equal(group.excluded, true);
  assert.equal(group.members.length, 2, "chỉ báo vẫn hiện để đọc");
  assert.match(marketFallNote({ ...calm, vnindex_drawdown_60d_pct: 0 }), /^VN-Index đang ở đỉnh 60 phiên \(/);
  // Mã mới niêm yết chưa đủ 60 phiên giá, dòng v4 và dòng v5 cũ: không có câu nào.
  const young = flat({ ...v5Rows[0], signals: { ...signals, fall_60d: null, below_high_60d: null }, factors: { ...factors, rebound: null }, factor_shares: without(factor_shares, ["rebound"]) });
  assert.equal(marketFallNote(young), undefined);
  assert.deepEqual(groupOf(young, "rebound").missing.map((member) => member.reason), ["chưa đủ 60 phiên giá", "chưa đủ 60 phiên giá"]);
  assert.equal(marketFallNote(flat(v4Rows[0])), undefined);
});

test("kế hoạch mua: giá, khoảng cách và câu giải thích lấy từ dòng dữ liệu", () => {
  const plan = buyPlan(flat(v5Rows[0]));
  assert.equal(plan.wait, false);
  assert.deepEqual(plan.levels.map(({ label, price, change, hint }) => [label, price, change && Number(change.toFixed(2)), hint]), [
    ["Giá mua", 15.85, null, undefined], ["Cắt lỗ", 15, -5.36, "Cách giá mua 3 ATR"],
    ["Chốt nửa đầu", 17.25, 8.83, "Cách giá mua 5 ATR"], ["Chốt nửa còn lại", 18.1, 14.2, "Cách giá mua 8 ATR"],
  ]);
  assert.match(plan.reason, /thấp hơn đỉnh 60 phiên 11,4% .*từ 8% trở lên/);
  assert.match(plan.holding, /tối đa 20 phiên/);
  assert.match(plan.sizing, /cách giá mua 5,4%: .* mua khoảng 18,6 triệu/);

  // Mỗi lý do của pipeline có đúng một câu, không để trống số nào.
  assert.equal(PLAN_REASONS.length, 8);
  const sentences = PLAN_REASONS.map((reason) => buyPlan(flat({ ...v5Rows[0], trade_plan: { ...trade_plan, reason } })).reason);
  assert.equal(new Set(sentences).size, PLAN_REASONS.length);
  for (const sentence of sentences) assert.ok(sentence && !sentence.includes("—") && !sentence.includes("undefined"), sentence);

  const waiting = buyPlan(flat({ ...v5Rows[0], trade_plan: { ...trade_plan, action: "wait", reason: "first_buy" } }));
  assert.equal(waiting.wait, true);
  assert.equal(waiting.levels[0].label, "Đặt mua");
  assert.match(waiting.reason, /thấp hơn giá đóng cửa 0,5 lần ATR/);
  // Lý do web chưa biết thì vẫn hiện mức giá, chỉ thiếu câu giải thích.
  const later = buyPlan(flat({ ...v5Rows[0], trade_plan: { ...trade_plan, reason: "moi" } }));
  assert.equal(later.reason, undefined);
  assert.equal(later.levels.length, 4);
  // Không phải BUY, dòng v4 và dòng v5 cũ: không có kế hoạch, dù vẫn có giá vào.
  for (const row of [flat({ ...v5Rows[0], trade_plan: null }), flat(v4Rows[0]), flat(without(v5Rows[0], ["trade_plan"])), {}]) assert.equal(buyPlan(row), null);
});

/** Chỉ báo thêm vào ở ADR-064: tám chỉ báo, trong đó hai nhóm mới. */
const ADDED_LAST = ["floor_hits", "up_days", "hurst", "supertrend_side", "share_turnover", "volume_dry", "insider_net", "wall_balance"];
/** Số thô chỉ có từ ADR-064. */
const EVIDENCE_LAST = ["book_bid_share_usual", "book_bid_share_gap", "bid_wall_vs_usual", "ask_wall_vs_usual", "wall_balance", "usual_book_sessions",
  "supertrend_gap_pct", "share_turnover_20", "share_turnover_median", "share_turnover_vs_median", "volume_20d_prior", "volume_120d_prior",
  "volume_ratio_20_120", "insider_90d_net_count"];
/** Dòng v5 như lúc chỉ có các nhóm này và chưa có tám chỉ báo của ADR-064. */
const olderRow = (groups, dropped = []) => {
  const added = Object.keys(V5).filter((group) => !groups.includes(group));
  return flat({
    ...without(v5Rows[0], dropped),
    signals: without(signals, [...ADDED_LAST, ...added.flatMap((group) => Object.keys(V5[group]))]), factors: without(factors, added),
    ...(dropped.includes("factor_shares") ? {} : { factor_shares: without(factor_shares, added) }),
    indicator_evidence: without(v5Rows[0].indicator_evidence, EVIDENCE_LAST),
  });
};

test("dòng v5 cũ hiện đúng 5 hay 7 nhóm nó có, không báo nhóm thêm sau là thiếu, không có đèn, tỷ trọng, kế hoạch", () => {
  const cases = {
    "trước ADR-059": { groups: ["risk", "value", "trend", "earnings", "position"], lights: [], count: 10 },
    "trước ADR-060": { groups: ["risk", "value", "trend", "earnings", "position", "orders", "session"], lights: ["session_light"], count: 15 },
  };
  for (const [name, { groups, lights, count }] of Object.entries(cases)) {
    const old = olderRow(groups, ["factor_shares", "factor_contributions", "trade_plan", "score_trade_base",
      ...["session_light", "proprietary_light"].filter((light) => !lights.includes(light))]);
    for (const row of [old, todayBreakdown(old), buyBreakdown(old)]) {
      const views = factorGroupViews(row);
      assert.deepEqual(views.map((group) => group.key), groups, name);
      assert.equal(views.flatMap((group) => group.members).length, count, name);
      assert.ok(views.every((group) => !group.missing.length && !group.excluded && !("share" in group) && !group.note), name);
      assert.deepEqual(["session_light", "proprietary_light"].filter((light) => light in row), lights, name);
      assert.equal(buyPlan(row), null, name);
    }
  }
});

test("dòng v5 của ADR-060 giữ 10 nhóm, 19 chỉ báo, và Bid/Ask vẫn đọc theo mốc cũ", () => {
  const groups = Object.keys(V5).filter((group) => !["liquidity", "insider"].includes(group));
  const old = olderRow(groups);
  for (const row of [old, todayBreakdown(old), buyBreakdown(old)]) {
    const views = factorGroupViews(row);
    assert.deepEqual(views.map((group) => group.key), groups);
    assert.equal(views.flatMap((group) => group.members).length, 19);
    assert.ok(views.every((group) => !group.missing.length && !group.excluded && group.share > 0));
    // Trước ADR-064 chỉ báo này so với 50%, chưa so với mức thường của mã: câu chữ phải theo đúng cách đã chấm.
    const book = views.flatMap((group) => group.members).find((member) => member.key === "s_book_balance");
    assert.equal(book.text, "lượng chờ mua dày hơn chờ bán");
    assert.equal(book.raw, "Bid/Ask hiện tại, bên mua 68.7% lượng chờ");
    assert.ok(buyPlan(row));
  }
});

test("nhóm phiên thiếu khối ngoại: nói rõ vì sao và nói là không tính vào điểm", () => {
  // VIC lượt chốt 25/12/2026: khối ngoại bán ròng 464 tỷ gồm cả thỏa thuận, phiên chỉ khớp 262 tỷ.
  const vic = (change) => flat({
    ...v5Rows[0], signals: { ...signals, foreign_session: null }, factors: { ...factors, session: null }, session_light: null,
    factor_shares: without(factor_shares, ["session"]),
    indicator_evidence: { ...v5Rows[0].indicator_evidence, ff_intra_net: -463835734200, ff_intra_ratio: null, adtv_bil: 262.00602, ...change },
  });
  for (const cut of [todayBreakdown, buyBreakdown]) {
    const row = cut(vic({}));
    const session = groupOf(row, "session");
    assert.equal(session.excluded, true);
    assert.equal(session.share, 0);
    assert.deepEqual(session.members.map((member) => member.key), ["s_active_buy", "s_book_balance", "s_wall_balance"]);
    assert.deepEqual(session.missing.map((member) => member.reason), ["KN ròng −463.84 tỷ gồm cả thỏa thuận, lớn hơn giá trị khớp của phiên (262.01 tỷ)"]);
    assert.equal(row.session_light, null, "thiếu dữ liệu khác với không có đèn");
  }
  // Không có số khối ngoại thì không được đổ cho giao dịch thỏa thuận.
  const reason = (row, key) => factorGroupViews(row).flatMap((group) => group.missing).find((member) => member.key === key).reason;
  assert.match(reason(vic({ ff_intra_net: null }), "s_foreign_session"), /^Chưa có dữ liệu nguồn/);
  // BMP lượt 09:25 ngày 25/12/2026: băng giao dịch đủ, chưa có lệnh khớp chủ động nào.
  const noTape = (status) => flat({ ...v5Rows[0], signals: { ...signals, active_buy: null }, indicator_evidence: { ...v5Rows[0].indicator_evidence, depth_tape_status: status } });
  assert.equal(reason(noTape("tape_thin"), "s_active_buy"), "chưa có lệnh khớp chủ động nào tới giờ chụp");
  assert.equal(reason(noTape("tape_missing"), "s_active_buy"), "chưa có băng giao dịch của phiên");
});

test("chỉ báo v5 thiếu dữ liệu được nêu là bị loại, không hiện 0 điểm", () => {
  const risk = groupOf(flat({ ...v5Rows[0], signals: { ...signals, zero_return: null } }), "risk");
  assert.deepEqual(risk.members.map((member) => member.key), ["s_low_vol", "s_floor_hits", "s_up_days"]);
  assert.deepEqual(risk.missing.map((member) => member.key), ["s_zero_return"]);
  assert.equal(risk.spanTotal, 6);

  const reason = (key, change) => groupOf(flat({
    ...v5Rows[0], signals: { ...signals, [key]: null }, indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change },
  }), { prop_5d: "proprietary", quality_rank: "quality" }[key] ?? "orders").missing[0].reason;
  assert.equal(reason("prop_5d", { proprietary_age_sessions: 4, proprietary_as_of: "2026-12-21" }), "số tự doanh mới nhất đã cũ 4 phiên (tới phiên 21/12)");
  assert.match(reason("prop_5d", { proprietary_net_5d: null, proprietary_net_20d: null, proprietary_age_sessions: null }), /^Chưa có dữ liệu nguồn/);
  assert.match(reason("quality_rank", { quality_peer_rank: null, quality_basis: null }), /chưa có số liệu để xếp hạng/);
  assert.deepEqual(["order_size", "buy_demand"].map((key) => reason(key)), Array(2).fill("chưa đủ 3 phiên trước có số lệnh đặt"));
});

test("chỉ báo thêm ở ADR-064 thiếu dữ liệu thì nói rõ thiếu gì", () => {
  const reason = (key, change = {}) => factorGroupViews(flat({
    ...v5Rows[0], signals: { ...signals, [key]: null }, indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change },
  })).flatMap((group) => group.missing).find((member) => member.key === `s_${key}`).reason;
  assert.equal(reason("floor_hits"), "chưa đủ 120 phiên giá");
  assert.equal(reason("hurst"), "chưa đủ 126 phiên giá");
  assert.equal(reason("up_days"), "chưa đủ 252 phiên giá");
  assert.match(reason("share_turnover"), /số cổ phiếu niêm yết/);
  assert.match(reason("volume_dry"), /60 trong 120 phiên/);
  for (const key of ["book_balance", "wall_balance"]) {
    assert.equal(reason(key, { book_bid_share_3: null, book_bid_share_usual: null }), "không có bid/ask cùng phiên");
    assert.match(reason(key, { book_bid_share_usual: null }), /mức thường của mã$/);
  }
  assert.match(reason("wall_balance"), /có khối lượng$/);
  assert.match(reason("insider_net", { insider_90d_status: "not_available", insider_90d_buy_count: null, insider_90d_sell_count: null }), /^Chưa có dữ liệu nguồn/);
  // Mỗi chỉ báo của bộ tính đều có một câu lý do riêng hoặc câu chung, không bao giờ để trống.
  for (const key of Object.keys(signals)) assert.ok(reason(key).length > 10, key);
});

test("số thô của chỉ báo mới đọc đúng ở các trường hợp đặc biệt", () => {
  const raw = (key, change) => factorGroupViews(flat({ ...v5Rows[0], indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change } }))
    .flatMap((group) => group.members).find((member) => member.key === `s_${key}`).raw;
  // KOS (29 phiên sàn), CTS (3 phiên), mã ít giao dịch và mã dưới Supertrend, lượt chốt 25/12/2026.
  assert.equal(raw("floor_hits", { floor_hit_ratio_120: 29 / 120 }), "29 trong 120 phiên");
  assert.equal(raw("floor_hits", { floor_hit_ratio_120: 0.025 }), "3 trong 120 phiên");
  assert.equal(raw("supertrend_side", { supertrend_gap_pct: -7.4 }), "giá thấp hơn đường Supertrend 7.40%");
  assert.equal(raw("share_turnover", { share_turnover_20: 0.0331, share_turnover_vs_median: 0.19 }),
    "mỗi phiên 0.033% số cổ phiếu niêm yết sang tay, bằng 0.19 lần mã đứng giữa");
  // BVH, 29/12/2026: đăng ký bán tới 18/11 nhưng không bán cổ phiếu nào (ADR-073).
  assert.equal(raw("insider_net", { insider_90d_status: "no_deals_in_window", insider_90d_buy_count: 0, insider_90d_sell_count: 0, insider_as_of: "2026-11-18" }),
    "Không có lần mua, bán nội bộ nào trong 90 ngày (công bố gần nhất 2026-11-18)");
});

test("thứ hạng chất lượng nói đúng tỷ số đã dùng của từng ngành", () => {
  const raw = (change) => groupOf(flat({ ...v5Rows[0], indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change } }), "quality").members[0].raw;
  // FPT, SSI lượt chốt 25/12/2026.
  assert.equal(raw({ quality_basis: "dso_days+cash_cycle_days", quality_peer_group: "other", quality_peers: 7, quality_peer_rank: -0.428571, dso_days: 67.562, cash_cycle_days: 60.896 }),
    "thu tiền sau 68 ngày, chu kỳ tiền mặt 61 ngày, tốt hơn khoảng 29% số mã trong nhóm các ngành còn lại (7 mã)");
  assert.equal(raw({ quality_basis: "ratio_roe", quality_peer_group: "finance", quality_peers: 14, quality_peer_rank: 0.5, ratio_roe: 0.11777 }),
    "ROE 11.78%, tốt hơn khoảng 75% số mã trong nhóm chứng khoán, bảo hiểm, tài chính (14 mã)");
  // Mọi nhóm cùng ngành pipeline dùng đều có tên tiếng Việt.
  const groups = [...scorer.split("PEER_GROUPS: dict")[1].split("\n}")[0].matchAll(/^ {4}"(\w+)": \(/gm)].map(([, group]) => group);
  assert.equal(groups.length, 8);
  const names = [...groups, "other"].map((group) => raw({ quality_peer_group: group }).split("trong nhóm ")[1].split(" (")[0]);
  assert.equal(new Set(names).size, 9);
  assert.match(raw({ quality_peer_group: "moi" }), /trong nhóm \(18 mã\)$/);
});

test("lọc trường trước khi gửi xuống trình duyệt không làm đổi phần diễn giải của dòng v5", () => {
  const row = flat(v5Rows[0]);
  for (const cut of [todayBreakdown(row), buyBreakdown(row)]) {
    assert.deepEqual(factorGroupViews(cut), factorGroupViews(row));
    assert.deepEqual(buyPlan(cut), buyPlan(row));
    assert.equal(marketFallNote(cut), marketFallNote(row));
    for (const light of ["session_light", "proprietary_light"]) assert.equal(cut[light], "adverse");
    assert.equal(cut.score_trade_base, 58.42);
  }
  // Số điểm nhóm Rơi sâu góp vào do pipeline ghi; web không nhân lại tỷ trọng.
  assert.equal(todayBreakdown(row).points_rebound, -24);
  assert.ok(!("points_risk" in todayBreakdown(row)), "chỉ gửi phần bảng đang đọc");
  assert.deepEqual(todayBreakdown(row).signal_definitions, { earnings_yield: "…", pb_value: "…" });
  // Bảng Hôm nay chỉ nhận mức giá của dòng có kế hoạch mua.
  assert.ok(!("stop" in todayBreakdown(flat({ ...v5Rows[0], trade_plan: null }))));
});

test("công thức của một dòng đọc từ nhóm nó mang, không từ tên bản", () => {
  assert.equal(formulaOf(flat(v5Rows[0])), "v5");
  assert.equal(formulaOf(flat({ ...v5Rows[0], scoring_version: "ten-bat-ky" })), "v5");
  assert.equal(formulaOf(flat(v4Rows[0])), "v4");
  assert.equal(formulaOf({}), "v4", "dòng trống hiện như trước khi có v5");
  assert.equal(formulaOf({ trade_risk_norm: null, trade_value_norm: 0.4 }), "v5", "nhóm thiếu dữ liệu vẫn là nhóm của v5");
  assert.equal(formulaOfGroups(Object.keys(v5Rows[0].factors)), "v5");
  assert.equal(formulaOfGroups(Object.keys(v4Rows[0].factors)), "v4");
  assert.equal(formulaOfGroups([]), "v4");
  // Trường gửi xuống trình duyệt vẫn đủ để nhận ra công thức.
  for (const cut of [todayBreakdown, buyBreakdown]) {
    assert.equal(formulaOf(cut(flat(v5Rows[0]))), "v5");
    assert.equal(formulaOf(cut(flat(v4Rows[0]))), "v4");
  }
});

test("mọi nhóm, chỉ báo và số thô của v5 đều có tên tiếng Việt", () => {
  assert.deepEqual(GROUPS_BY_FORMULA.v5.map((group) => group.key), Object.keys(V5));
  assert.equal(new Set(FACTOR_GROUPS.map((group) => group.key)).size, FACTOR_GROUPS.length, "khóa nhóm không trùng giữa hai công thức");
  assert.equal(new Set(SIGNAL_META.map((signal) => signal.key)).size, SIGNAL_META.length, "không khai một chỉ báo hai lần");
  assert.deepEqual(new Set(SIGNAL_META.map((signal) => signal.key)), new Set(FACTOR_GROUPS.flatMap((group) => group.members)));
  for (const group of FACTOR_GROUPS) {
    assert.notEqual(varName(group.normKey), group.normKey);
    assert.deepEqual(signalGuide(group.key).map((signal) => signal.key), group.members);
    for (const member of group.members) assert.ok(SIGNAL_SPAN[member] > 0, member);
  }
  // Ngày, nguồn, tên nhóm và mức giá đi kèm câu chữ riêng, không đứng một mình trên màn hình.
  const notes = ["growth_period", "buy_demand_from", "placed_orders_as_of", "placed_orders_blank", "order_book_observed_source", "proprietary_as_of", "vnindex_as_of", "quality_basis",
    "quality_peer_group", "insider_90d_status", "entry", "stop", "tp1", "tp2"];
  for (const field of Object.keys(evidence)) {
    if (!notes.includes(field)) assert.notEqual(varName(field), field);
  }
  // Tab Phân tích liệt kê số thô đứng sau từng chỉ báo, theo đúng danh sách của pipeline (`analysis_inputs`).
  const raw = [...scorer.matchAll(/^ {4}Signal\("\w+", "\w+", [\d.]+, "(\w+)"/gm)].map(([, field]) => field);
  assert.equal(raw.length, GROUPS_BY_FORMULA.v5.flatMap((group) => group.members).length);
  for (const field of raw) assert.notEqual(varName(field), field);
});
