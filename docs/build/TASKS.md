# TASKS — Backlog epic → task

> Backlog thực thi. Mỗi task: **ID · skill gate · Definition of Done · status · dependency**.
> Cập nhật `status` **ngay khi xong task**. Nguồn chân lý trạng thái build tổng: `PROJECT_STATE.md`.
> Status: `TODO · DOING · BLOCKED · DONE · NEEDS-APPROVAL`

**Ngày:** 2026-09-12 · **HEAD gốc:** `38de5bb`

---

## E0 — Foundation *(DOING)*

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E0.1 | Verify connections (Supabase/GitHub/n8n) | — | 3 connection sống + 5 bảng `v4_*` tồn tại RLS-on (evidence log) | **DONE** | — |
| E0.2 | Viết `PRD.md` comprehensive (E0-E6) | grill-me | PRD khớp HEAD thật, có acceptance criteria từng epic | **DONE** | E0.1 |
| E0.3 | Viết `PLAN.md` (phase + dependency + cadence) | — | Lộ trình + dependency graph + milestone | **DONE** | E0.2 |
| E0.4 | Viết `DECISIONS.md` (ADR khởi tạo) | — | ADR-001..006 (shared-project, outcomes-deferred, source-of-truth, config-driven, promote-security, run_id) | **DONE** | E0.2 |
| E0.5 | Viết `TASKS.md` (backlog) | — | Backlog E0-E6 có DoD/dep/status | **DONE** | E0.2 |
| E0.6 | Viết `PROJECT_STATE.md` | project-update | State khớp evidence repo | **DONE** | E0.2 |
| E0.7 | Commit + push branch `claude/bold-pascal-768taz` | — | Push thành công, working tree clean (mốc 2026-09-12: push `adb5d4f`) | **DONE** | E0.2-6 |

---

## E1 — Data Sync (JSONL → Supabase)

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E1.1 | Chốt ADR-002 schema outcomes (wide/long) | grill-me | ADR-002 CLOSED = WIDE | **DONE** | E0 |
| E1.2 | Migration `0002` đổi `v4_outcomes` sang WIDE | — | Applied (Supabase), 21 cột khớp ledger, unique(symbol,signal_date,snap_time,lens) | **DONE** | E1.1 |
| E1.3 | Chốt ADR-006 công thức `run_id` | — | `run_id=signal_date_snap_time`, kind='intraday' | **DONE** | E0 |
| E1.4 | Viết `scripts/sync_supabase.py` (predictions → v4_signals + v4_runs) | — | py_compile OK; transform 3700→3700 signals+37 runs; breakdown=full record; version khớp | **DONE** | E1.3 |
| E1.5 | Sync outcomes → v4_outcomes | — | build_outcome_row 1-1 khớp schema wide | **DONE** | E1.2 |
| E1.6 | Test idempotency + schema (DB thật) | app-test | Upsert 2× qua MCP → counts 1/2/1 không đổi; FK+unique OK; dọn về 0 rows | **DONE** | E1.4-5 |
| E1.7 | Security review (service_role, không log secret) | security-review | **DONE** — PASS, 0 Critical/High/Med; fix gitignore __pycache__; note escape breakdown ở E3 | **DONE** | E1.4-5 |
| E1.8 | Append step sync non-blocking vào `v2f_cron_intraday.yml` (ADR-008) | security-review | **DONE** — commit `1fad8df`; step SAU "Commit V2F output", `continue-on-error: true`, skip mềm khi thiếu secret; YAML hợp lệ. **Chờ anh: (1) set secret GH `SUPABASE_SERVICE_ROLE_KEY`, (2) merge vào main** | **DONE** | E1.6-7 |
| E1.9 | Sync FULL data thật lên bảng | — | Không còn cần: dashboard đọc serving trên GitHub. Supabase `v4_*` dừng ở 10/11/2026 (`v4_signals` 54.660 dòng, `v4_outcomes` tới 27/10), giữ làm lưu trữ, không xóa | **SUPERSEDED** | — |

---

## E2 — Web Foundation

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E2.1 | Design khung app + nav (5 route) | frontend-design | **DONE** — shell sidebar/top-nav + header version badge động + màu semantic decision | **DONE** | E0 |
| E2.2 | Scaffold `web/` Next.js App Router + TS | — | **DONE (code)** — package/tsconfig/next/postcss/tailwind + 5 route + login + auth callback. ⏳ `npm install`+build verify local/Vercel (không chạy ở phiên: tránh cạn disk) | **DONE (code)** | E2.1 |
| E2.3 | `lib/supabase/{server,client,middleware}.ts` (đúng lớp key) | — | **DONE** — client+server dùng anon+cookie; getUser/isOwner; service_role KHÔNG dùng ở E2 | **DONE** | E2.2 |
| E2.4 | Supabase Auth **đơn owner** (login) + `middleware.ts` (ADR-007) | — | **DONE** — middleware gate /config (redirect /login), kiểm lại server-side; login email+password; allowlist NEXT_PUBLIC_OWNER_EMAIL | **DONE** | E2.3 |
| E2.5 | Verify secret không vào client bundle | security-review | **DONE** — grep web/ sạch; service_role/GITHUB_TOKEN chỉ trong comment/env-example | **DONE** | E2.3-4 |
| E2.6 | Visual QA khung + responsive | visual-qa | QA local 22/12 (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): 12 trang × 2 khổ, 0 tràn ngang sau khi sửa bộ lọc `/history` (trước đó tràn 69 px ở 390 px), 0 lỗi JS | **DONE** | E2.2 |

---

## E3 — Read Dashboards

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E3.1 | Design Today/History/Drill-down | frontend-design | **DONE** — dùng lại design language E2 (bảng data-dense, DecisionBadge semantic, stat cards) | **DONE** | E2 |
| E3.2 | Trang `today` (run mới nhất) | — | **DONE (code)** — đọc v4_runs started_at max + signals; stat cards; version động | **DONE (code)** | E1, E3.1 |
| E3.3 | Trang `history` (filter + phân trang server-side) | — | **DONE (code)** — filter ngày/mã/decision + phân trang range(50) + count; empty state | **DONE (code)** | E1, E3.1 |
| E3.4 | Trang `history/[id]` (drill-down) | — | **DONE (code)** — breakdown s_*/norms/gates/ranks/shadow/trade-levels + outcome forward. React escape mặc định → XSS-safe (thỏa note E1) | **DONE (code)** | E1, E3.1 |
| E3.5 | App-test luồng đọc | app-test | QA local 22/12 (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): mọi trang trả 200; bấm dòng ở `/history` và `/ssi/history` mở được trang chi tiết (trước đó mọi dòng dẫn tới 404); mã sai hoặc ngày sai hiện trang không tìm thấy | **DONE** | E3.2-4 |
| E3.6 | Visual QA | visual-qa | QA local 22/12 (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): trang chi tiết 0 tràn ngang ở cả hai engine; số dài hiển thị tối đa 4 chữ số thập phân, 1 cột trên điện thoại | **DONE** | E3.2-4 |

---

## E4 — Config & Promote

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E4.1 | Grill-me + design Config editor | grill-me, frontend-design | **DONE** — dùng lại design language E2; config surface chốt ADR-009 | **DONE** | E3 |
| E4.2 | `config/scoring/schema.json` (validate) | — | **DONE** — JSON Schema đủ 4 nhóm; +`config/scoring/active.json` baseline v4.17 (mirror registry) | **DONE** | E4.1 |
| E4.3 | Trang `config` editor + validate | — | **DONE (code)** — editor weights/gate(6×6)/thresholds/extras + load config production/baseline; validate ở promote route | **DONE (code)** | E4.2 |
| E4.4 | `lib/scoring/simulate.ts` (nhãn simulation) | — | **DONE** — Σ weight×gate×norm, nhãn SIMULATION rõ; +default-config.ts | **DONE** | E4.3 |
| E4.5 | `app/api/promote/route.ts` (server-only) | security-review | **DONE (code)** — owner gate + validate + commit active.json (GITHUB_TOKEN) + ghi v4_scoring_configs (service_role). Cần env runtime GITHUB_TOKEN+service key | **DONE (code)** | E4.3 |
| E4.6 | Enforce one-change-per-cycle | — | **DONE** — guard đếm nhóm đổi >1 → 409; nút Force cố ý. (shadow≥30 enforce ở E5 scorer) | **DONE** | E4.5 |
| E4.7 | Security review (Promote/secret/input) | security-review | **DONE** — 0 Critical/High; +same-origin guard CSRF. Low: commit+insert không atomic (207 handled) | **DONE** | E4.5 |
| E4.8 | App-test + Visual QA | app-test, visual-qa | Kiểm phần bảo vệ: `/config` chưa đăng nhập chuyển về `/login`; `POST /api/promote` không phải owner → 403, khác origin → 403. Không promote thật: Promote chỉ lưu đề xuất, không scorer nào đọc (`v4_scoring_configs` 0 dòng); chữ trên trang đã nói rõ | **DONE** | E4.5 |

---

## E5 — Scorer config-driven *(NEEDS-APPROVAL · Python)*

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E5.0 | **HỎI DUYỆT** sửa `steps/v2f_step_scoring_v4.py` | grill-me | Không còn áp dụng: scorer cũ không chạy nữa (`cron_daily`, `v2f_cron_intraday`, `cron_weekly` chỉ chạy tay; lần cuối 11/11/2026, lỗi). Điểm production do SSI (`config/ssi_independent.json`) và Gen 6 (hồ sơ trong code) tính; đổi điểm đi qua PR + ADR + chạy thử trên release thật | **SUPERSEDED** | — |
| E5.1 | Loader đọc `active.json` + fallback registry | — | Xem E5.0 | **SUPERSEDED** | — |
| E5.2 | Shadow fields + bump version khi đổi số | — | Xem E5.0 | **SUPERSEDED** | — |
| E5.3 | Security review (production Python) | security-review | Xem E5.0 | **SUPERSEDED** | — |
| E5.4 | Shadow ≥30 phiên trước promote thật | — | Xem E5.0 | **SUPERSEDED** | — |

---

## E6 — IC Evaluator

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E6.1 | `scripts/export_ic_to_supabase.py` (rank-IC Python) | — | **DONE** — import methodology IC chính thức (eval_forward_ic: daily-last→IC/ngày→trung bình) + class Supabase (sync). 7 factor × 4 horizon | **DONE** | E1 |
| E6.2 | Ghi `v4_ic_metrics` idempotent | — | **DONE** — upsert on_conflict(config_version,factor,horizon); dry-run 64 dòng trên data 07/08 (MR IC dương mạnh nhất, verify hợp lý). Ghi thật cần service key | **DONE** | E6.1 |
| E6.3 | Trang `ic` (bảng/heatmap) | frontend-design | **DONE (code)** — heatmap table factor×horizon theo version, màu diverging theo IC (|IC| chuẩn ±0.2), hover xem n; empty state | **DONE (code)** | E2, E6.2 |
| E6.4 | App-test + Visual QA | app-test, visual-qa | QA local 22/12 (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): `/ic` và `/ssi/ic` trả 200, 0 tràn ngang, 0 lỗi JS; số IC theo ADR-028 | **DONE** | E6.3 |
| E6.5 | Chạy export_ic lên Supabase | — | Không còn cần: IC chính thức nằm trong `ic.json` của SSI và Gen 6 (ADR-028); `v4_ic_metrics` (144 dòng, tới 10/11) chỉ còn là đường dự phòng | **SUPERSEDED** | — |

