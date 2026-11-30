import { SsiAlignedDashboard } from "@/components/ssi-aligned-dashboard";
export const dynamic = "force-dynamic";
export default async function SsiBuyPage({
  searchParams,
}: {
  searchParams: Promise<{ version?: string }>;
}) {
  const params = await searchParams;
  return <SsiAlignedDashboard tab="buy" requestedVersion={params.version} />;
}
