// Tab Phân tích: gộp các dòng kết quả pipeline đã tính. Hai giao diện (chung cho v4, Gen 6 và riêng cho công thức v5)
// dùng cùng các hàm này, nên sai ở đây là sai cả hai nơi.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { outcomeOptions, sessionsPassed, trackingSpan } from "../components/desk/signal-definition.ts";
import { watchedSignal } from "../lib/display-fields.ts";
import {
  dailySignals, fiveDayReturns, matrixFactors, nearDuplicates, rankedFactors, scoreBuckets, signalCoverage, splitBuckets,
  strongestLink, tallyOutcomes,
} from "../lib/signal-results.ts";
import { readScreen } from "./screens.mjs";

const signal = (over) => ({
  symbol: "AAA", signal_date: "2026-12-01", snap_time: "15:00", decision: "BUY", score_trade: 30, ret_5d: null, mfe_pct: null, mae_pct: null,
  std_outcome: null, std3_outcome: null, ...over,
});
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 1e-9, `${actual} khác ${expected}`);

test("mỗi mã mỗi phiên giữ một dòng, là lượt chụp muộn nhất", () => {
  const rows = dailySignals([
    signal({ snap_time: "11:25", score_trade: 10 }), signal({ snap_time: "15:00", score_trade: 20 }), signal({ snap_time: "13:25", score_trade: 15 }),
    signal({ symbol: "BBB" }), signal({ signal_date: "2026-12-02" }),
  ]);
  assert.equal(rows.length, 3);
  assert.equal(rows.find((row) => row.symbol === "AAA" && row.signal_date === "2026-12-01").score_trade, 20);
});

test("đếm tín hiệu, số mã, khoảng ngày; đủ kết quả là đã biết chạm mốc nào trước", () => {
  assert.deepEqual(signalCoverage([
    signal({ std_outcome: "tp", signal_date: "2026-12-03" }), signal({ std_outcome: "open" }), signal({ symbol: "BBB", ret_5d: 1.5 }),
  ]), { n: 3, mature: 2, pending: 1, symbols: 2, from: "2026-12-01", to: "2026-12-03" });
  assert.deepEqual(signalCoverage([]), { n: 0, mature: 0, pending: 0, symbols: 0, from: undefined, to: undefined });
});

test("lời 5 phiên chỉ tính tín hiệu đã đủ 5 phiên; đứng giá không phải là có lời", () => {
  const even = fiveDayReturns([signal({ ret_5d: 4 }), signal({ ret_5d: -2 }), signal({ ret_5d: 0 }), signal({ ret_5d: "1" }), signal({})]);
  assert.equal(even.n, 4);
  near(even.mean, 0.75);
  near(even.median, 0.5);
  near(even.winRate, 50);
  assert.equal(even.mfe, null);
  const odd = fiveDayReturns([signal({ ret_5d: 3, mfe_pct: 5, mae_pct: -1 }), signal({ ret_5d: -9, mfe_pct: 1, mae_pct: -11 }), signal({ ret_5d: 1 })]);
  near(odd.median, 1);
  near(odd.mfe, 3);
  near(odd.mae, -6);
  assert.deepEqual(fiveDayReturns([signal({})]), { n: 0, mean: null, median: null, winRate: null, mfe: null, mae: null });
});

test("năm nhóm điểm đi từ thấp tới cao, không sót tín hiệu nào", () => {
  const rows = Array.from({ length: 12 }, (_, index) => signal({ score_trade: 100 - index, ret_5d: index % 2 ? 1 : -1 }));
  const buckets = scoreBuckets(rows);
  assert.deepEqual(buckets.map((bucket) => bucket.rank), [1, 2, 3, 4, 5]);
  assert.equal(buckets.reduce((sum, bucket) => sum + bucket.n, 0), 12);
  const [lowest] = scoreBuckets([signal({ score_trade: 50, ret_5d: 9 }), ...[1, 2, 3, 4].map((score) => signal({ score_trade: score, ret_5d: score }))]);
  assert.deepEqual(lowest, { rank: 1, n: 1, avgRet: 1, winRate: 100 });
  // Ba tín hiệu thì chỉ có ba nhóm, không vẽ nhóm rỗng.
  assert.equal(scoreBuckets([1, 2, 3].map((score) => signal({ score_trade: score, ret_5d: 0 }))).length, 3);
  assert.deepEqual(scoreBuckets([signal({})]), []);
});

test("đếm chạm TP, chạm SL, chưa chạm và đang chờ theo từng mốc", () => {
  const rows = [
    signal({ std3_outcome: "tp", std_outcome: "sl" }), signal({ std3_outcome: "tp", std_outcome: "open" }), signal({ std3_outcome: "sl", std_outcome: "sl" }), signal({}),
  ];
  assert.deepEqual(tallyOutcomes(rows, "std3_outcome"), { tp: 2, sl: 1, open: 0, pending: 1, n: 3 });
  assert.deepEqual(tallyOutcomes(rows, "std_outcome"), { tp: 0, sl: 2, open: 1, pending: 1, n: 3 });
});

