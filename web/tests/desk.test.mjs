// ADR-067: giao diện "Bàn giao dịch" của công thức v5. Kiểm phần đổi số thành hình và chữ: khung xem, toạ độ, nhãn giá,
// thước điểm, cách viết số. Số điểm từng nhóm phải lấy đúng từ dòng dữ liệu của pipeline.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { chartGeometry, everyLayer, moved, visibleRange, zoomed } from "../components/desk/chart-geometry.ts";
import { contributionBars, reachScale, scoreBar, scoreStrip, sideOf, twoWayBar } from "../components/desk/scales.ts";
import {
  capital, countWord, dateRange, localText, dayMonth, decimal, measureValue, percent, pointTone, searchable, sessionText, signed, signTone, toNumber,
} from "../components/desk/text.ts";
import { buyVotes, CALL_FILTERS, isThin, sortToday } from "../components/desk/today-rows.ts";
import { buyBreakdown } from "../lib/display-fields.ts";
import { formulaOfGroups } from "../lib/interpret.ts";
import { flatSsiFields } from "../lib/ssi-flat-row.ts";
import { readScreen } from "./screens.mjs";

// ── Viết số ──

test("số viết kiểu Việt Nam, dấu trừ thật, không có số thì gạch ngang", () => {
  assert.equal(decimal(31.8), "31,80");
  assert.equal(decimal(-3.456, 1), "−3,5");
  assert.equal(decimal(1234.5, 1), "1.234,5");
  assert.equal(decimal(null), "—");
  assert.equal(decimal(NaN), "—");
  assert.equal(signed(20.25), "+20,25");
  assert.equal(signed(-1.07), "−1,07");
  assert.equal(percent(18.396), "+18,4%");
  assert.equal(percent(undefined), "—");
});

test("làm tròn ra 0 thì không có dấu", () => {
  for (const value of [0, 0.001, -0.001, -0]) {
    assert.equal(signed(value), "0,00");
    assert.equal(decimal(value), "0,00");
    assert.equal(percent(value), "0,0%");
  }
});

test("câu của phần diễn giải đổi sang dấu phẩy, dấu trừ thật và ngày kiểu Việt Nam, chữ giữ nguyên", () => {
  assert.equal(localText("P/E 7.86 (ngành 9.1), dòng tiền -463.84 tỷ"), "P/E 7,86 (ngành 9,1), dòng tiền −463,84 tỷ");
  assert.equal(localText("~-0.5% tới 2026-12-25 (kỳ 2026-Q3)"), "~−0,5% tới 25/12/2026 (kỳ 2026-Q3)");
  assert.equal(localText("Bán cổ phiếu."), "Bán cổ phiếu.");
});

test("ngày, giờ chụp giá của phiên, tìm không dấu, số dạng chữ, màu theo dấu", () => {
  assert.equal(dayMonth("2026-12-05"), "05/12");
  const rows = [
    { signal_date: "2026-12-25", snap_time: "14:30" }, { signal_date: "2026-12-25", snap_time: "15:00" },
    { signal_date: "2026-12-25", snap_time: "" }, { signal_date: "2026-12-24", snap_time: "23:00" },
  ];
  assert.equal(sessionText(rows, "2026-12-25"), "Phiên 25/12, giá lúc 15:00");
  assert.equal(sessionText([], "2026-12-25"), "Phiên 25/12");
  assert.equal(searchable(" Ngân hàng Quân Đội "), "ngan hang quan doi");
  assert.deepEqual(["", null, "abc", "4.2", 0].map(toNumber), [null, null, null, 4.2, 0]);
  assert.deepEqual([1.2, -0.1, 0, null].map(signTone), ["up", "down", "flat", "flat"]);
});

test("màu của số điểm theo đúng con số hiện ra: làm tròn thành 0,00 thì để xám", () => {
  assert.deepEqual([1.54, 0.005, 0.0011, 0, -0.0044, -0.006, -4, null].map(pointTone), ["up", "up", "flat", "flat", "flat", "down", "down", "flat"]);
  for (const points of [0.0011, -0.0044, 0]) assert.equal(signed(points), "0,00");
});

