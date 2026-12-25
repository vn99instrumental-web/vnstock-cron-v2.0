import { readFileSync } from "node:fs";

/**
 * Đọc một file màn hình thật do pipeline ghi, vd `ssi/current/dashboard.json`.
 * ADR-056: màn hình không nằm trên `main`; CI và người chạy test ở máy mình phải lấy về trước.
 */
export function readScreen(path) {
  try {
    return JSON.parse(readFileSync(new URL(`../../output/serving/${path}`, import.meta.url), "utf8"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    throw new Error(`Thiếu màn hình ${path}. Ở thư mục gốc của repo, chạy: python3 -m scripts.serving_branch restore ssi gen6`);
  }
}
