// ADR-057: danh sách và ô tìm của tab Thư viện chỉ báo, kiểm trên catalog.json thật do Python sinh ra.
// (Tên, định nghĩa có đủ hay không do tests/test_ssi_quant_catalog.py kiểm.)
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { englishName, formulaSteps, libraryFigures, searchItems, searchText, toListItems } from "../lib/quant-view.ts";

const catalog = JSON.parse(readFileSync(new URL("../../foundation/quant/catalog.json", import.meta.url), "utf8"));
const items = toListItems(catalog);
const texts = items.map(searchText);
const find = (query) => searchItems(items, texts, query).map((item) => item.id);

test("mỗi dòng có tên gọi thay cho mã hàm và định nghĩa bằng lời", () => {
  assert.equal(items.length, catalog.totals.entries);
  for (const item of items) {
    assert.notEqual(item.title, item.name, item.id);
    assert.ok(item.text && !item.text.includes("`"), item.id);
  }
});

test("gõ tên quen thuộc, có dấu hay không dấu, thì đúng chỉ báo đó đứng đầu", () => {
  for (const [query, id] of [
    ["bollinger", "ta.bbands"], ["dải bollinger", "ta.bbands"], ["dai bollinger", "ta.bbands"], ["bollinger bands", "ta.bbands"],
    ["rsi", "ta.rsi"], ["relative strength index", "ta.rsi"], ["macd", "ta.macd"], ["roe", "fa.RT_PRT_ROE"],
    ["nến búa", "cdl.CDL_HAMMER"], ["nen bua", "cdl.CDL_HAMMER"], ["hammer", "cdl.CDL_HAMMER"], ["sao mai", "cdl.CDL_MORNINGSTAR"],
    ["RT_PRT_ROE", "fa.RT_PRT_ROE"], ["ta.bbands", "ta.bbands"],
  ]) {
    assert.equal(find(query)[0], id, query);
  }
});

test("ô tìm trống giữ nguyên thư viện, từ lạ không ra gì, nhiều từ thì phải có đủ", () => {
  assert.deepEqual(find("  "), items.map((item) => item.id));
  assert.deepEqual(find("khongcochibaonay"), []);
  assert.deepEqual(find("bollinger khongcochibaonay"), []);
  const both = find("độ lệch chuẩn");
  assert.ok(both.length > 1 && both.length < items.length);
});

test("tách công thức thành từng bước không làm mất chữ nào", () => {
  for (const entry of catalog.entries) {
    assert.equal(formulaSteps(entry.summary).join("; "), entry.summary.replace(/;\s+/g, "; ").trim(), entry.id);
  }
  assert.deepEqual(formulaSteps("`a; b` rồi `c`; `d`"), ["`a; b` rồi `c`", "`d`"]);
});

test("con số tóm tắt thư viện khớp từng mục trong catalog", () => {
  const { entries, totals } = catalog, uses = (stage) => entries.filter((entry) => entry.usage.stage === stage).length;
  const figures = libraryFigures(catalog, items);
  assert.equal(figures.available, entries.filter((entry) => ["implemented", "partial"].includes(entry.status)).length);
  assert.deepEqual([figures.ssiCalls, figures.trialCalls], [uses("production"), uses("shadow")]);
  assert.deepEqual([figures.gen6, figures.gen6Matched], [entries.filter((entry) => entry.usage.gen6).length, entries.filter((entry) => entry.usage.gen6 && entry.parity.status === "matched").length]);
  assert.ok(figures.ssiCalls > 0 && figures.gen6 > 0 && figures.available <= totals.entries);
  assert.equal(libraryFigures({ totals: {} }, []).available, 0);
});

test("tên quốc tế không lặp lại khi tên gọi đã có sẵn", () => {
  assert.equal(englishName({ title: "Dải Bollinger", title_en: "Bollinger Bands" }), "Bollinger Bands");
  assert.equal(englishName({ title: "Supertrend – Đường bám xu hướng", title_en: "Supertrend" }), null);
  assert.equal(englishName({}), null);
});

test("catalog bản cũ chưa có tên và định nghĩa vẫn dựng được danh sách", () => {
  const old = catalog.entries.slice(0, 3).map((entry) => {
    const copy = { ...entry };
    for (const key of ["title", "title_en", "plain", "reading", "symbols", "input_labels"]) delete copy[key];
    return copy;
  });
  for (const [index, item] of toListItems({ ...catalog, entries: old }).entries()) {
    assert.deepEqual([item.title, item.titleEn, item.text], [old[index].name, null, old[index].summary]);
  }
});
