// ADR-074 (E15.11): web chỉ đọc khối `plan_outcomes` do Python tính, lọc trường và đặt câu từ chính các con số đó.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { outcomeText, parsePlanOutcomes, policyLabel, shortProfile, viNumber } from "../lib/plan-outcomes.ts";

const V5 = "ssi-v5.0-shadow-independent";
const V4 = "ssi-v4.19-shadow-independent";

function summary(extra = {}) {
  return {
    signals: 3, pending: 1, open: 1, closed: 1, fills: { limit: 1, close: 0, market: 1 },
    closed_ret: -5.2, closed_median: -5.2, closed_win_pct: 0, closed_excess: -4.9, closed_days: 1, closed_excess_t: null,
    closed_sessions: 4, exits: { sl: 1, tp1_be: 0, tp1_time: 0, tp2: 0, time: 0 }, closed_sl_pct: 100,
    open_ret: 1.1, open_excess: 0.3, open_half_sold: 0, all_ret: -2.05, all_excess: -2.3, all_days: 2, all_excess_t: null,
    enough_closed: false, ...extra,
  };
}

function block(version = V5) {
  return {
    schema_version: 1, version, generated_at: "t",
    definition: { cost_round_trip_pct: 0.4, sell_from_session: 2, same_bar: "stop_first", min_closed: 100, bars_to: "2026-12-28" },
    counts: { signals: 4, measured: 3, waiting_close: 1, no_atr: 0, published: 3 },
    policies: [
      { key: "plan", entry: "plan", levels: { stop_atr: 3, tp1_atr: 5, tp2_atr: 8 }, levels_source: "trade_plan", rounded: true, max_sessions: 20, wait_atr: 0.5, summary: summary() },
      { key: "legacy", entry: "now", levels: { stop_atr: 1.5, tp1_atr: 2, tp2_atr: 3 }, levels_source: "v4", rounded: false, max_sessions: 20, summary: summary() },
      { key: "hold", entry: "now", levels: null, levels_source: null, rounded: false, max_sessions: 20, summary: summary() },
      { key: "broken", entry: "later", max_sessions: 20, summary: {} },
    ],
    trades: [
      { symbol: "AAA", signal_date: "2026-12-25", decision: "BUY", reason: "first_buy", action: "wait", close: 30, atr: 0.5,
        outcomes: { plan: { status: "closed", fill: "limit", buy: 29.75, exit: "sl", exit_date: "2026-12-30", sessions: 3, ret: -5.2, extra: "x" },
          legacy: { status: "open", fill: "market", buy: 30, sessions: 1, ret: 1.1, half_sold: true },
          unknown: { status: "open" } } },
      { symbol: "BBB", signal_date: "2026-12-28", outcomes: { plan: { status: "pending", limit: 9.9 }, hold: { status: "weird" } } },
      { signal_date: "2026-12-28", outcomes: {} },
    ],
  };
}

test("chỉ nhận khối của đúng bản, có chính sách hợp lệ", () => {
  assert.equal(parsePlanOutcomes(undefined, V5), null);
  assert.equal(parsePlanOutcomes(block(), V4), null);
  assert.equal(parsePlanOutcomes({ ...block(), policies: [] }, V5), null);
  assert.equal(parsePlanOutcomes({ ...block(), trades: null }, V5), null);
});

test("lọc trường: bỏ chính sách hỏng, kết quả lạ và trường thừa; trường thiếu thành null", () => {
  const data = parsePlanOutcomes(block(), V5);
  assert.deepEqual(data.policies.map((policy) => policy.key), ["plan", "legacy", "hold"]);
  assert.equal(data.policies[0].summary.closed_sl_pct, 100);
  assert.equal(data.policies[0].summary.enough_closed, false);
  assert.equal(data.trades.length, 2);
  const [first, second] = data.trades;
  assert.deepEqual(Object.keys(first.outcomes), ["plan", "legacy"]);
  assert.equal("extra" in first.outcomes.plan, false);
  assert.equal(first.outcomes.plan.stop, null);
  assert.equal(first.outcomes.legacy.half_sold, true);
  assert.deepEqual(Object.keys(second.outcomes), ["plan"]);
  assert.equal(second.outcomes.plan.limit, 9.9);
  assert.deepEqual(data.counts, { signals: 4, measured: 3, waiting_close: 1, no_atr: 0, published: 3 });
  assert.equal(data.definition.bars_to, "2026-12-28");
});

test("tên cách mua/bán ghép từ số của dữ liệu, không ghi cứng mức ATR", () => {
  const data = parsePlanOutcomes(block(), V5);
  const [plan, legacy, hold] = data.policies.map(policyLabel);
  assert.equal(plan.title, "Kế hoạch của bản này");
  assert.match(plan.detail, /chờ thấp hơn 0,5 ATR/);
  assert.match(plan.detail, /cắt lỗ −3 ATR, bán nửa ở \+5 ATR, nửa còn lại ở \+8 ATR/);
  assert.equal(legacy.title, "Mua ngay, 1,5 / 2 / 3 ATR (mức cũ của v4)");
  assert.equal(hold.title, "Mua ngay, giữ 20 phiên");
  const changed = parsePlanOutcomes({ ...block(), policies: [{ ...block().policies[0], levels: { stop_atr: 2.5, tp1_atr: 4, tp2_atr: 7 }, wait_atr: 0.25, max_sessions: 15 }] }, V5);
  assert.match(policyLabel(changed.policies[0]).detail, /0,25 ATR.*−2,5 ATR.*\+4 ATR.*\+7 ATR/);
  const reference = { key: "reference", entry: "now", levels: { stop_atr: 3, tp1_atr: 5, tp2_atr: 8 }, levels_source: "trade_plan", levels_of: V5, max_sessions: 20, summary: summary() };
  const v4 = parsePlanOutcomes({ ...block(V4), policies: [{ ...block().policies[1], key: "plan" }, reference] }, V4);
  assert.equal(policyLabel(v4.policies[0]).title, "Kế hoạch của bản này");
  assert.match(policyLabel(v4.policies[0]).detail, /^Mua giá đóng cửa phiên tín hiệu; .*\(mức cũ của v4\)/);
  assert.equal(policyLabel(v4.policies[1]).title, "Mua ngay, 3 / 5 / 8 ATR (mức của v5.0)");
  assert.equal(shortProfile(V5), "v5.0");
  assert.equal(viNumber(1.5), "1,5");
});

test("câu trạng thái của từng lượt", () => {
  const data = parsePlanOutcomes(block(), V5);
  assert.equal(outcomeText(data.trades[0].outcomes.plan), "Cắt lỗ");
  assert.equal(outcomeText(data.trades[0].outcomes.legacy), "Đang giữ nửa");
  assert.equal(outcomeText(data.trades[1].outcomes.plan), "Lệnh chờ chưa tới phiên");
  assert.equal(outcomeText(undefined), "—");
});
