// Đường quay về sau đăng nhập (ADR-049): giữ ngày và bộ lọc trong link đã lưu, không mở được trang ngoài.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { DEFAULT_DASHBOARD_PATH, returnPath, safeNextPath } from "../lib/default-route.ts";

/** Middleware ghi `next`, trang đăng nhập đọc lại. */
const roundTrip = (pathname, search) => {
  const login = new URL("https://app.test/login");
  login.searchParams.set("next", returnPath(pathname, search));
  return safeNextPath(new URL(login.href).searchParams.get("next"));
};

test("link tín hiệu và link bộ lọc mở lại đúng trang sau khi đăng nhập", () => {
  assert.equal(roundTrip("/ssi/history/ssi_4550e46cda3a81513502", "?date=2026-12-24"), "/ssi/history/ssi_4550e46cda3a81513502?date=2026-12-24");
  assert.equal(roundTrip("/ssi/history", "?version=ssi-v4.18-independent&decision=STRONG%20BUY&page=2"), "/ssi/history?version=ssi-v4.18-independent&decision=STRONG+BUY&page=2");
  assert.equal(roundTrip("/ssi/today", ""), "/ssi/today");
  const search = new URL(roundTrip("/thu-vien", "?q=khối%20ngoại&group=ta"), "https://app.test").searchParams;
  assert.deepEqual(Object.fromEntries(search), { q: "khối ngoại", group: "ta" });
});

test("bỏ tham số nội bộ của Next; đường quá dài thì chỉ giữ tên trang", () => {
  assert.equal(returnPath("/ssi/history", "?_rsc=1abc"), "/ssi/history");
  assert.equal(returnPath("/ssi/history", "?symbol=FPT&_rsc=1abc"), "/ssi/history?symbol=FPT");
  assert.equal(roundTrip("/ssi/history", `?symbol=${"A".repeat(600)}`), "/ssi/history");
});

test("không đưa người dùng ra trang ngoài", () => {
  for (const next of ["//evil.test", "https://evil.test", "/\\evil.test", "/\t/evil.test", "javascript:alert(1)", "", null, undefined, `/${"a".repeat(600)}`]) {
    assert.equal(safeNextPath(next), DEFAULT_DASHBOARD_PATH, String(next));
  }
  assert.equal(roundTrip("//evil.test", "?a=1"), DEFAULT_DASHBOARD_PATH);
  for (const search of ["?next=https://evil.test", "?next=//evil.test", "?a=%0d%0aLocation:%20https://evil.test", "?a=\\\\evil.test"]) {
    const target = new URL(roundTrip("/ssi/today", search), "https://app.test");
    assert.equal(target.origin + target.pathname, "https://app.test/ssi/today", search);
  }
});
