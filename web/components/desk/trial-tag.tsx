/** Nhãn của bản chạy thử do pipeline khai báo (ADR-058): có tính, có đo, chủ dự án chưa duyệt để dùng. */
export function TrialTag({ stage }: { stage?: string }) {
  return stage === "shadow" ? <span className="trial">Chạy thử, chưa dùng để ra quyết định</span> : null;
}
