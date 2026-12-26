// ADR-039: web không ghi cứng tên profile SSI. Danh sách profile và bản chính do pipeline SSI khai báo
// (`primary_version`, `scoring_versions` trong output/serving/ssi/current/dashboard.json, lấy từ
// config/ssi_independent.json). File này chỉ kiểm hình dạng tên và sinh nhãn hiển thị.
// Không import gì để test chạy thẳng bằng Node (`npm test`).

export type SsiScoringVersion = `ssi-${string}-independent`;

/**
 * Hình dạng tên profile SSI: `ssi-v<số>[.<số>…][-<nhãn>…]-independent`, ví dụ
 * `ssi-v4.19-shadow-independent`. Tên còn đi vào đường dẫn file serving, nên chỉ cho chữ thường,
 * số, dấu chấm giữa hai số và gạch ngang (không có "..", "/" hay "\").
 */
const SSI_PROFILE_NAME = /^ssi-(v\d+(?:\.\d+)*)((?:-[a-z0-9]+)*)-independent$/;
const MAX_PROFILE_NAME_LENGTH = 64;
export const MAX_SSI_PROFILES = 12;

export interface SsiProfileSet {
  /** Bản chính pipeline khai báo; là bản mặc định ở mọi tab SSI. */
  primary: SsiScoringVersion;
  /** Thứ tự pipeline khai báo; giữ nguyên khi hiển thị. */
  versions: SsiScoringVersion[];
}

export function isSsiProfileName(value: unknown): value is SsiScoringVersion {
  return typeof value === "string"
    && value.length <= MAX_PROFILE_NAME_LENGTH
    && SSI_PROFILE_NAME.test(value);
}

/** Kiểm cặp (bản chính, danh sách) do pipeline xuất; sai bất kỳ điều kiện nào thì trả null. */
export function parseSsiProfileSet(primary: unknown, versions: unknown): SsiProfileSet | null {
  if (!Array.isArray(versions) || versions.length === 0 || versions.length > MAX_SSI_PROFILES) return null;
  if (!versions.every(isSsiProfileName)) return null;
  if (new Set(versions).size !== versions.length) return null;
  if (!isSsiProfileName(primary) || !versions.includes(primary)) return null;
  return { primary, versions: [...versions] };
}

/** `ssi-v4.19-shadow-independent` → `SSI v4.19 Shadow · bộ tính độc lập`. */
export function ssiProfileLabel(version: string): string {
  const match = isSsiProfileName(version) ? SSI_PROFILE_NAME.exec(version) : null;
  if (!match) return version;
  const qualifiers = match[2]
    .split("-")
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1));
  return `SSI ${[match[1], ...qualifiers].join(" ")} · bộ tính độc lập`;
}

/** Nhãn gọn cho ô chọn bản: `SSI v4.19`. Hai bản trùng số thì cả hai giữ nhãn đầy đủ để không lẫn. */
export function ssiShortLabels(versions: readonly string[]): Record<string, string> {
  const short = versions.map((version) => {
    const match = isSsiProfileName(version) ? SSI_PROFILE_NAME.exec(version) : null;
    return match ? `SSI ${match[1]}` : version;
  });
  return Object.fromEntries(versions.map((version, index) => [
    version, short.indexOf(short[index]) === short.lastIndexOf(short[index]) ? short[index] : ssiProfileLabel(version),
  ]));
}

export interface SsiGen6Pairing {
  /** [bản Gen 6, profile SSI], theo thứ tự profile SSI pipeline khai báo. */
  pairs: Array<[string, SsiScoringVersion]>;
  /** Profile SSI chưa có bản Gen 6 tương ứng (ví dụ profile mới chỉ có ở SSI). */
  unpaired: SsiScoringVersion[];
}

/**
 * Ghép profile SSI với bản Gen 6 qua `reference_profile` mà pipeline SSI ghi cho từng profile.
 * Chỉ ghép khi Gen 6 có bản đó; mỗi bản Gen 6 chỉ ghép một lần.
 */
export function pairSsiWithGen6(
  versions: readonly SsiScoringVersion[],
  referenceProfiles: Readonly<Record<string, string | null | undefined>>,
  gen6Versions: Iterable<string>,
): SsiGen6Pairing {
  const available = new Set(gen6Versions);
  const used = new Set<string>();
  const pairs: Array<[string, SsiScoringVersion]> = [];
  const unpaired: SsiScoringVersion[] = [];
  for (const version of versions) {
    const reference = referenceProfiles[version];
    if (typeof reference === "string" && available.has(reference) && !used.has(reference)) {
      used.add(reference);
      pairs.push([reference, version]);
    } else {
      unpaired.push(version);
    }
  }
  return { pairs, unpaired };
}
