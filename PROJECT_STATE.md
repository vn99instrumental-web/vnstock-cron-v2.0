# Project state — Gen 6 và SSI độc lập

## Shared-input parity hardening - 2026-12-01

Implementation status: production verified on `main`.

- One immutable SSI/FHSC raw release remains the only collected input. SSI current-session data is selected first; current FHSC is the fallback; verified immutable raw cache is used only after current data is unavailable.
- Gen 6 and SSI now share one provider-neutral input-normalization policy for endpoint selection, OHLC history, EMA semantics and BCTC aliases/period selection. This layer contains no signal, factor, score or decision.
- Both calculators remain independent after normalization. SSI never imports Gen 6 calculation modules or reads Gen 6 calculated artifacts. Raw runs no longer seed Gen 6 from private calculated market/finance caches.
- If current SSI raw history has fewer than 252 sessions, both calculators may use the existing Gen 6-era **raw OHLC/VNINDEX history cache** as a temporary history bridge. This is not a Gen 6 feature/signal/score fallback and no backfill is required.
- BCTC/proprietary/insider fallback is resolved per symbol from the latest verified immutable raw release; order book fallback is restricted to the same market session. Stale dated `active_session` rows are rejected.
- Workflow order is now: calculate Gen 6 -> calculate SSI -> validate all 17 numeric signals plus `score_trade`, `score_hold` and decision -> publish. If only one calculator succeeds, its namespace may still publish independently; if both succeed but numeric parity fails, neither new calculated namespace is published.
- PR #74 (`35652e4d9`) delivered the shared input policy and pre-publication numeric parity gate. PR #75 (`b8f4a3304`) aligned the Gen 6 quality gate with availability-aware scoring: missing cash-flow overlays are null/amber, while every present cash-flow score still requires period and source provenance.
- Gen 6-only recovery run [46586962447](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46586962447) reused raw release `20261201T042621Z-f505e901`; collection, SSI and parity were skipped, while Gen 6 calculate/publish, health publication and Vercel revalidation passed.
- Final unified run [46587494635](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46587494635) reused the same raw release without recollection. Gen 6, SSI, pre-publication parity, both publications, health publication, Vercel revalidation and final enforcement all passed.
- Production parity is `PASS` for all three version pairs at 100/100 symbols: 17 signal values, `score_trade`, `score_hold` and decision all match; signal, score and decision mismatch counts are zero.
- `output/calculation-status/{gen6,ssi,pair}.json` records `success`, `success` and `PASS` for run `46587494635`. Anonymous smoke checks for `/ssi`, `/ssi/today` and `/today` return HTTP 200 through the expected login redirect.
- Verification: 87 focused Python tests PASS; standalone boundary validation and secret scan PASS.

No implementation task remains in the shared-input/parity scope. Provider gaps remain null/amber by design and future market-data availability remains time-dependent.

## Latest production recovery - 2026-12-01

Status: PASS on `main`.

- Unified run `46560891819` failed because Gen 6 correctly rejected stale FHSC `active_session` rows as a same-session depth denominator, while SSI still consumed them and the Gen 6 quality gate required depth coverage even when no valid same-session denominator existed.
- PR #72 (`9cdff245d`) makes SSI reject stale active-session rows, keeps unavailable same-session depth fields null and excluded from scoring, and reports their coverage as a warning. Atomic depth provenance is still required whenever a depth score exists.
- Parity now requires the two calculators to publish exactly the same symbol set, contain no symbol outside the configured universe, and meet `minimum_coverage`; it no longer fabricates or requires unavailable provider rows up to 100.
- Calculator-only retry run `46566460263` reused raw release `20261201T022623Z-c3fd3fde` without recollection and completed successfully: Gen 6 publish, SSI publish, 17-signal parity, health publication, Vercel revalidation, and final enforcement all passed.
- Production parity is `PASS` for all three version pairs at 99/100 symbols. `KDC` is explicitly reported missing because its immutable raw intraday payload was empty; `failure_count=0`.
- Production commits: Gen 6 `ba01280d0`, SSI `9c2b0161b`, health/parity `c6a92e357`. Anonymous smoke checks for `/ssi`, `/ssi/today`, and `/today` return HTTP 200 through the expected login redirect.

