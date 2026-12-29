import { TodayPageView } from "@/components/today-page-view";

export const dynamic = "force-dynamic";

export default async function SsiTodayPage({ searchParams }: { searchParams: Promise<{ version?: string }> }) {
  return <TodayPageView forcedSource="ssi" version={(await searchParams).version} />;
}