test("số đo của chỉ báo: dấu phẩy thập phân, đơn vị liền sau số, dấu cộng chỉ khi số có chiều", () => {
  assert.equal(measureValue({ name: "P/B", value: 1.18 }), "1,18");
  assert.equal(measureValue({ name: "Giá so với đường", value: 5.173, unit: "%", sign: true }), "+5,17%");
  assert.equal(measureValue({ name: "Giá so với đường", value: -9.392, unit: "%", sign: true }), "−9,39%");
  assert.equal(measureValue({ name: "Thu tiền sau", value: 1342.9, digits: 0, unit: " ngày" }), "1.343 ngày");
  assert.equal(measureValue({ name: "Squeeze", value: "đang nén" }), "đang nén");
});

test("khoảng ngày viết gọn khi cùng năm, số đếm nhỏ viết bằng chữ", () => {
  assert.equal(dateRange("2026-11-27", "2026-12-25"), "27/11 đến 25/12/2026");
  assert.equal(dateRange("2026-12-30", "2027-01-04"), "30/12/2026 đến 04/01/2027");
  assert.equal(dateRange("2026-12-25", "2026-12-25"), "25/12/2026");
  assert.deepEqual([1, 4, 10, 12].map(countWord), ["một", "bốn", "mười", "12"]);
  assert.equal(capital(countWord(4)), "Bốn");
});

// ── Bảng Hôm nay ──

test("bảng Hôm nay: sắp theo bản đang xem, số thiếu xuống cuối, bằng nhau thì theo điểm rồi tên mã", () => {
  const row = (symbol, over = {}) => ({ symbol, company: null, price: 10, changePct: 0, traded: 50, calls: [{ score: 20, decision: "BUY" }], detail: null, ...over });
  const rows = [
    row("CCC", { price: null }), row("BBB"), row("AAA"), row("DDD", { price: 30, changePct: -4, calls: [{ score: 9, decision: "NEUTRAL" }, { score: 80, decision: "STRONG BUY" }, null] }),
    row("EEE", { calls: [null, { score: 50, decision: "BUY" }, { score: 50, decision: "BUY" }], changePct: null }),
  ];
  const order = (key) => sortToday(rows, key).map((item) => item.symbol).join(" ");
  assert.equal(order("score"), "AAA BBB CCC DDD EEE", "bản đang xem không chấm mã nào thì mã đó xuống cuối");
  assert.equal(order("votes"), "EEE AAA BBB CCC DDD");
  assert.equal(order("price-high"), "DDD AAA BBB EEE CCC");
  assert.equal(order("price-low"), "AAA BBB EEE DDD CCC");
  assert.equal(order("fall"), "DDD AAA BBB CCC EEE");
  assert.deepEqual(rows.map((item) => item.symbol), ["CCC", "BBB", "AAA", "DDD", "EEE"], "không đổi thứ tự mảng gốc");
  assert.deepEqual(rows.map(buyVotes), [1, 1, 1, 1, 2]);
});

test("lọc khuyến nghị và mã mỏng; mã chưa có số thanh khoản không bị coi là mỏng", () => {
  const calls = ["STRONG BUY", "BUY", "NEUTRAL", "SELL", null];
  const kept = Object.fromEntries(CALL_FILTERS.map(({ key, match }) => [key, calls.filter(match).length]));
  assert.deepEqual(kept, { both: 2, strong: 1, buy: 1, all: 5 });
  assert.deepEqual([{ traded: 4.9 }, { traded: 5 }, { traded: null }].map((row) => isThin(row, 5)), [true, false, false]);
});

// ── Thước điểm ──

