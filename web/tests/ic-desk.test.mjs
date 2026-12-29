// Tab Chất lượng (IC) của giao diện "Bàn giao dịch" (ADR-067). IC do pipeline Python tính; ở đây kiểm web sắp đúng số
// nào vào ô nào, không rơi mất nhóm hay ngành, và các mốc kết luận đứng đúng chỗ trên trục thời gian.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { labelRows, reviewMilestones, reviewSets } from "../components/desk/ic-review.ts";
import { groupName, versionGroup } from "../components/desk/text.ts";
import { cohortGroups, factorIcs, industryIcs, modelFit, signalVerdict } from "../lib/ic-read.ts";
import { FACTOR_GROUPS } from "../lib/interpret.ts";
import { readScreen } from "./screens.mjs";

const ic = readScreen("ssi/current/ic.json");
const GROUPS = [{ key: "score_trade", members: [] }, ...FACTOR_GROUPS];

// ── Tên gọi ──

test("gọi gộp các bản cùng dòng, bản lẻ thì gọi tên bản đó", () => {
  assert.equal(versionGroup(["SSI v4.19", "SSI v4.18", "SSI v4.17"]), "ba bản v4");
  assert.equal(versionGroup(["SSI v5.0"]), "v5.0");
  assert.equal(versionGroup(["SSI v4.19", "SSI v5.0"]), "v4.19, v5.0");
  assert.equal(versionGroup([]), "");
});

test("tên nhóm điểm bỏ phần tiếng Anh trong ngoặc và vẫn khác nhau trong cùng công thức", () => {
  const names = FACTOR_GROUPS.map((group) => groupName(group.label));
  for (const name of names) assert.doesNotMatch(name, /[()]/);
  assert.equal(new Set(names).size, names.length);
});

// ── Mốc kết luận ──

const review = {
  stage: "waiting", estimated_dates: { ic_review: "2027-01-14", statistical_review: "2027-04-22" },
  versions: [{ version: "a" }, { version: "b" }],
  trials: [{ version: "c", stage: "waiting", estimated_dates: { ic_review: "2027-02-05", statistical_review: "2027-05-14" } }],
};
const milestones = (input, latest, viewed = "c") => reviewMilestones(reviewSets(input), latest, viewed, (versions) => versions.join("+"));

test("mốc xếp theo ngày, phiên mới nhất đứng đầu trục, mốc cuối đứng cuối trục", () => {
  const { ahead, reached } = milestones(review, "2026-12-25");
  assert.deepEqual(ahead.map(({ date, name, kind, at }) => [date, name, kind, at]), [
    ["2026-12-25", "Phiên mới nhất", "now", 0],
    ["2027-01-14", "Mốc 1, a+b", "other", 14.3],
    ["2027-02-05", "Mốc 1, c", "own", 30],
    ["2027-04-22", "Mốc 2, a+b", "other", 84.3],
    ["2027-05-14", "Mốc 2, c", "own", 100],
  ]);
  assert.deepEqual(reached, []);
});

test("mốc đã tới thì rời trục và được gọi tên; tới hết thì không còn trục", () => {
  const partly = milestones(review, "2027-01-14", "a");
  assert.deepEqual(partly.reached, ["mốc 1 của a+b"]);
  assert.deepEqual(partly.ahead.map(({ name }) => name), ["Phiên mới nhất", "Mốc 1, c", "Mốc 2, a+b", "Mốc 2, c"]);
  assert.deepEqual(partly.ahead.map(({ kind }) => kind), ["now", "other", "own", "other"]);
  const done = milestones(review, "2027-06-01");
  assert.deepEqual(done.ahead, []);
  assert.equal(done.reached.length, 4);
});

test("không có bản chạy thử thì chỉ còn một bộ mốc", () => {
  assert.deepEqual(milestones({ ...review, trials: undefined }, "2026-12-25").ahead.map(({ name }) => name), ["Phiên mới nhất", "Mốc 1, a+b", "Mốc 2, a+b"]);
});

test("nhãn sát nhau xuống hàng dưới: không đè chữ nhau, và đường nối không cắt chữ nào", () => {
  const rowsOf = (at, width) => labelRows(at, at.map(() => width));
  assert.deepEqual(rowsOf([0, 14.3, 30, 84.3, 100], 9.5), [0, 0, 0, 0, 0]);
  assert.deepEqual(rowsOf([0, 12.1, 30, 82, 100], 15), [1, 0, 0, 0, 0]);
  assert.deepEqual(rowsOf([0, 5, 16], 14), [2, 1, 0]);
  // Nhãn dài thì xuống hàng, nhãn ngắn ở cùng khoảng cách thì không.
  assert.deepEqual(labelRows([0, 12, 24], [13, 11, 11]), [1, 0, 0]);
  for (let seed = 1; seed <= 400; seed += 1) {
    const random = (index) => Math.abs((Math.sin(seed * 12.9898 + index * 78.233) * 43758.5453) % 1);
    const at = [0, ...[0, 1, 2, 3].map((index) => random(index) * 100)].sort((a, b) => a - b), widths = at.map((_, index) => 8 + random(index + 9) * 8);
    const rows = labelRows(at, widths);
    at.forEach((left, index) => at.forEach((other, next) => {
      if (next <= index || other - left >= widths[index]) return;
      // Mốc `next` nằm trong bề ngang nhãn của `index`: nhãn của `index` phải ở hàng thấp hơn hẳn.
      assert.ok(rows[index] > rows[next], `${at} ${widths} ${rows}`);
    }));
  }
});

