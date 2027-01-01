// ADR-077: chọn một nhóm điểm của công thức v5 thì chart chỉ vẽ thứ nhóm đó đo, cạnh mức giữa. Kiểm trên dòng dữ liệu và nến
// thật của mọi mã: mức giữa đúng là chỗ điểm đổi dấu, hình dựng lại từ nến khớp số của pipeline, nhãn không đè nhau.
// ADR-078: năm nhóm vẽ thêm cột từng phiên, từng quý từ số pipeline ghi cạnh nến. File chart của lượt trước ADR này chưa có
// các số đó thì chart vẽ như cũ, nên mọi bài dưới đây phải qua với cả hai loại file.
// ADR-081: thời đoạn do người xem chọn, nhóm không tự đổi, nên hình nào cũng phải đọc được ở mọi thời đoạn.
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { chartGeometry, visibleRange } from "../components/desk/chart-geometry.ts";
import { fullOf, lensOf, middleOf, POSITION_STEPS } from "../components/desk/group-lens.ts";
import { lensGeometry, plotHeight, roomOf } from "../components/desk/lens-geometry.ts";
import { chartRecord } from "../lib/chart-record.ts";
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
  const { ohlc, series } = readScreen(`ssi/current/charts/${symbol}.json`);
  const bars = ohlc.map(({ date, open, high, low, close, volume }) => ({ date, open: +open, high: +high, low: +low, close: +close, volume: +volume, snaps: [] }));
  return { raw, full, row: buyBreakdown(full), symbol, date, bars, series: { adx: adxSeries(bars), choppiness: choppinessSeries(bars) }, record: chartRecord(series) };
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

/** Một mã thật, đủ nến và có nến của phiên này, để thay số vào mà thử. */
const model = stocks.find(({ row, bars, date }) => bars.at(-1).date === date && bars.length >= 480 && /^\d{4}-Q\d$/.test(row.growth_period));
/** Số từng phiên đặt sẵn cho 33 phiên cuối của mã đó: `read` nhận thứ tự phiên, từ 0 tới 32 là phiên này. */
const recordOf = (read, others = {}) => chartRecord({
  sessions: model.bars.slice(-33).map(({ date }, index) => ({ date, ...read(index) })), insider_deals: [], profit_quarters: [], ...others,
});
const sampleLens = (key, record, row = {}) => picturesOf({ ...model, record, row: { ...model.row, ...row } }).find((lens) => lens.key === key);
/** Thứ tự nến của phiên thứ `index` trong 33 phiên trên, và ngày của nó. */
const at = (index) => model.bars.length - 33 + index;
const dayOf = (index) => model.bars[at(index)].date.split("-").slice(1).reverse().join("/");

/** Thời đoạn lúc mở tab, và các thời đoạn khác mà người xem chọn được: năm nút, "Tất cả", rồi kéo lùi về trước. */
const OPENING = { count: 252, back: 0 };
const VIEWS = [OPENING, ...[20, 40, 60, 120, 1e9].map((count) => ({ count, back: 0 })), { count: 60, back: 25 }, { count: 60, back: 150 }, { count: 120, back: 330 }];
const viewName = ({ count, back }) => `${count === 1e9 ? "tất cả" : count} phiên${back ? `, lùi ${back}` : ""}`;