---

## E7 — Buy Board & Chart *(epic mới)*

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E7.1 | Grill + design layout `/buy` (list trái + chart phải) | grill-me, frontend-design | **DONE** — chốt nguồn chart (ADR-010), khung intraday+daily, master-detail | **DONE** | E3 |
| E7.2 | Query builder chuỗi giá 1 mã từ `v4_signals` | — | **DONE** — `lib/chart.ts`: buildCandles (O/H/L/C từ snap) + snaps intraday + tpHit | **DONE** | E7.1 |
| E7.3 | Trang `/buy`: list BUY/STRONG BUY (run mới nhất) | frontend-design | **DONE (code)** — `buy/page.tsx` + `buy-board.tsx` master-detail; `.in(decision,[BUY,STRONG BUY])`; sort score; mobile xếp dọc | **DONE (code)** | E7.2 |
| E7.4 | Component chart nến + overlay entry/stop/TP + highlight TP-hit | dataviz | **DONE (code)** — `price-chart.tsx` SVG nến daily + IntradayStrip; entry/stop/tp1/tp2 lines; ★ highlight khi high≥TP; nhãn "không phải tick OHLC" | **DONE (code)** | E7.2 |
| E7.5 | Nav thêm mục "Mua" (/buy) + empty/loading states | — | **DONE** — nav có "Mua"; empty + loading states | **DONE** | E7.3 |
| E7.6 | App-test + Visual QA | app-test, visual-qa | QA local 22/12 (bản build production, dữ liệu repo thật, Playwright 1280 px và 390 px): `/buy` và `/ssi/buy` 0 tràn ngang. Biểu đồ cần đăng nhập (`/api/chart` trả 401 cho khách, đúng thiết kế; production bật bắt buộc đăng nhập) | **DONE** | E7.3-4 |

