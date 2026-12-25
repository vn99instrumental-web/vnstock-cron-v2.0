import { readFileSync } from "node:fs";

/** Đọc một file màn hình thật do pipeline ghi, vd `ssi/current/dashboard.json`. */
export function readScreen(path) {
  return JSON.parse(readFileSync(new URL(`../../output/serving/${path}`, import.meta.url), "utf8"));
}
