"use client";

import { useEffect, useSyncExternalStore } from "react";

type Theme = "system" | "light" | "dark";
const NEXT: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
const LABEL: Record<Theme, string> = { system: "Theo máy", light: "Sáng", dark: "Tối" };
const STORAGE_KEY = "vnstock-theme";
const CHANGE_EVENT = "vnstock-theme-change"; // sự kiện "storage" chỉ báo cho các tab khác

function readTheme(): Theme {
  const saved = localStorage.getItem(STORAGE_KEY);
  return saved === "light" || saved === "dark" ? saved : "system";
}

function subscribe(onChange: () => void) {
  window.addEventListener(CHANGE_EVENT, onChange);
  window.addEventListener("storage", onChange);
  return () => {
    window.removeEventListener(CHANGE_EVENT, onChange);
    window.removeEventListener("storage", onChange);
  };
}

export function ThemeToggle() {
  // Máy chủ không biết lựa chọn đã lưu trong trình duyệt, nên bản dựng đầu luôn là "Theo máy".
  const theme = useSyncExternalStore<Theme>(subscribe, readTheme, () => "system");
  useEffect(() => {
    if (theme === "system") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.dataset.theme = theme;
  }, [theme]);
  function cycle() {
    const next = NEXT[theme];
    if (next === "system") localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, next);
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }
  return <button type="button" onClick={cycle} aria-label={`Đổi giao diện, hiện tại ${LABEL[theme]}`} className="grid h-8 w-8 place-items-center rounded-md border border-[var(--color-border)] text-sm text-[var(--color-muted)]" title={`Giao diện: ${LABEL[theme]}`}>{theme === "dark" ? "☾" : theme === "light" ? "☀" : "◐"}</button>;
}
