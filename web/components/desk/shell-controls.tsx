"use client";

import { useLinkStatus } from "next/link";
import { useTheme } from "@/components/theme-toggle";
import { ThemeIcon } from "./icons";

/** Vạch chạy dưới tab vừa bấm trong lúc chờ trang mới. */
export function TabBusy() {
  const { pending } = useLinkStatus();
  return pending ? <span className="busy" aria-hidden="true" /> : null;
}

/** Đổi sáng, tối, theo máy. Nút ở đầu trang dùng chung (đang ẩn) lắng nghe và gắn lựa chọn vào trang. */
export function ThemeButton() {
  const { label, cycle } = useTheme();
  return (
    <button type="button" className="iconbtn" onClick={cycle} aria-label={`Đổi giao diện, hiện tại ${label}`} title={`Giao diện: ${label}`}>
      <ThemeIcon />
    </button>
  );
}
