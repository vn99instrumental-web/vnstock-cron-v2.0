import { timingSafeEqual } from "node:crypto";
import { revalidateTag } from "next/cache";
import { NextResponse } from "next/server";

export const runtime = "nodejs";

function authorized(request: Request) {
  const configured = process.env.REVALIDATE_SECRET;
  const supplied = request.headers.get("authorization")?.replace(/^Bearer\s+/i, "") ?? "";
  if (!configured || !supplied) return false;
  const left = Buffer.from(configured);
  const right = Buffer.from(supplied);
  return left.length === right.length && timingSafeEqual(left, right);
}

export async function POST(request: Request) {
  if (!process.env.REVALIDATE_SECRET) return NextResponse.json({ error: "Revalidation is not configured" }, { status: 503 });
  if (!authorized(request)) return NextResponse.json({ error: "Unauthorized" }, { status: 401 });
  // Pipeline gọi ngay sau khi xuất bản: lượt xem kế tiếp phải thấy số mới. Kiểu "max" mà Next 16 khuyên dùng
  // sẽ trả số cũ cho lượt đó rồi mới tải lại.
  revalidateTag("dashboard-data", { expire: 0 });
  return NextResponse.json({ ok: true, revalidatedAt: new Date().toISOString() });
}