test("thanh góp điểm: chung một mốc 0, dài theo số điểm, không tràn khung", () => {
  const { zero, bars } = contributionBars([20.25, 9.89, 0, null, -3.7]);
  assert.ok(Math.abs(bars[0].left - zero) < 0.02 && Math.abs(bars[0].left + bars[0].width - 100) < 0.02, "nhóm góp nhiều nhất chạm mép phải");
  assert.ok(Math.abs(bars[4].left) < 0.02 && Math.abs(bars[4].left + bars[4].width - zero) < 0.02, "nhóm trừ nhiều nhất chạm mép trái");
  assert.ok(Math.abs(bars[1].width / bars[0].width - 9.89 / 20.25) < 0.001);
  assert.deepEqual([bars[2].width, bars[3].width], [0, 0]);
  const oneSided = contributionBars([5, 1]);
  assert.ok(oneSided.zero > 20, "không có nhóm trừ điểm: mốc 0 vẫn cách mép trái");
  assert.deepEqual(contributionBars([]).bars, []);
});

test("thước điểm của lượt: đúng thứ tự, đếm đủ ba phía, nhãn không đè nhau", () => {
  const marks = [["STRONG SELL", -58], ["SELL", -30], ["NEUTRAL", 0], ["NEUTRAL", 10], ["BUY", 26], ["STRONG BUY", 53]]
    .map(([decision, score]) => ({ score, side: sideOf(decision) }));
  const { at, sides } = scoreStrip(marks);
  assert.ok(at(-58) > 0 && at(53) < 100 && at(-58) < at(0) && at(0) < at(53));
  assert.deepEqual(sides.map(({ side, count }) => [side, count]), [["sell", 2], ["neutral", 2], ["buy", 2]]);
  const crowded = scoreStrip([50, 51, 52].map((score, index) => ({ score, side: ["sell", "neutral", "buy"][index] })).concat({ score: -60, side: "sell" }));
  const places = crowded.sides.map((side) => side.at);
  for (let i = 1; i < places.length; i++) assert.ok(places[i] - places[i - 1] >= 21.99, String(places));
  assert.ok(places.at(-1) <= 92.01 && places[0] >= 7.99);
  assert.deepEqual(scoreStrip([]).sides, []);
  assert.deepEqual(scoreStrip([{ score: 5, side: "buy" }]).sides.map(({ count }) => count), [1]);
  assert.equal(sideOf(null), "neutral");
});

test("thanh hai phía: mốc 0 ở giữa, âm sang trái, vượt thước thì dừng ở mép", () => {
  assert.deepEqual(twoWayBar(0.1, 0.2), { left: 50, width: 25 });
  assert.deepEqual(twoWayBar(-0.1, 0.2), { left: 25, width: 25 });
  assert.deepEqual(twoWayBar(-9, 0.2), { left: 0, width: 50 });
  assert.deepEqual(twoWayBar(0, 0.2), { left: 50, width: 0 });
  assert.equal(scoreBar(null), null);
  assert.deepEqual(scoreBar(65), { left: 50, width: 50 });
});

test("thước lời lỗ: hai đầu giữ chỗ cho nhãn, mốc 0 luôn nằm trong thước", () => {
  const at = reachScale([-5.81, -1.34, -1.08, 3.98]);
  assert.deepEqual([at(-5.81), at(3.98)], [4.75, 86.35]);
  assert.ok(at(-1.34) < at(-1.08) && at(-1.08) < at(0) && at(0) < at(3.98));
  assert.equal(reachScale([1, 2])(0), 4.75, "mọi mức đều lời: mốc 0 ở mép trái");
  assert.equal(reachScale([-2, -1])(0), 86.35, "mọi mức đều lỗ: mốc 0 ở mép phải");
  assert.equal(reachScale([0])(0), 4.75);
});

// ── Chart ──

const SIMPLE = { range52: true, fit20: true, plan: true, entry: true, squeeze: false, stLine: false, pct: false };
const ALL = everyLayer(true);

