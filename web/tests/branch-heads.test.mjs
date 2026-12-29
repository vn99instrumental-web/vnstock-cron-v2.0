// ADR-052, ADR-055: web hỏi GitHub commit mới nhất của từng nhánh rồi đọc mọi file ở đúng commit đó.
// Chạy: npm test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  branchOf, createPoller, isCommit, lsRefsRequest, parseLsRefs, processWide, SCREEN_BRANCHES,
} from "../lib/data-source/branch-heads.ts";

const A = "a920dbe57fcef56418ce19d12b3a3c86d304d736";
const B = "2be4cad8d1c0f0b7e6a59c3d2e1f0a9b8c7d6e5f";

test("chỉ mã commit đủ 40 ký tự mới được coi là không đổi", () => {
  assert.ok(isCommit(A));
  for (const ref of ["main", A.slice(0, 39), `${A}0`, A.toUpperCase(), "", "refs/heads/main"]) assert.ok(!isCommit(ref), ref);
});

test("web đọc màn hình đúng nhánh và thư mục mà pipeline xuất bản; sổ cái và phần còn lại ở main", () => {
  const publisher = readFileSync(new URL("../../scripts/serving_branch.py", import.meta.url), "utf8");
  const published = [...publisher.matchAll(/Screens\("(serving-[a-z0-9]+)", "([^"]+)"/g)].map(([, branch, folder]) => ({ folder: `${folder}/`, branch }));
  assert.deepEqual(SCREEN_BRANCHES, published);
  assert.equal(branchOf("output/serving/ssi/current/dashboard.json.gz"), "serving-ssi");
  assert.equal(branchOf("output/serving/vnstock6/current/history/v6.4.18.json.gz"), "serving-gen6");
  for (const path of [
    "output/serving/ssi/history-bootstrap/current.json", "output/history/ssi-independent/predictions/2026-12-24.jsonl",
    "output/history/vnstock6/predictions/2026-12-24.jsonl", "output/vnstock6-preview/dashboard.json",
    "output/calculation-status/pair.json", "comparison/gen6-retirement-gate.json", "config/vnstock6.json",
    "config/gen6_ssi_parity.json",
  ]) assert.equal(branchOf(path), "main", path);
});

test("yêu cầu hỏi nhánh đúng định dạng giao thức Git v2", () => {
  assert.equal(
    lsRefsRequest(["main", "serving-ssi"]),
    "0014command=ls-refs\n0016object-format=sha1" + "0001" + "001fref-prefix refs/heads/main\n0026ref-prefix refs/heads/serving-ssi\n" + "0000",
  );
});

test("đọc câu trả lời của GitHub: đủ nhánh, đúng commit; câu trả lời lạ thì không có nhánh nào", () => {
  const answer = `003d${A} refs/heads/main\n0044${B} refs/heads/serving-ssi\n0000`;
  assert.deepEqual([...parseLsRefs(answer)], [["main", A], ["serving-ssi", B]]);
  for (const other of ["", "0000", "<html>503</html>", `003d${A} refs/tags/v1\n0000`]) assert.equal(parseLsRefs(other).size, 0);
});

/** Nguồn giả: đếm số lần đọc, đổi được câu trả lời và đồng hồ. */
function harness(answer) {
  const state = { answer, clock: 1_000, reads: 0, errors: [] };
  const load = createPoller({
    read: async () => {
      state.reads += 1;
      if (state.answer instanceof Error) throw state.answer;
      return state.answer;
    },
    onError: (error) => state.errors.push(error.message),
    checkEveryMs: 15_000,
    now: () => state.clock,
  });
  return { state, load };
}

test("50 lượt xem đến cùng lúc chờ chung một lần hỏi; trong 15 giây sau không hỏi lại", async () => {
  const { state, load } = harness(A);
  assert.deepEqual(new Set(await Promise.all(Array.from({ length: 50 }, () => load()))), new Set([A]));
  state.clock += 14_999;
  assert.equal(await load(), A);
  assert.equal(state.reads, 1);
});

test("hết 15 giây thì lượt xem kế tiếp chờ câu trả lời mới, không nhận số cũ", async () => {
  const { state, load } = harness(A);
  await load();
  Object.assign(state, { answer: B, clock: state.clock + 15_000 });
  assert.equal(await load(), B);
  assert.equal(state.reads, 2);
});

test("GitHub lỗi: giữ câu trả lời gần nhất, 15 giây sau mới hỏi lại; chưa có lần nào thì trả null", async () => {
  const { state, load } = harness(new Error("mất mạng"));
  assert.equal(await load(), null);
  assert.equal(await load(), null);
  assert.equal(state.reads, 1);
  Object.assign(state, { answer: A, clock: state.clock + 15_000 });
  assert.equal(await load(), A);
  Object.assign(state, { answer: new Error("mất mạng"), clock: state.clock + 15_000 });
  assert.equal(await load(), A);
  assert.equal(await load(), A);
  assert.equal(state.reads, 3);
  assert.deepEqual(state.errors, ["mất mạng", "mất mạng"]);
});

test("máy chủ vừa bật lúc GitHub hỏng: dùng bản nhớ ngoài tiến trình; khỏi lỗi thì theo câu trả lời mới", async () => {
  const state = { live: new Error("mất mạng"), kept: A, clock: 1_000, keptReads: 0 };
  const answer = async (value) => { if (value instanceof Error) throw value; return value; };
  const load = createPoller({
    read: () => answer(state.live),
    remembered: () => { state.keptReads += 1; return answer(state.kept); },
    checkEveryMs: 15_000,
    now: () => state.clock,
  });
  assert.equal(await load(), A);
  Object.assign(state, { live: B, clock: state.clock + 15_000 });
  assert.equal(await load(), B);
  // Đã có câu trả lời thật thì bản nhớ (cũ hơn) không bao giờ được thay vào, nhưng vẫn được gọi để theo kịp.
  Object.assign(state, { live: new Error("mất mạng"), clock: state.clock + 15_000 });
  assert.equal(await load(), B);
  assert.equal(state.keptReads, 3);
});

test("GitHub đã trả lời thì không chờ bản nhớ; cả hai cùng lỗi thì trả null", async () => {
  const never = () => new Promise(() => {});
  assert.equal(await createPoller({ read: async () => A, remembered: never, checkEveryMs: 15_000 })(), A);
  const broken = async () => { throw new Error("mất mạng"); };
  assert.equal(await createPoller({ read: broken, remembered: broken, checkEveryMs: 15_000 })(), null);
});

test("hàm đọc ném lỗi ngay lập tức: vẫn giữ bản đang có và vẫn hỏi lại ở nhịp sau", async () => {
  let clock = 1_000, live = () => Promise.resolve(A);
  const load = createPoller({ read: () => live(), checkEveryMs: 15_000, now: () => clock });
  assert.equal(await load(), A);
  live = () => { throw new Error("hỏng ngay"); };
  clock += 15_000;
  assert.equal(await load(), A);
  live = () => Promise.resolve(B);
  clock += 15_000;
  assert.equal(await load(), B);
});

test("trang và API dùng chung một bản dù module bị đóng gói hai lần", async () => {
  const copy = await import("../lib/data-source/branch-heads.ts?ban-sao");
  assert.notEqual(copy.processWide, processWide);
  let created = 0;
  const create = () => ({ id: (created += 1) });
  assert.equal(processWide("test", create), copy.processWide("test", create));
  assert.equal(created, 1);
});
