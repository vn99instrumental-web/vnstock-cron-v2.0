// ADR-058, ADR-059, ADR-060: web nhận cả hai công thức, 17 chỉ báo trong 6 nhóm (v4) và 19 chỉ báo trong 10 nhóm (v5), mà
// không hỏi tên bản: số chỉ báo và bộ nhóm đọc từ chính dòng dữ liệu. Dòng v5 cũ có 10 chỉ báo trong 5 nhóm (trước ADR-059)
// hoặc 15 chỉ báo trong 7 nhóm (trước ADR-060). Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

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

// Dòng MSB lượt chốt 25/12/2026 do bộ tính v5 chấm.
const signals = {
  low_vol: 3.378, zero_return: 4, earnings_yield: 3.5578, pb_value: 1.3339, adx_level: -0.5643, choppiness: 1.4119, squeeze: 0, linreg_fit: 2,
  profit_growth: 5, quality_rank: 2, pos_52w: 4, order_size: 5, buy_demand: 3, prop_5d: -1, foreign_session: -3, active_buy: -1.21,
  book_balance: 0.7479, fall_60d: -3, below_high_60d: -3,
};
const factors = {
  risk: 0.92225, value: 0.6114625, trend: 0.28476, earnings: 1, quality: 0.5, position: 1, orders: 1,
  proprietary: -0.3333333333333333, session: -0.5770166666666666, rebound: -1,
};
const factor_shares = {
  risk: 0.128, value: 0.128, trend: 0.104, earnings: 0.072, quality: 0.04, position: 0.072, orders: 0.144, proprietary: 0.04, session: 0.072, rebound: 0.2,
};
const trade_plan = { action: "now", reason: "market_down", wait_atr: 0.5, market_down_pct: 8, stop_atr: 3, tp1_atr: 5, tp2_atr: 8, max_sessions: 20 };
const evidence = {
  idio_vol_60: 1.193295, zero_return_ratio_252: 0.17857142857142858, pe_ttm: 9.471636835037064, pb: 1.266456303422463,
  adx: 22.307019098333193, choppiness_14: 40.940493550380815, squeeze_on: 0, linreg_r2_20: 0.7536568304778826,
  growth_profit_yoy: 0.2943239618233202, growth_period: "2026-Q3", position_52w: 0.974086997464283,
  bank_nim: 0.03196254825391513, dso_days: null, cash_cycle_days: null, ratio_roe: 0.14037665060331733,
  quality_peer_rank: 0.5, quality_basis: "bank_nim", quality_peer_group: "bank", quality_peers: 18,
  order_size_ratio_10: 1.409388, buy_demand_ratio_3: 6.162197, placed_orders_as_of: "2026-12-24",
  proprietary_net_5d: -1448480000, proprietary_net_20d: 160464057000, proprietary_as_of: "2026-12-24", proprietary_age_sessions: 1,
  ff_intra_net: -57027525000, ff_intra_ratio: -0.46603441882605795, active_buy_share: 0.379004, book_bid_share_3: 0.686981,
  order_book_observed_source: "FHSC",
  return_60d: 20.565692708856286, average_return_60d: -11.526176, drawdown_60d_pct: -0.9375000000000022, average_drawdown_60d_pct: -17.524005,
  vnindex_high_60d: 1774.15, vnindex_drawdown_60d_pct: -11.444353634134663, vnindex_as_of: "2026-12-24",
  entry: 15.85, stop: 15, tp1: 17.25, tp2: 18.1,
};
const v5Rows = v4Rows.map((row) => ({
  ...row, scoring_version: VERSION, signals, factors, factor_shares, trade_plan, score_trade_base: 59.88,
  session_light: "adverse", proprietary_light: "adverse", signal_count: 19, signal_coverage: 19,
  signal_definitions: Object.fromEntries(Object.keys(signals).map((key) => [key, "…"])),
  indicator_evidence: { ...row.indicator_evidence, ...evidence },
}));
/** Dòng phẳng như lớp serving SSI dựng trên máy chủ. */
const flat = (row) => ({ ...row, ...row.indicator_evidence, ...flatSsiFields(row) });
const without = (values, names) => Object.fromEntries(Object.entries(values).filter(([key]) => !names.includes(key)));
const groupOf = (row, key) => factorGroupViews(row).find((group) => group.key === key);

