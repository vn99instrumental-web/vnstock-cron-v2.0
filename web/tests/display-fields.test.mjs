// ADR-046, ADR-049: bỏ bớt trường trước khi gửi xuống trình duyệt không được làm đổi bất cứ điều gì trên màn hình.
// Kiểm trên toàn bộ dòng của màn hình SSI và Gen 6 mới nhất: phần diễn giải các nhóm trước và sau khi lọc phải giống hệt nhau.
// (Trường mới mà bảng đọc nhưng chưa khai báo thì `npm run typecheck` chặn.)
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { analysisResult, buyBreakdown, todayBreakdown, todaySignal } from "../lib/display-fields.ts";
import { buyPlan, factorGroupViews } from "../lib/interpret.ts";
import { flatSsiFields } from "../lib/ssi-flat-row.ts";
import { readScreen } from "./screens.mjs";

const bundle = readScreen("ssi/current/dashboard.json");

/** Dòng đầy đủ như lớp serving SSI dựng trên máy chủ. */
const rows = bundle.scoring_versions.flatMap((version) => bundle.versions[version].latest)
  .map((row) => ({ ...row, ...row.indicator_evidence, ...flatSsiFields(row) }));

test("các nhóm yếu tố và kế hoạch mua của mọi mã giữ nguyên sau khi lọc, ở cả bảng Hôm nay và bảng Mua", () => {
  assert.ok(rows.length >= 80 * bundle.scoring_versions.length);
  for (const row of rows) {
    const expected = factorGroupViews(row);
    assert.deepEqual(factorGroupViews(todayBreakdown(row)), expected, `Hôm nay: ${row.symbol} ${row.scoring_version}`);
    assert.deepEqual(factorGroupViews(buyBreakdown(row)), expected, `Mua: ${row.symbol} ${row.scoring_version}`);
    for (const cut of [todayBreakdown, buyBreakdown]) assert.deepEqual(buyPlan(cut(row)), buyPlan(row), `Kế hoạch mua: ${row.symbol} ${row.scoring_version}`);
  }
});

test("bảng Hôm nay Gen 6: diễn giải giữ nguyên, lớp ngoài chỉ còn trường bảng đọc", () => {
  const signals = Object.keys(readScreen("vnstock6/current/metadata.json").runs)
    .flatMap((version) => readScreen(`vnstock6/current/today/${version}.json`).signals);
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
    // P/E, P/B vào điểm Cơ bản (v4) hoặc là hai chỉ báo riêng (v5, ADR-058): bảng chỉ cần đúng các định nghĩa đó.
    const expected = ["fund_core", "earnings_yield", "pb_value"].filter((key) => key in row.signal_definitions);
    assert.ok(expected.length > 0, row.scoring_version);
    assert.deepEqual(definitions, Object.fromEntries(expected.map((key) => [key, row.signal_definitions[key]])));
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
  const { results } = readScreen(`ssi/current/analysis/${bundle.primary_version}.json`);
  assert.ok(results.length > 0);
  for (const row of results) {
    const kept = analysisResult(row);
    for (const [key, value] of Object.entries(kept)) assert.equal(value, row[key]);
    for (const key of ["pred_id", "symbol", "signal_date", "decision", "std3_outcome", "ret_5d"]) assert.ok(key in kept, key);
    for (const key of ["scoring_version", "regime", "own_tp1", "own_stop"]) assert.ok(!(key in kept), key);
  }
});
