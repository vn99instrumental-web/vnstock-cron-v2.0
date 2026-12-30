# VNStock Signals

Pipeline thu thập và chấm điểm 100 cổ phiếu Việt Nam, kèm dashboard Next.js để theo dõi tín hiệu, lịch sử, phân tích và chất lượng dự báo (IC).

Dashboard production: <https://trading-snapshot-dl.vercel.app>. Cần đăng nhập; trang mở đầu là SSI Hôm nay (`/ssi/today`).

## Đọc gì trước

| Cần biết | Đọc |
|---|---|
| Hiện trạng dự án | [PROJECT_STATE.md](PROJECT_STATE.md) |
| Việc đang làm và đang chờ | [docs/build/TASKS.md](docs/build/TASKS.md) |
| Vì sao làm như hiện nay | [docs/build/DECISIONS.md](docs/build/DECISIONS.md) |
| Một lượt chạy đi qua những bước nào | [docs/vnstock6-flow.md](docs/vnstock6-flow.md) |
| Luật giữa SSI và Gen 6 | [docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md) |
| Lịch chạy và cách chạy lại | [n8n/README.md](n8n/README.md) |
| Công thức chỉ báo, thư viện `ssi_quant` | [foundation/quant/README.md](foundation/quant/README.md) |
| Cách chấm điểm của v5.0 | [docs/V5_SCORING.md](docs/V5_SCORING.md) |
| Dữ liệu nằm ở đâu, giữ bao lâu | [docs/DATA_RETENTION.md](docs/DATA_RETENTION.md), [docs/GITHUB_SERVING.md](docs/GITHUB_SERVING.md) |
| Chạy web ở máy | [web/README.md](web/README.md) |
| Gộp code và xác minh bản phát hành | [docs/RELEASE_PROCESS.md](docs/RELEASE_PROCESS.md) |
| Quy tắc cho trợ lý AI | [CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md) |

## Thành phần chính

| Ở đâu | Là gì |
|---|---|
| `scripts/` | Pipeline đang chạy: `ssi_*` (SSI), `ssi_quant/` (thư viện chỉ báo của SSI), `vnstock6_*` và `gen6_*` (Gen 6) |
| `config/` | Danh sách mã, bản chấm điểm, chỉ báo, danh sách số được đối chiếu |
| `.github/workflows/` | Các lượt chạy trên GitHub Actions. n8n là nơi gọi; lịch ở `n8n/` |
| `output/history/`, `output/ssi/raw/` | Sổ điểm từng phiên và số gốc SSI, nằm trên `main` |
| Nhánh `serving-ssi`, `serving-gen6` | Màn hình của dashboard, chỉ giữ bản mới nhất |
| `web/` | Dashboard, chạy trên Vercel |
| `foundation/quant/` | Công thức, đáp án mẫu và danh mục 434 chỉ báo |
| `steps/`, `utils/` | Pipeline v2/v4 cũ. Không lượt chạy nào gọi tới |
| `supabase/migrations/` | Bảng cho đăng nhập và cài đặt (đang dùng); các bảng số `v4_*` dừng từ 10/11/2026 |

## SSI và Gen 6

- **SSI là bản chính.** SSI tự lấy số từ SSI và Finhay (FHSC), tự tính chỉ báo, tự chấm điểm. Phần thu, tính và đăng điểm của SSI không đọc số của Gen 6 và không cần thư viện `vnstock`. Từ 17/12 đến 29/12/2026 có 6 lượt chạy chung bị lỗi, cả 6 đều do Gen 6; SSI vẫn chạy xong và đăng điểm.
- **Gen 6 để đối chiếu.** Gen 6 tính bằng `vnstock_quant` trên đúng bản số gốc mà SSI vừa thu, nên hai bên so được với nhau. Khi SSI không thu được số, Gen 6 mới tự lấy qua `vnstock` (ADR-018).
- **Mỗi lượt đều so hai bên:** 165 con số mỗi mã, theo danh sách ở `config/gen6_ssi_parity.json` (ADR-072). Kết quả ở trang Đối chiếu (`/vnstock6`). Phép so chỉ báo cáo, không chặn việc đăng điểm.
- Gen 6 được giữ chạy song song theo quyết định của chủ dự án (ADR-065). Gói vnstock Silver mà Gen 6 cần hết hạn ngày 21/03/2027; SSI không bị ảnh hưởng.

## Nguồn kỹ thuật cho bài phân tích cổ phiếu: SSI (từ 30/12/2026)

Khi phân tích một mã cổ phiếu, trợ lý AI đọc số của **SSI** tại `output/serving/ssi/current/` trên nhánh [`serving-ssi`](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/tree/serving-ssi/output/serving/ssi/current) (ADR-075). Tên bản chấm chính lấy từ `primary_version` trong [`metadata.json`](https://raw.githubusercontent.com/vn99instrumental-web/vnstock-cron-v2.0/serving-ssi/output/serving/ssi/current/metadata.json) ở mỗi lần đọc, nên trợ lý và dashboard nói cùng một khuyến nghị.

Gen 6 vẫn chạy song song để đối chiếu trên dashboard. **Không lấy điểm Gen 6 hay file V4 cũ trong `output/` làm số kỹ thuật cho bài phân tích.** Các bước, tên trường, đơn vị và đoạn chữ để dán vào hướng dẫn của trợ lý: [docs/STOCK_ANALYSIS_SOURCE.md](docs/STOCK_ANALYSIS_SOURCE.md).

Quy ước này dành cho bài phân tích, không đổi cách chấm điểm hay lịch chạy.

Hệ thống V4 cũ (`v4.19-shadow`, `v4.18`, `v4.17`, `v4.9`, `v4.8`, `v4.1`, `v2.3`) ghi sổ lần cuối ngày 10/11/2026, chỉ còn để tra cứu. Sổ nằm trong lịch sử Git ([docs/DATA_RETENTION.md](docs/DATA_RETENTION.md)); cách tính trọng số của `v4.19-shadow` ở [docs/V419_SHADOW_WEIGHTING.md](docs/V419_SHADOW_WEIGHTING.md).

## Kiểm tra dashboard

```bash
python3 -m scripts.serving_branch restore ssi gen6
cd web
npm ci
npm test
npm run check
```

Dòng đầu lấy màn hình mới nhất về máy vì `npm test` đọc số thật. `npm run check` gồm lint, typecheck và build. Xem [web/README.md](web/README.md) để chạy web ở máy.
