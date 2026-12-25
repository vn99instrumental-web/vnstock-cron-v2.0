// Bộ lọc tab Lịch sử SSI (ADR-049): lọc trên toàn bộ lịch sử SSI mới nhất phải đủ và đúng dòng, không cắt bớt.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { HISTORY_PAGE_SIZE, historyHref, historyPage, parseHistoryQuery } from "../lib/history-query.ts";
import { readScreen } from "./screens.mjs";

const { primary_version: primary, scoring_versions: versions } = readScreen("ssi/current/metadata.json");
const historyOf = (version) => readScreen(`ssi/current/history/${version}.json`).rows;
const everything = parseHistoryQuery({});

/** Mọi dòng khớp, gom từ tất cả các trang. */
function allPages(rows, query) {
  const { totalPages } = historyPage(rows, query);
  return Array.from({ length: totalPages }, (_, index) => historyPage(rows, { ...query, page: index + 1 }).rows).flat();
}

test("đọc URL: chuẩn hóa mã, bỏ qua giá trị sai dạng, tham số lặp lấy giá trị đầu", () => {
  assert.deepEqual(everything, { date: "", symbol: "", decision: "", page: 1 });
  assert.deepEqual(
    parseHistoryQuery({ date: "2026-12-24", symbol: " fpt ", decision: "STRONG BUY", page: "3" }),
    { date: "2026-12-24", symbol: "FPT", decision: "STRONG BUY", page: 3 },
  );
  assert.deepEqual(parseHistoryQuery({ date: "24/12/2026", symbol: "", decision: "buy", page: "0" }), everything);
  assert.deepEqual(parseHistoryQuery({ symbol: ["acb", "FPT"], date: [], page: ["2", "9"] }), { ...everything, symbol: "ACB", page: 2 });
  for (const page of ["-1", "abc", "2.5", "1e99", "NaN", ""]) assert.equal(parseHistoryQuery({ page }).page, 1, page);
});

test("mỗi mã, mỗi ngày, mỗi khuyến nghị đều tìm lại đủ dòng trong sổ của mọi bản", () => {
  // Bản vừa thêm mới có sổ của vài phiên (ADR-058), nên chỉ đòi sổ dài ở bản chính.
  assert.ok(historyOf(primary).length > 200, "sổ phải dài hơn 200 dòng mà tab từng hiện");
  for (const version of versions) {
    const history = historyOf(version);
    assert.ok(history.length > 0, version);
    assert.deepEqual(allPages(history, everything), history);
    for (const [field, query] of [["symbol", "symbol"], ["signal_date", "date"], ["decision", "decision"]]) {
      for (const value of new Set(history.map((row) => row[field]))) {
        const found = allPages(history, { ...everything, [query]: value });
        assert.deepEqual(found, history.filter((row) => row[field] === value), `${version} ${field}=${value}`);
      }
    }
  }
});

test("ghép điều kiện; không khớp thì rỗng; trang vượt quá trả trang cuối", () => {
  const history = historyOf(primary);
  const row = history.at(-1);
  const one = historyPage(history, { date: row.signal_date, symbol: row.symbol, decision: row.decision, page: 1 });
  assert.deepEqual(one.rows, history.filter((item) => item.signal_date === row.signal_date && item.symbol === row.symbol));
  assert.deepEqual(historyPage(history, { ...everything, symbol: "KHONGCO" }), { rows: [], total: 0, page: 1, totalPages: 1 });
  const last = historyPage(history, { ...everything, page: 9999 });
  assert.equal(last.page, last.totalPages);
  assert.ok(last.rows.length > 0 && last.rows.length <= HISTORY_PAGE_SIZE);
});

test("link sang trang giữ nguyên bản chấm điểm và bộ lọc", () => {
  const query = { date: "2026-12-24", symbol: "FPT", decision: "STRONG BUY", page: 1 };
  const url = new URL(historyHref("/ssi/history", primary, query, 4), "http://x");
  assert.equal(url.pathname, "/ssi/history");
  assert.equal(url.searchParams.get("version"), primary);
  assert.deepEqual(parseHistoryQuery(Object.fromEntries(url.searchParams)), { ...query, page: 4 });
  assert.equal(historyHref("/ssi/history", "v", everything, 1), "/ssi/history?version=v");
});