## P0-P2 isolation rollout - 2026-12-01

Status: production verified on `main`.

- **P0 DONE:** the unified GitHub Action calculates and publishes Gen 6 first, then calculates and publishes SSI. A failure in one engine no longer discards or blocks a valid publication from the other engine.
- **P0 DONE:** `engine=gen6|ssi|both` is supported for calculator-only retry. A single-engine retry is rejected unless an existing immutable `raw_release_id` is supplied, so retry never recollects provider data.
- **P1 DONE:** `output/calculation-status/{gen6,ssi,pair}.json` records per-engine outcome, last-known-good release and parity. The final job still fails for alerting when a requested calculator, publication or parity check fails.
- **P1 DONE:** Vercel revalidation runs after health publication even when one calculator fails. The dashboard displays an amber warning only for the affected engine; a parity failure is shown on both versions.
- **P2 DONE:** n8n/unified-workflow contracts, health-state behavior, 17-signal parity, TypeScript/build and security boundaries are covered by verification. n8n remains the only scheduler and always dispatches `engine=both`.

Production proof: calculator-only run [46554593826](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46554593826) reused raw release `20261130T072957Z-56679bd0`. Provider persistence was skipped; Gen 6 calculate/publish, SSI calculate/publish, parity, health publication, Vercel revalidation and the final gate all succeeded. `output/calculation-status/{gen6,ssi,pair}.json` on `main` records `success`, `success` and `PASS` for that run.

```text
n8n cadence -> collect raw once -> persist immutable raw release
                               -> Gen 6 calculate -> publish Gen 6
                               -> SSI calculate   -> publish SSI
                               -> parity/status -> Vercel revalidate -> final alert gate
retry: same raw_release_id + one engine; collector is skipped
```


Ngày cập nhật: 2026-12-01
Trạng thái: production PASS; không còn task triển khai trong phạm vi shared raw / hai calculator / dashboard parity.

## Kiến trúc production

- n8n workflow `Unified SSI FHSC data cadence` (`RPjryobbCgj9dcOLM`) là scheduler canonical.
- Mỗi cadence chỉ collect một lần và tạo một immutable raw release SSI/FHSC trong `output/shared-raw/ssi-fhsc/releases/<raw_release_id>`.
- Gen 6 và SSI nhận cùng raw release và cùng signal contract, nhưng tự normalize, tính feature/BCTC, 17 signal, factor, score và decision bằng module/config riêng.
- Kết quả được lưu riêng dưới namespace history/serving Gen 6 và SSI. Dashboard đọc hai nguồn calculated riêng.
- Unified workflow publish từng namespace độc lập: Gen 6 trước, SSI sau. Parity và final gate vẫn báo FAIL sau publication nếu có lỗi, còn output hợp lệ của engine kia được giữ nguyên.
- Retry calculator dùng release đã lưu; không recollect. Consumer không được tự dispatch collector.

```text
n8n cadence
  -> collect SSI/FHSC once -> immutable shared raw release
       -> Gen 6 calculator -> Gen 6 ledger/serving
       -> SSI calculator   -> SSI ledger/serving
  -> independent publish -> parity/status -> Vercel revalidate -> final alert gate
```

## Nguồn và ranh giới độc lập

