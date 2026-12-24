import path from "node:path";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  turbopack: {
    // Web đọc output/industry_map.json nằm ngoài web/ (lib/company-names.ts), nên gốc phải là cả repo.
    root: path.dirname(import.meta.dirname),
  },
  // Quy tắc cho công cụ AI chỉ nằm ở CLAUDE.md: không để `next dev` tự ghi AGENTS.md,
  // cũng không để `next dev`/`next build` dừng giữa chừng để nhắc nâng bản.
  agentRules: false,
  // Ảnh không dùng ở E2; bật khi cần. Không expose secret nào ở đây.
  // typedRoutes: true, // bật khi routes ổn định
  experimental: {
    agentUpgrade: false,
  },
};

export default nextConfig;
