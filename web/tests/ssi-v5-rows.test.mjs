// ADR-058, ADR-059: web nhận cả hai công thức, 17 chỉ báo trong 6 nhóm (v4) và 15 chỉ báo trong 7 nhóm (v5), mà không
// hỏi tên bản: số chỉ báo và bộ nhóm đọc từ chính dòng dữ liệu. Dòng v5 chấm trước ADR-059 có 10 chỉ báo trong 5 nhóm.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { buyBreakdown, todayBreakdown } from "../lib/display-fields.ts";
import {
  FACTOR_GROUPS, GROUPS_BY_FORMULA, SIGNAL_META, SIGNAL_SPAN, factorGroupViews, formulaOf, formulaOfGroups, groupsOf, signalGuide, varName,
} from "../lib/interpret.ts";
import { validLatestRows } from "../lib/ssi-latest-rows.ts";
import { readScreen } from "./screens.mjs";

const bundle = readScreen("ssi/current/dashboard.json");
const v4Rows = bundle.versions[bundle.primary_version].latest;
const VERSION = "ssi-v5.0-shadow-independent";

// Bảng điểm trong scripts/ssi_v5_scoring.py: nhóm → chỉ báo → điểm tối đa.
const V5 = {
  risk: { low_vol: 4, zero_return: 4 },
  value: { earnings_yield: 5, pb_value: 3 },
  trend: { adx_level: 4, choppiness: 2, squeeze: 2, linreg_fit: 2 },
  earnings: { profit_growth: 5 },
  position: { pos_52w: 4 },
  orders: { order_size: 5, buy_demand: 3 },
  session: { foreign_session: 3, active_buy: 2, book_balance: 1 },
};
// Dòng ACB lượt 14:25 ngày 25/12/2026 do bộ tính v5 chấm.
const signals = {
  low_vol: 4, zero_return: 4, earnings_yield: 5, pb_value: 1.8981, adx_level: -0.1589, choppiness: 1.9513, squeeze: 0,
  linreg_fit: 0.9526, profit_growth: 1.9542, pos_52w: 2,
  order_size: -1.4407, buy_demand: 0.5327, foreign_session: 3, active_buy: 1.038, book_balance: -0.6129,
};
const factors = {
  risk: 1, value: 0.8622624999999999, trend: 0.2745, earnings: 0.39083999999999997, position: 0.5,
  orders: -0.11350000000000002, session: 0.57085,
};
const evidence = {
  idio_vol_60: 1.076834, zero_return_ratio_252: 0.1388888888888889, pe_ttm: 6.725264667952214, pb: 1.040757714112964,
  adx: 23.52325208842453, choppiness_14: 38.243473417813135, squeeze_on: 0, linreg_r2_20: 0.5928897453243932,
  growth_profit_yoy: 0.09770804905586594, growth_period: "2026-Q3", position_52w: 0.06306306306306267,
  order_size_ratio_10: 0.715972, buy_demand_ratio_3: 1.82258, placed_orders_as_of: "2026-12-24",
  ff_intra_net: 15617332550, ff_intra_ratio: 0.15521947080799073, active_buy_share: 0.603803, book_bid_share_3: 0.346774,
  order_book_observed_source: "FHSC",
};
const v5Rows = v4Rows.map((row) => ({
  ...row, scoring_version: VERSION, signals, factors, session_light: "favourable", signal_count: 15, signal_coverage: 15,
  signal_definitions: Object.fromEntries(Object.keys(signals).map((key) => [key, "…"])),
  indicator_evidence: { ...row.indicator_evidence, ...evidence },
}));
/** Dòng phẳng như lớp serving SSI dựng trên máy chủ. */
const flat = (row) => ({
  ...row, ...row.indicator_evidence,
  ...Object.fromEntries(Object.entries(row.signals).map(([key, value]) => [`s_${key}`, value])),
  ...Object.fromEntries(Object.entries(row.factors).map(([key, value]) => [`trade_${key}_norm`, value])),
});

test("cổng kiểm bundle nhận 17 hay 15 chỉ báo, vẫn chặn số khai sai", () => {
  const changed = (rows, index, change) => rows.map((row, i) => (i === index ? { ...row, ...change } : row));
  assert.ok(validLatestRows(v4Rows, bundle.primary_version));
  assert.ok(validLatestRows(v5Rows, VERSION));
  assert.ok(validLatestRows(changed(v5Rows, 7, { signal_coverage: 14 }), VERSION), "thiếu một chỉ báo vẫn hợp lệ");
  for (const [name, change] of Object.entries({
    "phủ vượt số chỉ báo": { signal_coverage: 16 }, "phủ âm": { signal_coverage: -1 }, "không khai độ phủ": { signal_coverage: undefined },
    "khai khác các dòng còn lại": { signal_count: 17 }, "không khai số chỉ báo": { signal_count: undefined },
    "sai bản": { scoring_version: bundle.primary_version }, "điểm không phải số": { score_trade: null },
  })) {
    assert.ok(!validLatestRows(changed(v5Rows, 7, change), VERSION), name);
  }
  assert.ok(!validLatestRows(v5Rows.map((row) => ({ ...row, signal_count: 0, signal_coverage: 0 })), VERSION));
  assert.ok(!validLatestRows(v5Rows.slice(0, 79), VERSION));
});