/** 400 phiên giá lượn quanh 30, ngày thật để có đầu tháng. */
const bars = Array.from({ length: 400 }, (_, index) => {
  const date = new Date(Date.UTC(2025, 5, 2) + index * 86_400_000).toISOString().slice(0, 10);
  const open = 30 + 4 * Math.sin(index / 25), close = open + (index % 2 ? 0.4 : -0.4);
  return { date, open, close, high: Math.max(open, close) + 0.3, low: Math.min(open, close) - 0.3 };
});
const shapes = {
  supertrend: bars.map((_, index) => (index < 10 ? { value: null, dir: null } : { value: 27, dir: index % 40 < 20 ? "up" : "down" })),
  squeeze: bars.map((_, index) => index >= 390 && index < 395),
  fit: { from: 380, first: 30, last: 31 },
};
const last = bars.at(-1).close;
const levels = { entry: last, stop: last * 0.9, tp1: last * 1.1, tp2: last * 1.2, signalDate: bars.at(-1).date, high52w: 34, low52w: 26 };
const draw = (options = {}) => chartGeometry({
  bars, levels, markers: [], shapes, range: visibleRange({ count: 252, back: 0 }, bars.length), layers: SIMPLE, height: 380, ...options,
});
const count = (path, letter) => path.split(letter).length - 1;

test("khung xem: chọn số phiên, phóng quanh con trỏ, kéo về trước, không ra ngoài dữ liệu", () => {
  assert.deepEqual(visibleRange({ count: 252, back: 0 }, 400), { start: 148, end: 400, count: 252 });
  assert.deepEqual(visibleRange({ count: 252, back: 0 }, 90), { start: 0, end: 90, count: 90 });
  assert.deepEqual(visibleRange({ count: 1, back: 9999 }, 400), { start: 0, end: 5, count: 5 });
  assert.deepEqual(visibleRange({ count: 20, back: 0 }, 1), { start: 0, end: 1, count: 1 });

  const view = { count: 100, back: 100 }, before = visibleRange(view, 400);
  const middle = visibleRange(zoomed(view, 400, 0.5, 0.5), 400);
  assert.equal(middle.count, 50);
  assert.ok(Math.abs((middle.start + middle.end) / 2 - (before.start + before.end) / 2) <= 1, "phiên dưới con trỏ đứng yên");
  assert.equal(visibleRange(zoomed({ count: 252, back: 0 }, 400, 0.75), 400).end, 400, "nút phóng giữ phiên mới nhất");
  assert.equal(visibleRange(zoomed(view, 400, 1000), 400).count, 400);

  assert.deepEqual(visibleRange(moved({ count: 100, back: 0 }, 400, 30), 400), { start: 270, end: 370, count: 100 });
  assert.equal(moved({ count: 100, back: 10 }, 400, -50).back, 0);
  assert.equal(moved({ count: 100, back: 0 }, 400, 9999).back, 300);
});

test("mỗi phiên một nến, xanh khi đóng cửa không thấp hơn mở cửa, và mọi mức giá nằm trong khung", () => {
  const { candles, ticks, days, tags, ladder, range52 } = draw();
  assert.equal(count(candles.up.wicks, "M") + count(candles.down.wicks, "M"), 252);
  assert.equal(count(candles.up.bodies, "Z"), bars.slice(148).filter((bar) => bar.close >= bar.open).length);
  for (const { y } of [...ticks, ...tags, ...range52]) assert.ok(y >= 14 && y <= 356, String(y));
  assert.ok(ticks.length >= 3 && ticks.length <= 9);
  assert.match(days[0].text, /^T\d+\/2[56]$/);
  assert.deepEqual(tags.map(({ key }) => key), ["tp2", "tp1", "stop", "entry"], "giá đang bằng giá mua thì không thêm nhãn giá");
  assert.ok(ladder.second < ladder.first && ladder.first < ladder.entry && ladder.entry < ladder.stop);
  const change = Object.fromEntries(tags.map(({ key, change }) => [key, change == null ? null : Math.round(change)]));
  assert.deepEqual(change, { tp2: 20, tp1: 10, stop: -10, entry: null });
});

test("nhãn giá không đè nhau và nằm trong khung, kể cả khi bật mọi lớp", () => {
  for (const away of [0, 0.02, -0.02]) {
    const { tags } = draw({ layers: ALL, levels: { ...levels, entry: last * (1 + away) } });
    assert.ok(tags.length >= 8);
    const places = tags.map(({ at }) => at).sort((a, b) => a - b);
    for (let i = 1; i < places.length; i++) assert.ok(places[i] - places[i - 1] >= 24.99, String(places));
    assert.ok(places[0] >= 10.99 && places.at(-1) <= 369.01, String(places));
  }
});