test("chỉ báo xếp theo độ mạnh, không kể dấu, lọc được theo nhóm", () => {
  const corr = [
    { factor: "a", grp: "signal", n: 50, corr_ret5: 0.05, corr_win: -0.3 }, { factor: "b", grp: "flow", n: 40, corr_ret5: "-0.4", corr_win: 0.1 },
    { factor: "c", grp: "signal", n: 60, corr_ret5: null, corr_win: 0.2 },
  ];
  assert.deepEqual(rankedFactors(corr, "corr_win", "all").map((row) => row.factor), ["a", "c", "b"]);
  assert.deepEqual(rankedFactors(corr, "corr_ret5", "all").map((row) => row.value), [-0.4, 0.05]);
  assert.deepEqual(rankedFactors(corr, "corr_win", "signal").map((row) => row.factor), ["a", "c"]);
  assert.equal(strongestLink(corr, "corr_ret5"), 0.4);
  assert.equal(strongestLink([corr[1]], "corr_win"), 0.2, "hệ số yếu không được phóng to thành thanh dài hết khung");
  assert.deepEqual(matrixFactors(corr, "all"), ["b", "a", "c"]);
  assert.deepEqual(matrixFactors(corr, "signal"), ["a", "c"]);
});

test("nhóm tách: chất lượng từ cao xuống thấp, thị trường từ nhiều tới ít; cặp trùng nhau từ 0,9", () => {
  const row = (dim, bucket, n) => ({ dim, bucket, factor: "a", grp: "signal", n, corr_ret5: 0, corr_win: 0 });
  const split = [row("confidence", "LOW", 9), row("confidence", "HIGH", 3), row("confidence", "HIGH", 7), row("regime", "UP", 5), row("regime", "DOWN", 80)];
  assert.deepEqual(splitBuckets(split, "confidence"), [{ bucket: "HIGH", n: 7 }, { bucket: "LOW", n: 9 }]);
  assert.deepEqual(splitBuckets(split, "regime"), [{ bucket: "DOWN", n: 80 }, { bucket: "UP", n: 5 }]);
  const pairs = [{ fa: "a", fb: "b", n: 9, corr: 0.89 }, { fa: "a", fb: "c", n: 9, corr: -0.95 }, { fa: "b", fb: "c", n: 9, corr: "0.99" }, { fa: "c", fb: "d", n: 9, corr: null }];
  assert.deepEqual(nearDuplicates(pairs).map((pair) => pair.value), [0.99, -0.95]);
});

test("dòng đang chờ mang theo giá của kế hoạch mua, dòng đã có kết quả thì không", () => {
  const prices = { own_entry: 27.2, own_stop: 23.7, own_tp1: 33, own_tp2: 36.5 };
  const { own_entry, own_stop, own_tp1, own_tp2 } = watchedSignal({ ...signal({}), ...prices });
  assert.deepEqual({ own_entry, own_stop, own_tp1, own_tp2 }, prices);
  assert.ok(!("own_entry" in watchedSignal({ ...signal({ std_outcome: "tp" }), ...prices })));
});

test("cách đo lấy từ file của pipeline; file cũ không ghi thì dùng mốc quen thuộc", () => {
  assert.equal(trackingSpan({ mature_bars: 12 }), 12);
  assert.equal(trackingSpan(undefined), 10);
  assert.equal(trackingSpan({ mature_bars: "nhiều" }), 10);
  assert.deepEqual(outcomeOptions(undefined).map((option) => option.label), ["+3% / −3%", "+6% / −4%"]);
  assert.deepEqual(outcomeOptions({ std3: { tp_pct: 2.5, sl_pct: 3 }, std: { tp_pct: 8, sl_pct: 5 } }), [
    { key: "std3_outcome", label: "+2,5% / −3%" }, { key: "std_outcome", label: "+8% / −5%" },
  ]);
});

test("số phiên đã qua: phiên mới nhất chỉ tính khi đã đóng cửa, và dừng ở mức đủ", () => {
  const history = ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-24"].map((signal_date) => ({ signal_date }));
  const latest = (snap_time) => [{ signal_date: "2026-12-24", snap_time }];
  const dates = ["2026-12-21", "2026-12-24"];
  assert.deepEqual(sessionsPassed(dates, history, latest("14:45"), 10), { "2026-12-21": 3, "2026-12-24": 0 });
  assert.deepEqual(sessionsPassed(dates, history, latest("11:25"), 10), { "2026-12-21": 2, "2026-12-24": 0 });
  assert.deepEqual(sessionsPassed(dates, history, latest(null), 10), { "2026-12-21": 2, "2026-12-24": 0 });
  assert.deepEqual(sessionsPassed(dates, history, latest("15:00"), 2), { "2026-12-21": 2, "2026-12-24": 0 });
});

test("số liệu thật: đếm lại từ các dòng ra đúng số pipeline ghi, ở mọi bản", () => {
  for (const version of readScreen("ssi/current/metadata.json").scoring_versions) {
    const { counts, results } = readScreen(`ssi/current/analysis/${version}.json`);
    const { n, mature } = signalCoverage(dailySignals(results));
    assert.equal(n, counts.published, version);
    // File cắt bớt tín hiệu cũ khi quá dài, lúc đó số đủ kết quả tính lại sẽ ít hơn.
    if (counts.published === counts.signals) assert.equal(mature, counts.matured, version);
  }
});