const levels = { entry: null, stop: null, tp1: null, tp2: null, high52w: null, low52w: null };
const shapes = new WeakMap(stocks.map(({ bars }) => [bars, { supertrend: [], squeeze: squeezeSessions(bars), fit: fitLine(bars) }]));
function draw(lens, { bars, row }, height = 380, view = OPENING) {
  const room = roomOf(lens, height);
  const chart = chartGeometry({
    bars, levels: { ...levels, high52w: row.high_52w, low52w: row.low_52w, entry: row.price }, markers: [],
    shapes: shapes.get(bars) ?? { supertrend: [], squeeze: squeezeSessions(bars), fit: fitLine(bars) }, layers: lens.layers, height,
    range: visibleRange(view, bars.length), marks: lens.marks, zones: lens.zones, keep52: lens.layers.range52, above: room.above, below: room.below,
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

test("số được đủ điểm đọc từ định nghĩa của pipeline đúng là chỗ điểm của chỉ báo chạm trần", () => {
  const same = (value) => value, readings = {
    order_size: [(row) => row.order_size_ratio_10, Math.log], buy_demand: [(row) => row.buy_demand_ratio_3, Math.log],
    foreign_session: [(row) => row.ff_intra_ratio, same], active_buy: [(row) => row.active_buy_share, same],
    insider_net: [(row) => row.insider_90d_net_count, same], profit_growth: [(row) => row.growth_profit_yoy, same],
  };
  for (const [key, [read, scale]] of Object.entries(readings)) {
    const zero = scale(middleOf(definitions[key]) ?? 0), reach = scale(fullOf(definitions[key])) - zero;
    for (const { full, row, symbol } of stocks) {
      const member = factorGroupViews(row).flatMap(({ members }) => members).find((one) => one.key === `s_${key}`);
      if (!member?.span || !member.measures?.length) continue;
      const part = Math.max(-1, Math.min(1, (scale(read(full)) - zero) / reach));
      assert.ok(Math.abs(member.score / member.span - part) < 0.005, `${symbol} ${key}: số ${read(full)}, điểm ${member.score}/${member.span}, tính ra ${part}`);
    }
  }
  assert.deepEqual([undefined, "proprietary_net_5d_steps_of_v4_at_most_3_sessions_old"].map(fullOf), [null, null]);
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

test("cột đậm gộp lại đúng bằng số đã vào điểm ở mọi mã", (t) => {
  const written = stocks.filter(({ record, bars, date }) => record && bars.at(-1).date === date);
  if (!written.length) return t.skip("màn hình lấy về là của lượt chưa ghi số từng phiên");
  const near = (drawn, scored, by, name) => assert.ok(Math.abs(drawn - scored) <= by * Math.max(1, Math.abs(scored)), `${name}: hình ${drawn}, điểm tính từ ${scored}`);
  const sum = (values) => values.reduce((total, value) => total + (value ?? 0), 0);
  for (const stock of written) {
    const { full, symbol } = stock, panes = Object.fromEntries(picturesOf(stock).flatMap((lens) => lens.panes.map((pane) => [pane.key, pane])));
    const dark = (key) => (panes[key]?.dark ? panes[key].values.slice(panes[key].dark.from, panes[key].dark.to + 1).filter((value) => value != null) : null);
    // Chỉ báo nào vào điểm lượt này thì phải có cột đậm, và gộp các cột đó theo đúng cách của pipeline phải ra số đã chấm.
    const check = {
      s_order_size: (columns) => near(Math.exp(sum(columns.map(Math.log)) / columns.length), full.order_size_ratio_10, 2e-3, `${symbol} cỡ lệnh`),
      // Tỷ số của hai tổng nên nằm giữa số nhỏ nhất và lớn nhất. Chỉ 2 cột khi một trong 3 phiên nguồn không đếm lệnh (ADR-079).
      s_buy_demand: (columns) => assert.ok((columns.length === 3 || (columns.length === 2 && full.placed_orders_blank)) && Math.min(...columns) - 1e-3 <= full.buy_demand_ratio_3 && full.buy_demand_ratio_3 <= Math.max(...columns) + 1e-3, `${symbol} lượng đặt mua ${columns}`),
      s_prop_5d: (columns) => near(sum(columns), full.proprietary_net_5d / 1e9, 1e-3, `${symbol} tự doanh ${columns.length} phiên`),
      s_foreign_session: ([last]) => near(last, full.ff_intra_ratio * 100, 6e-3, `${symbol} khối ngoại`),
      s_active_buy: ([last]) => near(last, full.active_buy_share * 100, 6e-3, `${symbol} mua chủ động`),
    };
    for (const [key, compare] of Object.entries(check)) if (full[key] != null) compare(dark(key) ?? assert.fail(`${symbol} ${key}: vào điểm mà không có cột đậm`));
    const { values = [], below = [] } = panes.s_insider_net ?? {};
    assert.deepEqual([sum(values), sum(below)], [full.insider_90d_buy_count ?? 0, full.insider_90d_sell_count ?? 0], `${symbol} giao dịch nội bộ`);
    const [before, latest] = ["middle", "own"].map((role) => panes.profit?.levels.find((level) => level.role === role)?.value);
    if (panes.profit?.blocks && before) near(latest / Math.abs(before) - Math.sign(before), full.growth_profit_yoy, 2e-3, `${symbol} lợi nhuận`);
  }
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

test("file chart chưa có số từng phiên: chỉ báo thiếu số thì chart không tô các phiên của nó; cả nhóm thiếu số thì chỉ còn nến", () => {
  const stock = { ...stocks.find(({ row }) => row.placed_orders_as_of), record: null }, size = "s_order_size", demand = "s_buy_demand";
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

test("ở thời đoạn nào mọi hình cũng nằm trong khung, nhãn cột phải và số trên trục không đè nhau, cả chart lớn và chart nhỏ", () => {
  for (const stock of stocks) for (const lens of picturesOf(stock)) for (const view of VIEWS) for (const height of [380, 300].map((full) => plotHeight(lens, full))) {
    const name = `${stock.symbol} ${lens.key} ${height}px ${viewName(view)}`, { chart, panes, spans, aside, zones, fans } = draw(lens, stock, height, view);
    assertSound({ ticks: chart.ticks, candles: chart.candles, range52: chart.range52, panes, spans, aside, zones, fans }, name);
    const tags = [...chart.tags, ...panes.flatMap((pane) => pane.tags)], places = tags.map(({ at }) => at).sort((a, b) => a - b);
    for (let i = 1; i < places.length; i++) assert.ok(places[i] - places[i - 1] >= 22, `${name}: ${places}`);
    assert.ok(places[0] >= 10.99 && places.at(-1) <= height - 10.99, `${name}: ${places}`);
    for (const { price, y, beyond } of chart.tags) if (!beyond) assert.ok(price >= chart.scale.low && price <= chart.scale.high && y >= chart.scale.top - 1 && y <= chart.scale.bottom + 1, name);
    for (const { ticks, top } of panes) {
      assert.ok(ticks.length >= 2 && ticks.every(({ y }) => y > top && y < height), `${name}: trục khung nhỏ`);
      assert.ok(ticks.every(({ y }, i) => !i || ticks[i - 1].y - y >= 11.5), `${name}: số trên trục ${ticks.map(({ y }) => y)}`);
    }
  }
});

test("phần tô của một đường: trên mức giữa một màu, dưới mức giữa một màu, cắt đúng chỗ đường băng qua", () => {
  const stock = stocks[0], bars = stock.bars.slice(-10), values = [10, 10, 10, 10, 10, 30, 30, 30, 30, 30];
  const pane = { key: "x", name: "X", kind: "line", values, middle: 20, levels: [] };
  const lens = { ...picturesOf(stock).find(({ key }) => key === "trend"), marks: [], panes: [pane] };
  const sides = (lowIsGood) => Object.fromEntries(draw({ ...lens, panes: [{ ...pane, lowIsGood }] }, { ...stock, bars }).panes[0].fills.map(({ side, d }) => [side, d]));
  const high = sides(false), low = sides(true);
  assert.match(high.down, /^M50 .*L500 [\d.]+Z$/, "năm phiên đầu ở dưới, tới đúng giữa phiên 5 và 6");
  assert.match(high.up, /^M500 .*L950 [\d.]+Z$/);
  assert.deepEqual([low.up, low.down], [high.down, high.up], "chỉ báo càng thấp càng tốt thì đổi màu hai phía");
});

// ── Thời đoạn nào cũng còn chỗ để so ──

/** Tên các khoảng phiên đang hiện, theo thứ tự trên hình. */
const spanNames = ({ spans, aside }) => [...spans.map(({ name }) => name.text), ...aside.map(({ text }) => text)];

test("khoảng được đo nằm ngoài thời đoạn đang xem thì tên đứng ở mép phía đó, khoảng bị cắt thì ngoặc để hở", () => {
  const now = at(32), lens = { ...sampleLens("rebound", null), fans: [], marks: [], panes: [] };
  const names = (spans, view) => spanNames(draw({ ...lens, spans }, model, 380, view));
  const old = { from: now - 200, to: now - 150, key: "old", name: "Quý cũ" }, recent = { from: now - 90, to: now, key: "recent", name: "90 ngày" }, anchor = { from: now - 60, to: now - 60, key: "anchor", name: "Đỉnh", away: "Đỉnh 13,90", row: 1 };
  assert.deepEqual(names([old, recent, anchor], { count: 252, back: 0 }), ["Quý cũ", "90 ngày", "Đỉnh"]);
  assert.deepEqual(names([old, recent, anchor], { count: 60, back: 0 }), ["← 90 ngày", "← Đỉnh 13,90"], "hàng đang có tên thì không chen thêm, mốc ngoài khung kèm giá");
  assert.deepEqual(names([recent, anchor], { count: 60, back: 100 }), ["90 ngày →", "Đỉnh 13,90 →"]);
  assert.deepEqual(names([old, { ...old, name: "Quý sau", from: now - 140, to: now - 130 }], { count: 60, back: 0 }), ["← Quý cũ, quý sau"]);
  assert.deepEqual(names([old, recent], { count: 40, back: 100 }), ["← Quý cũ", "90 ngày →"], "hai bên đều có thì mỗi bên một tên");
  const legs = (view) => draw({ ...lens, spans: [recent] }, model, 380, view).spans[0].bracket;
  assert.match(legs({ count: 120, back: 0 }), /^M[\d.]+ 24V19H1000V24$/);
  assert.match(legs({ count: 60, back: 0 }), /^M0 19H1000V24$/, "cắt phía trái");
  assert.match(legs({ count: 60, back: 60 }), /^M[\d.]+ 24V19H1000$/, "cắt phía phải");
});

test("nhóm nào có khoảng phiên thì thời đoạn nào cũng ghi tên khoảng đó; đường 52 tuần luôn có tên và giá", () => {
  for (const stock of stocks) for (const lens of picturesOf(stock).filter(({ spans, layers }) => spans.length || layers.range52)) for (const view of VIEWS) {
    const picture = draw(lens, stock, 380, view), name = `${stock.symbol} ${lens.key} ${viewName(view)}`, { start, end } = picture.chart.scale;
    const rows = [0, 1].filter((row) => lens.spans.some((span) => (span.row ?? 0) === row));
    const shown = spanNames(picture).join(" | ").toLowerCase();
    for (const row of rows) assert.ok(lens.spans.some((span) => (span.row ?? 0) === row && shown.includes(span.name.toLowerCase())), `${name}: hàng ${row} không có tên`);
    for (const { from, to, name: text } of lens.spans) if (to >= start && from < end) assert.ok(shown.includes(text.toLowerCase()), `${name}: thiếu ${text}`);
    const lines = [stock.row.high_52w, stock.row.low_52w].filter((price) => price != null);
    if (lens.key === "position") assert.deepEqual(picture.chart.range52.map(({ price }) => price), lines, name);
    else assert.deepEqual(picture.chart.range52, [], name);
    for (const { price, beyond, y, nameY } of picture.chart.range52) {
      const { low, high, top, bottom } = picture.chart.scale;
      assert.equal(beyond, price > high ? "up" : price < low ? "down" : undefined, name);
      assert.ok(y >= top - 1 && y <= bottom + 1 && nameY >= 0 && nameY <= bottom + 12, `${name}: tên đường ở ${nameY}`);
    }
    const [first, second] = picture.chart.range52;
    if (first?.beyond && first.beyond === second?.beyond) assert.ok(Math.abs(first.nameY - second.nameY) >= 14, `${name}: hai tên đường đè nhau`);
  }
});

test("lợi nhuận: thời đoạn ngắn không còn cột quý nào thì vẫn thấy hai mức và phần chênh", () => {
  let checked = 0;
  for (const stock of stocks) {
    const lens = picturesOf(stock).find(({ key }) => key === "earnings"), [pane] = lens.panes;
    if (!pane) continue;
    for (const view of VIEWS.filter(({ back }) => !back)) {
      const { own, middle, fills, columns } = draw(lens, stock, 380, view).panes[0], name = `${stock.symbol} ${viewName(view)}`;
      const compared = pane.levels.some(({ role }) => role === "middle");
      assert.ok(own.endsWith("H1000"), `${name}: mức của quý này không tới mép phải`);
      if (!compared) continue;
      checked++;
      assert.ok(middle.endsWith("H1000") && (fills.length || columns.up || columns.down), `${name}: không so được với cùng kỳ`);
    }
    const values = Object.fromEntries(lens.legend.filter(({ value }) => value).map(({ mark, value }) => [mark, value.value]));
    if (pane.blocks) assert.deepEqual(values, Object.fromEntries(pane.levels.map(({ role, value }) => [role, value])), `${stock.symbol}: chú giải ghi đúng hai số được so`);
  }
  assert.ok(checked >= 300, `chỉ kiểm được ${checked} hình`);
});

// ── Cột từng phiên, từng quý ──

test("số cạnh nến: số thiếu là null, dòng hỏng thì bỏ, file chưa có thì không có gì", () => {
  assert.deepEqual(chartRecord({
    sessions: [{ date: "2026-12-30", order_size_ratio: 0.8, buy_demand_ratio: 2, foreign_net_share: 0, proprietary_net_bil: -1.5, active_buy_share: 0.4 }, { date: "2026-12-31", buy_demand_ratio: "2" }, { order_size_ratio: 1 }, null],
    insider_deals: [{ date: "2026-12-01", buy: 2, sell: 1 }, "x"], profit_quarters: [{ quarter: "2026-Q2", net_profit_bil: null }, { quarter: "2026-Q3", net_profit_bil: -12.5 }],
  }), {
    sessions: [
      { date: "2026-12-30", orderSize: 0.8, buyDemand: 2, foreignShare: 0, activeBuy: 0.4, proprietary: -1.5 },
      { date: "2026-12-31", orderSize: null, buyDemand: null, foreignShare: null, activeBuy: null, proprietary: null },
    ],
    deals: [{ date: "2026-12-01", buy: 2, sell: 1 }], quarters: [{ quarter: "2026-Q3", profit: -12.5 }],
  });
  assert.deepEqual([undefined, null, "x", 1].map(chartRecord), [null, null, null, null]);
});

test("cung cầu đặt lệnh: đậm đúng 10 và 3 phiên thị trường trước phiên này, kể cả phiên nguồn chưa trả số", () => {
  const record = recordOf((index) => (index === 25 || index === 32 ? {} : { order_size_ratio: index < 22 ? 2 : 0.5, buy_demand_ratio: 3 }));
  const row = { s_order_size: -1, s_buy_demand: 1, order_size_ratio_10: 0.5, buy_demand_ratio_3: 3 };
  const lens = sampleLens("orders", record, row), [size, demand] = lens.panes;
  assert.deepEqual([size.dark, demand.dark], [{ from: at(22), to: at(31) }, { from: at(29), to: at(31) }]);
  assert.deepEqual([size.values[at(21)], size.values[at(22)], size.values[at(25)], size.values[at(32)]], [2, 0.5, null, null]);
  assert.deepEqual(size.levels.map(({ role, value, from, to, side }) => [role, value, from, to, side]), [["own", 0.5, at(22), at(31), "down"], ["middle", middleOf(definitions.order_size), 0, at(32), undefined]]);
  assert.deepEqual([lens.gauges, lens.spans], [[], []], "thước nhường chỗ cho cột");
  assert.ok(lens.hint.includes(`Có số từng phiên từ ${dayOf(0)}.`), lens.hint);
  const count = (path) => path.split("M").length - 1, { columns } = draw(lens, model, 380).panes[0];
  assert.deepEqual(["up", "down", "up past", "down past"].map((role) => count(columns[role])), [0, 9, 22, 0], "phiên không vào điểm thì nhạt");

  // Pipeline ghi phiên đầu tiên nó xét: đủ số thì vẫn là 3 phiên, hai trong ba phiên trống thì lùi thêm (ADR-079).
  const demandFrom = (index) => sampleLens("orders", record, { ...row, buy_demand_from: model.bars[at(index)].date }).panes[1].dark;
  assert.deepEqual([29, 26].map(demandFrom), [{ from: at(29), to: at(31) }, { from: at(26), to: at(31) }]);

  const late = sampleLens("orders", record, { ...row, s_buy_demand: null, buy_demand_ratio_3: null });
  assert.deepEqual(late.panes.map(({ dark, levels }) => [Boolean(dark), levels.map(({ role }) => role)]), [[true, ["own", "middle"]], [false, ["middle"]]]);
  assert.match(late.hint, /chưa có số để chấm/);
  assert.doesNotMatch(lens.hint, /chưa có số để chấm/);
});

test("tự doanh: đậm từ phiên thứ năm có số tính ngược lại; không phiên nào có số thì vẽ bằng thước như trước", () => {
  const blank = [28, 31, 32], record = recordOf((index) => (blank.includes(index) ? {} : { proprietary_net_bil: index - 20 }));
  const lens = sampleLens("proprietary", record, { s_prop_5d: 2 }), [pane] = lens.panes;
  assert.deepEqual([pane.dark, pane.values[at(28)], pane.values[at(30)]], [{ from: at(25), to: at(30) }, null, 10]);
  assert.deepEqual([lens.gauges.length, lens.spans.length], [1, 0]);
  const none = sampleLens("proprietary", recordOf(() => ({})), { s_prop_5d: 2 });
  assert.deepEqual([none.panes.length, none.gauges.length, none.spans.length], [0, 1, 1]);
});

test("dòng tiền trong phiên: chỉ phiên này đậm, chỉ báo có cột thì thôi thước, và nói mỗi nguồn có số từ hôm nào", () => {
  const record = recordOf((index) => ({ foreign_net_share: (index - 30) / 100, ...(index < 29 ? {} : { active_buy_share: 0.6 }) }));
  const row = { s_foreign_session: 0.3, s_active_buy: 1, s_book_balance: 1, s_wall_balance: 1, ff_intra_ratio: 0.02, active_buy_share: 0.6 };
  const { panes, gauges, hint } = sampleLens("session", record, row);
  assert.deepEqual(panes.map(({ key, dark, values }) => [key, dark, values[at(32)]]), [["s_foreign_session", { from: at(32), to: at(32) }, 2], ["s_active_buy", { from: at(32), to: at(32) }, 60]]);
  assert.deepEqual(gauges.map(({ key }) => key).sort(), ["s_book_balance", "s_wall_balance"]);
  assert.ok(hint.includes(`Có số từng phiên: khối ngoại từ ${dayOf(0)}, mua chủ động từ ${dayOf(29)}.`), hint);
});

test("giao dịch nội bộ: mua vẽ lên, bán vẽ xuống ở cùng một phiên; rơi vào ngày nghỉ thì vẽ ở phiên kế tiếp", () => {
  const { bars } = model, monday = bars.findLastIndex((bar, index) => index && Date.parse(bar.date) - Date.parse(bars[index - 1].date) >= 3 * 86_400_000);
  const saturday = new Date(Date.parse(bars[monday - 1].date) + 86_400_000).toISOString().slice(0, 10);
  const record = recordOf(() => ({}), { insider_deals: [{ date: saturday, buy: 2, sell: 0 }, { date: bars[monday].date, buy: 0, sell: 1 }] });
  const lens = sampleLens("insider", record, { s_insider_net: 1 }), [{ values, below, texts }] = lens.panes;
  assert.deepEqual([values[monday], below[monday], texts[monday], values.filter((value) => value != null).length], [2, 1, "2 mua, 1 bán", 1]);
  const { columns, ticks } = draw(lens, model, 380).panes[0], [up, down] = [columns.up, columns.down].map((path) => /^M([\d.]+) ([\d.]+)H([\d.]+)V([\d.]+)H\1Z$/.exec(path).slice(1).map(Number));
  assert.deepEqual([up[0], up[2], up[3]], [down[0], down[2], down[1]], "hai cột cùng bề ngang, chung một chân");
  assert.ok(Math.abs((up[3] - up[1]) / 2 - (down[3] - down[1])) < 0.02, "hai lần mua cao gấp đôi một lần bán");
  assert.ok(ticks.every(({ value }) => value >= 0 && Number.isInteger(value)), "số lần thì không có dấu trừ hay số lẻ");
  assert.deepEqual(sampleLens("insider", recordOf(() => ({})), { s_insider_net: 0 }).panes, []);
});

test("tăng trưởng lợi nhuận: năm quý, quý mới nhất so với cùng kỳ; số quá dài thì đổi đơn vị", () => {
  const [year, last] = model.row.growth_period.split("-Q").map(Number), names = [4, 3, 2, 1, 0].map((back) => { const place = year * 4 + last - 1 - back; return `${Math.floor(place / 4)}-Q${(place % 4) + 1}`; });
  const lens = (profits, score) => sampleLens("earnings", recordOf(() => ({}), { profit_quarters: names.map((quarter, index) => ({ quarter, net_profit_bil: profits[index] })) }), { s_profit_growth: score });
  const { panes: [pane], spans } = lens([100, 50, -30, 400, 120], 1), quarterOf = ({ date }) => `${date.slice(0, 4)}-Q${Math.ceil(Number(date.slice(5, 7)) / 3)}`;
  assert.deepEqual(pane.blocks.map(({ value, role }) => [value, role]), [[100, "dark"], [50, "dark past"], [-30, "dark past"], [400, "dark past"], [120, "up"]]);
  pane.blocks.forEach(({ from, to }, index) => assert.deepEqual([from, to].map((bar) => quarterOf(model.bars[bar])), [names[index], names[index]]));
  assert.ok(pane.blocks.every(({ from }, index) => !index || from === pane.blocks[index - 1].to + 1), "các quý nối liền nhau");
  assert.deepEqual(pane.levels.map(({ role, value, from, to }) => [role, value, from, to]), [["own", 120, pane.blocks[4].from, at(32)], ["middle", 100, pane.blocks[0].from, at(32)]]);
  assert.deepEqual(pane.bands, [{ from: pane.blocks[4].to + 1, to: at(32), low: 100, high: 120, side: "up" }], "điểm còn dùng quý này, nên phần chênh kéo tới phiên này");
  assert.deepEqual(spans.map(({ from }) => from), [pane.blocks[0].from, pane.blocks[4].from]);
  assert.equal(pane.values[pane.blocks[2].from], -30, "rê tới phiên nào thì đọc được lợi nhuận của quý đó");
  assert.equal(lens([100, 50, -30, 400, 80], -1).panes[0].blocks[4].role, "down");
  assert.deepEqual([[9000, 8000, 7000, 6000, 9999], [9000, 8000, 7000, 6000, 10_500], [100, -1500, 90, 80, 70]].map((profits) => { const [{ name, blocks }] = lens(profits, 1).panes; return [name, blocks[4].value]; }),
    [["Lợi nhuận từng quý, tỷ đồng", 9999], ["Lợi nhuận từng quý, nghìn tỷ đồng", 10.5], ["Lợi nhuận từng quý, nghìn tỷ đồng", 0.07]]);
});

test("trục của cột hai phía: chênh nhỏ trông nhỏ, một phiên đột biến không ép dẹp các phiên khác, hai phía cùng tỷ lệ", () => {
  const zero = middleOf(definitions.order_size), full = fullOf(definitions.order_size), row = { s_order_size: 1, order_size_ratio_10: 1 };
  /** Cao bao nhiêu px so với vạch giữa, xếp theo thứ tự phiên; dấu trừ là cột đi xuống. */
  const heights = (read) => {
    const { columns, cuts, middle } = draw(sampleLens("orders", recordOf((index) => ({ order_size_ratio: read(index) })), row), model, 350).panes[0], base = Number(/ ([\d.]+)H/.exec(middle)[1]);
    const all = Object.values(columns).flatMap((path) => [...path.matchAll(/M([\d.]+) ([\d.]+)H[\d.]+V([\d.]+)H/g)].map(([, x, top, bottom]) => [Number(x), Number(bottom) <= base + 0.01 ? base - Number(top) : base - Number(bottom)]));
    return { px: all.sort((a, b) => a[0] - b[0]).map(([, tall]) => tall), cuts: cuts.split("M").length - 1 };
  };
  const calm = heights(() => zero * 1.01), usual = heights(() => full), odd = heights((index) => (index === 5 ? 60 : full)), pair = heights((index) => (index % 2 ? zero * 1.3 : zero / 1.3));
  assert.ok(Math.max(...calm.px) <= 2.5, `lệch 1% mà cao ${Math.max(...calm.px)} px`);
  assert.ok(usual.px[0] >= 30 && usual.cuts === 0, `đủ điểm mà chỉ cao ${usual.px[0]} px`);
  assert.ok(odd.cuts === 1 && odd.px[0] >= 15, `một phiên gấp 60 lần: các phiên khác còn ${odd.px[0]} px, ${odd.cuts} vết cắt`);
  assert.ok(Math.abs(pair.px[0] + pair.px[1]) < 0.05, `gấp 1,3 lần và bằng một phần 1,3 phải cao bằng nhau: ${pair.px.slice(0, 2)}`);
  // Cả tháng đặt mua gấp nhiều lần khớp là chuyện thường của mã đó, không phải đột biến: trục cao theo, chỉ cắt phiên cá biệt.
  const heavy = heights((index) => 3 + (index % 5)), { ticks } = draw(sampleLens("orders", recordOf((index) => ({ order_size_ratio: index % 2 ? 0.4 : 9 })), row), model, 350).panes[0];
  assert.equal(heavy.cuts, 0);
  assert.deepEqual(ticks.map(({ value, digits }) => [value, digits]), [[0.5, 1], [1, 0], [2, 0], [4, 0], [8, 0]].slice(5 - ticks.length));
});

test("thiếu số, ít nến hay nhóm lạ thì chart còn nến, không báo lỗi", () => {
  const stock = stocks[0], views = factorGroupViews(stock.row);
  const bare = Object.fromEntries(Object.entries(stock.row).filter(([key]) => key.startsWith("s_") || key.startsWith("trade_")));
  const days = stock.bars.slice(-20).map(({ date }) => date), zeros = { order_size_ratio: 0, buy_demand_ratio: 0, foreign_net_share: 0, proprietary_net_bil: 0, active_buy_share: 0 };
  for (const view of views) {
    for (const [what, input] of Object.entries({
      "chưa có số từng phiên": { record: null }, "danh sách trống": { record: chartRecord({}) },
      "mọi phiên bằng 0": { record: chartRecord({ sessions: days.map((date) => ({ date, ...zeros })), insider_deals: [{ date: days[0], buy: 0, sell: 0 }], profit_quarters: [{ quarter: stock.row.growth_period, net_profit_bil: 0 }] }) },
      "số của phiên lạ": { record: chartRecord({ sessions: [{ date: "1999-01-04", ...zeros }, { date: "2999-01-04", ...zeros }], insider_deals: [{ date: "2999-01-04", buy: 1, sell: 0 }], profit_quarters: [{ quarter: "x", net_profit_bil: 1 }] }) },
      "có số, một phiên": { bars: stock.bars.slice(-1), series: { adx: [null], choppiness: [null] }, record: chartRecord({ sessions: [{ date: stock.date, ...zeros, foreign_net_share: 0.1 }] }) },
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
