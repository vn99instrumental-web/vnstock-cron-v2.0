// Auth callback — exchange code → session (dùng cho magic-link/OAuth nếu bật sau).
// Password sign-in không cần route này, nhưng để sẵn cho luồng email link.
import { NextResponse } from "next/server";
import { createClient } from "@/lib/supabase/server";
import { safeNextPath } from "@/lib/default-route";

export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  // safeNextPath: chỉ đường dẫn nội bộ; "@host" ghép sau origin sẽ thành URL sang host khác.
  const next = safeNextPath(searchParams.get("next"));

  if (code) {
    const supabase = await createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      return NextResponse.redirect(`${origin}${next}`);
    }
  }
  return NextResponse.redirect(`${origin}/login?error=auth`);
}
