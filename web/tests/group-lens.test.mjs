// ADR-077: chọn một nhóm điểm của công thức v5 thì chart chỉ vẽ thứ nhóm đó đo, cạnh mức giữa. Kiểm trên dòng dữ liệu và nến
// thật của mọi mã: mức giữa đúng là chỗ điểm đổi dấu, hình dựng lại từ nến khớp số của pipeline, nhãn không đè nhau.
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { chartGeometry, visibleRange } from "../components/desk/chart-geometry.ts";
import { lensOf, middleOf, POSITION_STEPS } from "../components/desk/group-lens.ts";
import { lensGeometry, roomOf } from "../components/desk/lens-geometry.ts";
import { adxSeries, choppinessSeries, fitLine, squeezeSessions } from "../lib/chart-shapes.ts";
import { buyBreakdown } from "../lib/display-fields.ts";
import { factorGroupViews, formulaOfGroups } from "../lib/interpret.ts";
import { flatSsiFields } from "../lib/ssi-flat-row.ts";
import { readScreen } from "./screens.mjs";

const latest = Object.values(readScreen("ssi/current/dashboard.json").versions).map((version) => version.latest)
  .find((rows) => formulaOfGroups(Object.keys(rows[0].factors)) === "v5");
const definitions = latest[0].signal_definitions;
const peers = latest.map(({ symbol, indicator_evidence: { quality_peer_group: group, quality_peer_rank: rank } }) => ({ symbol, group, rank }))
  .filter(({ rank }) => rank != null);

/** Mọi thứ tab Mua có để vẽ một mã: dòng dữ liệu đã lọc như khi gửi xuống trình duyệt, nến và hai đường dựng lại. */
const stocks = latest.map((raw) => {
  const full = { ...raw, ...raw.indicator_evidence, ...flatSsiFields(raw) }, { symbol, signal_date: date } = raw;
  const bars = readScreen(`ssi/current/charts/${symbol}.json`).ohlc
    .map(({ date, open, high, low, close, volume }) => ({ date, open: +open, high: +high, low: +low, close: +close, volume: +volume, snaps: [] }));
  return { raw, full, row: buyBreakdown(full), symbol, date, bars, series: { adx: adxSeries(bars), choppiness: choppinessSeries(bars) } };
});
const picturesOf = ({ row, ...stock }) => factorGroupViews(row).map((view) => lensOf({ ...stock, view, row, definitions, peers }));

/** Số hỏng lọt vào hình thì trình duyệt bỏ trống hoặc vẽ sai chỗ mà không báo lỗi. */
function assertSound(picture, name) {
  JSON.stringify(picture, (key, value) => {
    if (typeof value === "number") assert.ok(Number.isFinite(value), `${name} ${key}`);
    if (typeof value === "string") assert.ok(!/NaN|Infinity|undefined|null/.test(value), `${name} ${key}: ${value.slice(0, 80)}`);
    return value;
  });
}

const levels = { entry: null, stop: null, tp1: null, tp2: null, high52w: null, low52w: null };
function draw(lens, { bars, row }, height = 380) {
  const room = roomOf(lens, height);
  const chart = chartGeometry({
    bars, levels: { ...levels, high52w: row.high_52w, low52w: row.low_52w, entry: row.price }, markers: [],
    shapes: { supertrend: [], squeeze: squeezeSessions(bars), fit: fitLine(bars) }, layers: lens.layers, height,
    range: visibleRange({ count: lens.sessions, back: 0 }, bars.length), marks: lens.marks, zones: lens.zones, above: room.above, below: room.below,
  });
  return { chart, ...lensGeometry(lens, chart.scale, room, height) };
}

// ── Mức giữa ──

