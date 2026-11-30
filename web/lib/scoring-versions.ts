export const REVIEW_VERSIONS = ["ssi-v4.19-shadow-independent", "ssi-v4.18-independent", "ssi-v4.17-independent", "v6.4.19-shadow", "v6.4.18", "v6.4.17", "v6.2-quant", "v6.1-availability", "v6.0-native", "v4.19-shadow", "v4.18", "v4.17", "v4.8", "v4.1", "v2.3"] as const;
export type ReviewVersion = (typeof REVIEW_VERSIONS)[number];
export const DEFAULT_SCORING_VERSION: ReviewVersion = "v4.19-shadow";

export function isReviewVersion(value: unknown): value is ReviewVersion {
  return typeof value === "string" && REVIEW_VERSIONS.includes(value as ReviewVersion);
}

export function availableReviewVersions(available: Iterable<string>): ReviewVersion[] {
  const values = new Set(available);
  return REVIEW_VERSIONS.filter((version) => values.has(version));
}

export function versionLabel(version: string): string {
  if (version === "ssi-v4.19-shadow-independent") return "SSI v4.19 Shadow · bộ tính độc lập";
  if (version === "ssi-v4.18-independent") return "SSI v4.18 · bộ tính độc lập";
  if (version === "ssi-v4.17-independent") return "SSI v4.17 · bộ tính độc lập";
  if (version === "v6.4.19-shadow") return "v6.4.19 Shadow - Gen6 profile";
  if (version === "v6.4.18") return "v6.4.18 - Gen6 production reference";
  if (version === "v6.4.17") return "v6.4.17 - Gen6 comparison";
  if (version === "v6.2-quant") return "v6.2 - Native SSI/FHSC + Vnstock Quant";
  if (version === "v6.1-availability") return "v6.1 · Native, loại factor thiếu";
  if (version === "v6.0-native") return "v6.0 · Native SSI/FHSC";
  if (version === "v4.19-shadow") return "v4.19 · Shadow IC-weighted";
  return version === "v2.3" ? "v2.3 · Legacy" : version;
}
