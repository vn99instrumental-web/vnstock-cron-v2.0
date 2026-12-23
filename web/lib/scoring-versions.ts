import { isSsiProfileName, ssiProfileLabel, type SsiScoringVersion } from "@/lib/ssi-profiles";

// Bản Gen 6 và bản lịch sử. Profile SSI không nằm ở đây: pipeline SSI khai báo danh sách và bản chính
// (ADR-039), web nhận mọi tên đúng hình dạng `ssi-v…-independent` theo thứ tự pipeline đưa ra.
export const REVIEW_VERSIONS = ["v6.4.19-shadow", "v6.4.18", "v6.4.17", "v6.2-quant", "v6.1-availability", "v6.0-native", "v4.19-shadow", "v4.18", "v4.17", "v4.8", "v4.1", "v2.3"] as const;
export type ReviewVersion = (typeof REVIEW_VERSIONS)[number] | SsiScoringVersion;
export const DEFAULT_SCORING_VERSION: ReviewVersion = "v4.19-shadow";

export function isReviewVersion(value: unknown): value is ReviewVersion {
  return isSsiProfileName(value)
    || (typeof value === "string" && (REVIEW_VERSIONS as readonly string[]).includes(value));
}

/**
 * Lọc và sắp các version đang có: profile SSI trước, theo thứ tự xuất hiện (thứ tự pipeline),
 * rồi bản Gen 6 / lịch sử theo thứ tự cố định ở trên.
 */
export function availableReviewVersions(available: Iterable<string>): ReviewVersion[] {
  const values = [...available];
  const ssi = [...new Set(values.filter(isSsiProfileName))];
  const present = new Set(values);
  return [...ssi, ...REVIEW_VERSIONS.filter((version) => present.has(version))];
}

export function versionLabel(version: string): string {
  if (isSsiProfileName(version)) return ssiProfileLabel(version);
  if (version === "v6.4.19-shadow") return "v6.4.19 Shadow - Gen6 profile";
  if (version === "v6.4.18") return "v6.4.18 - Gen6 production reference";
  if (version === "v6.4.17") return "v6.4.17 - Gen6 comparison";
  if (version === "v6.2-quant") return "v6.2 - Native SSI/FHSC + Vnstock Quant";
  if (version === "v6.1-availability") return "v6.1 · Native, loại factor thiếu";
  if (version === "v6.0-native") return "v6.0 · Native SSI/FHSC";
  if (version === "v4.19-shadow") return "v4.19 · Shadow IC-weighted";
  return version === "v2.3" ? "v2.3 · Legacy" : version;
}