test("dòng v5 hiện 7 nhóm, đủ 15 chỉ báo với điểm và số thô; dòng v4 và dòng trống vẫn 6 nhóm", () => {
  const row = flat(v5Rows[0]);
  const views = factorGroupViews(row);
  assert.deepEqual(views.map((group) => group.key), Object.keys(V5));
  for (const group of views) {
    assert.equal(group.norm, factors[group.key]);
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
    "1.08%/phiên", "13.9% số phiên", "P/E 6.73", "P/B 1.04", "ADX 23.52", "Choppiness 38.24", "không nén", "R² 0.59", "+9.77% (kỳ 2026-Q3)", "6% biên 52T",
    "lệnh mua bằng 0.72 lần lệnh bán (tới phiên 24/12)", "đặt mua gấp 1.82 lần lượng khớp (tới phiên 24/12)",
    "KN ròng +15.62 tỷ (15.52% GT)", "60.4% khối lượng khớp chủ động là mua", "Bid/Ask hiện tại, bên mua 34.7% lượng chờ",
  ]) {
    assert.ok(text.includes(part), part);
  }
  assert.ok(views.every((group) => !group.excluded));
  assert.deepEqual(factorGroupViews(flat(v4Rows[0])).map((group) => group.key), groupsOf({}).map((group) => group.key));
  assert.equal(groupsOf({}).length, 6);
});

test("dòng v5 chấm trước ADR-059 hiện đúng 5 nhóm nó có, không báo hai nhóm sau là thiếu, không có đèn", () => {
  const without = (values, names) => Object.fromEntries(Object.entries(values).filter(([key]) => !names.includes(key)));
  const added = Object.keys({ ...V5.orders, ...V5.session });
  const old = flat({
    ...without(v5Rows[0], ["session_light"]), signals: without(signals, added), factors: without(factors, ["orders", "session"]),
    signal_count: 10, signal_coverage: 10,
  });
  for (const row of [old, todayBreakdown(old), buyBreakdown(old)]) {
    assert.deepEqual(factorGroupViews(row).map((group) => group.key), ["risk", "value", "trend", "earnings", "position"]);
    assert.ok(factorGroupViews(row).every((group) => !group.missing.length));
    assert.ok(!("session_light" in row));
  }
});

test("nhóm phiên thiếu khối ngoại: nói rõ vì sao và nói là không tính vào điểm", () => {
  // VIC lượt chốt 25/12/2026: khối ngoại bán ròng 464 tỷ gồm cả thỏa thuận, phiên chỉ khớp 262 tỷ.
  const vic = (change) => flat({
    ...v5Rows[0], signals: { ...signals, foreign_session: null }, factors: { ...factors, session: null }, session_light: null,
    indicator_evidence: { ...v5Rows[0].indicator_evidence, ff_intra_net: -463835734200, ff_intra_ratio: null, adtv_bil: 262.00602, ...change },
  });
  for (const cut of [todayBreakdown, buyBreakdown]) {
    const row = cut(vic({}));
    const session = factorGroupViews(row).find((group) => group.key === "session");
    assert.equal(session.excluded, true);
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
  const views = factorGroupViews(flat({ ...v5Rows[0], signals: { ...signals, zero_return: null } }));
  const risk = views.find((group) => group.key === "risk");
  assert.deepEqual(risk.members.map((member) => member.key), ["s_low_vol"]);
  assert.deepEqual(risk.missing.map((member) => member.key), ["s_zero_return"]);
  assert.equal(risk.spanTotal, 4);
});

test("lọc trường trước khi gửi xuống trình duyệt không làm đổi phần diễn giải của dòng v5", () => {
  const row = flat(v5Rows[0]);
  const expected = factorGroupViews(row);
  assert.deepEqual(factorGroupViews(todayBreakdown(row)), expected);
  assert.deepEqual(factorGroupViews(buyBreakdown(row)), expected);
  assert.deepEqual(todayBreakdown(row).signal_definitions, { earnings_yield: "…", pb_value: "…" });
  assert.equal(todayBreakdown(row).session_light, "favourable");
  assert.equal(buyBreakdown(row).session_light, "favourable");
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
  assert.equal(new Set(SIGNAL_META.map((signal) => signal.key)).size, 32);
  for (const group of FACTOR_GROUPS) {
    assert.notEqual(varName(group.normKey), group.normKey);
    assert.deepEqual(signalGuide(group.key).map((signal) => signal.key), group.members);
    for (const member of group.members) assert.ok(SIGNAL_SPAN[member] > 0, member);
  }
  const notes = ["growth_period", "placed_orders_as_of", "order_book_observed_source"];
  for (const field of Object.keys(evidence)) {
    if (!notes.includes(field)) assert.notEqual(varName(field), field);
  }
});
