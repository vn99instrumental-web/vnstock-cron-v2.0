// ADR-058: web nhận cả hai công thức, 17 chỉ báo trong 6 nhóm (v4) và 10 chỉ báo trong 5 nhóm (v5), mà không hỏi
// tên bản: số chỉ báo và bộ nhóm đọc từ chính dòng dữ liệu. Chạy: npm test.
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
};
// Dòng ACB ngày 24/12/2026 do bộ tính v5 chấm.
const signals = {
  low_vol: 4, zero_return: 4, earnings_yield: 5, pb_value: 1.94, adx_level: -0.7532, choppiness: 2, squeeze: 0,
  linreg_fit: -0.2322, profit_growth: 1.9542, pos_52w: 2,
};
const factors = { risk: 1, value: 0.8675, trend: 0.10146, earnings: 0.39084, position: 0.5 };
const evidence = {
  idio_vol_60: 1.064131, zero_return_ratio_252: 0.1388888888888889, pe_ttm: 6.617083466859149, pb: 1.0240163031620853,
  adx: 21.740284133788563, choppiness_14: 36.43009783704801, squeeze_on: 0, linreg_r2_20: 0.4151662747851421,
  growth_profit_yoy: 0.09770804905586594, growth_period: "2026-Q3", position_52w: 0.009009009009009136,
};
const v5Rows = v4Rows.map((row) => ({
  ...row, scoring_version: VERSION, signals, factors, signal_count: 10, signal_coverage: 10,
  signal_definitions: Object.fromEntries(Object.keys(signals).map((key) => [key, "…"])),
  indicator_evidence: { ...row.indicator_evidence, ...evidence },
}));
/** Dòng phẳng như lớp serving SSI dựng trên máy chủ. */
const flat = (row) => ({
  ...row, ...row.indicator_evidence,
  ...Object.fromEntries(Object.entries(row.signals).map(([key, value]) => [`s_${key}`, value])),
  ...Object.fromEntries(Object.entries(row.factors).map(([key, value]) => [`trade_${key}_norm`, value])),
});

test("cổng kiểm bundle nhận 17 hay 10 chỉ báo, vẫn chặn số khai sai", () => {
  const changed = (rows, index, change) => rows.map((row, i) => (i === index ? { ...row, ...change } : row));
  assert.ok(validLatestRows(v4Rows, bundle.primary_version));
  assert.ok(validLatestRows(v5Rows, VERSION));
  assert.ok(validLatestRows(changed(v5Rows, 7, { signal_coverage: 9 }), VERSION), "thiếu một chỉ báo vẫn hợp lệ");
  for (const [name, change] of Object.entries({
    "phủ vượt số chỉ báo": { signal_coverage: 11 }, "phủ âm": { signal_coverage: -1 }, "không khai độ phủ": { signal_coverage: undefined },
    "khai khác các dòng còn lại": { signal_count: 17 }, "không khai số chỉ báo": { signal_count: undefined },
    "sai bản": { scoring_version: bundle.primary_version }, "điểm không phải số": { score_trade: null },
  })) {
    assert.ok(!validLatestRows(changed(v5Rows, 7, change), VERSION), name);
  }
  assert.ok(!validLatestRows(v5Rows.map((row) => ({ ...row, signal_count: 0, signal_coverage: 0 })), VERSION));
  assert.ok(!validLatestRows(v5Rows.slice(0, 79), VERSION));
});

test("dòng v5 hiện 5 nhóm, đủ 10 chỉ báo với điểm và số thô; dòng v4 và dòng trống vẫn 6 nhóm", () => {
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
  for (const part of ["1.06%/phiên", "13.9% số phiên", "P/E 6.62", "P/B 1.02", "ADX 21.74", "Choppiness 36.43", "không nén", "R² 0.42", "+9.77% (kỳ 2026-Q3)", "1% biên 52T"]) {
    assert.ok(text.includes(part), part);
  }
  assert.deepEqual(factorGroupViews(flat(v4Rows[0])).map((group) => group.key), groupsOf({}).map((group) => group.key));
  assert.equal(groupsOf({}).length, 6);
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
  assert.equal(new Set(SIGNAL_META.map((signal) => signal.key)).size, 27);
  for (const group of FACTOR_GROUPS) {
    assert.notEqual(varName(group.normKey), group.normKey);
    assert.deepEqual(signalGuide(group.key).map((signal) => signal.key), group.members);
    for (const member of group.members) assert.ok(SIGNAL_SPAN[member] > 0, member);
  }
  for (const field of Object.keys(evidence)) {
    if (field !== "growth_period") assert.notEqual(varName(field), field);
  }
});
