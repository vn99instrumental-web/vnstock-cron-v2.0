// E15.20: dòng "Từ ngày báo" dưới chart của tab Mua. Ngày báo là phiên đầu của chuỗi BUY đang chạy, và chỉ giá của các
// phiên sau đó mới được tính, so với giá đóng cửa phiên báo. Hai giao diện dùng chung phép tính này.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { buySince, sinceFacts } from "../lib/buy-streak.ts";

const run = (signal_date, decision, snap_time = "14:45") => ({ signal_date, snap_time, decision, price: 20 });
const bar = (date, high, low, close = (high + low) / 2) => ({ date, open: close, high, low, close });

test("ngày báo là phiên đầu của chuỗi BUY đang chạy, gồm cả STRONG BUY", () => {
  assert.equal(buySince([run("2026-12-24", "HOLD"), run("2026-12-25", "BUY"), run("2026-12-28", "STRONG BUY"), run("2026-12-29", "BUY")]), "2026-12-25");
  assert.equal(buySince([run("2026-12-28", "SELL"), run("2026-12-29", "BUY")]), "2026-12-29");
  assert.equal(buySince([run("2026-12-28", "BUY"), run("2026-12-29", "BUY")]), "2026-12-28");
});

test("chuỗi BUY bị ngắt thì chỉ tính từ lần báo lại, không quay về lần báo cũ", () => {
  assert.equal(buySince([run("2026-12-23", "BUY"), run("2026-12-24", "BUY"), run("2026-12-25", "WATCH"), run("2026-12-28", "BUY"), run("2026-12-29", "BUY")]), "2026-12-28");
});

test("phiên mới nhất không BUY hoặc chưa có lượt nào thì không có ngày báo", () => {
  assert.equal(buySince([run("2026-12-28", "BUY"), run("2026-12-29", "HOLD")]), null);
  assert.equal(buySince([run("2026-12-29", null)]), null);
  assert.equal(buySince([]), null);
});

test("phiên có nhiều lượt chấm thì lấy nhãn của lượt cuối, dữ liệu xếp chiều nào cũng vậy", () => {
  const gaveUp = [run("2026-12-28", "BUY", "09:30"), run("2026-12-28", "HOLD", "14:45"), run("2026-12-29", "BUY", "09:30")];
  const cameLate = [run("2026-12-25", "HOLD"), run("2026-12-28", "HOLD", "09:30"), run("2026-12-28", "BUY", "14:45"), run("2026-12-29", "HOLD", "09:30"), run("2026-12-29", "BUY", "10:30")];
  for (const order of [(runs) => runs, (runs) => runs.toReversed()]) {
    assert.equal(buySince(order(gaveUp)), "2026-12-29");
    assert.equal(buySince(order(cameLate)), "2026-12-28");
  }
});

test("Gen 6 ghi nhiều lượt chốt cùng giờ: lượt mới nhất đứng trước trong file chart nên được tính", () => {
  // SHB, v6.4.18, phiên 24/12/2026: lượt chốt đầu NEUTRAL, hai lượt sau BUY; file chart ghi ngược lại thứ tự đó.
  const close = (...decisions) => decisions.map((decision) => run("2026-12-24", decision, "2026-12-24T15:00:00+07:00"));
  const later = [run("2026-12-25", "BUY", "2026-12-25T15:00:00+07:00")];
  assert.equal(buySince([run("2026-12-24", "NEUTRAL", "2026-12-24T14:25:00+07:00"), ...close("BUY", "BUY", "NEUTRAL"), ...later]), "2026-12-24");
  assert.equal(buySince([run("2026-12-24", "BUY", "2026-12-24T14:25:00+07:00"), ...close("NEUTRAL", "BUY", "BUY"), ...later]), "2026-12-25");
});

test("mã vừa báo ở phiên mới nhất thì chưa có câu nào, dù giá trong phiên đó đi rất xa", () => {
  const candles = [bar("2026-12-28", 21, 19, 20), bar("2026-12-29", 30, 10, 20)];
  assert.deepEqual(sinceFacts(candles, "2026-12-29"), []);
  assert.deepEqual(sinceFacts(candles, null), []);
  assert.deepEqual(sinceFacts([], "2026-12-29"), []);
});

test("chỉ tính giá của các phiên sau, so với giá đóng cửa phiên báo", () => {
  // Phiên báo từng lên 23 và xuống 17, nhưng đóng cửa 20: hai phiên sau chỉ đi từ 19,50 tới 20,70 (+3,5%).
  const candles = [bar("2026-12-24", 40, 5, 20), bar("2026-12-25", 23, 17, 20), bar("2026-12-28", 20.7, 19.9, 20.2), bar("2026-12-29", 20.4, 19.5, 20)];
  assert.deepEqual(sinceFacts(candles, "2026-12-25"), [{
    name: "Từ ngày báo 25/12", text: "đã đạt +3%", tone: "up",
    hint: "Giá cao nhất từ phiên kế tiếp là 20,70, so với giá đóng cửa 20,00 của phiên báo. Mã giữ BUY từ phiên đó tới nay",
  }]);
});

test("nói mức xa nhất ở cả hai chiều; chạm đúng mức cũng tính, chưa tới thì không", () => {
  const facts = (high, low) => sinceFacts([bar("2026-12-28", 21, 19, 20), bar("2026-12-29", high, low, 20)], "2026-12-28").map(({ text, tone }) => `${tone} ${text}`);
  assert.deepEqual(facts(21.2, 18.8), ["up đã đạt +6%", "down đã thủng −6%"]);
  assert.deepEqual(facts(20.6, 19.4), ["up đã đạt +3%", "down đã thủng −3%"]);
  assert.deepEqual(facts(20.59, 19.41), []);
  // 1,03 và 0,97 không viết chính xác được bằng số nhị phân: mọi mức giá có thật vẫn phải tính là đã chạm.
  for (let base = 5; base <= 200; base += 0.05) {
    const up = sinceFacts([bar("2026-12-28", base, base, base), bar("2026-12-29", base * 1.03, base, base)], "2026-12-28");
    const down = sinceFacts([bar("2026-12-28", base, base, base), bar("2026-12-29", base, base * 0.97, base)], "2026-12-28");
    assert.deepEqual([up[0]?.text, down[0]?.text], ["đã đạt +3%", "đã thủng −3%"], String(base));
  }
});

test("không có nến của phiên báo thì không có mốc để so, nên không nói gì", () => {
  assert.deepEqual(sinceFacts([bar("2026-12-24", 20, 20, 20), bar("2026-12-29", 30, 10, 20)], "2026-12-28"), []);
});
