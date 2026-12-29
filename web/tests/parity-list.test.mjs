// ADR-072: web và bước đo Python cùng đọc một danh sách số được so giữa Gen 6 và SSI. Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { ssiGen6View } from "../lib/data-source/gen6-equivalent.ts";
import { compareRows, parseParityList, parseParityScope, sameValue } from "../lib/parity-list.ts";

const raw = JSON.parse(readFileSync(new URL("../../config/gen6_ssi_parity.json", import.meta.url), "utf8"));
const list = parseParityList(raw);
const listed = list.groups.flatMap((group) => group.fields);
const numbers = list.numbers.flatMap((set) => set.fields);
const edited = (change) => { const value = structuredClone(raw); change(value); return value; };

const definitions = { insider: "window_90d", depth_wall: "trade_tape", trade_extras: "v4", fund_core: "six_ratio", growth_core: "all_sectors" };
/** Hai dòng khớp nhau ở mọi mục, đúng hình dạng mà lớp dữ liệu của web trả về cho bảng Hôm nay. */
function rows(decision = "BUY") {
  const same = Object.fromEntries(numbers.map((name) => [name, 10]));
  const signals = Object.fromEntries(list.signals.map((name) => [`s_${name}`, 10]));
  const top = { symbol: "FPT", decision, score_trade: 30, confidence: 80, n_aligned: 4, ff_score: 10, fundamental_score: 10 };
  const { ff_score, fundamental_score, ...detail } = same;
  assert.equal(ff_score + fundamental_score, 20);
  const breakdown = () => ({ ...detail, ...signals, score_trade: 30, score_hold: 20, signal_definitions: { ...definitions } });
  return [{ ...top, breakdown: breakdown() }, { ...top, breakdown: breakdown() }];
}
const compare = (gen6, ssi) => compareRows(list, gen6, ssi, ssiGen6View(ssi, gen6));

test("đọc đúng danh sách của pipeline: đủ nhóm, có nhãn tiếng Việt, không mục nào ghi hai lần", () => {
  assert.deepEqual(list.groups.slice(0, 2).map((group) => group.id), ["signals", "scores"]);
  assert.deepEqual(list.groups[1].fields, ["score_trade", "score_hold", "decision", "confidence", "n_aligned"]);
  for (const group of list.groups) assert.ok(group.label && group.includes && group.fields.length, group.id);
  const all = [...listed, ...list.notCompared.flatMap((item) => item.fields)];
  assert.equal(new Set(all).size, all.length);
  assert.equal(list.toleranceByField.adx, 0.01);
});

test("danh sách sai hình dạng thì báo lỗi, không âm thầm so ít đi", () => {
  for (const change of [
    (value) => { value.schema_version = 2; },
    (value) => { delete value.tolerance; },
    (value) => { value.groups = value.groups.filter((group) => group.id !== "signals"); },
    (value) => { value.groups[4].sets[0].fields = "rsi_14"; },
    (value) => { value.groups[4].sets[0].when = 1; },
    (value) => { delete value.groups[4].label; },
    (value) => { value.not_compared[0].fields = [null]; },
  ]) assert.throws(() => parseParityList(edited(change)), /không đúng định dạng/);
  for (const value of [null, [], "x", {}]) assert.throws(() => parseParityList(value), /không đúng định dạng/);
});

test("hai dòng khớp nhau thì so đủ mọi mục và không báo gì", () => {
  const result = compare(...rows());
  assert.deepEqual([result.signals, result.scores, result.decision, result.numbers], [[], [], false, []]);
  assert.deepEqual([...result.compared].sort(), [...listed].sort());
});

