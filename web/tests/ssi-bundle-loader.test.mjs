// ADR-046: bundle SSI ~11 MB chỉ được tải khi nhánh main có bản mới hơn bản đi kèm lần deploy,
// và chỉ một lần cho mọi lượt xem. Mạng lỗi hay dữ liệu hỏng không được làm mất bản đang dùng.
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { createBundleLoader } from "../lib/ssi-bundle-loader.ts";

const T1 = "2026-12-24T04:38:40.100000+00:00";
const T2 = "2026-12-24T06:40:15.200000+00:00";
const T3 = "2026-12-24T07:39:41.808688+00:00";
const bundle = (generated_at) => ({ generated_at });

/** Nguồn giả: đếm số lần gọi và cho đổi câu trả lời giữa chừng. */
function harness({ bundled = bundle(T1), stamp = T1, remote = bundle(T1) } = {}) {
  const state = { stamp, remote, clock: 1_000, calls: { bundled: 0, stamp: 0, download: 0 } };
  const load = createBundleLoader({
    bundled: () => { state.calls.bundled += 1; return bundled; },
    latestStamp: async () => { state.calls.stamp += 1; if (state.stamp instanceof Error) throw state.stamp; return state.stamp; },
    download: async () => { state.calls.download += 1; if (state.remote instanceof Error) throw state.remote; return state.remote; },
    checkEveryMs: 60_000,
    now: () => state.clock,
  });
  return { state, load };
}

test("bản đi kèm lần deploy đã mới nhất: không tải bundle, chỉ kiểm schema một lần", async () => {
  const { state, load } = harness();
  for (let view = 0; view < 20; view += 1) assert.equal((await load()).generated_at, T1);
  assert.deepEqual(state.calls, { bundled: 1, stamp: 1, download: 0 });
});

test("main mới hơn: 50 lượt xem đến cùng lúc dùng chung một lần tải", async () => {
  const { state, load } = harness({ stamp: T2, remote: bundle(T2) });
  const results = await Promise.all(Array.from({ length: 50 }, () => load()));
  assert.ok(results.every((value) => value.generated_at === T2));
  assert.deepEqual(state.calls, { bundled: 1, stamp: 1, download: 1 });
});

test("bản đã tải được giữ lại; chỉ hỏi lại main sau mỗi chu kỳ và chỉ tải khi có bản mới", async () => {
  const { state, load } = harness({ stamp: T2, remote: bundle(T2) });
  await load();
  state.clock += 59_999;
  await load();
  assert.equal(state.calls.stamp, 1);
  state.clock += 60_000;
  await load();
  assert.deepEqual(state.calls, { bundled: 1, stamp: 2, download: 1 });
  Object.assign(state, { stamp: T3, remote: bundle(T3), clock: state.clock + 60_000 });
  assert.equal((await load()).generated_at, T3);
  assert.equal(state.calls.download, 2);
});

test("main cũ hơn bản deploy (CDN chưa cập nhật): giữ bản deploy, không tải", async () => {
  const { state, load } = harness({ bundled: bundle(T3), stamp: T2, remote: bundle(T2) });
  assert.equal((await load()).generated_at, T3);
  assert.equal(state.calls.download, 0);
});

test("con trỏ đã mới nhưng CDN còn trả bundle cũ: giữ bản đang có, không tải lại ở từng lượt xem", async () => {
  const { state, load } = harness({ bundled: bundle(T2), stamp: T3, remote: bundle(T1) });
  for (let view = 0; view < 10; view += 1) assert.equal((await load()).generated_at, T2);
  assert.equal(state.calls.download, 1);
  Object.assign(state, { remote: bundle(T3), clock: state.clock + 60_000 });
  assert.equal((await load()).generated_at, T3);
});

test("mất mạng, bản hỏng hay mốc thời gian sai: tiếp tục dùng bản tốt gần nhất rồi tự hồi phục", async () => {
  for (const broken of [
    { stamp: new Error("mất mạng") },
    { stamp: null },
    { stamp: "không phải ngày" },
    { stamp: T2, remote: new Error("đứt giữa chừng") },
    { stamp: T2, remote: null },
  ]) {
    const { state, load } = harness(broken);
    assert.equal((await load()).generated_at, T1);
    Object.assign(state, { stamp: T3, remote: bundle(T3), clock: state.clock + 60_000 });
    assert.equal((await load()).generated_at, T3);
  }
});

test("bản đi kèm lần deploy sai schema: tải bản trên main dù không đọc được con trỏ", async () => {
  const { state, load } = harness({ bundled: null, stamp: null, remote: bundle(T2) });
  assert.equal((await load()).generated_at, T2);
  assert.deepEqual(state.calls, { bundled: 1, stamp: 0, download: 1 });
});

test("không có bản nào dùng được: trả null, lần kiểm sau thử lại", async () => {
  const { state, load } = harness({ bundled: null, remote: null });
  assert.equal(await load(), null);
  assert.equal(await load(), null);
  assert.equal(state.calls.download, 1);
  Object.assign(state, { remote: bundle(T3), clock: state.clock + 60_000 });
  assert.equal((await load()).generated_at, T3);
});

test("con trỏ pipeline ghi mang đúng mốc của bundle đang commit", () => {
  const readJson = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), "utf8"));
  const pointer = readJson("../../output/serving/ssi/current/metadata.json");
  const committed = readJson("../data/ssi-independent-dashboard.json");
  assert.equal(pointer.generated_at, committed.generated_at);
  assert.equal(pointer.source_provenance.raw_release_id, committed.source_provenance.raw_release_id);
  assert.ok(Number.isFinite(Date.parse(pointer.generated_at)));
});