- Market/technical raw: SSI. Fundamental/BCTC và slow-data raw: FHSC/Finhay theo endpoint được phép.
- Shared layer chỉ chứa provider raw và lineage; không chứa ratio, feature, signal, score hay decision đã tính.
- SSI không import `scripts/vnstock6_*`, không gọi `vnstock_quant`, và không đọc calculated artifact Gen 6 để tính score.
- Metadata SSI production xác nhận `input_layer=shared_raw`, `feature_engine=ssi`, `bctc_engine=ssi`, `standalone=true`, `gen6_dependencies=[]`.
- Gen 6 history chỉ được dùng làm fallback trình bày có nhãn vàng trên `/ssi/history` cho ngày SSI chưa tồn tại; không đi vào SSI score, outcome, IC, Buy, Today hoặc Analysis.
- Provider trả empty/error thì giữ `null`, loại khỏi phép tính theo policy và highlight vàng trên dashboard; không điền 0 hoặc lấy calculated output của engine còn lại để bù.

## Version và dashboard

- SSI mặc định: `ssi-v4.19-shadow-independent`.
- SSI có ba profile độc lập: `ssi-v4.17-independent`, `ssi-v4.18-independent`, `ssi-v4.19-shadow-independent`.
- Mapping đối chiếu: `v6.4.17`, `v6.4.18`, `v6.4.19-shadow`.
- Hai dashboard giữ cùng cấu trúc/tab và contract 17 signal. Missing/uncertified SSI data hiển thị màu vàng.

## Cadence

- Intraday: 09:25, 10:25, 11:25, 13:25, 14:25 ngày làm việc.
- Daily: 15:05 ngày làm việc.
- Weekly: Chủ nhật 07:15.
- Múi giờ: Asia/Bangkok (ICT).
- `.github/workflows/shared_raw_ssi_fhsc.yml` chỉ nhận `workflow_dispatch`; GitHub Actions không có cron trùng với n8n.

## Previous production verification - 2026-11-30

- Raw release: `20261130T072957Z-56679bd0`.
- Market session: `2026-11-30`, observed at `14:25` ICT, universe 100 symbols.
- Calculator-only run: [GitHub Actions 46554593826](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/46554593826) — SUCCESS.
- Bước persist provider raw được skip; Gen 6, SSI, parity, separate-storage publish, dashboard validation và Vercel revalidation đều SUCCESS. Run không gọi lại collector.
- Production commits trên `main`: Gen 6 `a9c8c4130`, SSI `3794d8c6f`, calculation health `a7c157744`.
- Parity `PASS`: cùng raw release/date/universe/contract; 17 signal; cả ba cặp version đều 100/100 symbol bằng nhau; `failure_count=0`.
- SSI serving: primary 4.19, 100 latest rows, 200 primary-history rows trên 2 ngày; 37 symbols đủ 17 signal, coverage thấp nhất 14 signal; phần thiếu còn lại là provider gap.
- Depth cache fix đã merge qua PR #68: `active_session` phải cùng signal date; cache depth chỉ hợp lệ khi bundle có order book, average order size dương và `depth_captured_at`.

## Verification code và bảo mật

- Python full suite: 151/151 PASS.
- Workflow/parser, n8n JSON, TypeScript và Next.js production build đã PASS trong milestone này.
- Security review: không có finding; không thêm dependency, không lộ credential/client secret, không mở rộng quyền ghi. GitHub/Vercel secrets vẫn server-side.
- Production routes chưa đăng nhập vẫn đi qua auth gate; visual tương tác sau đăng nhập phụ thuộc owner browser session.

## Pending hợp lệ

Không còn task code, collector, calculator, n8n activation, publication hoặc parity nào trong phạm vi đã duyệt.

- `PENDING_PROVIDER_DATA`: provider có thể trả raw empty/error cho một số symbol/endpoint. Giữ `null` và highlight vàng; chỉ cadence tương lai được phép thử lại tự nhiên.
- `PENDING_TIME`: outcome D+10 và horizon tương lai chỉ có sau đủ phiên giao dịch.

Không rerun collector để xử lý hai trạng thái trên.

## Tài liệu chính

- `docs/SSI_STANDALONE_SOURCE_BOUNDARY_20261125.md`
- `docs/SSI_GEN6_INDICATOR_INDEPENDENCE_AUDIT_20261130.md`
- `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md`