test("sửa sai bất kỳ mục nào cũng bị báo đúng tên mục đó", () => {
  for (const name of numbers) {
    const [gen6, ssi] = rows();
    if (name in ssi.breakdown) ssi.breakdown[name] = 10.5; else ssi[name] = 10.5;
    assert.deepEqual(compare(gen6, ssi).numbers, [name], name);
  }
  for (const name of list.signals) {
    const [gen6, ssi] = rows();
    ssi.breakdown[`s_${name}`] = 0;
    assert.deepEqual(compare(gen6, ssi).signals, [name], name);
  }
  const [gen6, ssi] = rows();
  Object.assign(ssi, { decision: "SELL", score_trade: 1, confidence: 1, n_aligned: 1 });
  ssi.breakdown.score_hold = 1;
  const result = compare(gen6, ssi);
  assert.deepEqual([result.scores, result.decision, result.numbers], [["score_trade", "score_hold"], true, ["confidence", "n_aligned"]]);
});

test("số chỉ một bên có là lệch; cả hai bên trống là bằng nhau", () => {
  const [gen6, ssi] = rows();
  ssi.breakdown.ema200 = null;
  assert.deepEqual(compare(gen6, ssi).numbers, ["ema200"]);
  delete gen6.breakdown.ema200;
  assert.deepEqual(compare(gen6, ssi).numbers, []);
});

test("bảng Mua: mục một bên không mang thì bỏ qua, mục cả hai cùng mang vẫn so", () => {
  const [gen6, ssi] = rows();
  delete gen6.breakdown.previous_close;
  delete ssi.fundamental_score;
  Object.assign(ssi.breakdown, { ema20: 10.5, ema50: null });
  const board = compareRows(list, gen6, ssi, ssiGen6View(ssi, gen6), { carriedByBoth: true });
  assert.deepEqual(board.numbers, ["ema20", "ema50"]);
  assert.deepEqual(compare(gen6, ssi).numbers.sort(), ["ema20", "ema50", "fundamental_score", "previous_close"]);
});

test("kế hoạch mua chỉ so ở mã MUA; số của một định nghĩa chỉ so khi hai bên cùng khai báo định nghĩa đó", () => {
  const [gen6, ssi] = rows("NEUTRAL");
  for (const name of ["entry", "stop", "tp1", "tp2"]) delete gen6.breakdown[name];
  const neutral = compare(gen6, ssi);
  assert.deepEqual(neutral.numbers, []);
  assert.ok(!neutral.compared.includes("tp2"));

  const [other, same] = rows();
  other.breakdown.signal_definitions.fund_core = "another";
  Object.assign(other.breakdown, { pe_ttm: 99, depth_tape_status: "x", growth_period: "x" });
  assert.deepEqual(compare(other, same).numbers, ["growth_period"], "chỉ định nghĩa tăng trưởng còn chung");
});

test("ADX chênh vì cách khởi động phép làm mượt là làm tròn, chênh thấy được trên web là lệch", () => {
  const [gen6, ssi] = rows();
  Object.assign(gen6.breakdown, { adx: 51.26849119025518, supertrend: 51.26849119025518 });
  Object.assign(ssi.breakdown, { adx: 51.26849347668748, supertrend: 51.26849119025518 });
  assert.deepEqual(compare(gen6, ssi).numbers, []);
  ssi.breakdown.adx = 51.29;
  assert.deepEqual(compare(gen6, ssi).numbers, ["adx"]);
  assert.ok(!sameValue(51.26849119, 51.26849348, list.tolerance));
});

test("phạm vi của lần đo gần nhất: đọc được khi có, bỏ qua khi sổ chưa ghi", () => {
  const scope = {
    market_signal_date: "2026-12-29", cadence: "daily", failure_count: 0, fields: 165, pairs: 55508, by_group: { signals: 17 },
    empty_fields: ["depth_bid_price"], skipped_fields: [], unlisted_fields: [], unpaired_ssi_profiles: ["ssi-v5.0-shadow-independent"],
  };
  const parsed = parseParityScope(scope);
  assert.deepEqual([parsed.fields, parsed.pairs, parsed.by_group, parsed.empty_fields], [165, 55508, { signals: 17 }, ["depth_bid_price"]]);
  assert.deepEqual(parsed.unpaired_ssi_profiles, ["ssi-v5.0-shadow-independent"]);
  for (const missing of [undefined, null, {}, { fields: 165 }, []]) assert.equal(parseParityScope(missing), null);
});