test("mức giữa đọc từ định nghĩa của pipeline đúng là chỗ điểm của chỉ báo đổi dấu", () => {
  // Số vào điểm của từng chỉ báo, và phía được cộng: 1 là càng cao càng tốt.
  const readings = {
    low_vol: [(row) => row.idio_vol_60, -1], zero_return: [(row) => row.zero_return_ratio_252, 1],
    floor_hits: [(row) => row.floor_hit_ratio_120 * 120, -1], up_days: [(row) => row.up_ratio_252, -1],
    earnings_yield: [(row) => 1 / row.pe_ttm, 1], pb_value: [(row) => (row.pb < 0 ? Infinity : row.pb), -1],
    adx_level: [(row) => row.adx, 1], choppiness: [(row) => row.choppiness_14, -1], linreg_fit: [(row) => row.linreg_r2_20, 1],
    hurst: [(row) => row.hurst_rs_126, 1], order_size: [(row) => row.order_size_ratio_10, 1], buy_demand: [(row) => row.buy_demand_ratio_3, 1],
    share_turnover: [(row) => row.share_turnover_vs_median, -1], volume_dry: [(row) => row.volume_ratio_20_120, -1],
    active_buy: [(row) => row.active_buy_share, 1],
  };
  assert.deepEqual(Object.keys(definitions).filter((key) => middleOf(definitions[key]) != null).sort(), Object.keys(readings).sort());
  for (const [key, [read, good]] of Object.entries(readings)) {
    const middle = middleOf(definitions[key]);
    for (const { full, symbol } of stocks) {
      const score = full[`s_${key}`], value = read(full);
      if (score == null || Math.abs(score) < 0.005) continue;
      assert.equal(Math.sign(score), Math.sign(value - middle) * good, `${symbol} ${key}: số ${value}, mức giữa ${middle}, điểm ${score}`);
    }
  }
  assert.equal(middleOf("net_profit_yoy_scale_0_25"), null);
  assert.equal(middleOf(undefined), null);
});

test("sáu vùng giá trong biên 52 tuần trùng bậc điểm của bộ tính, và giá của mỗi mã nằm đúng vùng có số điểm của nó", () => {
  const steps = readFileSync(new URL("../../scripts/ssi_v5_scoring.py", import.meta.url), "utf8").split("def _position_52w")[1].split("\ndef ")[0];
  const read = [...steps.matchAll(/if position >= ([\d.]+):\s+return (-?[\d.]+)/g)].map(([, from, part]) => [Number(from), Number(part)]);
  const [, part, from, rest] = /return (-?[\d.]+) if position >= ([\d.]+) else (-?[\d.]+)/.exec(steps);
  assert.deepEqual(POSITION_STEPS.steps, [...read, [Number(from), Number(part)], [0, Number(rest)]]);
  assert.equal(definitions.pos_52w, POSITION_STEPS.definition, "pipeline đổi bậc điểm thì phải sửa theo");

  for (const stock of stocks) {
    const { full, symbol } = stock, { zones } = picturesOf(stock).find(({ key }) => key === "position");
    if (full.s_pos_52w == null || POSITION_STEPS.steps.some(([edge]) => Math.abs(full.position_52w - edge) < 1e-6)) continue;
    assert.equal(zones.length, 6, symbol);
    const [own, ...others] = zones.filter((zone) => zone.own);
    assert.ok(own && !others.length && full.price >= own.low - 1e-9 && full.price <= own.high + 1e-9, `${symbol}: giá không nằm trong vùng được tô`);
    assert.ok(Math.abs(own.label.value - full.s_pos_52w) < 0.005, `${symbol}: vùng ${own.label.value}, điểm ${full.s_pos_52w}`);
  }
});

// ── Khớp số của pipeline ──

test("hình dựng lại từ nến khớp số của pipeline ở mọi mã", () => {
  const near = (drawn, sent, name) => assert.ok(Math.abs(drawn - sent) <= 1e-6 * Math.max(1, Math.abs(sent)), `${name}: hình ${drawn}, pipeline ${sent}`);
  let compared = 0;
  for (const stock of stocks) {
    const { full, symbol, date, bars, series } = stock;
    if (bars.at(-1).date !== date || bars.length < 260) continue; // chart chưa có phiên này thì không có gì để so
    compared++;
    near(series.adx.at(-1), full.adx, `${symbol} ADX`);
    near(series.choppiness.at(-1), full.choppiness_14, `${symbol} Choppiness`);
    const lenses = Object.fromEntries(picturesOf(stock).map((lens) => [lens.key, lens]));

    const [change] = lenses.risk.panes, year = change.values.slice(-252);
    const tally = Object.fromEntries(lenses.risk.legend.map(({ mark, value }) => [mark, value.value]));
    assert.deepEqual([year.filter((value) => value > 0).length, year.filter((value) => value === 0).length], [tally.column, tally.still], `${symbol} phiên tăng, phiên đứng giá`);
    assert.equal(change.red.size, tally.red, `${symbol} phiên giá sàn`);
    for (const index of change.red) assert.ok(change.values[index] < -6.7, `${symbol} giá sàn ${bars[index].date}: ${change.values[index]}`);

    const mean = (count) => bars.slice(-count - 1, -1).reduce((sum, { volume }) => sum + volume, 0) / count;
    near(mean(20), full.volume_20d_prior, `${symbol} khối lượng 20 phiên`);
    near(mean(120), full.volume_120d_prior, `${symbol} khối lượng 120 phiên`);

    const [start, high] = lenses.rebound.fans;
    near((start.own / start.start - 1) * 100, full.return_60d, `${symbol} 60 phiên`);
    near((high.own / high.start - 1) * 100, full.drawdown_60d_pct, `${symbol} từ đỉnh 60 phiên`);
    for (const { own, usual, side } of [start, high]) assert.ok(side === "flat" || (own < usual) === (side === "up"), `${symbol} giảm sâu hơn thì được cộng`);
  }
  assert.ok(compared >= 50, `chỉ so được ${compared} mã`);
});

