"use client";

import { useEffect, useState } from "react";

const BEAT_MS = 100;
const WINDOW_MS = 30_000;

/**
 * Giữ cho việc chuyển trang không đứng im (ADR-049). Bản React đi kèm Next 15 có lúc bỏ lỡ tín hiệu "dữ liệu đã
 * về" rồi chờ mãi, tới khi trang có một cập nhật bất kỳ. Component này tạo ra cập nhật đó: sau mỗi lần bấm, chọn
 * hoặc Back, nó tăng một số đếm không hiển thị, 10 lần mỗi giây trong 30 giây. Gỡ bỏ sau khi nâng Next 16.
 */
export function NavigationHeartbeat() {
  const [, beat] = useState(0);

  useEffect(() => {
    let timer: number | undefined;
    let until = 0;
    const stop = () => {
      window.clearInterval(timer);
      timer = undefined;
    };
    const start = () => {
      until = Date.now() + WINDOW_MS;
      timer ??= window.setInterval(() => (Date.now() < until ? beat((count) => count + 1) : stop()), BEAT_MS);
    };
    // capture: vẫn nhận được khi nơi khác chặn sự kiện lan ra ngoài.
    const events = ["click", "change", "popstate"];
    events.forEach((name) => window.addEventListener(name, start, true));
    return () => {
      stop();
      events.forEach((name) => window.removeEventListener(name, start, true));
    };
  }, []);

  return null;
}
