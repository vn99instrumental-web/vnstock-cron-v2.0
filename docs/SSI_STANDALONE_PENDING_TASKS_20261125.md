# SSI standalone - current task and pending list

Updated: 2026-12-04. Canonical repository: `vn99instrumental-web/vnstock-cron-v2.0`.

Gen 6 is the one-way anchor. SSI must independently produce the same indicator set, display contract, signals, scores, and decisions without reading Gen 6 calculated artifacts at runtime.

## Status

| Priority | Task | Status | Verified evidence or next gate |
|---|---|---|---|
| P0 | Keep Gen 6 running as the benchmark without reducing coverage | DONE PROD | Gen 6 remains in its own vnstock/cache/serving path; 100 symbols/profile on the comparable release |
| P0 | Remove SSI runtime dependency on Gen 6/vnstock | DONE PROD | PR #99 and #100; standalone validator checks 9 runtime files |
| P0 | Move past raw, display history, and annual BCTC seed into SSI-owned immutable namespaces | DONE PROD | Hash/size/count/cutoff validation; runtime never rereads Gen 6 |
| P0 | Collect annual FHSC income and cash flow weekly only | DONE PROD CODE | Annual endpoints use `period=year`; intraday/daily reuse SSI-owned last-known-good |
| P0 | Calculate SSI BCTC point-in-time and independently | DONE PROD | PR #100; zero cash-flow core mismatch; no score/signal/decision copied |
| P0 | Production calculation-only parity on one raw release | DONE PROD | Raw `20261204T042630Z-3df5fdba`; Gen 6 run `47271277425`; SSI run `47271673482` |
| P0 | Production signal/score/decision parity | DONE PROD | 100 symbols x 3 profiles; BUY 40/68/43; zero mismatches |
| P0 | Vercel deployment and adapter parity | DONE PROD | Deployment for `b1e2aabfe` completed; live API HTTP 200 PASS |
| P0 | Align excluded liquidity-wall explanation with Gen 6 | READY TO MERGE | Local fix preserves current Bid/Ask, clears unscored `depth_*`, and normalizes status |
| P0 | Expand parity gates to cash-flow/insider/depth detail | READY TO MERGE | Local Python gate PASS; Vercel route compiles; 204 Python tests and production build PASS |
| P0 | Publish detailed display-parity fix | PENDING PROD | Merge, then SSI calculation-only on the same raw release; no recollection |
| P0 | Verify expanded live parity API | PENDING PROD | Must report zero detail mismatch after the new code and SSI publication |
| P0 | Signed-in visual comparison of Gen 6 and SSI dashboards | BLOCKED AUTH SESSION | Public API is verified; protected pages redirect the available session to `/login` |
| P1 | Replace live n8n graph with canonical collect-once flow in place | BLOCKED LIVE ACCESS | `RPjyobbCgj9dcOLM` is active but `availableInMCP=false`; do not create a duplicate |
| P1 | Observe one real unified intraday/daily/weekly run | PENDING N8N | Require exactly one raw collection and both calculators receiving the same release ID |
| P2 | Coverage/provenance/drift monitoring | PARTIAL PROD | Drift step passed in SSI production run; continue observation after n8n correction |

## Required execution order

1. Commit only source, tests, and Markdown for the detailed display-parity fix.
2. Push, review checks, and merge with a head-SHA guard.
3. Dispatch `ssi_e2e_production.yml` calculation-only with `raw_release_id=20261204T042630Z-3df5fdba` and `enforce_parity=true`.
4. Do not run the collector again for this release.
5. Verify SSI publication, expanded parity artifact, Vercel production deployment, and live `/api/dashboard-parity`.
6. Perform the signed-in visual comparison when an authenticated dashboard session is available.
7. Update live n8n workflow in place when definition access is available; never activate a second scheduler.
8. Observe one real cadence and confirm collect-once plus independent failure handling.

## Standalone data rules

- Gen 6 is a specification and expected-output benchmark, never a runtime data source for current SSI calculation.
- Shared immutable provider raw is allowed and preferred.
- Past bootstrap is copied once and never refreshed from Gen 6.
- Post-cutoff SSI updates come from SSI/FHSC direct raw stored under SSI namespaces.
- SSI owns endpoint selection, aliases, units, periods, EMA/BCTC normalization, indicators, signals, profile weights, scores, decisions, and serving projection.
- Missing SSI data stays null and yellow; it never causes Gen 6 data to be removed.
- Observed Bid/Ask and scored liquidity wall are separate contracts. An incomplete scoring bundle may display current Bid/Ask, but `s_depth_wall` and scored `depth_*` fields must remain null.
- A calculator retry always reuses the existing `raw_release_id`.

## Local verification recorded for this branch

- standalone boundary: PASS;
- strict detailed parity: PASS;
- 47 focused tests: PASS;
- 204 full Python tests: PASS;
- ESLint: PASS;
- TypeScript typecheck: PASS;
- Next.js production build: PASS.

Local PASS is not the final production claim. The two remaining production gates for this change are merge/deploy and expanded live API verification.