test("định giá: giá suy ra ở mức giữa trả lại đúng P/E, P/B; lỗ hay vốn chủ âm thì không có mức giá", () => {
  const stock = stocks.find(({ row }) => row.pe_ttm > 0 && row.pb > 0);
  const value = (change) => picturesOf({ ...stock, row: { ...stock.row, ...change } }).find(({ key }) => key === "value");
  const { marks, zones } = value({ price: 20, pe_ttm: 10, pb: 2 });
  assert.deepEqual(marks.map(({ key, price }) => [key, Math.round(price * 1000) / 1000]), [["pe", 28.571], ["pb", 18]]);
  assert.deepEqual(zones.map(({ low, high, side }) => [low && Math.round(low), high && Math.round(high), side]), [[null, 18, "up"], [29, null, "down"]]);
  assert.deepEqual(value({ pe_ttm: -4 }).marks.map(({ key }) => key), ["pb"]);
  const none = value({ pe_ttm: -4, pb: -1 });
  assert.deepEqual([none.marks, none.zones], [[], []]);
  assert.match(none.hint, /không có mức giá/);
});

// ── Vẽ được, không đè nhau ──

test("mười hai nhóm của mọi mã đều có hình riêng, chỉ dùng số đã gửi xuống tab Mua", () => {
  for (const stock of stocks) {
    const pictures = picturesOf(stock), scored = factorGroupViews(stock.row).map(({ members }) => members.length > 0);
    assert.equal(pictures.length, 12);
    assert.deepEqual(picturesOf({ ...stock, row: stock.full }), pictures, `${stock.symbol}: chart đọc trường chưa gửi xuống`);
    pictures.forEach((lens, index) => {
      const name = `${stock.symbol} ${lens.key}`;
      assertSound(lens, name);
      if (!scored[index]) return; // lượt này nhóm chưa có số nào
      assert.ok([lens.marks, lens.zones, lens.spans, lens.fans, lens.panes, lens.gauges, lens.ranks].some((part) => part.length), `${name}: không có hình`);
      for (const { key, at, reading, middle } of lens.gauges) assert.ok(Math.abs(at) <= 1 && middle && (reading || key === "s_insider_net"), `${name} ${key}`);
      assert.equal(lens.ranks.filter(({ own }) => own).length, Number(lens.key === "quality"), name);
    });
  }
});

test("chỉ báo thiếu số thì chart không tô các phiên của nó; cả nhóm thiếu số thì chỉ còn nến", () => {
  const stock = stocks.find(({ row }) => row.placed_orders_as_of), size = "s_order_size", demand = "s_buy_demand";
  const picture = (key, scores) => picturesOf({ ...stock, row: { ...stock.row, ...scores } }).find((lens) => lens.key === key);
  const orders = (first, second) => {
    const { gauges, spans } = picture("orders", { [size]: first, [demand]: second });
    return { gauges: gauges.map(({ key }) => key).sort(), spans: spans.map(({ key, row }) => (row ? `${key}, hàng dưới` : key)) };
  };
  assert.deepEqual(orders(1, 1), { gauges: [demand, size], spans: [size, `${demand}, hàng dưới`] });
  assert.deepEqual(orders(1, null), { gauges: [size], spans: [size] }, "SSI chưa trả số lệnh đặt của phiên trước, như ngày 31/12/2026");
  assert.deepEqual(orders(null, 1), { gauges: [demand], spans: [demand] });
  for (const [key, scores] of Object.entries({ orders: { [size]: null, [demand]: null }, proprietary: { s_prop_5d: null }, insider: { s_insider_net: null } })) {
    const { gauges, spans, legend, hint } = picture(key, scores);
    assert.deepEqual([gauges, spans, legend, hint], [[], [], [], "Lượt này nhóm chưa có số nào để vẽ."], key);
  }
});

