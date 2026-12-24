// ADR-046, ADR-052, ADR-055: bundle SSI ~11 MB chỉ được tải khi pipeline vừa xuất bản bản mới, và chỉ một lần
// cho mọi lượt xem. Mạng lỗi hay dữ liệu hỏng không được làm mất bản đang dùng. Bundle luôn đi kèm commit của nó
// để biểu đồ và IC được đọc ở cùng lượt chạy.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { createBundleLoader } from "../lib/ssi-bundle-loader.ts";
import { readScreen } from "./screens.mjs";

const RETRY_MS = 15_000;

/**
 * Kho giả: `commits` là bundle ở từng commit (Error = đứt mạng, null = không qua bước kiểm), `head` là commit mới
 * nhất. Ref không bắt đầu bằng "c" là tên nhánh.
 */
function harness({ commits = { c1: "lượt 1" }, head = "c1" } = {}) {
  const state = { commits, head, clock: 1_000, downloads: 0, failedAt: [] };
  const load = createBundleLoader({
    latestRef: async () => state.head,
    isImmutable: (ref) => ref.startsWith("c"),
    downloadAt: async (ref) => {
      state.downloads += 1;
      const value = state.commits[ref];
      if (value instanceof Error) throw value;
      return value ? { run: value } : null;
    },
    onError: (_error, ref) => state.failedAt.push(ref),
    retryAfterMs: RETRY_MS,
    now: () => state.clock,
  });
  return { state, load };
}
const seen = async (load) => { const value = await load(); return value && [value.ref, value.bundle.run]; };

test("commit chưa đổi: tải một lần rồi dùng mãi", async () => {
  const { state, load } = harness();
  for (let view = 0; view < 20; view += 1) {
    assert.deepEqual(await seen(load), ["c1", "lượt 1"]);
    state.clock += 600_000;
  }
  assert.equal(state.downloads, 1);
});

test("50 lượt xem đến cùng lúc dùng chung một lần tải và cùng một bản trong bộ nhớ", async () => {
  const { state, load } = harness();
  const results = await Promise.all(Array.from({ length: 50 }, () => load()));
  assert.ok(results.every((value) => value.bundle === results[0].bundle));
  assert.equal(state.downloads, 1);
});

test("pipeline xuất bản bản mới: lượt xem kế tiếp nhận ngay bản mới, chỉ tải một lần", async () => {
  const { state, load } = harness();
  await load();
  Object.assign(state, { commits: { ...state.commits, c2: "lượt 2" }, head: "c2" });
  const results = await Promise.all(Array.from({ length: 50 }, () => seen(load)));
  assert.ok(results.every(([ref, run]) => ref === "c2" && run === "lượt 2"));
  assert.equal(state.downloads, 2);
});

test("nhánh bị đưa về commit cũ (khôi phục số): web theo đúng bản đó", async () => {
  const { state, load } = harness({ commits: { c1: "lượt 1", c2: "lượt 2" }, head: "c2" });
  await load();
  state.head = "c1";
  assert.deepEqual(await seen(load), ["c1", "lượt 1"]);
});

test("đứt mạng hay bản hỏng ở commit mới: giữ nguyên bản cũ cùng commit của nó, 15 giây sau thử lại", async () => {
  for (const broken of [new Error("đứt giữa chừng"), null]) {
    const { state, load } = harness();
    await load();
    Object.assign(state, { commits: { ...state.commits, c2: broken }, head: "c2" });
    for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["c1", "lượt 1"]);
    assert.equal(state.downloads, 2);
    Object.assign(state, { commits: { ...state.commits, c2: "lượt 2" }, clock: state.clock + RETRY_MS });
    assert.deepEqual(await seen(load), ["c2", "lượt 2"]);
    assert.deepEqual(state.failedAt, ["c2"]);
  }
});

test("bước tải ném lỗi ngay lập tức: không kẹt, vẫn trả bản đang có rồi thử lại", async () => {
  let ref = "c1", clock = 1_000, broken = false;
  const load = createBundleLoader({
    latestRef: async () => ref,
    isImmutable: () => true,
    downloadAt: (at) => { if (broken) throw new Error("hỏng ngay"); return Promise.resolve({ run: at }); },
    retryAfterMs: RETRY_MS,
    now: () => clock,
  });
  assert.deepEqual(await seen(load), ["c1", "c1"]);
  ref = "c2"; broken = true;
  assert.deepEqual(await seen(load), ["c1", "c1"]);
  broken = false; clock += RETRY_MS;
  assert.deepEqual(await seen(load), ["c2", "c2"]);
});

test("chỉ biết tên nhánh (chưa hỏi được commit): vẫn có số, 15 giây xem lại một lần", async () => {
  const { state, load } = harness({ commits: { "serving-ssi": "lượt 1" }, head: "serving-ssi" });
  for (let view = 0; view < 10; view += 1) assert.deepEqual(await seen(load), ["serving-ssi", "lượt 1"]);
  assert.equal(state.downloads, 1);
  Object.assign(state, { commits: { "serving-ssi": "lượt 2" }, clock: state.clock + RETRY_MS });
  assert.deepEqual(await seen(load), ["serving-ssi", "lượt 2"]);
  assert.equal(state.downloads, 2);
});

test("chưa tải được bản nào: trả null, 15 giây sau thử lại", async () => {
  for (const broken of [new Error("mất mạng"), null]) {
    const { state, load } = harness({ commits: { c1: broken } });
    assert.deepEqual(await Promise.all([load(), load()]), [null, null]);
    assert.equal(await load(), null);
    assert.equal(state.downloads, 1);
    Object.assign(state, { commits: { c1: "lượt 1" }, clock: state.clock + RETRY_MS });
    assert.deepEqual(await seen(load), ["c1", "lượt 1"]);
  }
});

test("mọi file một trang SSI ghép lại đều thuộc cùng một lượt: nhãn bản chấm điểm, bundle, lịch sử từng bản", () => {
  const metadata = readScreen("ssi/current/metadata.json"), bundle = readScreen("ssi/current/dashboard.json");
  assert.equal(metadata.generated_at, bundle.generated_at);
  assert.equal(metadata.primary_version, bundle.primary_version);
  assert.equal(metadata.source_provenance.raw_release_id, bundle.source_provenance.raw_release_id);
  for (const version of bundle.scoring_versions) {
    const history = readScreen(`ssi/current/history/${version}.json`), { signal_date, summary, latest } = bundle.versions[version];
    assert.equal(history.version, version);
    assert.equal(history.rows.length, summary.history_rows);
    const newest = new Map(history.rows.filter((row) => row.signal_date === signal_date).map((row) => [row.pred_id, row.score_trade]));
    assert.deepEqual(newest, new Map(latest.map((row) => [row.pred_id, row.score_trade])));
  }
});
