import Link from "next/link";

/** Khối dùng chung cho các trang 404: vì sao không có, và đi đâu tiếp. */
export function NotFoundMessage({
  title,
  children,
  href,
  linkLabel,
}: {
  title: string;
  children: React.ReactNode;
  href: string;
  linkLabel: string;
}) {
  return (
    <div className="mx-auto max-w-lg px-4 py-14 text-center">
      <h1 className="text-lg font-semibold">{title}</h1>
      <p className="mt-1 text-sm text-[var(--color-muted)]">{children}</p>
      <Link href={href} className="mt-4 inline-flex min-h-[40px] items-center rounded-md bg-[var(--color-accent)] px-4 text-sm font-medium text-white">
        {linkLabel}
      </Link>
    </div>
  );
}