test("mốc trong dữ liệu thật: đủ mốc của mọi bản, đúng ngày pipeline ghi", () => {
  const sets = reviewSets(ic.version_review), versions = sets.flatMap((set) => set.versions);
  assert.deepEqual([...versions].sort(), [...ic.scoring_versions].sort());
  const { ahead, reached } = reviewMilestones(sets, ic.version_review.as_of, versions[0], (names) => names.join("+"));
  assert.equal(Math.max(0, ahead.length - 1) + reached.length, sets.length * 2);
  if (ahead.length) {
    assert.equal(ahead[0].at, 0);
    assert.equal(ahead.at(-1).at, 100);
    assert.deepEqual(ahead.map(({ at }) => at), ahead.map(({ at }) => at).sort((a, b) => a - b));
  }
});

// ── Bảng IC ──

test("kết luận về một chỉ báo theo độ tin cậy, dấu và mức trùng lặp", () => {
  assert.equal(signalVerdict(0.12, 2, 0.05), "GIỮ/tăng");
  assert.equal(signalVerdict(-0.12, -2.4, 0.05), "GIẢM/đảo");
  assert.equal(signalVerdict(0.03, 1.9, 0.09), "trùng lặp");
  assert.equal(signalVerdict(0.09, 1.9, 0.09), "yếu");
  assert.equal(signalVerdict(0.03, 1.9, 0.02), "yếu");
  assert.equal(signalVerdict(null, 3, 0.1), "");
});

test("bảng nhóm điểm giữ đúng mọi số của pipeline, không rơi nhóm hay chỉ báo nào", () => {
  for (const version of ic.scoring_versions) {
    const metrics = ic.metrics.filter((row) => row.config_version === version);
    const marginal = ic.marginal.filter((row) => row.version === version && row.indicator !== "_model_r2");
    const table = factorIcs(ic.metrics, ic.marginal, version, GROUPS);
    assert.deepEqual(table.map(({ key }) => key).sort(), [...new Set([...metrics.map((row) => row.factor), ...marginal.map((row) => row.factor)])].sort(), version);
    for (const { factor, horizon, ic: value, n } of metrics) {
      assert.deepEqual(table.find(({ key }) => key === factor).cells[horizon], { ic: value, n });
    }
    assert.equal(table.flatMap(({ signals }) => signals).length, new Set(marginal.map((row) => row.indicator)).size, version);
    for (const { factor, indicator, horizon, coef, tstat, univar_ic, n } of marginal) {
      const signal = table.find(({ key }) => key === factor).signals.find(({ key }) => key === indicator);
      assert.deepEqual(signal.cells[horizon], { ic: univar_ic, n });
      assert.deepEqual(signal.own[horizon], { coef, tstat, sure: tstat != null && Math.abs(tstat) >= 2 });
    }
    const fit = ic.marginal.find((row) => row.version === version && row.indicator === "_model_r2" && row.horizon === 5);
    assert.equal(modelFit(ic.marginal, version), fit?.coef ?? null);
  }
});

test("bảng ngành: ngành đoán đúng nhất ở 5 phiên đứng đầu, ngành ít mẫu thì bỏ", () => {
  const row = (industry, horizon, value, n) => ({ version: "a", factor: "score_trade", industry, horizon, ic: value, n });
  const rows = [
    row("Thép", 3, 0.1, 60), row("Thép", 5, -0.2, 40), row("Dầu khí", 5, 0.3, 30), row("Điện", 5, 0.9, 29),
    { ...row("Cảng", 5, 0.5, 90), version: "b" }, { ...row("Cảng", 5, 0.5, 90), factor: "value" },
  ];
  assert.deepEqual(industryIcs(rows, "a", "score_trade"), [
    { industry: "Dầu khí", cells: { 5: { ic: 0.3, n: 30 } } },
    { industry: "Thép", cells: { 3: { ic: 0.1, n: 60 }, 5: { ic: -0.2, n: 40 } } },
  ]);
});

test("IC theo từng cách tính: mỗi nhóm một dòng cho điểm tổng, thêm chỉ báo mà cách tính đó đổi", () => {
  const { versions } = readScreen("ssi/current/dashboard.json");
  for (const [version, payload] of Object.entries(versions)) {
    const groups = cohortGroups(payload.ic_cohorts), key = ({ dimension, cohort, factor }) => `${dimension}|${cohort}|${factor}`;
    assert.ok(groups.length, version);
    assert.equal(new Set(groups.map(key)).size, groups.length, version);
    const rows = new Set(payload.ic_cohorts.rows.map(key));
    for (const group of groups) assert.ok(rows.has(key(group)), `${version} ${key(group)}`);
  }
});
