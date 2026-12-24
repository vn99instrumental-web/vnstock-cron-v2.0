// ADR-046, ADR-052: bundle SSI ~11 MB chỉ được tải khi pipeline vừa xuất bản bản mới, và chỉ một lần cho mọi
// lượt xem. Mạng lỗi hay dữ liệu hỏng không được làm mất bản đang dùng. Bundle luôn đi kèm commit của nó để
// biểu đồ và IC được đọc ở cùng lượt chạy.
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { createBundleLoader } from "../lib/ssi-bundle-loader.ts";

const T1 = "2026-12-24T04:38:40.100000+00:00";
const T2 = "2026-12-24T06:40:15.200000+00:00";
const T3 = "2026-12-24T07:39:41.808688+00:00";
const RETRY_MS = 15_000;
const bundle = (generated_at) => ({ generated_at });

/**
 * Kho giả: `commits` là bundle ở từng commit (Error = đứt mạng, null = hỏng), `head` là commit mới nhất,
 * `stamps` là mốc con trỏ báo khi khác bundle. Ref không bắt đầu bằng "c" là tên nhánh.
 */
function harness({ commits = { c1: bundle(T1) }, head = "c1", shipped = null } = {}) {
  const state = { commits, stamps: {}, head, shipped, clock: 1_000, calls: { stamp: 0, download: 0, shipped: 0 }, failedAt: [] };
  const at = (ref) => {
    const value = state.commits[ref];
    if (value instanceof Error) throw value;
    return value ?? null;
  };
  const load = createBundleLoader({
    latestRef: async () => state.head,
    isImmutable: (ref) => ref.startsWith("c"),
    stampAt: async (ref) => { state.calls.stamp += 1; return state.stamps[ref] ?? at(ref)?.generated_at ?? null; },
    downloadAt: async (ref) => { state.calls.download += 1; return at(ref); },
    bundled: async () => { state.calls.shipped += 1; return state.shipped; },
    onError: (_error, ref) => state.failedAt.push(ref),
    retryAfterMs: RETRY_MS,
    now: () => state.clock,
  });
  return { state, load };
}
const seen = async (load) => { const value = await load(); return value && [value.ref, value.bundle.generated_at]; };

test("commit chưa đổi: tải một lần rồi dùng mãi, không hỏi gì thêm", async () => {
  const { state, load } = harness();
  for (let view = 0; view < 20; view += 1) {
    assert.deepEqual(await seen(load), ["c1", T1]);
    state.clock += 600_000;
  }
  assert.deepEqual(state.calls, { stamp: 0, download: 1, shipped: 0 });
});

test("50 lượt xem đến cùng lúc dùng chung một lần tải và cùng một bản trong bộ nhớ", async () => {
  const { state, load } = harness();
  const results = await Promise.all(Array.from({ length: 50 }, () => load()));
  assert.ok(results.every((value) => value.bundle === results[0].bundle));
  assert.equal(state.calls.download, 1);
});

test("pipeline xuất bản bản mới: lượt xem kế tiếp nhận ngay bản mới, chỉ tải một lần", async () => {
  const { state, load } = harness();
  await load();
  Object.assign(state, { commits: { ...state.commits, c2: bundle(T2) }, head: "c2" });
  const results = await Promise.all(Array.from({ length: 50 }, () => seen(load)));
  assert.ok(results.every(([ref, stamp]) => ref === "c2" && stamp === T2));
  assert.deepEqual(state.calls, { stamp: 1, download: 2, shipped: 0 });
});

test("nhánh có commit khác nhưng số không đổi: chỉ đọc con trỏ, giữ bundle, đổi sang commit mới", async () => {
  const { state, load } = harness();
  const before = await load();
  Object.assign(state, { commits: { ...state.commits, c2: bundle(T1) }, head: "c2" });
  const after = await load();
  assert.equal(after.ref, "c2");
  assert.equal(after.bundle, before.bundle);
  assert.deepEqual(state.calls, { stamp: 1, download: 1, shipped: 0 });
});

