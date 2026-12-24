// ADR-046: giữ bundle SSI (~11 MB) trong bộ nhớ máy chủ, mọi lượt xem dùng chung một bản đã kiểm.
// Data Cache của Next từ chối mục trên 2 MB, nên trước đây mỗi trang SSI tải lại cả file rồi đọc và kiểm
// lại nó 9–16 lần; một lần mở /ssi/today (kèm 4 tab tải trước) là 5 lần tải và 62 lần đọc lại.
// Không import gì để test chạy thẳng bằng Node (`npm test`).

export interface StampedBundle {
  /** Thời điểm pipeline tính xong bản này (ISO 8601). */
  generated_at: string;
}

export interface BundleSource<T extends StampedBundle> {
  /** Bản đi kèm lần deploy; null khi không qua bước kiểm schema. */
  bundled: () => T | null;
  /** `generated_at` của bản mới nhất trên nhánh main (file nhỏ); null khi không đọc được. */
  latestStamp: () => Promise<string | null>;
  /** Tải bản mới nhất trên nhánh main; null khi lỗi mạng hoặc không qua bước kiểm schema. */
  download: () => Promise<T | null>;
  /** Khoảng cách tối thiểu giữa hai lần hỏi nhánh main có bản mới không. */
  checkEveryMs: number;
  now?: () => number;
}

function isNewer(candidate: string, reference: string): boolean {
  const candidateTime = Date.parse(candidate);
  const referenceTime = Date.parse(reference);
  if (Number.isNaN(candidateTime)) return false;
  return Number.isNaN(referenceTime) || candidateTime > referenceTime;
}

/**
 * Trả hàm lấy bundle mới nhất đang có. Bình thường đó là bản đi kèm lần deploy, không tải gì thêm.
 * Khi main có bản mới hơn (đang chờ Vercel build, hoặc build lỗi) thì tải đúng một lần rồi dùng chung;
 * các lượt xem đến cùng lúc chờ chung lần tải đó. Lỗi mạng, bản hỏng hay CDN còn giữ bản cũ thì
 * tiếp tục dùng bản tốt gần nhất và hỏi lại sau `checkEveryMs`.
 */
export function createBundleLoader<T extends StampedBundle>(source: BundleSource<T>): () => Promise<T | null> {
  const now = source.now ?? Date.now;
  let current: T | null | undefined;
  let nextCheckAt = 0;
  let refreshing: Promise<void> | null = null;

  async function refresh(): Promise<void> {
    if (current) {
      const latest = await source.latestStamp();
      if (latest === null || !isNewer(latest, current.generated_at)) return;
    }
    const downloaded = await source.download();
    if (downloaded && (!current || isNewer(downloaded.generated_at, current.generated_at))) {
      current = downloaded;
    }
  }

  return async function load(): Promise<T | null> {
    if (current === undefined) current = source.bundled();
    if (!refreshing && now() >= nextCheckAt) {
      refreshing = refresh()
        .catch(() => undefined)
        .finally(() => {
          nextCheckAt = now() + source.checkEveryMs;
          refreshing = null;
        });
    }
    if (refreshing) await refreshing;
    return current;
  };
}
