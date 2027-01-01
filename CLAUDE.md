# CLAUDE.md — Hiến pháp dự án (Claude Code đọc mỗi phiên)

> Đây là app web hiển thị & điều chỉnh cho pipeline chấm điểm cổ phiếu VN
> `vn99instrumental-web/vnstock-cron-v2.0`. App **không** thay bộ não Python —
> app là lớp hiển thị và tương tác (Next.js/Vercel), đọc số pipeline đã đăng trên GitHub.

---

## 1. Bối cảnh & stack

- **Repo:** `vn99instrumental-web/vnstock-cron-v2.0` (public). App sống trong subfolder `web/`.
- **Stack:** Next.js 16 (App Router) + TypeScript · Supabase (Auth + bảng cài đặt, RLS) · Vercel · Recharts.
- **Pipeline Python:** giữ nguyên, chạy trên GitHub Actions, n8n gọi theo lịch: mỗi ngày giao dịch 5 lượt trong phiên và 2 lượt chốt (18:30, 23:30), chủ nhật 1 lượt tuần (`n8n/README.md`). **Nguồn chân lý duy nhất** cho mọi con số điểm/IC.
- **Hai bộ máy chấm:** SSI là bản chính, tự thu và tự tính; Gen 6 (vnstock) chỉ để đối chiếu (ADR-018, ADR-037, ADR-065). Luật giữa hai bên: `docs/GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md`.
- **Phân tích một mã cổ phiếu:** đọc số SSI ở `output/serving/ssi/current/tickers/<MÃ>.json` trên nhánh `serving-ssi`, theo `docs/STOCK_ANALYSIS_SOURCE.md` (ADR-075, ADR-082). Không lấy điểm Gen 6 hay file V4 cũ trong `output/`.
- **Nguồn dữ liệu:** GitHub JSONL ledger (`output/history/ssi-independent/`, `output/history/vnstock6/`) = sổ cái append-only. Sổ v2/v4 cũ nằm trong lịch sử Git (ADR-053, `docs/DATA_RETENTION.md`). Màn hình (`output/serving/ssi/current/`, `output/serving/vnstock6/`) không nằm trên `main` mà ở nhánh `serving-ssi` và `serving-gen6`, chỉ giữ bản mới nhất; lấy về bằng `python3 -m scripts.serving_branch restore ssi gen6` (ADR-056). Web đọc thẳng các file này ở commit mới nhất (ADR-052). Supabase chỉ còn dùng cho đăng nhập và cài đặt; bản mirror `v4_*` dừng từ 10/11/2026.

## 2. Golden rules (bắt buộc, không thương lượng)

1. **Evidence-first.** Trước khi kết luận, đọc data/HEAD thật. Không suy diễn từ trí nhớ hay tài liệu cũ. `git rev-parse HEAD` + đọc file gốc trước mọi thay đổi.
2. **Version-agnostic.** App đọc `SCORING_VERSION`/`GATE_VERSION` **động** từ output pipeline. **Không hardcode** version, weight, hay gate trong UI.
3. **Một nguồn chân lý cho scoring.** Không reimplement công thức chấm điểm/IC bằng TS làm căn cứ chính thức. Con số chính thức luôn từ Python. `simulate.ts` chỉ ước lượng, phải dán nhãn "simulation".
4. **Shadow-first & one-change-per-cycle.** Thay đổi production scorer → shadow ≥30 phiên trước khi promote. Mỗi chu kỳ đúng 1 thay đổi. Bump `SCORING_VERSION` reset forward-validation bucket.
5. **Forward > backtest.** What-if/backtest chỉ là giả thuyết; forward outcomes mới quyết định.
6. **Hỏi trước khi động production.** Không sửa `steps/`, `utils/`, workflow n8n, hay commit vào repo mà chưa được duyệt. Giao **full-file** khi cần commit tay, không đưa diff rời rạc.
7. **Bảo mật.** `SUPABASE_SERVICE_ROLE_KEY` và `GITHUB_TOKEN` **chỉ** ở server (Vercel env / GH secret). Không bao giờ vào client bundle. Anon/publishable key mới được ra browser.
8. **Chất lượng code Python.** `py_compile` + AST validate trước khi giao bất kỳ file Python nào.
9. **Ngôn ngữ.** Nhãn UI tiếng Việt. Giữ nguyên tên chỉ báo kỹ thuật (RSI, MFI…). Giải thích tránh jargon.

## 3. Never-do

- ❌ Hardcode trọng số/gate/version trong `web/`.
- ❌ Tính IC "chính thức" bằng TS.
- ❌ Đẩy `service_role`/GitHub token ra client.
- ❌ Sửa file pipeline (`steps/`, `utils/`, `scripts/` cũ) hoặc n8n workflow khi chưa duyệt.
- ❌ Chấm lại lịch sử rồi coi là production; what-if phải tách bạch.
- ❌ Bật RLS cho bảng app khác mà thiếu policy (khóa app cũ của user).

## 4. Skill workflow (áp dụng triệt để)

Vòng đời cố định mỗi task:

