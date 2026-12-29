// E15.16: `s_of_phasefix` (v4, Gen 6) từng mang tên "áp lực lệnh" dù chỉ so khối lượng phiên này với bình quân 4 phiên trước.
// Tên, lời giải thích và dòng bằng chứng phải nói đúng điều đó, không nhắc bên mua hay bên bán chủ động.
// Chạy: npm test.
import assert from "node:assert/strict";
import { test } from "node:test";

import { factorGroupViews, groupsOf, SIGNAL_META, varName } from "../lib/interpret.ts";

const KEY = "s_of_phasefix";
/** Dòng của chỉ báo này trong nhóm Dòng tiền. */
const shown = (row) => factorGroupViews(row).flatMap((group) => group.members).find((member) => member.key === KEY);

test("tên và lời giải thích nói về khối lượng, không nói về lệnh chủ động", () => {
  const meta = SIGNAL_META.find((signal) => signal.key === KEY), group = groupsOf({}).find(({ members }) => members.includes(KEY));
  assert.match(meta.name, /^Khối lượng/);
  for (const text of [meta.name, meta.buy, meta.sell, group.desc, varName("of_vol_spike_pct")]) assert.doesNotMatch(text, /order.?flow|áp lực|chủ động/i, text);
});

test("số thô ghi rõ mới tới giờ chụp, nên không trái với điểm cộng ở đầu phiên", () => {
  // Lượt 09:25 ngày 29/12/2026: BSR mới khớp bằng 13,3% bình quân 4 phiên trước. Quy ra cả ngày thì cao hơn hẳn, nên được cộng 4 điểm.
  assert.equal(shown({ [KEY]: 4, of_vol_spike_pct: -86.7 }).raw, "KL tới giờ chụp bằng 13.3% bình quân 4 phiên trước");
  assert.equal(shown({ [KEY]: 4, of_vol_spike_pct: 50.8 }).raw, "KL tới giờ chụp bằng 150.8% bình quân 4 phiên trước");
});

test("thiếu số khối lượng thì để trống, không mượn điểm lệnh mua chủ động (một thước đo khác)", () => {
  assert.equal(shown({ [KEY]: 2, of_bp_pts: 3 }).raw, undefined);
});
