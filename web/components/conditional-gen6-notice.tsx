"use client";

import { usePathname } from "next/navigation";

export function ConditionalGen6Notice({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  if (pathname === "/ssi" || pathname.startsWith("/ssi/")) return null;
  // Thư viện chỉ báo không đọc dữ liệu Gen 6: không hiện thông báo nguồn Gen 6.
  if (pathname === "/thu-vien" || pathname.startsWith("/thu-vien/")) return null;
  return children;
}
