// ADR-046, ADR-052, ADR-055: giữ bundle SSI (~11 MB) trong bộ nhớ máy chủ, mọi lượt xem dùng chung một bản đã
// kiểm. Nếu không giữ thì mỗi trang SSI giải nén, đọc và kiểm lại cả bundle 9–16 lần.
// Không import gì để test chạy thẳng bằng Node (`npm test`).

/** Bundle kèm commit của nó. File khác của cùng trang (biểu đồ, IC…) phải đọc ở đúng commit này. */
export interface PublishedBundle<T> {
  ref: string;
  bundle: T;
}

export interface BundleSource<T> {
  /** Commit mới nhất của nhánh giữ bundle; tên nhánh khi tạm thời không hỏi được commit. */
  latestRef: () => Promise<string>;
  /** false khi `ref` là tên nhánh: nội dung có thể đổi mà tên không đổi, nên phải hỏi lại định kỳ. */
  isImmutable: (ref: string) => boolean;
  /** Tải bản ở `ref`; null khi không qua bước kiểm schema. */
  downloadAt: (ref: string) => Promise<T | null>;
  /** Ghi lại một lần không lên được bản mới. */
  onError?: (error: unknown, ref: string) => void;
  /** Chờ bao lâu mới hỏi lại sau một lần lỗi, hoặc khi `ref` chỉ là tên nhánh. */
  retryAfterMs: number;
  now?: () => number;
}

/**
 * Trả hàm lấy bundle ở commit mới nhất. Commit chưa đổi thì không tải gì; commit đổi thì tải đúng một lần, các
 * lượt xem đến cùng lúc chờ chung. Chỉ đổi sang bản mới khi đã tải và kiểm xong; lỗi thì dùng tiếp bản tốt gần
 * nhất cùng commit của nó, nên một trang không bao giờ trộn hai bản. Trả null khi chưa tải được bản nào.
 */
export function createBundleLoader<T>(source: BundleSource<T>): () => Promise<PublishedBundle<T> | null> {
  const now = source.now ?? Date.now;
  let current: PublishedBundle<T> | null = null;
  let waitUntil = 0;
  let loading: Promise<void> | null = null;

  async function follow(ref: string): Promise<void> {
    try {
      const bundle = await source.downloadAt(ref);
      if (!bundle) throw new Error("SSI bundle is unreadable");
      current = { ref, bundle };
      waitUntil = source.isImmutable(ref) ? 0 : now() + source.retryAfterMs;
    } catch (error) {
      waitUntil = now() + source.retryAfterMs;
      source.onError?.(error, ref);
    }
  }

  return async function load(): Promise<PublishedBundle<T> | null> {
    for (;;) {
      const ref = await source.latestRef();
      if (ref === current?.ref && source.isImmutable(ref)) return current;
      if (!loading) {
        if (now() < waitUntil) return current;
        loading = follow(ref).finally(() => { loading = null; });
      }
      await loading;
    }
  };
}