test("nhánh bị đưa về commit cũ (khôi phục số): web theo đúng bản đó", async () => {
  const { state, load } = harness({ commits: { c1: bundle(T1), c2: bundle(T2) }, head: "c2" });
  await load();
  state.head = "c1";
  assert.deepEqual(await seen(load), ["c1", T1]);
});

test("đứt mạng hay bản hỏng ở commit mới: giữ nguyên bản cũ cùng commit của nó, 15 giây sau thử lại", async () => {
  for (const broken of [new Error("đứt giữa chừng"), null]) {
    const { state, load } = harness();
    await load();
    Object.assign(state, { commits: { ...state.commits, c2: broken }, head: "c2" });
    for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["c1", T1]);
    assert.equal(state.calls.stamp, 1);
    Object.assign(state, { commits: { ...state.commits, c2: bundle(T2) }, clock: state.clock + RETRY_MS });
    assert.deepEqual(await seen(load), ["c2", T2]);
    assert.deepEqual(state.failedAt, ["c2"]);
  }
});

test("con trỏ đã báo bản mới nhưng bundle hỏng: vẫn giữ bản cũ, không trộn commit mới với số cũ", async () => {
  const { state, load } = harness();
  await load();
  Object.assign(state, { commits: { ...state.commits, c2: null }, stamps: { c2: T2 }, head: "c2" });
  for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["c1", T1]);
  assert.deepEqual(state.calls, { stamp: 1, download: 2, shipped: 0 });
});

test("chỉ biết tên nhánh (chưa hỏi được commit): vẫn có số, 15 giây xem lại một lần", async () => {
  const { state, load } = harness({ commits: { main: bundle(T1) }, head: "main" });
  for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["main", T1]);
  assert.deepEqual(state.calls, { stamp: 0, download: 1, shipped: 0 });
  Object.assign(state, { commits: { main: bundle(T2) }, clock: state.clock + RETRY_MS });
  assert.deepEqual(await seen(load), ["main", T2]);
  assert.deepEqual(state.calls, { stamp: 1, download: 2, shipped: 0 });
});

test("chưa tải được bản nào: dùng bản đi kèm lần dựng web cùng commit của nó, rồi tự lên bản mới", async () => {
  const { state, load } = harness({ commits: { c2: new Error("mất mạng") }, head: "c2", shipped: { ref: "c0", bundle: bundle(T1) } });
  for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["c0", T1]);
  assert.deepEqual(state.calls, { stamp: 0, download: 1, shipped: 1 });
  Object.assign(state, { commits: { c2: bundle(T3) }, clock: state.clock + RETRY_MS });
  assert.deepEqual(await seen(load), ["c2", T3]);
});

test("không có bản nào dùng được: trả null, 15 giây sau thử lại", async () => {
  const { state, load } = harness({ commits: { c1: null } });
  assert.equal(await load(), null);
  assert.equal(await load(), null);
  assert.equal(state.calls.download, 1);
  Object.assign(state, { commits: { c1: bundle(T3) }, clock: state.clock + RETRY_MS });
  assert.deepEqual(await seen(load), ["c1", T3]);
});

test("pipeline ghi con trỏ, bundle trang đọc và bản đi kèm web trong cùng một lượt", () => {
  const readJson = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), "utf8"));
  const pointer = readJson("../../output/serving/ssi/current/metadata.json");
  assert.ok(Number.isFinite(Date.parse(pointer.generated_at)));
  for (const path of ["../../output/serving/ssi/current/dashboard.json", "../data/ssi-independent-dashboard.json"]) {
    const committed = readJson(path);
    assert.equal(pointer.generated_at, committed.generated_at, path);
    assert.equal(pointer.source_provenance.raw_release_id, committed.source_provenance.raw_release_id, path);
  }
});
