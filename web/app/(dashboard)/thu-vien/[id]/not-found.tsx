import Link from "next/link";

export default function QuantEntryNotFound() {
  return (
    <div className="mx-auto max-w-lg px-4 py-14 text-center">
      <h1 className="text-lg font-semibold">Không có hàm này trong thư viện</h1>
      <p className="mt-1 text-sm text-[var(--color-muted)]">
        Mã hàm có dạng <code className="font-mono">nhóm.tên</code>, ví dụ <code className="font-mono">ta.rsi</code> hoặc{" "}
        <code className="font-mono">fa.RT_PRT_ROE</code>.
      </p>
      <Link href="/thu-vien" className="mt-4 inline-flex min-h-[40px] items-center rounded-md bg-[var(--color-accent)] px-4 text-sm font-medium text-white">
        Về thư viện chỉ báo
      </Link>
    </div>
  );
}
