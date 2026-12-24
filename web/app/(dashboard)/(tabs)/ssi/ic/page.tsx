import { SsiAlignedDashboard } from "@/components/ssi-aligned-dashboard";
export const dynamic = "force-dynamic";
export default async function SsiIcPage({
  searchParams,
}: {
  searchParams: Promise<{ version?: string }>;
}) {
  const params = await searchParams;
  return <SsiAlignedDashboard tab="ic" requestedVersion={params.version} />;
}