test("cổng kiểm bundle nhận 17 hay 19 chỉ báo, vẫn chặn số khai sai", () => {
  const changed = (rows, index, change) => rows.map((row, i) => (i === index ? { ...row, ...change } : row));
  assert.ok(validLatestRows(v4Rows, bundle.primary_version));
  assert.ok(validLatestRows(v5Rows, VERSION));
  assert.ok(validLatestRows(changed(v5Rows, 7, { signal_coverage: 18 }), VERSION), "thiếu một chỉ báo vẫn hợp lệ");
  for (const [name, change] of Object.entries({
    "phủ vượt số chỉ báo": { signal_coverage: 20 }, "phủ âm": { signal_coverage: -1 }, "không khai độ phủ": { signal_coverage: undefined },
    "khai khác các dòng còn lại": { signal_count: 17 }, "không khai số chỉ báo": { signal_count: undefined },
    "sai bản": { scoring_version: bundle.primary_version }, "điểm không phải số": { score_trade: null },
  })) {
    assert.ok(!validLatestRows(changed(v5Rows, 7, change), VERSION), name);
  }
  assert.ok(!validLatestRows(v5Rows.map((row) => ({ ...row, signal_count: 0, signal_coverage: 0 })), VERSION));
  assert.ok(!validLatestRows(v5Rows.slice(0, 79), VERSION));
});

test("dòng v5 hiện 10 nhóm, đủ 19 chỉ báo với điểm, số thô và phần của nhóm trong điểm; dòng v4 và dòng trống vẫn 6 nhóm", () => {
  const row = flat(v5Rows[0]);
  const views = factorGroupViews(row);
  assert.equal(Object.keys(V5).length, 10);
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
    "KN ròng −57.03 tỷ (-46.60% GT)", "37.9% khối lượng khớp chủ động là mua", "Bid/Ask hiện tại, bên mua 68.7% lượng chờ",
    "mã +20.57% trong 60 phiên, trung bình các mã -11.53%", "so với đỉnh 60 phiên: mã -0.94%, trung bình các mã -17.52%",
  ]) {
    assert.ok(text.includes(part), `${part} không có trong: ${text}`);
  }
  assert.ok(views.every((group) => !group.excluded));
  assert.deepEqual(factorGroupViews(flat(v4Rows[0])).map((group) => group.key), groupsOf({}).map((group) => group.key));
  assert.ok(factorGroupViews(flat(v4Rows[0])).every((group) => !("share" in group) && !("note" in group)));
  assert.equal(groupsOf({}).length, 6);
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

test("dòng v5 cũ hiện đúng 5 hay 7 nhóm nó có, không báo nhóm thêm sau là thiếu, không có đèn, tỷ trọng, kế hoạch", () => {
  const cases = {
    "trước ADR-059": { groups: ["risk", "value", "trend", "earnings", "position"], lights: [] },
    "trước ADR-060": { groups: ["risk", "value", "trend", "earnings", "position", "orders", "session"], lights: ["session_light"] },
  };
  for (const [name, { groups, lights }] of Object.entries(cases)) {
    const added = Object.keys(V5).filter((group) => !groups.includes(group));
    const old = flat({
      ...without(v5Rows[0], ["factor_shares", "trade_plan", "score_trade_base", ...["session_light", "proprietary_light"].filter((light) => !lights.includes(light))]),
      signals: without(signals, added.flatMap((group) => Object.keys(V5[group]))), factors: without(factors, added),
    });
    for (const row of [old, todayBreakdown(old), buyBreakdown(old)]) {
      const views = factorGroupViews(row);
      assert.deepEqual(views.map((group) => group.key), groups, name);
      assert.ok(views.every((group) => !group.missing.length && !group.excluded && !("share" in group) && !group.note), name);
      assert.deepEqual(["session_light", "proprietary_light"].filter((light) => light in row), lights, name);
      assert.equal(buyPlan(row), null, name);
    }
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
    assert.deepEqual(session.members.map((member) => member.key), ["s_active_buy", "s_book_balance"]);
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
  assert.deepEqual(risk.members.map((member) => member.key), ["s_low_vol"]);
  assert.deepEqual(risk.missing.map((member) => member.key), ["s_zero_return"]);
  assert.equal(risk.spanTotal, 4);

  const reason = (key, change) => groupOf(flat({
    ...v5Rows[0], signals: { ...signals, [key]: null }, indicator_evidence: { ...v5Rows[0].indicator_evidence, ...change },
  }), key === "prop_5d" ? "proprietary" : "quality").missing[0].reason;
  assert.equal(reason("prop_5d", { proprietary_age_sessions: 4, proprietary_as_of: "2026-12-21" }), "số tự doanh mới nhất đã cũ 4 phiên (tới phiên 21/12)");
  assert.match(reason("prop_5d", { proprietary_net_5d: null, proprietary_net_20d: null, proprietary_age_sessions: null }), /^Chưa có dữ liệu nguồn/);
  assert.match(reason("quality_rank", { quality_peer_rank: null, quality_basis: null }), /chưa có số liệu để xếp hạng/);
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
    assert.equal(cut.score_trade_base, 59.88);
  }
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
  const notes = ["growth_period", "placed_orders_as_of", "order_book_observed_source", "proprietary_as_of", "vnindex_as_of", "quality_basis",
    "quality_peer_group", "entry", "stop", "tp1", "tp2"];
  for (const field of Object.keys(evidence)) {
    if (!notes.includes(field)) assert.notEqual(varName(field), field);
  }
});
