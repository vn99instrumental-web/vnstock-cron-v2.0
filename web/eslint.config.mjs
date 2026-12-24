import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypescript from "eslint-config-next/typescript";

export default defineConfig([
  globalIgnores([".next/**", "node_modules/**", "tsconfig.tsbuildinfo", "next-env.d.ts"]),
  ...nextVitals,
  ...nextTypescript,
]);
