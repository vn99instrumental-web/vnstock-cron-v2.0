// Hình vẽ của biểu đồ v5 phải khớp thư viện Python (scripts/ssi_quant), nơi tính ra số vào điểm. Các số đối chiếu bên
// dưới do `ta.squeeze` (20, 2, 20, 1,5), `ta.linreg`, `ta.linreg_slope` và `ta.linreg_r2` (20) cho trên đúng dãy này.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { fitLine, squeezeSessions } from "../lib/chart-shapes.ts";

// 60 phiên giả: lặng, rồi rung mạnh hơn, rồi tăng đều từ phiên 42. Toàn số nguyên để hai ngôn ngữ cho cùng dãy.
const bars = Array.from({ length: 60 }, (_, i) => {
  const close = 20000 + ((i * 7) % 5) * (i < 30 ? 20 : 150) + (i < 42 ? 0 : (i - 42) * 90);
  return { high: close + 120, low: close - 120, close };
});

test("vùng nén giá trùng cờ của thư viện Python ở mọi phiên", () => {
  const flags = squeezeSessions(bars).map((on) => (on ? "1" : "0")).join("");
  assert.equal(flags, `${"0".repeat(20)}${"1".repeat(32)}${"0".repeat(8)}`);
});

test("đường thẳng 20 phiên trùng hồi quy của thư viện Python", () => {
  const line = fitLine(bars);
  assert.equal(line.from, 40);
  assert.ok(Math.abs(line.last - 21851) < 1e-6);
  assert.ok(Math.abs(line.first - 20126.0) < 1e-6);
  const closes = bars.slice(line.from).map((bar) => bar.close);
  const mean = closes.reduce((sum, close) => sum + close, 0) / closes.length;
  const at = (i) => line.first + ((line.last - line.first) * i) / (closes.length - 1);
  const missed = closes.reduce((sum, close, i) => sum + (close - at(i)) ** 2, 0);
  const total = closes.reduce((sum, close) => sum + (close - mean) ** 2, 0);
  assert.ok(Math.abs(1 - missed / total - 0.8687068837056019) < 1e-9);
});

test("mã mới niêm yết chưa đủ phiên thì không vẽ hình nào", () => {
  assert.equal(fitLine(bars.slice(0, 19)), null);
  assert.equal(fitLine([]), null);
  assert.ok(squeezeSessions(bars.slice(0, 20)).every((on) => !on));
  assert.deepEqual(squeezeSessions([]), []);
});
