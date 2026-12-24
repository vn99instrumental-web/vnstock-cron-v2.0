// ADR-046, ADR-049: bỏ bớt trường trước khi gửi xuống trình duyệt không được làm đổi bất cứ điều gì trên màn hình.
// Kiểm trên toàn bộ dòng SSI và Gen 6 đang commit: phần diễn giải 6 nhóm trước và sau khi lọc phải giống hệt nhau.
// (Trường mới mà bảng đọc nhưng chưa khai báo thì `npm run typecheck` chặn.)
// Chạy: npm test.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

import { analysisResult, buyBreakdown, todayBreakdown, todaySignal } from "../lib/display-fields.ts";
import { factorGroupViews } from "../lib/interpret.ts";

const readJson = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), "utf8"));
const bundle = readJson("../data/ssi-independent-dashboard.json");

const prefixed = (values, name) => Object.fromEntries(Object.entries(values).map(([key, value]) => [name(key), value]));
/** Dòng đầy đủ như lớp serving SSI dựng trên máy chủ. */
const rows = bundle.scoring_versions.flatMap((version) => bundle.versions[version].latest).map((row) => ({
  ...row,
  ...row.indicator_evidence,
  ...prefixed(row.signals, (key) => `s_${key}`),
  ...prefixed(row.factors, (key) => `trade_${key}_norm`),
}));

test("6 nhóm yếu tố của mọi mã giữ nguyên sau khi lọc, ở cả bảng Hôm nay và bảng Mua", () => {
  assert.ok(rows.length >= 80 * bundle.scoring_versions.length);
  for (const row of rows) {
    const expected = factorGroupViews(row);
    assert.deepEqual(factorGroupViews(todayBreakdown(row)), expected, `Hôm nay: ${row.symbol} ${row.scoring_version}`);
    assert.deepEqual(factorGroupViews(buyBreakdown(row)), expected, `Mua: ${row.symbol} ${row.scoring_version}`);
  }
});

test("bảng Hôm nay Gen 6: diễn giải giữ nguyên, lớp ngoài chỉ còn trường bảng đọc", () => {
  const folder = "../../output/serving/vnstock6/current/today/";
  const signals = readdirSync(new URL(folder, import.meta.url)).filter((name) => name.endsWith(".json"))
    .flatMap((name) => readJson(folder + name).signals);
  assert.ok(signals.length > 0);
  for (const signal of signals) {
    const kept = todaySignal(signal), label = `${signal.symbol} ${signal.scoring_version}`;
    const { breakdown, ...outer } = kept;
    assert.deepEqual(factorGroupViews(breakdown), factorGroupViews(signal.breakdown), label);
    for (const [key, value] of Object.entries(breakdown)) {
      if (key !== "signal_definitions") assert.deepEqual(value, signal.breakdown[key], `${label} ${key}`);
    }
    for (const [key, value] of Object.entries(outer)) assert.equal(value, signal[key], `${label} ${key}`);
    for (const key of ["symbol", "scoring_version", "signal_date", "decision", "score_trade", "snap_time", "price"]) assert.ok(key in outer, key);
    for (const key of ["factor_status", "changePct", "calculation_engine"]) assert.ok(!(key in outer), key);
  }
  assert.equal(todaySignal({ symbol: "ACB", breakdown: null }).breakdown, null);
});

test("không gửi khối dữ liệu lồng nhau; định nghĩa chỉ báo chỉ còn phần bảng cần", () => {
  const nested = (value) => value !== null && typeof value === "object";
  for (const row of rows) {
    const { signal_definitions: definitions, ...today } = todayBreakdown(row);
    assert.deepEqual(definitions, { fund_core: row.signal_definitions.fund_core });
    assert.deepEqual(Object.entries(today).filter(([, value]) => nested(value)), []);
    assert.deepEqual(Object.entries(buyBreakdown(row)).filter(([, value]) => nested(value)), []);
  }
});

test("giữ null, không tự tạo trường vắng mặt: bảng hiện hai trường hợp này khác nhau", () => {
  assert.deepEqual(todayBreakdown({ adtv_bil: null, rsi_14: 0, source_provenance: {} }), { adtv_bil: null, rsi_14: 0 });
  assert.deepEqual(buyBreakdown({ ff_intra_net: null, entry: undefined }), { ff_intra_net: null });
  assert.deepEqual(todayBreakdown({ signal_definitions: null }), {});
});

test("tab Phân tích chỉ nhận trường bảng đọc, giá trị giữ nguyên", () => {
  const { results } = readJson(`../../output/serving/ssi/current/analysis/${bundle.primary_version}.json`);
  assert.ok(results.length > 0);
  for (const row of results) {
    const kept = analysisResult(row);
    for (const [key, value] of Object.entries(kept)) assert.equal(value, row[key]);
    for (const key of ["pred_id", "symbol", "signal_date", "decision", "std3_outcome", "ret_5d"]) assert.ok(key in kept, key);
    for (const key of ["scoring_version", "regime", "own_tp1", "own_stop"]) assert.ok(!(key in kept), key);
  }
});