| Bước | Skill | Kích hoạt khi |
|---|---|---|
| 1. Chốt yêu cầu, đào cạm bẫy | `grill-me` | Đầu mỗi epic / task mơ hồ |
| 2. Thiết kế UI | `frontend-design` | Trước khi code page/component mới (consume mockup Google Stitch nếu có) |
| 3. Implement | — | Full-file, dựa HEAD mới nhất |
| 4. Kiểm luồng | `app-test` | Sau feature/routing/form/auth/persistence |
| 5. Soi hiển thị/responsive | `visual-qa` | Sau đổi style/layout |
| 6. Rà bảo mật | `security-review` | Mọi code chạm auth/Supabase/API/secret/Promote/input ngoài |
| 7. Cập nhật trạng thái | `project-update` | Sau merge → refresh `PROJECT_STATE.md` |

**Cadence:** `grill-me` mở màn mỗi epic → `security-review` + `app-test` + `visual-qa` là cổng bắt buộc trước merge UI/nhạy cảm → `project-update` chốt sổ sau merge.

## 5. Cơ chế task & cập nhật

- **`PROJECT_STATE.md`** = nguồn chân lý trạng thái build. Do `project-update` tái sinh từ chứng cứ repo. Đọc đầu mỗi phiên.
- **`docs/build/TASKS.md`** = backlog epic→task. Mỗi task: ID · skill · Definition of Done · status · dependency. Cập nhật status ngay khi xong task.
- **`docs/build/DECISIONS.md`** = ADR, nhật ký quyết định kiến trúc (append-only).
- **`docs/build/PRD.md`** = yêu cầu sản phẩm & acceptance criteria. Không code trái PRD; nếu cần lệch, ghi ADR trước.

## 6. Bản đồ repo

```
README.md · CLAUDE.md · AGENTS.md · PROJECT_STATE.md
docs/build/{PRD,PLAN,TASKS,DECISIONS}.md · docs/vnstock6-flow.md   # flow = một lượt chạy đi qua những bước nào
n8n/shared-raw-ssi-fhsc-schedule.json          # bản sao lịch đang chạy trên n8n
.github/workflows/
  unified_raw_gen6_ssi.yml                     # lượt cha n8n gọi → ssi_e2e_production.yml, rồi gen6_e2e_production.yml
  ssi_trade_tape.yml                           # thu băng khớp lệnh trong phiên
  ssi_data_check.yml · pipeline_failure_alert.yml   # tự soát dữ liệu (ADR-068, 070, 071) · báo lượt lỗi (ADR-031)
config/
  ssi_independent.json · ssi_raw.json · ssi_features.json   # SSI: bản chấm · mã và nguồn · chỉ báo gọi từ thư viện
  vnstock6.json · gen6_ssi_parity.json         # Gen 6 · danh sách số được đối chiếu (ADR-072)
  scoring/{active.json, schema.json}           # đề xuất do Promote ghi; điểm SSI và Gen 6 không đọc
scripts/
  ssi_*.py · ssi_quant/                        # SSI: thu, tính, chấm · thư viện chỉ báo
  vnstock6_*.py · gen6_*.py                    # Gen 6
  validate_gen6_ssi_parity.py · serving_branch.py   # so hai bên · đăng và lấy màn hình
foundation/quant/                              # công thức, đáp án mẫu, catalog.json (sinh từ code)
output/history/ · output/ssi/raw/              # sổ điểm · số gốc SSI
steps/ · utils/ · scripts/{sync_supabase,export_ic_to_supabase}.py   # pipeline v4 cũ, không lượt chạy nào gọi
supabase/migrations/*.sql
web/                                           # Next.js app
  app/(dashboard)/(tabs)/ssi/{today,buy,history,ic,phan-tich}   # SSI; trang mở đầu là /ssi/today
  app/(dashboard)/(tabs)/{today,buy,history,ic,phan-tich}       # Gen 6
  app/(dashboard)/(tabs)/{thu-vien,vnstock6,config}             # thư viện chỉ báo · đối chiếu · đề xuất cấu hình
  app/(dashboard)/{history,ssi/history,thu-vien}/[id]           # trang chi tiết, ngoài (tabs) để trả đúng mã 404 (ADR-046)
  app/api/{chart,dashboard-parity,data-source,promote,revalidate}/route.ts   # promote: server-only, commit active.json
  lib/data-source/ · lib/supabase/ · lib/scoring/simulate.ts    # đọc số từ GitHub · đăng nhập · mô phỏng
  components/ · components/desk/ · proxy.ts    # desk: giao diện v5.0 (ADR-067); proxy.ts: cổng đăng nhập
```

## 7. Env vars

| Biến | Nơi | Bí mật? |
|---|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | client + server | Không |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` (publishable) | client + server | Không |
| `NEXT_PUBLIC_OWNER_EMAIL` (email được vào `/config`) | server | Không |
| `SUPABASE_SERVICE_ROLE_KEY` | server (Promote) | **CÓ** |
| `GITHUB_TOKEN` (fine-grained PAT, contents rw) | server (Promote) / GH Actions | **CÓ** |
| `REVALIDATE_SECRET` (phía GH Actions: `DASHBOARD_REVALIDATE_SECRET`) | server / GH Actions | **CÓ** |
| `GITHUB_REPO` = `vn99instrumental-web/vnstock-cron-v2.0` | server | Không |
| `CONFIG_PATH` = `config/scoring/active.json` | server | Không |
| `VNSTOCK6_NATIVE_MODE` = `1` (đặt sẵn trong `web/vercel.json`) | server | Không |

Khóa của nhà cung cấp số (`SSI_API_KEY`, `SSI_API_SECRET`, `FINHAY_API_KEY`, `VNSTOCK_API_KEY`, `VNSTOCK_DEVICE_ID`) chỉ nằm trong GitHub Secrets, web không dùng.
