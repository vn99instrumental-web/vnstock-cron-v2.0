import { SsiAlignedDashboard } from "@/components/ssi-aligned-dashboard";
export const dynamic = "force-dynamic";
export default async function SsiAnalysisPage({
  searchParams,
}: {
  searchParams: Promise<{ version?: string }>;
}) {
  const params = await searchParams;
  return <SsiAlignedDashboard tab="analysis" requestedVersion={params.version} />;
}