test("ô Chọn tất cả bật hay tắt đủ mọi lớp; tắt hết thì mọi hình biến mất, giá đang xem hiện lại", () => {
  for (const on of [true, false]) assert.deepEqual(everyLayer(on), Object.fromEntries(Object.keys(SIMPLE).map((layer) => [layer, on])));
  const none = draw({ layers: everyLayer(false) });
  assert.deepEqual(none.tags.map(({ key }) => key), ["price"]);
  assert.deepEqual([none.ladder, none.range52, none.squeeze, none.fit, none.supertrend], [null, [], "", "", { up: "", down: "" }]);
  const all = draw({ layers: ALL });
  assert.equal(count(all.squeeze, "Z"), 1, "các phiên nén liền nhau là một dải");
  assert.ok(all.fit && all.supertrend.up && all.supertrend.down);
});

test("tên đường 52 tuần tránh vạch giá và nến: phía ngoài, phía trong, kẹt cả hai thì ngay trên đường", () => {
  const LOW = 40;
  /** 100 phiên, giá đóng cửa theo `close`, một bóng nến xuống 38 ở cuối để trục giá đứng yên. Vạch giá đặt cách đường đáy đúng số px cần thử, dương là phía dưới. */
  const away = (close, plan = {}, line = { high52w: null, low52w: LOW }) => {
    const series = bars.slice(0, 100).map(({ date }, index) => (
      { date, open: close(index), close: close(index), high: close(index) + 0.4, low: index === 98 ? 38 : close(index) - 0.4 }
    ));
    const scene = (levels) => chartGeometry({
      bars: series, levels: { ...line, ...levels }, markers: [], shapes: { supertrend: [], squeeze: [], fit: null },
      range: { start: 0, end: 100, count: 100 }, layers: SIMPLE, height: 380,
    });
    const [first, second] = scene({}).ticks, unit = (first.y - second.y) / (second.price - first.price);
    const levels = Object.fromEntries(Object.entries(plan).map(([key, px]) => [key, LOW - px / unit]));
    const [{ y, nameX, nameY }] = scene(levels).range52;
    return [nameX, Math.round(nameY - y)];
  };
  const high = () => 50, near = (index) => (index < 90 ? LOW + 0.7 : 50);
  assert.deepEqual(away(high), [0, 10], "không vướng gì: phía ngoài, tức dưới đường đáy");
  assert.deepEqual(away(high, { stop: 18 }), [0, 10], "vạch cắt lỗ đủ xa chữ");
  assert.deepEqual(away(high, { stop: 11 }), [0, -10], "cắt lỗ chạy qua chữ: sang phía trên đường");
  assert.deepEqual(away(high, { stop: 11, entry: -8 }), [0, 0], "giá mua chắn nốt phía trên: ghi ngay trên đường");
  assert.deepEqual(away(near, { stop: 11 }), [0, 0], "phía trên toàn nến: ghi ngay trên đường");
  assert.deepEqual(away((index) => (index < 14 ? LOW - 0.4 : 50)), [15, 10], "nến cũ nằm dưới đường ở mép trái: dời sang phải");
  const thin = (index) => index >= 95 || (index >= 40 && index < 85 && index % 3);
  assert.deepEqual(away((index) => (thin(index) ? 50 : LOW - 0.4), { entry: -8 }), [40, 10], "nến khắp nơi: chỗ đè lên ít nến nhất");
  assert.deepEqual(away(high, {}, { high52w: 51, low52w: null }), [0, -10], "đường đỉnh: phía ngoài là phía trên");
});

