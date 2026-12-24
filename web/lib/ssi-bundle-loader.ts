// ADR-046, ADR-052: giữ bundle SSI (~11 MB) trong bộ nhớ máy chủ, mọi lượt xem dùng chung một bản đã kiểm.
// Data Cache của Next từ chối mục trên 2 MB, nên nếu không giữ thì mỗi trang SSI tải lại cả file rồi đọc và
// kiểm lại nó 9–16 lần.
// Không import gì để test chạy thẳng bằng Node (`npm test`).

export interface StampedBundle {
  /** Thời điểm pipeline tính xong bản này (ISO 8601). */
  generated_at: string;
}

/** Bundle kèm commit của nó. File khác của cùng trang (biểu đồ, IC…) phải đọc ở đúng commit này. */
export interface PublishedBundle<T extends StampedBundle> {
  ref: string;
  bundle: T;
}

export interface BundleSource<T extends StampedBundle> {
  /** Commit mới nhất của nhánh dữ liệu; tên nhánh khi tạm thời không hỏi được commit. */
  latestRef: () => Promise<string>;
  /** false khi `ref` là tên nhánh: nội dung có thể đổi mà tên không đổi, nên phải hỏi lại định kỳ. */
  isImmutable: (ref: string) => boolean;
  /** `generated_at` của bản ở `ref` (file nhỏ); null khi không đọc được. */
  stampAt: (ref: string) => Promise<string | null>;
  /** Tải bản ở `ref`; null khi lỗi mạng hoặc không qua bước kiểm schema. */
  downloadAt: (ref: string) => Promise<T | null>;
  /** Bản đi kèm lần dựng web, chỉ nạp khi chưa tải được bản nào; null khi không qua bước kiểm schema. */
  bundled: () => Promise<PublishedBundle<T> | null>;
  /** Ghi lại một lần không lên được bản mới. */
  onError?: (error: unknown, ref: string) => void;
  /** Chờ bao lâu mới hỏi lại sau một lần lỗi, hoặc khi `ref` chỉ là tên nhánh. */
  retryAfterMs: number;
  now?: () => number;
}

/**
 * Trả hàm lấy bundle ở commit mới nhất. Commit chưa đổi thì không tải gì. Commit đổi nhưng bundle vẫn là
 * bản cũ (nhánh có commit khác, vd sửa code) thì chỉ đọc con trỏ nhỏ. Bundle mới thì tải đúng một lần, các
 * lượt xem đến cùng lúc chờ chung. Chỉ đổi sang bản mới khi đã tải và kiểm xong; lỗi thì dùng tiếp bản tốt
 * gần nhất cùng commit của nó, nên một trang không bao giờ trộn hai bản.
 */
export function createBundleLoader<T extends StampedBundle>(
  source: BundleSource<T>,
): () => Promise<PublishedBundle<T> | null> {
  const now = source.now ?? Date.now;
  let current: PublishedBundle<T> | null = null;
  let waitUntil = 0;
  let loading: Promise<void> | null = null;

  async function follow(ref: string): Promise<void> {
    if (current) {
      const stamp = await source.stampAt(ref);
      if (stamp === null) throw new Error("SSI pointer is unreadable");
      if (stamp === current.bundle.generated_at) {
        current = { ref, bundle: current.bundle };
        return;
      }
    }
    const bundle = await source.downloadAt(ref);
    if (!bundle) throw new Error("SSI bundle is unreadable");
    current = { ref, bundle };
  }

  return async function load(): Promise<PublishedBundle<T> | null> {
    for (;;) {
      const ref = await source.latestRef();
      if (ref === current?.ref && source.isImmutable(ref)) break;
      if (loading) {
        await loading;
        continue;
      }
      if (now() < waitUntil) break;
      loading = follow(ref)
        .then(() => { waitUntil = source.isImmutable(ref) ? 0 : now() + source.retryAfterMs; })
        .catch((error: unknown) => {
          waitUntil = now() + source.retryAfterMs;
          source.onError?.(error, ref);
        })
        .finally(() => { loading = null; });
    }
    if (!current) {
      const shipped = await source.bundled();
      current ??= shipped;
    }
    return current;
  };
}
