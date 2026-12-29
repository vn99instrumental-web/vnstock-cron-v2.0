import type { ReactNode } from "react";
import { getUser, isOwner } from "@/lib/supabase/server";
import { DeskFrame, type DeskTab } from "./desk-frame";

/** Trang của một bản chấm theo công thức v5, đặt trong khung "Bàn giao dịch" (ADR-067). */
export async function DeskShell({ tab, version, children }: { tab: DeskTab; version: string; children: ReactNode }) {
  const user = await getUser();
  return <DeskFrame tab={tab} version={version} email={user?.email ?? null} owner={isOwner(user?.email)}>{children}</DeskFrame>;
}
