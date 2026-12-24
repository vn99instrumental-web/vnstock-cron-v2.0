import { SsiAlignedDashboard } from "@/components/ssi-aligned-dashboard";
import type { HistorySearchParams } from "@/lib/history-query";
export const dynamic = "force-dynamic";
export default async function SsiHistoryPage({
  searchParams,
}: {
  searchParams: Promise<HistorySearchParams & { version?: string }>;
}) {
  const params = await searchParams;
  return <SsiAlignedDashboard tab="history" requestedVersion={params.version} historyParams={params} />;
}
