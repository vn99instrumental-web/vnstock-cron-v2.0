# Workflow lưu trữ (ADR-031, 23/12/2026)

GitHub Actions chỉ chạy file trong `.github/workflows/`. 13 file trong bảng đầu được chuyển ra
vì **không chạy lần nào trong 30 ngày** (dữ liệu API GitHub Actions, đọc ngày 23/12/2026),
không được n8n nào đang bật gọi tới, và không có test hay code production nào đọc chúng.
Phần lớn thuộc pipeline v2/v4 cũ (trước SSI độc lập và Gen 6).

| File | Lần chạy cuối (UTC) | Thuộc |
|---|---|---|
| `backtest.yml` | 2026-07-23 | backtest v2 |
| `cron_news.yml` | 2026-08-05 | tin tức v2 |
| `v2f_data_qc.yml` | 2026-09-03 | QC dữ liệu v2f |
| `backfill_ohlc.yml` | 2026-09-18 | bảng `v4_ohlc` Supabase |
| `sync_supabase.yml` | 2026-10-13 | mirror `v4_*` (backfill) |
| `build_dashboard_serving.yml` | 2026-11-04 | serving cũ |
| `debug.yml` | 2026-11-09 | chạy script `scripts/diag_*.py` |
| `vnstock6_compare.yml` | 2026-11-09 | so sánh Gen 6 giai đoạn đầu |
| `vnstock6_discovery.yml` | 2026-11-09 | khảo sát Gen 6 giai đoạn đầu |
| `cron_weekly.yml` | 2026-11-10 | lịch tuần v2 |
| `sync_data_daily.yml` | 2026-11-10 | mirror `v4_*` hằng ngày |
| `cron_daily.yml` | 2026-11-11 | lịch ngày v2 |
| `v2f_cron_intraday.yml` | 2026-11-11 | intraday v2f |

Thêm ngày 24/12/2026 (ADR-053): hai file dưới chỉ tính lại được từ một bản trong `output/shared-raw`, mà kho đó đã
rời bản hiện tại của `main`. Lịch ngày và lịch tuần do `unified_raw_gen6_ssi.yml` chạy.

| File | Lần chạy cuối (UTC) | Thuộc |
|---|---|---|
| `vnstock6_daily_maintenance.yml` | 2026-11-27 (19 lượt) | lịch ngày Gen 6 trước PR #102 |
| `vnstock6_fundamental_refresh.yml` | 2026-11-27 (5 lượt) | lịch tuần Gen 6 trước PR #102 |

Thêm ngày 25/12/2026 (ADR-056): file dưới ghi màn hình Gen 6 thẳng lên `main`, nơi không còn chứa màn hình, và không
qua luật chốt phiên (ADR-043). Gen 6 production do `gen6_e2e_production.yml` chạy.

| File | Lần chạy cuối (UTC) | Thuộc |
|---|---|---|
| `vnstock6_native_production.yml` | 2026-11-27 (77 lượt) | Gen 6 production trước PR #102 |

Giữ lại trong `.github/workflows/` dù ít chạy: `vnstock6_upgrade_probe.yml` (lịch kiểm 06/01/2027),
`ssi_provider_contract_probe.yml`, `ssi_history_backfill.yml`, `ssi_historical_rescore.yml`,
`gen6_failed_bctc_retry.yml` và các workflow production.

**Khôi phục một file:** `git mv .github/workflows-archive/<file>.yml .github/workflows/<file>.yml`,
commit, rồi chạy tay từ tab Actions. Lịch sử các lần chạy cũ vẫn còn trên GitHub.