test("đường 52 tuần nằm ngoài khung giá: kế hoạch mua không vẽ, nhóm vị trí thì nới trục hoặc ghi tên ở mép phía đó", () => {
  const range = visibleRange({ count: 20, back: 0 }, bars.length), none = { entry: null, stop: null, tp1: null, tp2: null };
  const lines = (levels, options) => { const { range52, scale } = draw({ range, levels: { ...none, ...levels }, ...options }); return { scale, lines: range52.map(({ name, beyond, y, nameY }) => [name, beyond, y, nameY]) }; };
  const { scale: { low, high, top, bottom } } = lines({}), tall = high - low, near = { high52w: high + tall * 0.4, low52w: low + tall * 0.1 }, far = { high52w: high + tall * 5, low52w: low + tall * 0.1 };
  assert.deepEqual(lines(near).lines.map(([name]) => name), ["Đáy 52 tuần"]);
  assert.deepEqual(lines(near).scale.high, high, "kế hoạch mua giữ nguyên trục");
  const wide = lines(near, { keep52: true });
  assert.ok(wide.scale.high > near.high52w && wide.lines.every(([, beyond]) => !beyond) && wide.lines.length === 2, "đủ chỗ thì nới trục cho thấy cả hai đường");
  assert.deepEqual(lines(far, { keep52: true }).lines[0], ["Đỉnh 52 tuần", "up", top, top + 10], "xa quá thì nến giữ cỡ, tên đứng ở mép trên");
  const above = lines({ high52w: high + tall * 9, low52w: high + tall * 5 }, { keep52: true }).lines, below = lines({ high52w: low - tall * 5, low52w: low - tall * 9 }, { keep52: true }).lines;
  assert.deepEqual([above, below].map((pair) => pair.map(([, beyond, , nameY]) => [beyond, nameY])), [[["up", top + 10], ["up", top + 25]], [["down", bottom - 25], ["down", bottom - 10]]], "hai đường cùng một phía thì mỗi tên một hàng");
});

test("mức chốt lời quá xa thì không kéo giãn trục làm bẹp nến", () => {
  const far = draw({ levels: { ...levels, tp2: last * 5 } });
  assert.ok(!far.tags.some(({ key }) => key === "tp2"));
  assert.equal(far.ladder, null);
});

test("dấu báo BUY chỉ vẽ ở phiên đang xem; chuỗi ngắn, giá đứng yên và thiếu mức giá không làm hỏng chart", () => {
  const markers = [bars[10], bars[399]].map(({ date, close }) => ({ date, price: close, strong: false }));
  const { signals } = draw({ markers });
  assert.deepEqual(signals.map(({ marker }) => marker.date), [bars[399].date]);
  assert.ok(signals[0].x > 99 && signals[0].x < 100);

  const flat = [{ date: "2026-12-25", open: 10, high: 10, low: 10, close: 10 }];
  const empty = { entry: null, stop: null, tp1: null, tp2: null, signalDate: "2026-12-25" };
  const one = chartGeometry({
    bars: flat, levels: empty, markers: [], shapes: { supertrend: [{ value: null, dir: null }], squeeze: [false], fit: null },
    range: visibleRange({ count: 20, back: 0 }, 1), layers: ALL, height: 380,
  });
  JSON.stringify(one, (key, value) => {
    if (typeof value === "number") assert.ok(Number.isFinite(value), key);
    if (typeof value === "string") assert.ok(!/NaN|Infinity/.test(value), `${key}: ${value}`);
    return value;
  });
  assert.deepEqual(one.tags.map(({ key }) => key), ["price"]);
});

// ── Số của pipeline ──

test("số điểm từng nhóm gửi xuống tab Mua cộng lại đúng bằng điểm của mã", () => {
  const bundle = readScreen("ssi/current/dashboard.json");
  const rows = Object.values(bundle.versions).flatMap(({ latest }) => latest).filter((row) => formulaOfGroups(Object.keys(row.factors)) === "v5");
  assert.ok(rows.length >= 80, "không thấy bản nào chấm theo công thức v5");
  for (const row of rows) {
    const sent = buyBreakdown({ ...row, ...row.indicator_evidence, ...flatSsiFields(row) });
    const points = Object.keys(row.factors).map((group) => {
      if (row.factors[group] != null) assert.equal(typeof sent[`points_${group}`], "number", `${row.symbol} thiếu điểm nhóm ${group}`);
      return sent[`points_${group}`] ?? 0;
    });
    assert.ok(Math.abs(points.reduce((sum, value) => sum + value, 0) - row.score_trade) <= 0.005 * points.length + 0.005, row.symbol);
  }
});