## Cột mốc cập nhật
- 2026-12-29: E14.12 lên n8n lúc 17:26 (ADR-070, owner duyệt). Sau mỗi lượt, n8n gọi bước soát 2–3 phút sau khi số đến hạn, nên lượt bị GitHub bỏ quên được báo sau 27 phút (trong phiên), 48 phút (chốt) hoặc 52 phút (tuần), không phải chờ lượt sau. Giờ chạy, điểm và nhãn không đổi. Việc mới cho owner: thay khóa GitHub mà n8n dùng trước 02/06/2027 (E14.13).
- 2026-12-29: E15.16 và E15.20 DONE (ADR-069, owner duyệt), chỉ đổi phần hiển thị. Dòng "Từ ngày báo" dưới chart tính từ phiên đầu của chuỗi BUY và chỉ lấy giá các phiên sau đó. Chỉ báo "áp lực lệnh" của v4 và Gen 6 đổi tên thành "Khối lượng so với 4 phiên trước", đúng thứ nó đo. Điểm, nhãn và mức giá không đổi.
- 2026-12-29: E14.11 (ADR-068, owner duyệt). Sau mỗi lượt SSI có một bước tự đếm đủ mã, đủ phiên ở 18 nguồn, sổ điểm và màn hình; thiếu là mở issue nhắc owner, không chặn việc đăng điểm. Kiểm tuần đầu của gói 2 (E14.9): 5/5 lượt trong phiên ngày 28/12 đạt; `main` nhận khoảng 18 MiB mỗi phiên, nhiều hơn mức đã ước. Điểm, nhãn và mức giá không đổi.
- 2026-12-29: E15.19 DONE (ADR-067, owner chọn hướng A, chỉ cho v5.0). Chọn SSI v5.0 thì 5 tab, trang chi tiết và Thư viện mở trong giao diện "Bàn giao dịch": danh sách mã, chart lớn, kế hoạch mua và 12 nhóm điểm trên một màn. v4.17–4.19 và Gen 6 giữ nguyên từng điểm ảnh. Điểm, nhãn, mức giá và dữ liệu không đổi. E15.2 cũng DONE: 7 lượt SSI ngày 28/12 đều đạt.
- 2026-12-26: E15.17 DONE (ADR-066, owner duyệt phương án A). Mỗi lượt SSI tính, ghi sổ và đo thêm bốn chỉ báo quen dùng mà v5.0 chưa có: đà giá ngắn, P/S so trong ngành, P/E theo lãi bình quân 5 năm, MAX. Không bản nào chấm điểm bằng chúng; điểm, nhãn và mức giá không đổi. Xét ở E15.18 sau ít nhất 30 phiên.
- 2026-12-26: E15.15 DONE (ADR-064, owner yêu cầu "đủ chỉ báo và tối ưu nhất"). v5.0 lên 27 chỉ báo trong 12 nhóm: thêm nhóm Thanh khoản (9%) và Giao dịch nội bộ (3%); thêm Số phiên giá sàn, Tỷ lệ phiên tăng giá, Hurst, Supertrend và Tường thanh khoản vào nhóm sẵn có; Bid/Ask so với mức thường của chính mã. IC 5 phiên trên quá khứ +0,117 → +0,130, phần tốt lên chủ yếu là nhận ra mã yếu. Điểm, nhãn và mức giá của v4.17–4.19 không đổi.
- 2026-12-26: E14.10 và E9.10 DONE, E12.3 được duyệt (ADR-065). n8n chạy lượt chốt lúc 18:30 và 23:30, lượt 23:30 là số cuối. Giữ Gen 6 chạy song song. Không đổi cách chấm điểm.
- 2026-12-26: E15.13 DONE (ADR-063, owner duyệt). Web và tài liệu ghi rõ Lượng đặt mua của v5.0 gồm cả giao dịch thỏa thuận. Điểm, nhãn và mức giá không đổi.
- 2026-12-26: E15.12, E14.7 và E15.3 DONE (ADR-061, ADR-062, owner duyệt). Riêng v5.0 lỗi thì GitHub mở issue nhắc owner, trong khi ba bản kia vẫn công bố bình thường. Gói dữ liệu SSI của web từ 1.200 còn 775 KiB và không dài thêm theo phiên; file Phân tích đọc qua bản nén. Điểm, nhãn và mức giá của mọi bản không đổi.
- 2026-12-26: E15.9 (ADR-060, owner chọn phương án B và D). v5.0 lên 19 chỉ báo trong 10 nhóm: Rơi sâu vào điểm theo mức rơi của VN-Index (0–20%), Chất lượng doanh nghiệp so trong cùng ngành (5%), Tự doanh (5%, kèm đèn trên web). v5.0 có giá mua, cắt lỗ và chốt lời riêng. IC 5 phiên trên quá khứ +0,104 → +0,117. Điểm, nhãn và mức giá của v4.17–4.19 không đổi.
- 2026-12-25: E15.7 (ADR-059, owner chọn phương án C và D). v5.0 lên 15 chỉ báo trong 7 nhóm: thêm Cung cầu đặt lệnh (20% điểm) và Dòng tiền trong phiên (10% điểm: khối ngoại, mua chủ động, bid/ask), cộng đèn "Nhịp trong phiên" trên web. IC 5 phiên trên quá khứ +0,092 → +0,104. Điểm và nhãn của v4.17–4.19 không đổi.
- 2026-12-25: E15.1 DONE (ADR-058, owner duyệt 25/12: chạy song song và đưa lên dashboard). Rà 434 hàm của `ssi_quant` và 17 chỉ báo đang chấm trên 501 phiên. Bản v5.0 chạy thử chấm 10 chỉ báo trong 5 nhóm cạnh v4.17–4.19. IC 5 phiên trên quá khứ +0,092 so với −0,004 đến +0,004; số forward chưa có. Điểm production không đổi.
- 2026-12-25: E11.6 DONE (ADR-057). 434 mục của Thư viện chỉ báo có tên thường gọi, định nghĩa bằng lời và cách đọc; tham số, cột kết quả và ký hiệu trong công thức có lời giải nghĩa. Tìm "bollinger", "nến búa", "roe" ra đúng mục ở đầu danh sách. Điểm production không đổi.
- 2026-12-24: E13.9 DONE (ADR-050). Web lên Next.js 16.5.3 và React 19.3.1, gỡ đoạn chặn tạm của ADR-049 vì lỗi gốc đã được sửa trong bản này. Màn hình giống hệt bản trước, không còn gói nào có lỗ hổng đã biết. Điểm production không đổi.
- 2026-12-24: E13.8 DONE (ADR-049). Lịch sử SSI lọc được theo ngày, mã, quyết định trên toàn bộ sổ; đăng nhập xong về đúng link đã lưu; Hôm nay Gen 6 nhẹ hơn 62%. Tìm ra và chặn lỗi có sẵn khiến trang đứng im khi chuyển tab (lỗi của React đi kèm Next 15). Bỏ gói B. Điểm production không đổi.
- 2026-12-24: E13.7 DONE (ADR-048). Gói D sau báo cáo QA SSI: kho số SSI ghi giờ nhà cung cấp trả lời cho từng mã, thay cho một giờ bắt đầu chung. Chạy lại SSI và Gen 6 trước/sau: 0 ô lệch. Đo thêm: giờ chụp chung làm 33/900 dòng intraday bị chấm thấp hơn, chưa sửa vì là đổi cách chấm.
- 2026-12-24: E13.6 DONE (ADR-046, ADR-047). Gói A sau báo cáo QA SSI: máy chủ web giữ một bản bundle dùng chung thay vì mỗi trang tải và đọc lại 11 MB; trang SSI chỉ gửi trường màn hình đọc; link hỏng trả HTTP 404 bằng tiếng Việt. Ghi nhận 126 dòng nhãn cũ của v4.17 và v4.18 trước 22/12, giữ nguyên sổ. Điểm production không đổi.
- 2026-12-24: E13.3–E13.5 DONE (ADR-045). Nhãn "Tạm tính" kèm độ ổn định intraday trên trang SSI Hôm nay và Mua. Mốc rà soát bản mặc định và so sánh chọn theo thứ hạng với rổ BUY trên trang IC. Không đổi điểm production.
- 2026-12-24: E13.2 DONE (ADR-044). Shadow đường cong khối lượng trong phiên và ảnh chụp intraday chỉ ghi thêm, đo độ ổn định khuyến nghị intraday so với bản chốt. Trong mẫu 9 phiên: tín hiệu bớt thiên âm, khuyến nghị chưa ổn định hơn. Điểm production không đổi.
- 2026-12-24: E13.1 DONE (ADR-043). Mỗi phiên một bản chốt: weekly, lượt ngày lễ và lượt chạy lại buổi sáng không còn ghi đè sổ dự báo của phiên đã đóng (SSI và Gen 6 cùng quy tắc); cổng bỏ Gen 6 bỏ qua phiên đã qua mất lượt daily (phương án C). Điểm production không đổi.
- 2026-12-24: E10.8 DONE (ADR-042). Chụp ngay đáp án các hàm chiến lược trước đây chờ tới hạn 14/03/2027, dựng bản SSI: bảng luật DSL, kiểm nhân quả, quét tham số, walk-forward, danh mục nhiều mã (6/9 tình huống), nhà đầu tư quỹ. Còn lại đã có đáp án: rebalance/rotational, dừng lỗ/chốt lời. Điểm production không đổi.
- 2026-12-24: E12.1 DONE (ADR-040). Production SSI gọi `scripts/ssi_quant` qua `config/ssi_features.json` (25 trường: 16 chỉ báo kỹ thuật, 3 EMA VN-Index, 6 tỷ số FA) với tham số quy ước của production, chạy kép với code cũ. Chạy thử trước/sau: 0 khác biệt điểm và khuyến nghị ở 3 profile × 100 mã; quét 25 release: 23 sạch, 2 release dạng BCTC khởi tạo còn lệch có giải thích (giữ số cũ). Thêm E12.2 (bỏ code cũ sau 10 phiên sạch).
- 2026-12-23 (22:45 ICT): E9.37 DONE (ADR-039). Web không còn ghi cứng tên profile SSI; đổi tên hay thêm profile ở pipeline không làm hỏng các tab SSI (đã chạy thử local, code cũ lỗi 5/5 tab SSI). Web CI chạy thêm `npm test` và chạy khi config profile đổi. Production (PR #196, deploy `67214390f` READY): `/api/dashboard-parity` PASS với trường mới `unpaired_ssi_profiles` = [], BUY 43/59/30 khớp; đăng nhập QA tạm kiểm 5 tab SSI và 3 tab Gen 6 ở 1280 và 390 px, 20/20 lượt 200, 0 lỗi, 0 tràn ngang, tab Mua SSI chọn sẵn v4.19 Shadow, `?version=ssi-v4.18-independent` mở được, tên lạ `ssi-v9-bogus-independent` bị bỏ qua về bản chính. Tài khoản QA đã xóa.
- 2026-12-23 (khuya, sau E10): E11.1–E11.5 DONE (ADR-038). `ssi_quant` gọi theo mã (`registry.compute`, CLI), danh mục tri thức `foundation/quant/catalog.json` 434 mục sinh từ code + spec + golden (CI chặn lệch), `ssi_data()` nạp dữ liệu SSI theo release, tab "Thư viện chỉ báo" `/thu-vien`. Điểm production không đổi.
- 2026-12-23 (21:30 ICT): E9.10 DONE phần dashboard, E9.30 CLOSED (ADR-037, PR #190, deploy `cce41dfbd` READY). Kiểm production bằng tài khoản QA tạm: đăng nhập không có `next` vào `/ssi/today`; `?next=//evil.example`, `https://evil.example`, `/\evil.example` đều về `/ssi/today`; `?next=/today` vẫn mở Gen 6; nút chuyển engine đặt SSI trước ở 1280 và 390 px; logo trỏ `/ssi/today`; tab Mua SSI chọn sẵn v4.19 Shadow; đăng xuất về `/login?next=/ssi/today`; 24/24 lượt mở tab trả 200, 0 tràn ngang, 0 lỗi console. Đã xóa tài khoản QA (users = 1, `require_login` = true). Sổ parity: 22/12 có 7 lần đo, 23/12 có 6 lần đo, tất cả 0 lệch ở cả 3 profile.
- 2026-12-23 (khuya): E10.5–E10.7 DONE (ADR-036). Chụp bổ sung `portfolio` + `backtest` trên đầu vào đóng băng; thư viện thêm `micro`, `portfolio`, `cdl` (61 mẫu nến), `backtest` (biên độ, DSR, máy chạy tài khoản tiền mặt VN), `hurst_rs` khớp. E10.7 đo xong: lệch không đáng kể, giữ nguyên EMA/ATR của điểm. Điểm production không đổi.
- 2026-12-23 (tối): E10.1–E10.4 DONE (ADR-035). Golden `vnstock_quant` 1.3.0 đóng băng trên dữ liệu SSI; thư viện chuẩn Python `scripts/ssi_quant/` khớp golden (TA 124/125 biến thể, risk và điều chỉnh giá mọi điểm, FA 100/114 tỷ số với đầu vào đủ), khác biệt còn lại có nguyên nhân và được test đếm. Điểm production không đổi. Thêm E10.5 (hạn 14/03/2027), E10.6, E10.7.
- 2026-12-23 (tối, 18:28 ICT): đăng nhập kiểm 12 tab production, sửa 4 điểm hiển thị lệch và lỗi cắt menu ở laptop (E9.36, PR #184, #186–#188). Lượt daily chạy ngay (release `20261223T113107Z-60358c94`): parity PASS cả 3 profile, BUY 30/59/43 khớp, 0 lệch; cổng bỏ Gen 6 lên 2/10.
- 2026-12-23 (chiều, sau 13:25): E9.33 DONE trên production. E9.34 DONE: hết lỗi #418 ở tab Mua; trang Trạng thái flow hiện cổng bỏ Gen 6 thay cho probe 09/11. E9.35: Vercel chặn deploy lúc 14:43 vì chạm trần 100 lượt/ngày; tắt deploy preview cho nhánh `claude/**` (ADR-034). Lượt tape 2 ca thật đầu tiên đạt (E9.28); cảnh báo lỗi pipeline mở và tự đóng đúng 1 issue (E9.27). Zalo 11:45/13:45/14:45 gửi đúng slot trên bản `3bb3ec7e`.
- 2026-12-23 (chiều): kiểm 10 tab dashboard. Hôm nay, Lịch sử, IC, Mua đồng bộ; tab Phân tích của cả hai engine trống. Thêm E9.33 (ADR-033): Python tính TP/SL, MFE/MAE và tương quan chỉ báo cho từng engine.
- 2026-09-12: Khởi tạo backlog. E0.1-E0.7 DONE (push `adb5d4f`).
- 2026-12-23: review repo dựa trên dữ liệu. E9.27–E9.29 và E9.31 DONE (ADR-031, ADR-032); E9.30 BLOCKED vì cần gói Supabase Pro; thêm E9.32.
- 2026-12-22 (đêm): E9.24 DONE (ADR-030). Rà toàn bộ chỉ báo chưa vào điểm; chỉ biến động riêng 60 phiên qua cả ba lớp kiểm, chạy thử song song ở SSI, điểm thật không đổi. Thêm E9.25 (xét đưa vào điểm thật) và E9.26 (xét lại trọng số Hồi phục).
- 2026-12-22 (22:45 ICT): lượt daily chạy ngay sau ADR-029 (release `20261222T143200Z-062ea9c3`). SSI và Gen 6 cùng `defs-6` / `defs-5`; parity 0 lệch; cổng 1/10. E9.23 DONE (PR #173, #174).
- 2026-12-22 (tối): E9.20 (ADR-029), E9.21, E9.22 DONE. Đóng E9.15 (trễ 1 phiên, owner đã chấp nhận). E5 và E1.9/E6.5 chuyển SUPERSEDED (scorer cũ và Supabase `v4_*` không còn chạy). E2.6, E3.5, E3.6, E4.8, E6.4, E7.6 DONE qua QA local; sửa trang chi tiết bị 404 và bộ lọc `/history` tràn ngang ở 390 px.
- 2026-12-22 (tối): E9.19 (ADR-028) DONE: IC forward của SSI và Gen 6 tính lại từ sổ cái của từng engine (theo nhân tố, chỉ báo, ngành, IC biên), hiện trên `/ic` và `/ssi/ic`; Gen 6 đo lợi suất đóng cửa–đóng cửa (bỏ lỗi chia giá đã điều chỉnh cho giá chưa điều chỉnh). E9.14 đóng: owner quyết định không đổi token (22/12).
- 2026-12-22 (tối): E9.18 (ADR-027) DONE: đo IC trên sổ cái v4.18 cũ và sổ cái SSI, giữ bậc chấm hiện tại, không khôi phục bậc v4 cũ.
- 2026-12-22 (tối): owner chọn phương án lai cho E9.17; ADR-026 DONE.
- 2026-12-22 (chiều): E9.16 (ADR-025) DONE; thêm E9.17 chờ owner.
- 2026-12-22: E9.11 (ADR-024), E9.12 (Zalo trên feed SSI), E9.13 (bot tra cứu trên feed SSI) DONE. Thêm E9.14–E9.15. `sync_data_daily.yml` (E1.9/E6.5) chạy lần cuối 10/11/2026, theo pipeline cũ.
- 2026-09-12 (grill vòng 2): chốt ADR-007 (auth 1 owner), ADR-008 (sync non-blocking vào workflow cũ), ADR-009 (config surface đầy đủ); sửa decision buckets đúng data. Thêm E1.8. PRD → v2.0 GRILLED.

## E8 — Dashboard insight & serving layer

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E8.1 | Summary-first cho Buy/Today/IC/Phân tích | frontend-design | Header giữ nguyên; insight ưu tiên xuất hiện ngay bên dưới | **DONE** | E3,E6,E7 |
| E8.2 | Visual giao dịch và outcome | frontend-design | Today có transition + heatmap; History có tên công ty + ret3/ret5; Buy có độ bền/mẫu | **DONE** | E8.1 |
| E8.3 | So sánh công bằng version | — | Phân tích có common window; IC có coverage và ma trận version | **DONE** | E8.1 |
| E8.4 | Snapshot phép tính nặng | security-review | Migration 0031 + RPC service-role-only + daily refresh trước revalidate | **DONE** | E8.3 |
| E8.5 | Kiểm tra chất lượng | app-test, visual-qa, security-review | ESLint, TypeScript, build, workflow parse và review quyền đạt | **DONE** | E8.1-4 |
| E8.6 | Deploy production | deployments-cicd | Commit main, Git push và Vercel READY | **DONE** | E8.5 |

Mốc 2026-10-14: migration production đã refresh 5.936 dòng diagnostics, 136 dòng IC history và 6 version coverage.

## E9 — SSI standalone, Gen 6 benchmark và cổng bỏ Gen 6

Chi tiết bằng chứng: `docs/INDICATOR_AUDIT_20261221.md`; backlog đầy đủ: `docs/SSI_STANDALONE_PENDING_TASKS_20261125.md`.

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E9.1 | Insider đọc đủ trang, rỗng có xác nhận (ADR-015) | — | FHSC phân trang; `verified_empty` = 0 | **DONE** | — |
| E9.2 | Trade tape SSI V3 + depth_wall từ tape (ADR-016/017/020) | — | Tape trọn phiên 22/12: 98/100 đủ, 0 đứt; SSI chấm 72/99 lúc 09:25 | **DONE** | E9.1 |
| E9.3 | Cùng observation Gen 6 ↔ SSI (ADR-018) | — | Parity cùng release 22/12 09:25: 0 lệch × 3 profile, API PASS | **DONE** | E9.2 |
| E9.4 | Regime live + BCTC hằng ngày có hạn chót (ADR-019/021) | — | Regime giống nhau 99/99; BCTC không chạm phiên | **DONE** | E9.3 |
| E9.5 | Gen 6 cùng định nghĩa production + sổ/cổng 10 phiên (ADR-022) | security-review | PR #156 merge, Vercel READY, chạy thử 0 lệch | **DONE** | E9.3 |
| E9.6 | Xác nhận lượt production đầu tiên theo ADR-022 | app-test | Lượt 10:25 22/12: `gen6-signal-defs-2` 99/99, 17/17 96 = 96, parity production 0, API PASS, sổ có dòng | **DONE** | E9.5 |
| E9.7 | Đủ 10 phiên sạch liên tiếp | — | `comparison/gen6-retirement-gate.json` `ready=true` | **TODO** — 4/10 tới phiên 25/12, sớm nhất đủ ngày 05/01/2027. Từ ADR-065 chỉ còn để biết hai bên có khớp nhau không, không còn là điều kiện tắt Gen 6 | E9.6 |
| E9.8 | ADR-023: sổ lệnh cho depth daily | — | Daily chỉ dùng sổ chụp ≤ 14:45 (lượt 14:25); chạy lại trên 4 release daily: 3 ngày giữ nguyên, 21/12 đổi từ sổ 15:00–15:33 sang 14:31–14:41 | **DONE** | — |
| E9.9 | Forward IC tách theo `signal_definition_version`/`depth_tape_quality`/`regime_method` | visual-qa | `scripts/ic_cohorts.py` (methodology chính thức, test khớp `compute_ic_rows`); SSI `ic.json`/dashboard có `ic_cohorts`; trang `/ssi/ic` có bảng theo nhóm, nhóm < 3 ngày ghi "Chưa đủ k/3 ngày" | **DONE** (số tự lấp khi đủ ngày) | E9.6 |
| E9.10 | Chuyển dashboard mặc định sang SSI; n8n `engine=ssi` | `security-review`, `app-test` | Owner quyết 23/12 (ADR-037): mặc định SSI 4.19-shadow, giữ Gen 6 để đối chiếu. Trang vào mặc định `/ssi/today`; Gen 6 giữ đường dẫn cũ; nút chuyển đặt SSI trước. Phần n8n `engine=ssi` không làm cho đến khi cổng 10/10 và owner quyết bỏ Gen 6. Kèm vá chuyển hướng ra ngoài qua `?next=` | **DONE** — dashboard 23/12. Owner quyết 26/12 giữ Gen 6 (ADR-065), nên n8n giữ `both` và phần `engine=ssi` không làm nữa | E9.7 |
| E9.11 | Nâng Gen 6 lên vnstock 6.0.4 / oapi 0.1.5 / quant 1.3.0 (ADR-024) | security-review | Bản cũ và mới đo khớp (128×8 chỉ báo, 97×6 tỷ số, 14×12 trường FHSC); PR #163 merge; lượt 13:25 parity 0, API PASS | **DONE** | — |
| E9.12 | Zalo nhóm gửi ảnh BUY V4.17 từ feed SSI (n8n `gy5bMCRrABkdbjEc`) | app-test | Bỏ gọi pipeline cũ; nhận diện slot theo giờ thu raw; gửi 22/12 14:07 `ok: true` | **DONE** | — |
| E9.13 | Bot tra cứu 1 mã qua Zalo (`CGhTm7NrZfXcIAPB`) đọc feed SSI | app-test | Đọc `ssi-v4.17-independent.json` qua credential GitHub; chạy thử 5454 khớp feed; publish 22/12 14:31 | **DONE** | — |
| E9.14 | Đổi token đang ghi thẳng trong node n8n, chuyển vào Credentials | security-review | `gy5bMCRrABkdbjEc`: GitHub token ×2, token bot Zalo, token Browserless; `CGhTm7NrZfXcIAPB`: token bot Zalo. Owner quyết định 22/12: không đổi token, giữ nguyên cấu hình hiện tại | **CLOSED (owner: không đổi)** | — |
| E9.15 | Tự doanh trễ (FHSC) | — | Đã kiểm daily 22/12: `proprietary_as_of` = 21/12 ở 100/100 mã, tức trễ 1 phiên. Daily 21/12 (thứ Hai) nhận 18/12 (thứ Sáu) cũng là 1 phiên; ghi "2 phiên" trước đây là đếm sai. Owner đã chấp nhận trễ 1 phiên | **CLOSED** | — |
| E9.16 | Đưa lại vào điểm các phần v4 cũ có dùng; thêm định giá và số tuyệt đối BCTC vào feed SSI (ADR-025) | security-review | SSI và Gen 6 cùng định nghĩa (`ssi-signal-defs-4` / `gen6-signal-defs-3`); lượt 14:25 dựng lại: đổi 10/17/11 khuyến nghị, đẳng thức cộng điểm 300/300; Gen 6 chạy thử cùng release lệch 0; bot Zalo publish bản mới | **DONE** | E9.6 |
| E9.17 | P/E, P/B vào `fund_core` theo phương án lai (ADR-026) | security-review | SSI `ssi-signal-defs-5` / Gen 6 `gen6-signal-defs-4` cùng định nghĩa; lượt 14:25: đổi 7/5/7 khuyến nghị; Gen 6 chạy thử cùng release (run 51032502452) parity 0 lệch; dashboard và bot Zalo (bản `ab52001d`) đổi nhãn theo định nghĩa của dòng | **DONE** | E9.16 |
| E9.18 | Đối chiếu các bậc chấm v4 cũ còn khác (audit 13.2) và quyết định (ADR-027) | — | Hàm cũ chạy lại khớp 16.800/16.800 điểm production; đo IC 5 phiên trên sổ cái cũ (09–11) và sổ cái SSI (11–12): bậc cũ không thắng ở tín hiệu nào, đồng thuận hơn kém ngược chiều; giữ định nghĩa hiện tại; thêm `scripts/diag_v4_band_ic.py` | **DONE** | E9.17 |
| E9.19 | IC forward theo engine: SSI và Gen 6 tự tính từ sổ cái của mình; sửa gốc lợi suất Gen 6 (ADR-028) | app-test, visual-qa | `scripts/forward_ic_snapshot.py` khớp tuyệt đối evaluator chính thức (nhân tố, ngành, IC biên); `ic.json` của SSI và Gen 6 có đủ 4 bảng; `/ic` đọc file IC Gen 6 (không còn đọc Supabase dừng từ 10/11), `/ssi/ic` có cùng các bảng; Gen 6 `evaluate()` lấy giá đóng cửa ngày tín hiệu trên cùng chuỗi nến | **DONE** | E9.9 |
| E9.20 | Doanh thu YoY cho nhóm tài chính ở SSI và Gen 6; mốc −10/−25 của SSI theo v4 cũ (ADR-029) | security-review | `ssi-signal-defs-6` / `gen6-signal-defs-5` cùng định nghĩa; release daily 22/12 chấm lại: 24 mã tài chính đổi điểm, đổi 3/5/6 khuyến nghị; Gen 6 chạy thử (run 51063334678): mã thiếu một đầu vào tăng trưởng 32 → 0, parity 0 lệch | **DONE** | — |
| E9.21 | Trang chi tiết tín hiệu đọc sổ cái của từng engine; `/ssi/history/[id]` | app-test, visual-qa, security-review | Dòng ở `/history` và `/ssi/history` mở được chi tiết (trước đó 404); kết quả forward đúng sổ (ví dụ ret_5d −2,01% ở cả hai engine); mã và ngày được kiểm định dạng trước khi đọc sổ | **DONE** | E3.5 |
| E9.22 | Vì sao IC nhân tố Cơ bản của Gen 6 cao hơn SSI | — | Mẫu và lợi suất giống nhau; toàn bộ chênh đến từ giá trị nhân tố của 16–27/11 (Gen 6 lúc đó tính Cơ bản khác SSI); từ 21/12 hai bên trùng. Chi tiết: audit §15 | **DONE** | E9.19 |
| E9.23 | Daily chạy lại trong cùng phiên: Gen 6 phục vụ release mới nhất; API parity báo lệch đầu vào khi hai bên khác release | app-test | PR #173 và #174. Gen 6 chạy lại (run 51095988846): parity 0 lệch; API live PASS; chi tiết ở audit §15.4 | **DONE** | E9.20 |
| E9.24 | Rà chỉ báo chưa dùng và chỉ báo tính được; biến động riêng 60 phiên chạy thử song song ở SSI (ADR-030) | security-review, visual-qa | Bằng chứng ở audit §16. `idio_vol_60` và `score_trade_lowvol` có trong sổ SSI; chạy lại release `20261222T143200Z-062ea9c3`: 300/300 dòng giữ nguyên điểm và khuyến nghị; bảng chạy thử hiện ở `/ssi/ic` và dòng chạy thử trong chi tiết mã (1280 px, 390 px, 0 tràn trang) | **DONE** | E9.20 |
| E9.25 | Xét đưa biến động riêng vào điểm thật (ADR-030) | — | Đủ cả năm điều kiện của ADR-030 (≥ 30 ngày D+5 ở v4.17 và v4.18; IC5 điểm thử cao hơn ≥ 0,005; tốt hơn ≥ 55% số ngày; IC5 `idio_vol_60` âm; Gen 6 cùng định nghĩa nếu còn chạy), rồi đổi nhãn định nghĩa trong một chu kỳ riêng. Không đạt thì bỏ điểm thử | TODO (sớm nhất đầu 02/2027) | E9.24 |
| E9.26 | Xét lại trọng số nhóm Hồi phục (0,50 ở v4.18) | — | IC forward và 2 năm gần 0 (audit §16.5). Làm sau E9.25, mỗi chu kỳ một thay đổi; cần bằng chứng forward trước khi đổi | TODO | E9.25 |
| E9.27 | Cảnh báo khi workflow production lỗi (ADR-031) | security-review | `pipeline_failure_alert.yml`: lỗi trên `main` mở hoặc cập nhật một issue `pipeline-failure` cho mỗi workflow và cadence, có @mention owner; lượt thành công kế tiếp đóng issue. Quyền chỉ `issues: write`. 11 test; chạy thử chỉ đọc trên repo thật | **DONE** — xác nhận 23/12: `pages.yml` lỗi lúc 13:45 (GitHub báo "Fetching artifact metadata failed") mở đúng 1 issue (#180); lượt 14:45 thành công tự đóng | — |
| E9.28 | Thu tape thành 2 ca sáng/chiều (ADR-031) | app-test | Ca sáng dừng 11:35 với trạng thái nối tiếp và commit; ca chiều nối tiếp và ghi bản chốt. Mỗi job ≤ 300 phút (trước: 345 phút trong một job). 7 test mới; chạy thử 2 ca trên nhánh 23/12 | **DONE** — xác nhận phiên thật 23/12 (run 51224538375): ca sáng commit 11:35 `final: false` (74.549 tick); ca chiều nối tiếp, chốt 14:50 `final: true`, 2 lượt, 1 lần nối lại, 100/100 mã đủ, 197.237 tick, 0 khoảng trống / trùng / sai thứ tự; đủ 6 snapshot 09:22 → 14:22 | E9.2 |
| E9.29 | Lưu trữ 13 workflow không chạy trong 30 ngày (ADR-031) | — | Chuyển sang `.github/workflows-archive/`, README ghi ngày chạy cuối và cách khôi phục | **DONE** | — |
| E9.30 | Supabase: chặn mật khẩu đã bị lộ (advisor) | — | Cần gói Pro (tổ chức đang ở gói Free, theo tài liệu Supabase). Trên gói Free, owner có thể tăng độ dài tối thiểu và yêu cầu đủ loại ký tự (ảnh hưởng mọi app trong project) | **CLOSED** — 23/12, owner không nâng Supabase Pro (ADR-037). Không tự đặt thiết lập thay thế vì áp cho mọi app trong project | — |
| E9.31 | Sổ danh mục giấy: rổ BUY so với trung bình các mã, sau phí (ADR-032) | visual-qa | Mục `paper_portfolio` trong `ic.json` SSI và bảng trên `/ssi/ic` (1280 px, 390 px, 0 tràn trang). Phí từ `config/paper_portfolio.json`; t Newey–West; "Chưa đủ" khi < 20 khoảng độc lập. 14 test | **DONE** | E9.19 |
| E9.32 | Đọc lại sổ danh mục giấy khi đủ mẫu | — | Khi D+5 đủ 20 khoảng độc lập (khoảng 100 phiên): nếu rổ BUY của version mặc định vẫn có lời ròng âm, đề xuất ADR đổi version mặc định, ngưỡng BUY hoặc cách chọn theo thứ hạng (mỗi chu kỳ một thay đổi) | TODO (sớm nhất khoảng 05/2027) | E9.31 |
| E9.33 | Khôi phục tab Phân tích và insight tab Mua cho SSI và Gen 6 (ADR-033) | app-test, visual-qa | File `analysis/{version}.json` của cả hai engine có TP/SL, MFE/MAE, tương quan; tab Mua Gen 6 có kỳ vọng lợi suất, IC theo ngành, độ bền giữ qua lượt intraday; Lịch sử SSI có regime. QA local 10 tab ở 1280 px và 390 px, 0 tràn ngang | **DONE** — live 23/12 lượt 13:25 (PR #179): SSI và Gen 6 đều publish file analysis; Gen 6 giữ độ bền 40/57/21 dòng sau lượt intraday | E9.31 |
| E9.34 | Sửa lỗi hydration #418 ở tab Mua; trang "Trạng thái flow" (`/vnstock6`) hiện cổng bỏ Gen 6 | app-test, visual-qa | Dòng "cập nhật N phút trước" chỉ tính ở trình duyệt; 0 lỗi trang qua 3 lần khởi động lạnh × 4 lượt tải. `/vnstock6` đọc `comparison/gen6-retirement-gate.json` (số phiên sạch / yêu cầu lấy từ file); probe 09/11 và 2 bảng SSI v4.18 cũ vào mục lưu trữ có ghi ngày | **DONE** | E9.33 |
| E9.35 | Giữ deploy Vercel dưới hạn mức Hobby 100 lượt/ngày (ADR-034) | — | `web/vercel.json` tắt deploy tự động cho nhánh `claude/**`; main deploy như cũ; build PR do Web quality gate kiểm. 24 giờ đến 23/12 14:43 có 100 deployment (main 49, nhánh claude 51). | **DONE** — 23/12; production deploy lại `2bb194f48` lúc 17:47 ICT, parity PASS | — |
| E9.36 | Sửa 4 điểm hiển thị lệch tìm thấy khi đăng nhập kiểm 12 tab production (23/12) | `app-test`, `visual-qa` | (1) Nhãn `scoring … · gate …` ở đầu trang đọc Supabase `v4_runs` (dừng 10/11/2026) nên mọi tab hiện `v4.18 · gate 7`; nay đọc output pipeline của engine đang xem: Thế hệ 6 lấy `config/vnstock6.json` `scoring_version` + `gate_version` trong serving metadata, SSI lấy `primary_version` trong serving metadata SSI. (2) Nhãn Gen 6 `Thế hệ 6 · SSI · 6.0.0` là chuỗi viết cứng ở cả web và `scripts/materialize_vnstock6_serving.py`, trong khi workflow cài `vnstock==6.0.4`, `vnstock-oapi==0.1.5`, `vnstock_quant==1.3.0`; nay script ghi bản đang cài (`importlib.metadata`), web giữ nguyên giá trị pipeline ghi. (3) Tab Phân tích Gen 6 thiếu tiêu đề trang. (4) Tab Mua SSI chỉ ghi ngày, nay ghi cả giờ quan sát (`snap_time` lượt mới nhất) như tab Mua Gen 6. Ghi nhận, không sửa: tab IC đánh dấu "hiện tại" theo `primary_version` pipeline ghi; Gen 6 ghi `v6.4.18`, SSI ghi `ssi-v4.19-shadow-independent`, còn các tab khác mặc định bản 4.19-shadow ở cả hai engine. Chọn một bản chính chung là quyết định cấu hình pipeline. | **DONE** — 23/12; production `842240f74` READY 18:20 ICT, kiểm lại ở 640/768/1024/1280 px: nhãn đúng theo engine, tiêu đề và giờ quan sát hiện đủ, 0 lỗi console. Kiểm lại phát hiện đầu trang tràn ngang ở 640–768 px (138 px Gen 6, 222 px SSI ở 640 px) và menu bị cắt ở 1024–1366 px. Số đo ở 1600 px: lề 40 + logo 130 + menu 476 (+89 mục Cấu hình của owner) + cụm phải 435, nên owner cần 1.186 px kể cả không có badge; menu của owner đã bị cắt ở laptop 1280 px từ trước. Sửa: dưới 1024 px dùng thanh tab dưới đáy; 1024–1279 px dùng nhãn ngắn ("IC") và ẩn chữ thương hiệu; badge chỉ hiện từ 1536 px và tự co trước menu. Lượt daily chạy ngay lúc 18:28 (release `20261223T113107Z-60358c94`) ghi `dashboard.json` với `vnstock` 6.0.4, `vnstock-oapi` 0.1.5, `vnstock_quant` 1.3.0; banner hiện 6.0.4. Kiểm cuối 7 khổ (390–1600 px), cả người xem lẫn owner (giả lập mục Cấu hình): 14/14 đạt; 12 tab × 2 khổ: 24/24 đạt. Tài khoản QA tạm đã xóa (auth còn 1 user, `require_login` vẫn bật). |
| E9.37 | Web đọc profile SSI (danh sách, bản chính, nhãn, cặp Gen 6) từ dữ liệu pipeline, bỏ ghi cứng | `security-review`, `app-test` | ADR-039. Chạy thử local trên dữ liệu đổi tên và thêm profile: code cũ lỗi 5/5 tab SSI, code mới 10/10 trang đúng; dữ liệu thật cho kết quả giống code cũ. `npm test` 8/8 trong web CI | **DONE** — 23/12 | ADR-037 |
| E9.38 | Release SSI gắn dữ liệu khớp lệnh theo ngày phiên, khôi phục bản 23/12 (ADR-041) | — | Collector xin dữ liệu khớp lệnh theo `market_signal_date`; test lượt trước giờ mở phiên nhận bản chốt phiên trước (trượt trên code cũ); sổ dự báo 23/12 và serving về lượt 23:32 (PR #201); quy tắc chạy tay daily 15:00–24:00 ICT | **DONE** — 24/12 | ADR-017 |
| E9.39 | Gia hạn gói vnstock Silver để Gen 6 chạy tiếp (ADR-065) | — | Gói mới có hiệu lực trước 10:43 ngày 21/03/2027; lượt Gen 6 kế tiếp ghi `tier: silver` trong log và không lỗi. Hết gói thì Gen 6 dừng, SSI không bị ảnh hưởng | CHỜ OWNER — trước 21/03/2027 | — |

## E10 — Nền tính toán riêng của SSI (ADR-035)

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E10.1 | Dò danh mục `vnstock_quant` 1.3.0, quyền truy cập, giấy phép | — | Danh mục 106 TA, 36 features, 33 risk, 114 FA, 41 portfolio, 5 micro; điều khoản giấy phép đọc từ gói | **DONE** | — |
| E10.2 | Spec bằng lời của dự án + ADR-035 | — | `foundation/quant/spec/` (quy ước, ta, candles, features, risk, fa, prices, fhsc_fields); ADR-035 | **DONE** | E10.1 |
| E10.3 | Chụp golden trên đúng dữ liệu SSI | security-review | `foundation/quant/golden/vnstock_quant-1.3.0/` (lần chụp 3, 0 lỗi, sha256 trong manifest); `fa_closes` dựng lại từ release ghi trong manifest | **DONE** | E10.1 |
| E10.4 | Thư viện wave 1 + test so khớp trong CI | — | `scripts/ssi_quant/` ta, candles, features, risk, fa, prices; `tests/test_ssi_quant_parity.py` 10 test trong `source_boundary_ci`, qua trên Python 3.11 và 3.13; `validate_ssi_standalone` 31 file runtime | **DONE** | E10.3 |
| E10.5 | Rà golden còn thiếu trước hạn tài trợ | — | Mọi biến thể SSI/Gen 6 dùng đã có. Khoảng trống: nhóm backtest (chưa chụp) và giá trị lồng nhau của danh mục (bị mất khi đóng gói) → chế độ chụp bổ sung trên đầu vào đóng băng; chụp lại `portfolio` 47 + `backtest` 51 đáp án, 0 lỗi (2026-12-23T10:47:51Z, ADR-036) | **DONE** — 23/12 | E10.4 |
| E10.6 | Wave 2: 61 mẫu nến `CDL_*`, 41 hàm danh mục, 5 hàm vi cấu trúc, `hurst_rs`, backtest | — | `hurst_rs` mọi điểm (features 44/45 cột, profile 3.093/3.096); `micro.py` 8/8 (ADR-036 ghi 9, sửa ở ADR-038); `portfolio.py` 47/47; `cdl.py` 61 mẫu mọi ô (14.318 tín hiệu); `backtest.py` 139 sự kiện trần/sàn, 27 DSR, 12/12 lượt chạy mọi ô, pháp y 29/30 (`avg_exit_efficiency_pct` UNMATCHED). Test 15, Python 3.11 + 3.13; runtime 35 file; spec `micro.md`, `backtest.md`, `portfolio.md`, `candles.md` §2 | **DONE** — 23/12 | E10.4 |
| E10.7 | Xét đổi EMA/ATR của điểm SSI sang định nghĩa thư viện (khởi tạo SMA, `TR_0` trống) | — | Đo trên nến golden: ATR/RSI/EMA20/EMA50/MACD/OBV lệch ≤ 7e−13; EMA200 ≤ 6,83e−4 giá → `overext_ema` ≤ 0,0117 điểm (thang ±3); VN-Index 1,28e−6, 0 đổi trạng thái / 120 phiên. Không đáng một chu kỳ shadow → giữ nguyên (ADR-036) | **DONE (không đổi)** — 23/12 | E10.4 |
| E10.8 | Chụp ngay đáp án 7 hàm "chưa làm" + dựng bản SSI (ADR-042) | — | Golden `strategy` 46 + `strategy_runs` 42 đáp án, 0 lỗi; `fund_investor` 4/4, bảng luật 52/57 (5 lệch điểm hòa SMA của SSI), nhân quả 18/18, `sweep` 12/12, `walk_forward` 4/4, `run_portfolio` 6/9 (rebalance/rotational chưa làm, báo lỗi); luật `run` ghim thêm: kẹp biên độ, bộ đếm T+2, lệnh mở; `StrategyParity` 5 test; catalog 425 đã có / 1 chưa làm | **DONE** — 24/12 | E10.6 |

## E11 — Thư viện chỉ báo gọi theo mã (ADR-038)

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E11.1 | Registry + API `catalog/describe/compute/compute_many` + CLI | grill-me | Mỗi hàm một mã `nhóm.tên`; tham số lạ bị chặn; lỗi có mã + gợi ý mã gần đúng; `python -m scripts.ssi_quant list/describe/compute/catalog` | **DONE** — 23/12 | E10.6 |
| E11.2 | Danh mục tri thức `foundation/quant/catalog.json` + test chặn lệch | — | 434 mục (419 đã có, 2 một phần, 7 chưa làm, 6 không cần; 394 khớp golden mọi điểm, 18 lệch có giải thích); spec bổ sung bảng cho candles (61 mẫu nến), features, risk, portfolio, micro, prices, backtest; `test_ssi_quant_catalog` 17 test trong `source_boundary_ci`; giống nhau trên Python 3.11 và 3.13 | **DONE** — 23/12 | E11.1 |
| E11.3 | Bộ nạp dữ liệu SSI `ssi_data()` | — | Nến, VN-Index cùng ngày, BCTC, mẫu báo cáo, số cổ phiếu theo release (mặc định mới nhất, ghi `release_id`); `as_of` cắt dữ liệu; `validate_ssi_standalone` 38 file runtime | **DONE** — 23/12 | E11.1 |
| E11.4 | Tab "Thư viện chỉ báo" (`/thu-vien`, `/thu-vien/[id]`) | frontend-design, app-test, visual-qa, security-review | Đọc catalog trên `main` (Data Cache 5 phút), không tính bằng TS; tìm không dấu + 3 bộ lọc trên URL; chi tiết hàm; 404 và lỗi nguồn tiếng Việt; luồng desktop 35/36 (bước còn lại là thời gian chờ, kiểm riêng) + mobile 7/7, 0 lỗi console; 1280/1024/390 px sáng + tối 0 tràn ngang; menu owner vừa khung 1024–1920 px | **DONE** — 23/12 | E11.2 |
| E11.5 | Docs, PR, merge, kiểm production | project-update | ADR-038, README foundation §1/§4/§5, PROJECT_STATE; Vercel READY và tab chạy trên production | **DONE** — 23/12: PR #192 merge `e1bbfad`, deploy `dpl_GhwvjLwZuac8sCNb9xMwTKooh1sZ` READY 21:46 ICT; `/thu-vien` trên production chuyển về `/login` (`require_login` bật); cùng mã web chạy với catalog thật trên `main` (raw 200, 434 mục, trùng byte file repo) cho danh sách 434/434 và trang chi tiết; 0 lỗi runtime Vercel 30 phút sau deploy. Kiểm khi đăng nhập trên production bằng tài khoản QA tạm (đã xóa sau kiểm, còn 1 tài khoản, 0 session/token sót): 28/28 bước đạt ở 1280/1024/390 px — chưa đăng nhập bị chuyển về `/login?next=/thu-vien`; 434/434, KPI 421/394/18/7/7/10-10, bảng 10 nhóm; tìm không dấu, lọc FA + lệch = 14, Gen 6 = 10, bộ lọc giữ qua URL và tải lại; chi tiết `ta.rsi`, `fa.RT_PRT_ROE`, `cdl.CDL_MORNINGSTAR`, `backtest.PROFILES`; mã sai ra 404 tiếng Việt; menu dẫn về `/ssi/*`, nút engine không tô; 1024 px menu vừa khung; 390 px không tràn ngang, Back giữ ô tìm; 0 lỗi console, 0 request 4xx/5xx. Sau kiểm: rút 3 nhãn ô "Nơi dùng" thành "Gen 6 đang gọi" / "Trong điểm SSI" / "Chưa có ở SSI" (rộng ≤ 121 px kể cả số đếm, vừa từ 390 px; trước đó 2 nhãn cần 233 và 248 px, ô ở 1280 px chỉ có 187 px). Tiếp theo (owner giao chọn cách tối ưu): xếp lại dòng ô lọc thay vì bóp cột, vì tên nhóm/mức khớp lấy từ catalog và có thể dài thêm — < 640 px: tìm, Nhóm, Mức khớp mỗi ô một dòng, Nơi dùng chung dòng với Xóa lọc (3 → 4 dòng); 640–1023 px giữ nguyên 3 dòng; ≥ 1024 px: tìm một dòng, 3 ô chọn + Xóa lọc một dòng (1 → 2 dòng, cao thêm 44 px). Bỏ dấu "…" cuối gợi ý ô tìm (thiếu 3 px ở 360 px). Đo 11 khổ 360–1920 px: 0 nhãn bị cắt, 0 tràn ngang, biên dư nhỏ nhất 8 px (360 px), từ 1024 px dư ≥ 77 px. | E11.4 |
| E11.6 | Tên gọi và định nghĩa dễ hiểu cho 434 mục (ADR-057) | frontend-design, app-test, visual-qa, security-review | Mỗi mục có tên thường gọi, tên quốc tế, định nghĩa không công thức, cách đọc; tham số, đầu vào, cột kết quả, ký hiệu có nghĩa; viết ở `foundation/quant/spec/glossary.md`, web chỉ hiển thị; tìm theo tên không cần dấu, mục trúng tên đứng trước; CI đỏ nếu thiếu. Test: thư viện 20 + danh mục 24 (7 mới), web 6 mới; 434/434 trang chi tiết; 1280 và 390 px, sáng và tối, 0 tràn ngang | **DONE** — 25/12 | E11.5 |

## E12 — Production SSI gọi thư viện `ssi_quant` (ADR-040)

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E12.1 | File khai báo `config/ssi_features.json` + cầu nối `ssi_feature_engine` + chạy kép | grill-me, security-review | 25 trường production gọi thư viện với tham số quy ước; lệch > 1e−9 dùng số cũ + `::error`; `quant_parity` trong `dashboard.json`/`metadata.json`; cơ chế `stage: shadow` (tính, đo IC, không vào điểm); chạy thử 0 khác biệt điểm/khuyến nghị 3 × 100; `test_ssi_feature_engine` trong 2 CI; tab Thư viện hiện "SSI đang gọi" | **DONE** — 24/12 | E11 |
| E12.2 | Bỏ code cũ, chuyển `parity.mode` sang `library_only` | — | ≥ 10 phiên liên tiếp `quant_parity.status = clean` trên production; xử lý ngoại lệ 2 release BCTC khởi tạo (giữ nhánh đọc riêng hoặc ghi rõ không chấm lại); xóa phần tính trùng trong `ssi_raw_features.py`; chạy thử trước/sau 0 khác biệt | TODO — sớm nhất 07/01/2027, sau 10 phiên từ 24/12 | E12.1 |
| E12.3 | Chuyển beta 60 phiên và biến động riêng 60 phiên | — | Thư viện có hàm đúng định nghĩa production (hoặc tham số quy ước), khớp code cũ, thêm vào file khai báo | TODO — owner duyệt 26/12 (ADR-065); làm cùng E12.2 | E12.1 |

---

## E13 — Rà soát luồng SSI 24/12: lỗi và điểm yếu

| ID | Task | Skill | Definition of Done | Status | Dep |
|---|---|---|---|---|---|
| E13.1 | Mỗi phiên một bản chốt + cổng phương án C (ADR-043) | security-review | Quy tắc `decide()` dùng chung SSI/Gen 6; parity `NOT_COMPARABLE`; cổng bỏ qua phiên mất daily; input `rewrite_final_session` mặc định tắt; chạy lại 4 tình huống thật đúng kỳ vọng; test CI qua | **DONE** — 24/12 | — |
| E13.2 | Shadow đường cong khối lượng intraday (ADR-044) | — | Đường cong hiệu chỉnh đóng băng từ dữ liệu SSI; tính `of_phasefix`/điểm/khuyến nghị shadow mỗi lượt intraday, không vào điểm production; đo độ ổn định so với bản chốt | **DONE** — 24/12. Forward ≥ 30 phiên trước khi xét; trong mẫu chưa cải thiện khuyến nghị | E13.1 |
| E13.3 | Nhãn "tạm tính" và độ ổn định trên dashboard intraday | frontend-design, app-test, visual-qa, security-review | Số liệu do Python tính; nhãn hiện khi bản đang xem là intraday | **DONE** — 24/12 (ADR-044). Trang Hôm nay + Mua của SSI; ẩn khi lượt daily hoặc thiếu file | E13.2 |
| E13.4 | Mốc xem lại phiên bản mặc định | — | `ic.json` có khối xem lại theo số cửa sổ độc lập; dashboard hiện trạng thái | **DONE** — 24/12 (ADR-045). Mốc 1 (IC 30 phiên) ước tính 15/01/2027, mốc 2 (20 khoảng D+5) ước tính 23/04/2027 | — |
| E13.5 | Shadow chọn mã theo thứ hạng | — | Giỏ top 20% so với giỏ BUY theo cùng thước đo forward, không đổi nhãn production | **DONE** — 24/12 (ADR-045). Dùng rổ `top_quintile` sẵn có của sổ danh mục giấy (ADR-032); chênh lệch hiện trên trang IC | — |
| E13.6 | Gói A sau QA SSI: web nhanh hơn, 404 đúng mã, ghi nhận nhãn cũ (ADR-046, ADR-047) | app-test, visual-qa, security-review | Mở trang SSI không tải lại bundle khi main không có bản mới; nội dung màn hình giống hệt bản trước ở mọi mã và profile; đọc trường chưa khai báo thì typecheck lỗi; link hỏng trả 404, lỗi mạng trả 500 kèm nút thử lại; số đo nhãn cũ tính lại từ sổ | **DONE** — 24/12. `/ssi/today` 2,4 → 0,2 giây ở máy chủ, HTML 6,1 → 1,6 MB (đo local) | — |
| E13.7 | Gói D sau QA SSI: giờ lấy số riêng cho từng mã (ADR-048) | — | `fetched_at` của mỗi gói là giờ nhà cung cấp trả lời; giờ của bản thu giữ nguyên; SSI và Gen 6 tính lại trước/sau 0 ô lệch; test CI phủ câu trả lời dùng chung, nhiều trang, gọi lỗi và cả lượt thu | **DONE** — 24/12 | — |
| E13.8 | Phần còn lại sau QA SSI: lọc Lịch sử SSI, đăng nhập về đúng link, Hôm nay Gen 6 nhẹ hơn, chuyển trang không đứng im (ADR-049) | app-test, visual-qa, security-review | Bộ lọc chạy trên toàn bộ sổ và khớp sổ gốc; link có `?date=` mở đúng sau đăng nhập, không ra được trang ngoài; màn hình Hôm nay Gen 6 giống hệt bản trước; 0 lần kẹt trên mọi lối chuyển trang đã thử | **DONE** — 24/12. `/today` 3,59 → 1,37 MB, `/ssi/history` 1,14 → 0,31 MB, kẹt 0/350 (đo local) | — |
| E13.9 | Nâng web lên Next 16, gỡ nhịp giữ chuyển trang của ADR-049 (ADR-050) | app-test, visual-qa, security-review | Build, lint, typecheck, test sạch; 0 lần kẹt khi không còn `navigation-heartbeat.tsx`; màn hình giống hệt bản trước; đăng nhập và `/api/revalidate` chạy đúng | **DONE** — 24/12. Next 16.5.3, React 19.3.1; 1.094 khối và 90 ảnh chụp giống hệt, kẹt 0/400, `npm audit` 13 → 0 gói có lỗ hổng (đo local) | E13.8 |

## E14 — Gói 2: repo nhẹ hơn, điểm lên màn hình nhanh hơn, không mất dữ liệu

Owner duyệt 24/12 với điều kiện giữ đủ dữ liệu quá khứ và hiện tại. Không đổi cách chấm.

| ID | Task | Skill | Definition of Done | Status |
|---|---|---|---|---|
| E14.0 | Cổng dữ liệu: dựng lại màn hình từ sổ cái và số gốc | — | SSI và Gen 6 dựng lại đủ file, không lệch số so với bản đang phục vụ khi đã xóa mọi khu cũ | **DONE** — 24/12. SSI 164/164, Gen 6 315/315 file (ADR-051) |
| E14.1 | Hai workflow dùng lại bản tải repo của lượt trước (ADR-051) | — | Lượt sau tải ≤ 20 giây; kho không chứa token; kho hỏng vẫn chạy đúng | **DONE** — lượt thật 23:30 ngày 24/12: Gen 6 lấy kho 1 giây, tải phần mới 11 giây (trước đây 92–122 giây) |
| E14.2 | Web đọc số ở commit mới nhất, không dựng lại web mỗi lượt | app-test, visual-qa, security-review | Số mới lên web trong vài giây sau commit; mọi file của một trang cùng một commit; GitHub lỗi vẫn hiện bản tốt gần nhất | **DONE** — ADR-052. Lượt thật 23:30 ngày 24/12: số SSI lên web ≤ 11 giây và Gen 6 ≤ 19 giây sau khi tạo commit (trước đây trung vị 182 giây). Hai commit số không làm dựng lại web; 0 lần GitHub từ chối trong 55 phút |
| E14.3 | File màn hình sang nhánh riêng, chỉ giữ bản mới nhất | app-test, visual-qa, security-review | Nhánh chính không nhận thêm file màn hình; sổ cái và số gốc giữ nguyên lịch sử; có đường quay lại | **DONE** — 25/12. Hai nhánh nhận màn hình (ADR-054), web đọc hai nhánh (ADR-055), `main` thôi nhận màn hình (ADR-056). Hai lượt chốt ngày đầu tiên theo cách mới, 17:15 và 23:30 ngày 25/12, đạt mọi mục kiểm: `main` nhận 3,6 và 3,3 MiB mỗi lượt, trước đó 7,0 MiB. Theo dõi tiếp ở E14.9 |
| E14.4 | Gỡ 798 MiB dữ liệu v2/v4 cũ khỏi bản hiện tại (ADR-053) | app-test, security-review | Mọi file bị gỡ đọc lại được ở commit lưu trữ, giống từng byte; mọi lượt chạy và trang web không còn cần các file đó | **DONE** — 972/972 file đọc lại giống từng byte, màn hình Gen 6 dựng lại không đổi số. Bản hiện tại từ 2.309 MiB, 3.571 file còn 1.524 MiB, 2.617 file. Năm lượt trong phiên ngày 25/12 của cả hai bên đều xanh trên bản đã gỡ |
| E14.5 | Lịch sử Gen 6 hiện đủ kết quả đã có trong sổ | — | 4.996 dòng mỗi bản có lại kết quả; kết quả không còn phụ thuộc thứ tự đọc file | 24/12. `eval_forward_ic._load` đọc file tháng theo thứ tự tên. Trước đó máy chủ liệt kê file tháng 11 sau tháng 12 nên lần chấm cũ đè lần chấm mới (8/9 lượt daily 17–24/12). Chỉ ảnh hưởng màn hình Lịch sử; điểm, IC, kỳ vọng BUY và phân tích đọc theo cách khác nên không đổi. **DONE** — lượt thật 23:30: số dòng có kết quả D+10 từ 4.194 lên 9.190 |
| E14.6 | Lịch sử Gen 6 chỉ giữ hai tháng file gần nhất (có sẵn từ trước) | — | Owner chọn cách giữ các tháng cũ trên màn hình; sổ cái không đổi | **ĐÓNG** — owner 25/12: chỉ cần SSI đủ dữ liệu, Gen 6 không cần giữ thêm. Từ lượt đầu tiên của tháng 01/2027 màn hình Gen 6 bỏ tháng 11/2026 (5.596 dòng mỗi bản); sổ Gen 6 trên `main` vẫn đủ. Lịch sử SSI không cắt tháng nào |
| E14.7 | Bỏ lịch sử khỏi bundle SSI (`dashboard.json`) | — | Bundle không lớn dần theo số phiên; web và mọi nơi đọc bundle không đổi số | **DONE** — owner duyệt 26/12 (ADR-062). Bundle nén từ 1.200 còn 775 KiB và không dài thêm theo phiên. File Phân tích của v4.18 cũng sắp chạm trần (khoảng 19/01/2027) nên có thêm bản nén: 919 còn 132 KiB |
| E14.8 | Soát độ đủ dữ liệu SSI | — | Mọi sổ, số gốc và màn hình SSI được đếm theo phiên và theo mã; chỗ thiếu có nguyên nhân, tác động, cách xử lý | **DONE** — 25/12, [biên bản](../SSI_DATA_COMPLETENESS_20261225.md). Sổ 28/29 phiên, 15.000/15.000 kết quả đến hạn, 115/115 bản thu đúng mã kiểm. Thiếu từ nguồn: 11 phiên tự doanh của FHSC (0/400 khuyến nghị bị ảnh hưởng trong 4 phiên gần nhất) và quý 3 của HT1, NT2, PC1. Bù 3 lượt sáng 24/12 vào sổ trong phiên |
| E14.9 | Theo dõi một tuần sau gói 2 | — | Các lượt trong phiên đầu tiên theo cách ghi mới đạt; có số đo dung lượng `main` nhận trong một tuần, so với 151,3 MiB của tuần 18–25/12 | IN PROGRESS — phần lượt chạy **ĐẠT** 28/12: 5/5 lượt trong phiên xanh, 17–18 phút, 0 lỗi; sổ và màn hình khớp 400/400 dòng; `main` không nhận file màn hình nào ngoài file cho Zalo. Dung lượng ngày 28/12 là khoảng 18 MiB (năm lượt trong phiên 11,0; hai lượt chốt 3,7 và 3,3), lượt tuần 1,6. Vậy một tuần đủ 5 phiên khoảng 90 MiB, không phải 53 MiB như đã dự kiến. Còn lại: đo trọn tuần sáng 02/01/2027 (tuần này chỉ có 4 phiên vì nghỉ 01/01) |
| E14.10 | Có nên chốt ngày sớm hơn 23:30 | — | Owner chọn giờ; nếu đổi thì sửa lịch trên n8n và kiểm lượt đầu tiên | **DONE** — owner chọn 26/12: thêm lượt 18:30, giữ 23:30 làm số cuối (ADR-065). Lượt 18:30 tự động đầu tiên, 28/12: điểm SSI có lúc 19:05, Gen 6 lúc 19:20; lượt 23:30 xong lúc 00:06 và 00:19, chỉ TCH đổi điểm (có giao dịch nội bộ mới; v5.0 từ 23,58 NEUTRAL thành 25,02 BUY). Số đo lúc chọn: bốn phiên 22–25/12, lượt 23:30 nhận đúng nến, khối ngoại, băng lệnh và báo cáo tài chính mà lượt đầu tối cùng ngày đã có (18:47, 18:31, 16:59, 17:16). Khác biệt về số gốc chỉ có: giao dịch nội bộ của 4 mã ngày 23/12, làm đổi 1/300 khuyến nghị; tự doanh của 52 mã ngày 24/12, làm đổi 15/300 khuyến nghị và khiến phiên đó trộn hai ngày tự doanh. Chốt lúc 18:30 thì có điểm sớm khoảng 5 giờ. Đổi lại, báo cáo tài chính công bố buổi tối phải đợi lượt hôm sau |
| E14.11 | Tự soát dữ liệu SSI sau mỗi lượt (ADR-068) | security-review | Đếm đủ mã, đủ phiên ở từng nguồn, sổ điểm và màn hình; thiếu thì báo ngay; không chặn việc đăng điểm; không báo nhầm trên các bản thu đã lưu | IN PROGRESS — code và test xong 29/12. Soát lại 134 bản thu và 88 lượt công bố: báo đúng các lỗi đã biết, 0 chỗ thiếu ở 15 bản thu từ 17:16 ngày 25/12. Còn lại: xem bước soát tự chạy sau lượt 18:30 |
| E14.12 | n8n gọi bước soát đúng giờ | — | Lượt bị GitHub bỏ quên được báo trong vòng nửa giờ, không phải chờ lượt sau | IN PROGRESS — owner duyệt 29/12, chạy trên n8n từ 17:26 (ADR-070): 09:52, 10:52, 11:52, 13:52, 14:52 và 19:18 (thứ 2–6); 00:18 (thứ 3–7); 08:07 Chủ nhật. Gọi thử: GitHub nhận lệnh, soát xong sau 25 giây, đủ số. Còn lại: xem hai lần gọi theo giờ đầu tiên, 19:18 và 00:18 |
| E14.13 | Thay khóa GitHub mà n8n dùng | — | Credential `GitHub account` trên n8n có khóa mới (quyền Actions: write trên repo này) trước 00:00 ngày 02/06/2027; lượt kế tiếp chạy bình thường. Quá hạn thì mọi lượt dừng, cả SSI lẫn Gen 6 | CHỜ OWNER — trước 02/06/2027 |

## E15 — Công thức chấm điểm v5.0 (ADR-058, ADR-059, ADR-060, ADR-064, ADR-066)

Owner yêu cầu 25/12. Chạy thử cạnh v4.17–4.19, không thay bản chính.

| ID | Task | Skill | Definition of Done | Status |
|---|---|---|---|---|
| E15.1 | v5.0 chạy thử: pipeline, sổ dự báo, IC, web (ADR-058) | app-test, visual-qa, security-review | v4.17–4.19 không đổi một giá trị nào; v5.0 đủ 100 mã; v5.0 lỗi không chặn công bố; web hiện đúng 5 nhóm và nhãn "chạy thử"; màn hình v5.0 không còn chỉ báo của v4 | **DONE** — owner duyệt 25/12 |
| E15.2 | Theo dõi hai lượt thật đầu tiên có v5.0 | app-test | Lượt 23:30 và lượt 09:25 kế tiếp: đủ 4 bản, không cảnh báo, 5 tab SSI mở được | **DONE** — bốn lượt ngày 25/12 và cả bảy lượt ngày 28/12 đạt, không cảnh báo, không lượt nào bỏ v5.0. Lượt 09:25 có 99 mã ở cả bốn bản vì BWE lúc đó chưa khớp lệnh nào (nguồn trả về rỗng), các lượt sau đủ 100. v5.0 chấm đủ 27 chỉ báo, trừ MSB thiếu khối ngoại trong phiên từ 10:30 (bán ròng 93,0 tỷ, lớn hơn 72,6 tỷ khớp lệnh, vì có giao dịch thỏa thuận) và SJS, HT1 thiếu mua chủ động lúc 09:25. Mọi dòng BUY có kế hoạch mua. Nhãn cuối ngày: 1 STRONG BUY, 25 BUY, 56 NEUTRAL, 10 SELL, 8 STRONG SELL |
| E15.3 | E14.7 làm sớm: bỏ lịch sử khỏi bundle SSI | — | Bundle nén ổn định dưới 1.465 KiB | **DONE** — 26/12, xem E14.7 |
| E15.4 | Rà soát forward: mốc dừng sớm và mốc lên bản chính | — | 30 phiên có kết quả 5 phiên: owner quyết chạy tiếp hay dừng. 100 phiên: đọc 3 điều kiện trong `docs/V5_SCORING.md`, owner quyết lên bản chính hay không | TODO — ước tính 05/02/2027 và 14/05/2027, chưa trừ nghỉ Tết |
| E15.5 | Đo lại ba chỉ báo chưa được xác nhận (P/B, LNST so với cùng kỳ, vị trí 52 tuần) và tám chỉ báo vào điểm ở E15.15 (số phiên giá sàn, tỷ lệ phiên tăng, Hurst, Supertrend, vòng quay cổ phiếu, khối lượng co lại, giao dịch nội bộ, tường thanh khoản) | — | IC forward từng chỉ báo; giữ, giảm trọng số hoặc bỏ | TODO — cùng lúc E15.4 |
| E15.6 | Đo tự doanh 5 phiên và tường thanh khoản khi sổ đủ dài | — | ≥ 60 phiên mỗi chỉ báo; kết luận đưa vào v5 hay không | **DONE** — Tự doanh: đo trên 89 phiên, vào v5.0 (E15.9). Tường thanh khoản: đo trên 107 phiên có sổ lệnh trong phiên, vào v5.0 theo cách so với mức thường của mã (E15.15) |
| E15.7 | v5.0 chấm thêm cung cầu đặt lệnh và dòng tiền trong phiên, đèn "Nhịp trong phiên" (ADR-059) | app-test, visual-qa, security-review | v4.17–4.19 không đổi điểm và nhãn; v5.0 đủ 100 mã, 15 chỉ báo; dòng v5.0 cũ không vào số forward; web hiện đúng 7 nhóm và đèn, dòng cũ vẫn hiện 5 nhóm | **DONE** — owner chọn 25/12 |
| E15.8 | Đo lại nhóm Dòng tiền trong phiên trên số forward: khối ngoại, mua chủ động, bid/ask, tường thanh khoản, riêng cho lượt trong phiên và lượt chốt | — | ≥ 60 phiên theo định nghĩa mới; giữ, đổi trọng số hoặc chỉ dùng ở lượt trong phiên | TODO — cùng lúc E15.4 |
| E15.9 | v5.0 đưa Rơi sâu (0–20% theo mức rơi của VN-Index), Chất lượng doanh nghiệp (5%), Tự doanh (5%) vào lại điểm; kế hoạch mua riêng; đèn Tự doanh (ADR-060) | frontend-design, app-test, visual-qa, security-review | v4.17–4.19 không đổi điểm, nhãn và mức giá; v5.0 đủ 100 mã, 19 chỉ báo, 10 nhóm; dòng BUY có giá mua, cắt lỗ, hai mức chốt và lý do; dòng v5.0 cũ không vào số forward và vẫn hiện đúng 5 hoặc 7 nhóm | **DONE** — owner chọn 25/12, lên production 26/12 |
| E15.10 | Đo lại ba nhóm của E15.9 trên số forward | — | So `score_trade` với `score_trade_base` ở các phiên Rơi sâu có trọng số; phần chênh lệch điểm mà Rơi sâu thật sự quyết định (khi chiếm 20% điểm: 25/12 là 49%, trung bình trên quá khứ là 36%); IC của Chất lượng và Tự doanh; giữ, đổi trọng số hoặc bỏ từng nhóm | TODO — cùng lúc E15.4 |
| E15.11 | Đo kế hoạch mua của v5.0 trên lượt thật: lệnh chờ có khớp không, cắt lỗ và chốt lời theo đúng kế hoạch 20 phiên | — | ≥ 100 lượt BUY đã đóng; so với cách cũ 1,5 / 2 / 3 ATR và với mua giá thị trường | TODO — tab Phân tích hiện chỉ đếm 16 ngày lịch và không kiểm lệnh có khớp |
| E15.12 | Báo động riêng khi chỉ v5.0 lỗi (ADR-061) | security-review | Lượt chạy bỏ v5.0 thì có đúng một issue nhắc owner kèm lý do, tự đóng khi hết lỗi; lượt chạy vẫn xanh; lượt không lỗi thì không mở gì | **DONE** — owner duyệt 26/12 |
| E15.13 | Ghi rõ Lượng đặt mua của v5.0 gồm cả giao dịch thỏa thuận, trên web và tài liệu (ADR-063) | app-test, visual-qa, security-review | Mọi chỗ giải thích chỉ báo này nói đúng số đặt mua gồm những gì; điểm, nhãn và mức giá không đổi | **DONE** — owner duyệt 26/12 |
| E15.14 | So hai cách chấm khác của v5.0 trên số forward: trừ thỏa thuận khỏi số đặt mua; hạ một nửa trọng số Định giá và Tăng trưởng lợi nhuận (E15.15 đã hạ Định giá 16% → 12% và Tăng trưởng lợi nhuận 9% → 6%) | — | ≥ 30 phiên có kết quả 5 phiên; IC từng cách so với bản đang chạy trên cùng dòng; owner quyết giữ hay đổi | TODO — cùng lúc E15.4 |
| E15.15 | v5.0 đủ chủ đề của v4.17 và có thêm nhóm Thanh khoản: 27 chỉ báo trong 12 nhóm; Bid/Ask và tường thanh khoản so với mức thường của chính mã (ADR-064) | app-test, visual-qa, security-review | v4.17–4.19 không đổi điểm, nhãn và mức giá; v5.0 đủ 100 mã, 27 chỉ báo; mỗi chỉ báo có công thức tốt nhất đã đo và không làm xếp hạng kém đi; dòng v5.0 cũ không vào số forward và vẫn hiện đúng 5, 7 hoặc 10 nhóm | **DONE** — owner yêu cầu 26/12 |
| E15.16 | Web của v4.17–4.19 gọi `of_phasefix` là "Order flow (áp lực lệnh)" và giải thích là "lệnh mua chủ động" hoặc "lệnh bán chủ động", trong khi chỉ báo chỉ so khối lượng hôm nay, quy ra cả phiên, với bình quân 4 phiên trước. Sửa tên và lời giải thích | app-test, visual-qa | Mọi chỗ trên web nói đúng thứ chỉ báo đo; điểm, nhãn và mức giá không đổi | **DONE** — owner duyệt 29/12 (ADR-069); PR #243; production 16:19 ngày 29/12. Tên mới: "Khối lượng so với 4 phiên trước" |
| E15.17 | Theo dõi bốn chỉ báo quen dùng mà v5.0 chưa có: đà giá ngắn, P/S so trong ngành, P/E theo lãi bình quân 5 năm, MAX. Tính, ghi sổ và đo mỗi lượt, không chấm điểm (ADR-066) | app-test, security-review | Điểm, nhãn và mức giá của bốn bản không đổi ở dòng nào; giá trị và phép đo khớp bản nghiên cứu; lỗi ở phần này không chặn lượt chấm | **DONE** — owner duyệt 26/12; PR #236; production 20:29 ngày 26/12: 0/400 dòng đổi điểm hay nhãn |
| E15.18 | Xét bốn chỉ báo của E15.17 trên số forward | — | `counted_days` ≥ 30 trong `watched_indicators` của `ic.json`; đọc điều kiện ở ADR-066; cái nào đạt thì trình owner kèm trọng số, còn sát mốc thì đợi khoảng 60 phiên | TODO — khoảng 19/02/2027 nếu sàn nghỉ Tết 04–10/02 (HOSE chưa công bố lịch); mốc 60 phiên khoảng 02/04/2027. Đà giá ngắn muộn hơn vì chỉ đếm phiên thị trường yên |
| E15.19 | Giao diện riêng cho v5.0, hướng A "Bàn giao dịch"; giữ nguyên chart, giá mua và mọi con số; v4 và Gen 6 không đổi (ADR-067) | frontend-design, dataviz, app-test, visual-qa, security-review | Chọn v5.0 thì mọi tab SSI, trang chi tiết và Thư viện mở giao diện mới, con số khớp file của pipeline; v4 và Gen 6 giống bản cũ từng điểm ảnh; không chữ nào dưới 12 px, không tràn ngang từ 320 px | **DONE** — owner chọn 26/12 |
| E15.20 | Dòng "Từ ngày báo đã đạt +3%" và "đã thủng −3%" dưới chart tính cả giá của chính phiên báo, tức là giá có trước lúc báo. Chỉ tính từ phiên kế tiếp | app-test, visual-qa | Mã vừa báo thì chưa hiện dòng này; các phiên sau hiện đúng mức đã chạm; điểm, nhãn và mức giá không đổi | **DONE** — owner duyệt 29/12 (ADR-069); PR #243; production 16:19 ngày 29/12. Ngày báo là phiên đầu của chuỗi BUY đang chạy |