test("mọi hình nằm trong khung, nhãn cột phải không đè nhau, ở cả chart lớn và chart nhỏ", () => {
  for (const stock of stocks) for (const lens of picturesOf(stock)) for (const height of [380, 304, 190]) {
    if (height === 190 && lens.panes.length) continue; // chart có khung nhỏ không bị thu thấp tới mức này
    const name = `${stock.symbol} ${lens.key} ${height}px`, { chart, panes, spans, zones, fans } = draw(lens, stock, height);
    assertSound({ ticks: chart.ticks, candles: chart.candles, panes, spans, zones, fans }, name);
    const tags = [...chart.tags, ...panes.flatMap((pane) => pane.tags)], places = tags.map(({ at }) => at).sort((a, b) => a - b);
    for (let i = 1; i < places.length; i++) assert.ok(places[i] - places[i - 1] >= 22, `${name}: ${places}`);
    assert.ok(places[0] >= 10.99 && places.at(-1) <= height - 10.99, `${name}: ${places}`);
    for (const { price, y, beyond } of chart.tags) if (!beyond) assert.ok(price >= chart.scale.low && price <= chart.scale.high && y >= chart.scale.top - 1 && y <= chart.scale.bottom + 1, name);
    for (const { ticks, top } of panes) assert.ok(ticks.length >= 2 && ticks.every(({ y }) => y > top && y < height), `${name}: trục khung nhỏ`);
  }
});

test("phần tô của một đường: trên mức giữa một màu, dưới mức giữa một màu, cắt đúng chỗ đường băng qua", () => {
  const stock = stocks[0], bars = stock.bars.slice(-10), values = [10, 10, 10, 10, 10, 30, 30, 30, 30, 30];
  const pane = { key: "x", name: "X", kind: "line", values, middle: 20, levels: [] };
  const lens = { ...picturesOf(stock).find(({ key }) => key === "trend"), sessions: 10, marks: [], panes: [pane] };
  const sides = (lowIsGood) => Object.fromEntries(draw({ ...lens, panes: [{ ...pane, lowIsGood }] }, { ...stock, bars }).panes[0].fills.map(({ side, d }) => [side, d]));
  const high = sides(false), low = sides(true);
  assert.match(high.down, /^M50 .*L500 [\d.]+Z$/, "năm phiên đầu ở dưới, tới đúng giữa phiên 5 và 6");
  assert.match(high.up, /^M500 .*L950 [\d.]+Z$/);
  assert.deepEqual([low.up, low.down], [high.down, high.up], "chỉ báo càng thấp càng tốt thì đổi màu hai phía");
});

test("thiếu số, ít nến hay nhóm lạ thì chart còn nến, không báo lỗi", () => {
  const stock = stocks[0], views = factorGroupViews(stock.row);
  const bare = Object.fromEntries(Object.entries(stock.row).filter(([key]) => key.startsWith("s_") || key.startsWith("trade_")));
  for (const view of views) {
    for (const [what, input] of Object.entries({
      "dòng trống": { row: bare }, "không có định nghĩa": { definitions: {} }, "không xếp hạng": { peers: [] },
      "một phiên": { bars: stock.bars.slice(-1), series: { adx: [null], choppiness: [null] } },
      "không có khối lượng": { bars: stock.bars.map((bar) => ({ ...bar, volume: undefined })) },
      "chart chưa có nến": { bars: [], series: { adx: [], choppiness: [] } },
    })) {
      const lens = lensOf({ ...stock, definitions, peers, view, ...input }), name = `${view.key}, ${what}`, bars = input.bars ?? stock.bars;
      assertSound(lens, name);
      if (bars.length) assertSound(draw(lens, { ...stock, bars }), name);
    }
  }
  const unknown = lensOf({ ...stock, definitions, peers, view: { ...views[0], key: "new_group", desc: "Nhóm mới" } });
  assert.deepEqual([unknown.hint, unknown.panes, unknown.gauges], ["Nhóm mới", [], []]);
});
