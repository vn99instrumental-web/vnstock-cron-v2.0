// ADR-039: web đọc profile SSI từ dữ liệu pipeline. Test này giữ hợp đồng giữa pipeline và web:
// đổi tên hay thêm profile không được làm hỏng web, và tên lạ (có thể đi vào đường dẫn file) bị từ chối.
// Chạy: npm test (node --experimental-strip-types --test).
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import {
  isSsiProfileName,
  MAX_SSI_PROFILES,
  pairSsiWithGen6,
  parseSsiProfileSet,
  ssiProfileLabel,
  ssiShortLabels,
} from "../lib/ssi-profiles.ts";
import { readScreen } from "./screens.mjs";

const readJson = (relative) => JSON.parse(readFileSync(new URL(relative, import.meta.url), "utf8"));

test("màn hình SSI mới nhất qua được bước kiểm profile của web", () => {
  const bundle = readScreen("ssi/current/dashboard.json");
  const profiles = parseSsiProfileSet(bundle.primary_version, bundle.scoring_versions);
  assert.ok(profiles, "primary_version / scoring_versions trong bundle không đúng hợp đồng");
  assert.equal(bundle.version, profiles.primary);
  for (const version of profiles.versions) {
    assert.equal(bundle.versions[version]?.version, version, `thiếu payload cho ${version}`);
    assert.equal(typeof bundle.versions[version].reference_profile, "string");
  }
});

test("config SSI khai báo tên profile đúng hình dạng web nhận", () => {
  const config = readJson("../../config/ssi_independent.json");
  const profiles = parseSsiProfileSet(config.version, config.scoring_versions);
  assert.ok(profiles, "config/ssi_independent.json: version phải nằm trong scoring_versions, tên dạng ssi-v…-independent");
  if (Array.isArray(config.profiles)) {
    assert.deepEqual([...config.profiles].sort(), [...config.scoring_versions].sort());
  }
});

test("đổi tên và thêm profile vẫn đọc được, giữ đúng thứ tự và bản chính pipeline khai báo", () => {
  const versions = [
    "ssi-v4.20-shadow-independent",
    "ssi-v4.19-independent",
    "ssi-v4.18-independent",
    "ssi-v4.17-independent",
  ];
  assert.deepEqual(parseSsiProfileSet("ssi-v4.19-independent", versions), {
    primary: "ssi-v4.19-independent",
    versions,
  });
  assert.ok(parseSsiProfileSet("ssi-v5-independent", ["ssi-v5-independent"]));
});

test("từ chối danh sách sai hợp đồng", () => {
  const ok = "ssi-v4.19-shadow-independent";
  assert.equal(parseSsiProfileSet(ok, []), null);
  assert.equal(parseSsiProfileSet(ok, [ok, ok]), null);
  assert.equal(parseSsiProfileSet("ssi-v4.18-independent", [ok]), null);
  assert.equal(parseSsiProfileSet(ok, ok), null);
  assert.equal(parseSsiProfileSet(undefined, [ok]), null);
  const tooMany = Array.from({ length: MAX_SSI_PROFILES + 1 }, (_, index) => `ssi-v4.${index}-independent`);
  assert.equal(parseSsiProfileSet(tooMany[0], tooMany), null);
});

test("từ chối tên có thể thoát khỏi thư mục serving hoặc không phải profile SSI", () => {
  for (const name of [
    "../ssi-v4.19-independent",
    "ssi-v4.19-independent/../../x",
    "ssi-v4..19-independent",
    "ssi-v4.19-independent\n",
    "ssi-v4.19-indep\\endent",
    "SSI-v4.19-independent",
    "ssi-4.19-independent",
    "ssi-v4.19-shadow",
    "v6.4.18",
    `ssi-v4.19-${"x".repeat(60)}-independent`,
    "",
    null,
    419,
  ]) {
    assert.equal(isSsiProfileName(name), false, String(name));
  }
});

test("nhãn hiển thị giữ nguyên cho profile hiện có và tự sinh cho profile mới", () => {
  assert.equal(ssiProfileLabel("ssi-v4.19-shadow-independent"), "SSI v4.19 Shadow · bộ tính độc lập");
  assert.equal(ssiProfileLabel("ssi-v4.18-independent"), "SSI v4.18 · bộ tính độc lập");
  assert.equal(ssiProfileLabel("ssi-v4.17-independent"), "SSI v4.17 · bộ tính độc lập");
  assert.equal(ssiProfileLabel("ssi-v4.20-shadow-low-vol-independent"), "SSI v4.20 Shadow Low Vol · bộ tính độc lập");
  assert.equal(ssiProfileLabel("v6.4.18"), "v6.4.18");
});

test("ghép Gen 6 ↔ SSI theo reference_profile; profile chỉ có ở SSI không bị ép cặp", () => {
  const versions = [
    "ssi-v4.20-shadow-independent",
    "ssi-v4.19-shadow-independent",
    "ssi-v4.18-independent",
    "ssi-v4.17-independent",
  ];
  const references = {
    "ssi-v4.20-shadow-independent": "v6.4.20-shadow",
    "ssi-v4.19-shadow-independent": "v6.4.19-shadow",
    "ssi-v4.18-independent": "v6.4.18",
    "ssi-v4.17-independent": "v6.4.18",
  };
  assert.deepEqual(pairSsiWithGen6(versions, references, ["v6.4.19-shadow", "v6.4.18", "v6.4.17"]), {
    pairs: [["v6.4.19-shadow", "ssi-v4.19-shadow-independent"], ["v6.4.18", "ssi-v4.18-independent"]],
    unpaired: ["ssi-v4.20-shadow-independent", "ssi-v4.17-independent"],
  });
});

test("cặp Gen 6 ↔ SSI trên màn hình mới nhất khớp danh sách Gen 6", () => {
  const bundle = readScreen("ssi/current/dashboard.json");
  const gen6 = readJson("../../config/vnstock6.json");
  const profiles = parseSsiProfileSet(bundle.primary_version, bundle.scoring_versions);
  const references = Object.fromEntries(profiles.versions.map((version) => [version, bundle.versions[version].reference_profile]));
  const { pairs } = pairSsiWithGen6(profiles.versions, references, gen6.scoring_versions ?? []);
  // Gen 6 chỉ để đối chiếu (sẽ bỏ sau cổng 10/10): chỉ đòi ít nhất một cặp khi Gen 6 còn khai báo profile.
  if ((gen6.scoring_versions ?? []).length) assert.ok(pairs.length >= 1);
});

test("nhãn gọn cho ô chọn bản, giữ nhãn đầy đủ khi hai bản trùng số", () => {
  assert.deepEqual(ssiShortLabels(["ssi-v5.0-shadow-independent", "ssi-v4.19-shadow-independent"]), {
    "ssi-v5.0-shadow-independent": "SSI v5.0",
    "ssi-v4.19-shadow-independent": "SSI v4.19",
  });
  const twins = ssiShortLabels(["ssi-v4.19-shadow-independent", "ssi-v4.19-independent", "ssi-v4.18-independent"]);
  assert.equal(new Set(Object.values(twins)).size, 3);
  assert.equal(twins["ssi-v4.18-independent"], "SSI v4.18");
  assert.deepEqual(ssiShortLabels(["v4.17"]), { "v4.17": "v4.17" });
});
