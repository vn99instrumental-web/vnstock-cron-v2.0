"use client";

import { createClient } from "@/lib/supabase/client";
import { DEFAULT_DASHBOARD_PATH } from "@/lib/default-route";

export function SignOutButton() {
  async function signOut() {
    const supabase = createClient();
    await supabase.auth.signOut();
    // Hard reload để server render lại trạng thái đã đăng xuất.
    window.location.assign(DEFAULT_DASHBOARD_PATH);
  }

  return (
    <button
      onClick={signOut}
      className="w-fit rounded-md border border-[var(--color-border)] px-2 py-1 text-xs text-[var(--color-muted)] hover:text-[var(--color-ink)]"
    >
      Đăng xuất
    </button>
  );
}
