# DECISIONS — Architecture Decision Records (ADR)

> Nhật ký quyết định kiến trúc, **append-only**. Mỗi ADR: bối cảnh · quyết định · lý do · hệ quả · trạng thái.
> Không xoá/sửa ADR cũ; nếu đảo quyết định → thêm ADR mới "Supersedes ADR-xxx".

**HEAD gốc khi khởi tạo:** `38de5bb` · **Ngày:** 2026-09-12

---

## ADR-001 — Supabase project dùng chung, prefix `v4_`, không đụng bảng app khác
- **Trạng thái:** ACCEPTED (2026-09-12)
- **Bối cảnh:** Project `mcaqnaomzoqgxccdgvls` chứa nhiều app của user: `vibe_space` (rooms/messages/playlists/backgrounds/poems), `qcvn_*`, `n8n_chat_histories`, `staging_table_b`. Advisory Supabase báo **critical**: 4 bảng (`qcvn_documents`, `qcvn_parameters_master`, `n8n_chat_histories`, `staging_table_b`) **tắt RLS** — phơi anon.
- **Quyết định:** App VNStock **chỉ** đọc/ghi bảng tiền tố `v4_*`. **Không** bật/sửa RLS hay policy bảng app khác. Cảnh báo RLS được **surface cho user**, không tự remediate.
- **Lý do:** Never-do #7 CLAUDE.md — bật RLS thiếu policy sẽ khoá app cũ của user. 4 bảng kia không thuộc app này.
- **Hệ quả:** App an toàn tách biệt. User tự quyết xử lý advisory RLS của app khác (SQL remediation có sẵn trong advisory nếu cần).

---

## ADR-002 — Schema `v4_outcomes` (wide vs long): **WIDE** (CLOSED ở E1)
- **Trạng thái:** ✅ ACCEPTED — chọn (A) WIDE, migration `0002_outcomes_wide.sql` đã apply (2026-09-12, E1)
- **Chốt:** WIDE. Evidence quyết định: 12.794 rows outcomes 2026-08 đều đủ 20 field (hình chữ nhật hoàn hảo), chỉ 1 `lens='trade'`. Migration 0001 (long) sai: không có cột `horizon` trong ledger + unique thiếu `snap_time` (5 snap/ngày sẽ đè). Migration 0002: cột `ret_1d/3d/5d/10d/mfe_pct/mae_pct/t0_close/n_bars/eval_date/lens...`, `unique(symbol,signal_date,snap_time,lens)`. E6 IC vẫn tính per-horizon từ cột wide.
- **Bối cảnh:** Migration `0001` định nghĩa `v4_outcomes(symbol, signal_date, horizon int, ret)` — mô hình **long** (mỗi horizon 1 row). Nhưng ledger thật (`v2f_outcomes_v4/2026-08.jsonl`, evidence đã đọc) lưu **wide**: 1 row/prediction chứa `ret_1d, ret_3d, ret_5d, ret_10d, mfe_pct, mae_pct` + `lens`, `scoring_version_effective`, `t0_close`, `n_bars`.
- **Lựa chọn:**
  - **(A) Đổi migration sang wide** (migration `0002`): cột `ret_1d/3d/5d/10d/mfe_pct/mae_pct/lens`. Sync 1-1 với ledger, ít bug, mất khả năng query generic theo `horizon`.
  - **(B) Giữ long, sync explode**: mỗi dòng ledger → 4 rows (mỗi horizon). Query IC theo horizon linh hoạt, nhưng sync phức tạp, dễ lệch, ghi nhiều row hơn.
- **Quyết định:** **Treo** tới E1. Lý do treo (user chốt): E0 không phụ thuộc bảng outcomes; quyết khi thực sự code sync để có full context (IC cần dạng nào ở E6).
- **Hệ quả:** E1 phải mở lại ADR này, chọn A/B, và (nếu A) viết migration `0002`. Không code sync outcomes trước khi ADR này CLOSED.
- **Định hướng sơ bộ (chưa chốt):** nghiêng A (wide) vì đơn giản + khớp ledger; E6 IC vẫn tính được per-horizon từ cột wide. Xác nhận ở E1.

---

## ADR-003 — Một nguồn chân lý cho scoring: Python, không reimplement bằng TS
- **Trạng thái:** ACCEPTED (2026-09-12)
- **Bối cảnh:** App cần "what-if" cho user thử đổi config trước promote. Cám dỗ: viết lại công thức chấm điểm/IC bằng TS để preview.
- **Quyết định:** Con số **chính thức** luôn từ Python pipeline. `lib/scoring/simulate.ts` chỉ **ước lượng**, mọi output dán nhãn "simulation — không phải điểm chính thức". IC "chính thức" tính bằng Python (E6), không bằng TS.
- **Lý do:** Golden rule #3 — tránh 2 nguồn chân lý lệch nhau. Forward outcomes (Python) mới quyết.
- **Hệ quả:** UI phải phân biệt rõ vùng "simulation" vs "official". Không dùng simulate.ts làm căn cứ promote; promote chỉ ghi config, forward mới validate.

---

## ADR-004 — Config-driven scorer qua `active.json` (E5), fallback registry, shadow-first
- **Trạng thái:** PROPOSED (2026-09-12) — **cần duyệt trước khi thực thi E5**
- **Bối cảnh:** Evidence: `steps/v2f_step_scoring_v4.py:64` hardcode `SCORING_VERSION="v4.17"`, import `FACTOR_WEIGHTS/GATE_VERSION/gate_for` từ `utils.v2f_registry`; **không** đọc config ngoài. Để app điều chỉnh weights/gates, scorer cần đọc `config/scoring/active.json`.
- **Quyết định (đề xuất):** Thêm loader đọc `active.json` (weights/gates/thresholds) với **fail-soft** → registry defaults khi thiếu/hỏng. Giữ nguyên math. Đổi số → **bump `SCORING_VERSION`** + reset forward bucket. Shadow-first ≥30 phiên trước promote.
- **Lý do:** Version-agnostic (rule #2) + shadow-first (rule #4). Fail-soft đảm bảo không có config vẫn chạy y hệt hiện tại.
- **Hệ quả:** E5 chạm production Python → **HỎI DUYỆT**, `py_compile`+AST validate, giao full-file. DoD: không `active.json` → output byte-identical hiện tại.

---

## ADR-005 — Promote server-only, secret không ra client
- **Trạng thái:** ACCEPTED (2026-09-12)
- **Bối cảnh:** Promote phải commit `active.json` vào repo (cần `GITHUB_TOKEN`) và ghi Supabase config (cần logic tin cậy).
- **Quyết định:** `app/api/promote/route.ts` chạy **server-only**. `SUPABASE_SERVICE_ROLE_KEY` + `GITHUB_TOKEN` chỉ ở Vercel env server. Client chỉ dùng anon/publishable key. Promote validate theo `config/scoring/schema.json` trước khi ghi. Chỉ authenticated được gọi.
- **Lý do:** Golden rule #7 bảo mật. Chống inject config tuỳ tiện.
- **Hệ quả:** E4 bắt buộc `security-review`. Không có đường nào để secret vào client bundle (verify bằng grep + review).

---

## ADR-007 — Auth = Supabase Auth đơn owner; public read
- **Trạng thái:** ACCEPTED (2026-09-12, grill vòng 2)
- **Bối cảnh:** Hành động nhạy cảm duy nhất là Config editor + Promote. Còn lại (signals/outcomes/ic) repo vốn public, không nhạy cảm.
- **Lựa chọn cân nhắc:** (A) Supabase Auth 1 owner; (B) không auth, Promote qua secret server; (C) MVP read-only chưa có Config/Promote.
- **Quyết định:** **(A)** — Supabase Auth đơn owner (email của anh, whitelist 1 email). Public read toàn bộ. `/config` + Promote chỉ sau login. Không RBAC nhiều vai, không cho đăng ký user mới.
- **Lý do:** Bảo vệ được cả UI editor lẫn API Promote bằng session thật; RLS `read v4_configs = authenticated` đã sẵn sàng khớp mô hình này. Đơn giản, không over-engineer.
- **Hệ quả:** E2 dựng Supabase Auth + middleware chặn `/config`/Promote khi chưa auth. E4 kiểm tra session server-side trước khi ghi. Cần cấu hình allowlist email owner (Supabase Auth settings / kiểm tra trong route).

---

## ADR-008 — Sync chạy qua step non-blocking append vào cron workflow cũ
- **Trạng thái:** ACCEPTED (2026-09-12, grill vòng 2) — **thực thi ở E1 vẫn cần duyệt sửa workflow**
- **Bối cảnh:** Workflow intraday/daily hiện có `contents: write`, tự commit JSONL ledger vào `main`. Sync cần đọc ledger đã commit.
- **Lựa chọn cân nhắc:** (A) workflow GH Actions riêng trigger on push; (B) thêm step vào workflow cũ; (C) chạy tay/cron ngoài.
- **Quyết định:** **(B)** — append 1 step sync vào cuối cron workflow cũ (sau step commit-to-main), với **2 guardrail bắt buộc**:
  1. `continue-on-error: true` — sync fail **không** làm fail pipeline, **không** chặn git push (bảo vệ pipeline tiền thật đang chạy).
  2. Đặt SAU commit-to-main để đọc ledger đã persist.
- **Lý do:** Gộp 1 pipeline, data lên bảng ngay sau mỗi run, không cần cơ chế trigger riêng. User (owner) là người duyệt.
- **Hệ quả (never-do #6):** Sửa `.github/workflows/*.yml` là chạm production → E1 phải **hỏi duyệt lại + giao full-file workflow**, review kỹ concurrency, không tự ý sửa. Rủi ro chính: làm gãy cron → guardrail non-blocking là bắt buộc, không thương lượng.

---

## ADR-009 — Config surface = weights + gates + thresholds + extras (đầy đủ)
- **Trạng thái:** ACCEPTED (2026-09-12, grill vòng 2)
- **Bối cảnh:** App cho phép chỉnh cấu hình scorer. Bảng `v4_scoring_configs` đã có `factor_weights, gate_matrix, thresholds, extras_cfg`.
- **Lựa chọn cân nhắc:** (A) đầy đủ weights+gates+thresholds+extras; (B) chỉ factor weights; (C) chốt sau ở E4.
- **Quyết định:** **(A)** — bề mặt đầy đủ, khớp schema `v4_scoring_configs`.
- **Lý do:** Mục tiêu là tinh chỉnh scorer thật (không chỉ trọng số). Gate matrix (factor × regime) là đòn bẩy lớn với regime VN.
- **Hệ quả:** `config/scoring/schema.json` (E4) phải định nghĩa đủ 4 nhóm. `simulate.ts` phức tạp hơn (ước lượng ảnh hưởng gate). E5 loader `active.json` phải đọc đủ weights/gates/thresholds/extras, fail-soft từng nhóm. **One-change-per-cycle vẫn áp**: dù editor mở đủ, mỗi promote chỉ nên đổi 1 nhóm logic → UI cảnh báo.

---

## ADR-010 — Chart giá (E7) tái tạo từ ledger, KHÔNG fetch ngoài
- **Trạng thái:** ACCEPTED (2026-09-15, grill vòng 3)
- **Bối cảnh:** User muốn xem 1 mã BUY diễn biến giá sau các lần intraday + các ngày, dạng "chart OHLC", đánh dấu entry + highlight chạm TP. Nhưng **OHLC nến thật KHÔNG có trong Supabase** (ledger chỉ lưu `price` spot mỗi snap + forward returns). User chốt: "mục đích không phải xem OHLC realtime → chọn cách tối ưu nhất".
- **Lựa chọn cân nhắc:** (A) tái tạo nến từ giá snap đã có trong `v4_signals`; (B) thêm pipeline Python export OHLC thật → bảng `v4_ohlc` mới; (C) app tự fetch vnstock khi xem.
- **Quyết định:** **(A)**. Mỗi mã vn100 chấm mỗi ngày → có chuỗi giá snap. Dựng nến daily (O=snap đầu, C=snap cuối, H=max, L=min) + đường intraday ngày 0. Nhãn rõ "không phải tick OHLC đầy đủ".
- **Lý do:** Giữ kiến trúc **app = lớp query** (PRD non-goal: app không tự fetch chứng khoán). Không thêm bảng/pipeline/secret. Data đã sync + anon đọc được. Đủ cho mục đích theo dõi diễn biến + hit TP (đối chiếu `mfe_pct`).
- **Hệ quả:** Nến thô (≤5 điểm/ngày) — chấp nhận, dán nhãn. TP-hit suy từ giá snap ≥ tp (đối chiếu mfe_pct khi outcome chín).
- **Cập nhật 2026-09-15 — ĐÃ bổ sung phương án B** (user muốn nến daily thật + backfill quá khứ): thêm bảng `v4_ohlc` (migration 0005) + `scripts/export_ohlc_to_supabase.py` (vnstock VCI, chạy qua workflow `backfill_ohlc.yml`). Chart `/buy` **đọc `v4_ohlc` trước** (nến daily thật, lịch sử ~400 ngày); **fallback về nến-từ-snap (A)** khi mã chưa có OHLC. A vẫn giữ cho marker BUY/intraday strip (từ snap). Cần secret VNSTOCK_API_KEY (đã có) + chạy workflow backfill.

---

## ADR-012 — E8: theo dõi TP/SL & tương quan biến (trang /phan-tich)
- **Trạng thái:** ACCEPTED (2026-09-16)
- **Bối cảnh:** User muốn (1) xem tín hiệu BUY/SBUY theo thời gian trực quan; (2) mỗi tín hiệu chạm ĐÚNG TP của chính thời điểm đó (TP hôm qua ≠ TP hôm nay); (3) khi hit TP/SL thì biến đầu vào nào liên quan để điều chỉnh; (4) góc từng-mã + tổng thể.
- **Evidence data (đã kiểm):** outcomes chín chỉ 333 (BUY/SBUY, lens=trade, 30/07–25/08, 46 mã). TP/SL/entry RIÊNG chỉ populated từ T9/2026 → **overlap (own-TP + outcome chín) ≈ 0 hôm nay**, tự đầy từ cuối T9 (forward). Biến `s_*` có ở cả kỳ cũ → tương quan tính được ngay. `v4_ohlc` đủ để đi theo giá xác định TP/SL chạm trước.
- **Quyết định (user chốt 3 ngã rẽ):** (a) **cả hai** định nghĩa hit — TP riêng (forward, tự đầy) + mục tiêu CHUẨN ±3%/±6% (chạy ngay); (b) xác định chạm trước bằng **đi theo nến v4_ohlc** (chính xác thứ tự + ngày), quy ước bảo thủ TP&SL cùng ngày → SL trước; (c) **trang mới /phan-tich**.
- **Cài đặt:** migration 0008 — 2 view read-only: `v4_signal_results` (path-walk v4_ohlc: std +6/−4, +3/−3, own tp1/tp2/sl + days) và `v4_hit_factor_corr` (corr(biến s_*, ret_5d) & corr(biến, chạm TP) — **KHÁM PHÁ, không phải IC chính thức** theo Golden rule #3). Grant anon SELECT (chỉ aggregate data vốn public). UI `components/analysis-board.tsx`: tab Tổng thể (thanh tỷ lệ TP/SL/chưa chạm theo BUY vs SBUY + xếp hạng tương quan biến diễn giải tiếng Việt) + tab Từng mã (timeline chấm màu + bảng chi tiết).
- **Kết quả forward thật (ghi nhận, không kết luận):** std +6/−4: TP 12.9% / SL 22.5% / chưa chạm 64.6%. std +3/−3: TP 41.4% / SL 39.6%. Tương quan nổi bật: s_mkt_context −0.44, s_rs_reversal +0.21 (corr_win +0.38), s_dist_52w −0.18, total_score ≈ 0. Mẫu 1 tháng, scoring version cũ → chỉ là gợi ý soi trọng số, không nhân quả.
- **Hệ quả:** Cửa sổ hit cố định ~10 phiên (+16 ngày lịch) — nếu đổi horizon phải sửa view. Own-TP đang trống, page tự hiện khi outcome T9 chín. Không thêm pipeline/secret; app vẫn là lớp query.
- **Cập nhật 2026-09-16 (migration 0009):** mở rộng `v4_hit_factor_corr` ra **TẤT CẢ biến số** trong breakdown (45 biến: s_* 16, trade/hold_*_norm 12, rank_* 6, ff_intra_*/of_bp 6, khác 5) + cột `grp` để UI lọc theo nhóm. **Blocklist** biến rò rỉ kết quả (`result_5d/30d`), ID/version, score shadow (`_*delta`, `score_trade_*`), mức giá/ngưỡng (`price/entry/tp/stop`). Insight mới: `ff_intra_net` −0.40 (khối ngoại mua ròng ↔ lãi 5 phiên thấp hơn), `trade_breakout_norm` corr_win −0.40. Lưu ý biến trùng bản chất (vd s_mkt_context = trade_context_norm) hiện cùng hệ số — chấp nhận, vẫn là biến lưu riêng.
- **Cập nhật 2026-09-16 (migration 0010):** thêm 2 view: `v4_factor_pair_corr` (ma trận tương quan **biến×biến**, nửa trên fa<fb, n≥50) để bắt đa cộng tuyến — heatmap + list "cặp gần trùng" (|r|≥0.85). Phát hiện thật: `s_growth_core = trade_growth_norm = hold_growth_norm` (r=1.0), `s_mkt_context = trade_context_norm` (1.0), `rank_ff_grp ≈ s_ff_net` (0.95) → nhiều biến là bản sao. Và `v4_hit_factor_corr_split` (tương quan **tách theo confidence & regime**, min n/bucket=25). Contrast mạnh: `s_rs_reversal` HIGH −0.26 vs MEDIUM +0.47 (corr_win +0.63); regime DEEP_DOWN +0.28 vs DOWNTREND −0.27. Cảnh báo: mẫu Jul-Aug lệch nặng DEEP_DOWN (231/333) & LOW conf mỏng (37) → UI gắn cờ n<40.

---

## ADR-011 — Độ vững tín hiệu BUY (D/E/F) qua view read-only, không đụng scoring
- **Trạng thái:** ACCEPTED (2026-09-16)
- **Bối cảnh:** Review "để mua ngắn hạn" chỉ ra list BUY thiếu 3 lớp thông tin: (D) thanh khoản — mã mỏng khó vào/ra, dễ trượt giá; (E) độ bền — mã "nháy 1 lần" khác mã giữ BUY nhiều phiên; (F) đồng thuận intraday — BUY cả ngày khác BUY chớp 1 snap. (G) %vs TC đã có từ prevClose OHLC (phủ 100% mã BUY hiện tại; ref/tc trong breakdown = null nên không có nguồn fallback khác) → coi như đã đạt.
- **Lựa chọn cân nhắc:** (A) view SQL tổng hợp; (B) kéo trailing signals về client rồi tính TS; (C) thêm cột vào pipeline Python.
- **Quyết định:** **(A)** cho E/F — view `v4_buy_robustness` (migration 0007) tổng hợp `buy_days_15d/total_days_15d`, `buy_snaps_today/total_snaps_today`, `first_buy_snap_vn` cho các mã BUY của run mới nhất. **D** đọc thẳng `breakdown->>'adtv_bil'` (đã có trong `v4_signals`), không cần view.
- **Lý do:** Không reimplement scoring (chỉ COUNT/aggregate trên data đã public) → hợp Golden rule "một nguồn chân lý". View gọn hơn kéo ~3k dòng về client (B); không cần chờ pipeline (C). Grant anon SELECT như `v4_buy_expectancy` — không lộ thêm thông tin.
- **Hệ quả:** App `/buy` thêm badge ⚡ thanh khoản (đỏ <3 tỷ, vàng <10 tỷ), "bền {n}/{N} phiên", "{n}/{N} snap · từ HH:MM"; sort mới (bền / thanh khoản); toggle "ẩn mã <10 tỷ". Ngưỡng thanh khoản (3/10 tỷ) là mặc định UI, **không** phải gate scoring. View tính "latest BUY run" nội bộ (cùng logic page.tsx) — nếu đổi cách chọn run phải sync 2 nơi.

---

## ADR-006 — `run_id` deterministic (CLOSED ở E1)
- **Trạng thái:** ✅ ACCEPTED (2026-09-12, E1)
- **Bối cảnh:** `v4_runs` cần `run_id` (PK) nhưng ledger prediction không có field `run_id`.
- **Chốt:** `run_id = f"{signal_date}_{snap_time}"` (vd `2026-09-03_09:27`). `kind='intraday'`.
- **Evidence:** predictions 2026-09 — 1 "run" = đúng `(signal_date, snap_time)` → mỗi run 100 mã, `scoring_version` hằng số trong run (0 run có >1 version), flow/universe hằng. 37 run/tháng. Không cần đưa version vào run_id (đã hằng). Mọi run v4 là snap intraday → kind='intraday'; daily flow chưa xuất hiện trong ledger v4.
- **Hệ quả:** Human-readable, idempotent (cùng run → cùng id → upsert không nhân đôi). Nếu sau này có daily flow, map lại `kind` theo flow/snap.

---

## ADR-011 — v4.18: tái cân bằng weight TRADE theo forward-IC (GHI PRODUCTION, KHÔNG shadow)
- **Trạng thái:** ✅ ACCEPTED (2026-09-17) — owner yêu cầu ghi thẳng production, KHÔNG qua shadow (override rule shadow-first của CLAUDE.md §4).
- **Bối cảnh:** Forward rank-IC (bảng v4_ic_metrics) cho v4.1 (n=896), v4.8/v4.9 (n=400):
  - mean_reversion: IC DƯƠNG mạnh & bền nhất (v4.1 +0.14/+0.16 @3-5d; v4.8 +0.25/+0.28).
  - breakout: IC ÂM bền ở MỌI version (v4.1 −0.24/−0.26; v4.8 −0.29/−0.40) — phản tác dụng (regime hồi phục).
  - flow: yếu/âm (~−0.05, trong nhiễu); fundamental: mixed (+ ở 10d v4.1, − ở v4.9); growth: ≈0.
  - Trọng số production cũ (_W_TRADE_V4): MR 0.27 · breakout 0.1307 · flow 0.2724 · fund 0.2179 · growth 0.109 · context 0 → đặt ~40% vào flow+fundamental (yếu) và 13% vào breakout (âm).
- **Chốt (weight TRADE mới, tổng=1):** mean_reversion 0.50 · fundamental 0.20 · flow 0.15 · growth 0.10 · breakout 0.05 · context 0.
- **Nơi sửa (nguồn chân lý scoring):** `steps/v2f_step_scoring_v4.py::_W_TRADE_V4` (lever thật) + bump `SCORING_VERSION` v4.17→v4.18 (RESET forward-validation bucket). Đồng bộ `utils/v2f_registry.py::FACTOR_WEIGHTS['trade']` + `config/scoring/active.json` (hiển thị).
- **Rủi ro (trung thực):** KHÔNG shadow → thay đổi chưa được kiểm chứng forward đi thẳng production. IC dùng để quyết là của v4.1/v4.8/v4.9, KHÔNG phải v4.17 (v4.17 chưa đủ outcome). n=400–896 (~1–2 tháng). breakout âm là do regime hồi phục hiện tại, có thể lật khi trending → chỉ hạ trọng số, KHÔNG invert. Giữ shadow đối chứng "MR-off" (score_trade_nomr).
- **Theo dõi:** sau ~30 phiên v4.18, đọc IC score_trade — kỳ vọng về dương như v4.1 (+0.05). Nếu xấu hơn → revert (git history giữ v4.17).

---

## ADR-013 — Precompute diagnostics sau daily sync; Vercel chỉ đọc serving snapshot
- **Trạng thái:** ACCEPTED (2026-10-14)
- **Bối cảnh:** Tab Phân tích trước đây gọi trực tiếp ba view tương quan nặng, làm thời gian phản hồi không ổn định và có thể khiến trang trống khi một query timeout. Việc so sánh version cũng thiếu coverage/cùng cửa sổ.
- **Quyết định:** Daily workflow chạy `refresh_v4_dashboard_snapshots()` sau sync ledger + IC tổng + IC ngành và trước cache invalidation. RPC dùng `security definer`, cố định `search_path`, chỉ service role được execute. Anon/authenticated chỉ đọc ba bảng snapshot qua RLS.
- **Lý do:** Tách chi phí tính toán khỏi request Vercel, giữ kết quả nhất quán giữa các lần reload và không đưa secret vào client.
- **Hệ quả:** Diagnostics phản ánh lần daily refresh gần nhất, không phải realtime mỗi request. Nếu refresh thất bại, dashboard có thể hiển thị snapshot cũ; TTL/revalidation không tạo lại snapshot. IC daily history giữ 400 ngày; diagnostics và version summary ghi đè.
- **Phạm vi:** Không thay đổi công thức scoring hoặc IC chính thức; header dashboard được giữ nguyên.

## ADR-014 — Lịch sử Gen 6 trước 21/12/2026 là data quá khứ chỉ để hiển thị chart SSI (2026-12-21)
- **Bối cảnh:** Owner quyết định ngày 21/12/2026: SSI là engine ưu tiên; ở các ngày trước 21/12 mà SSI chưa có đủ dòng điểm, được dùng dòng của Gen 6 như data quá khứ để xem và dựng chart trên dashboard Vercel. Đo trên repo cùng ngày: SSI v4.17/v4.19 thiếu 9 ngày (13/11–26/11), v4.18 thiếu 25/11.
- **Quyết định:** Tạo bootstrap hiển thị bất biến `serving-history-20261221-f6b2376c` (cutoff 2026-12-21, nguồn Gen 6 serving history đến 18/12) bằng `migrate_ssi_serving_history_bootstrap.py --supersede serving-history-20261201-12e7f200`. Bản 01/12 giữ nguyên trên đĩa để truy vết. `ssiServing.chart()` ghép marker từ bootstrap chỉ vào ô (ngày, mã) mà SSI native thiếu, gắn `display_source=ssi_history_bootstrap`, `historical_only=true`, nhãn UI "lịch sử Gen 6"; giá marker căn theo nến SSI khi lệch >15%.
- **Ranh giới:** Không dùng cho score, decision hiện hành, IC, expectancy hay analysis của SSI (contract test giữ `analysis()` không đọc bootstrap). Runtime SSI không đọc lại thư mục Gen 6; chỉ đọc bản sao trong namespace SSI.
- **Hệ quả:** Chart v4.17/v4.19 có thêm 900 ô lịch sử (322/397 marker BUY), v4.18 thêm 100 ô (54 BUY). Từ 21/12 trở đi chỉ SSI native.

## ADR-015 — Insider FHSC đọc đủ trang, rỗng có xác nhận là kết quả; BCTC SSI 1 lần/ngày (2026-12-21)
- **Bối cảnh:** Audit 21/12 ([docs/INDICATOR_AUDIT_20261221.md](../INDICATOR_AUDIT_20261221.md)). Probe [#50731544617](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/50731544617) cho thấy FHSC `/trading/insider` phân trang cố định 20 dòng (`data.pagination.total_pages`; DXG 2 trang, MBB 8 trang, BID 0 trang). Collector SSI chỉ đọc trang 1, nên 24/100 mã bị cắt đúng 20 dòng, trong khi Gen 6 (vnstock) đọc đủ. FHSC giữ khoảng 12 tháng; khi giao dịch cũ rời cửa sổ thì fallback raw kéo lại giao dịch 2025 (STB, VPI, VPL). BCTC chỉ gọi ở weekly, nên báo cáo FHSC đăng trễ (HT1, NT2, PC1 còn Q2) phải chờ tới một tuần.
- **Quyết định:**
  1. Insider đọc mọi trang (trần 30), loại trùng theo `disclosure_id`, envelope raw ghi `provider_pagination`.
  2. Rỗng có `total_pages=0` (`verified_empty`) là quan sát hợp lệ: không bị thay bằng release cũ và chặn đường fallback.
  3. Năm endpoint BCTC chạy ở daily (23:30 ICT, 1 lần/ngày) và weekly; intraday không gọi.
  4. Gen 6 insider retry 3 lần, foreign-flow retry 1 lần khi exception.
- **Ranh giới:** Không đổi công thức hay trọng số. Rỗng vẫn là "thiếu", chưa thành 0 điểm. Chưa có cửa sổ thời gian insider. EVF giữ phân loại hiện tại. Cả ba điểm này là đề xuất riêng, cần duyệt và shadow ≥30 phiên. Release raw cũ không có `provider_pagination` nên vẫn theo luật fallback cũ; luật mới áp dụng từ release daily 21/12.
- **Hệ quả:** Điểm `insider` của một phần trong khoảng 24 mã có thể đổi theo hướng khớp Gen 6. STB/VPI/VPL sẽ trống thay vì chấm bằng dữ liệu một năm tuổi. Daily gọi thêm khoảng 500 request BCTC FHSC.

## ADR-016 — depth_wall từ trade tape và insider v2 là shadow; EVF sửa trực tiếp (2026-12-21)
- **Bối cảnh:** Audit 21/12 (mục 2, 5, 7 của [docs/INDICATOR_AUDIT_20261221.md](../INDICATOR_AUDIT_20261221.md)) còn 4 việc chờ duyệt. Owner duyệt "xử lý theo đề xuất tối ưu nhất; depth_wall phải có dữ liệu và tính toán đầy đủ". `depth_wall` trống 100/100 vì FHSC active-session luôn trả phiên T-1. Tape SSI V3 (ADR trước, PR #144) cho số lệnh cùng phiên, nhưng trước đây chỉ commit lúc 14:50 nên không có ích cho lượt intraday.
- **Quyết định:**
  1. **Dữ liệu tape cho intraday.** Job tape publish snapshot bất biến `trade-tape/<ngày>/snapshots/<HHMM>.jsonl` (+ `.json` có sha256) lúc 09:22, 10:22, 11:22, 13:22 và 14:22, tức 3 phút trước mỗi lượt n8n :25. Publish qua git worktree riêng để không đụng thư mục đang ghi. Collector SSI nhúng quan sát tape mới nhất có `observed_at` ≤ giờ bắt đầu thu thập vào release (`market/trade-tape.jsonl`), nên rescore đọc đúng số đã nhúng. Daily dùng bản final của phiên.
  2. **Tính toán đầy đủ.** `depth_tape_wall_score` dùng nguyên hàm `flow_features`, chỉ đổi mẫu số. Chỉ chấm khi tape đủ 100% khối lượng (không vào muộn, không hụt, không lệch) và có ≥30 lệnh chủ động. Mọi trường hợp khác có trạng thái riêng, không chấm.
  3. **Shadow.** Hai biến thể, mỗi biến thể thay đúng một signal: `depth_wall` ← tape; `insider` ← v2 (cửa sổ 90 ngày; `verified_empty` và "không có giao dịch trong cửa sổ" = 0). Pipeline ghi `shadow_signals`, `score_trade_shadow_{depth,insider}`, `decision_shadow_*` và `_shadow_*_delta`. `signals`, `score_trade`, `score_hold` và `decision` production không đọc biến thể; test khóa điều này.
  4. **EVF sửa trực tiếp.** `ssi_raw_features._is_financial` và `_cashflow_signal` dùng chung `ssi_normalization._financial`.
- **Lý do EVF không qua shadow:** Đây là lỗi nhất quán: cùng một mã bị coi là tài chính ở tầng tỷ số nhưng không ở tầng dòng tiền. Không phải lựa chọn mô hình. Shadow 30 phiên trên 1 mã không cho bằng chứng thống kê. Đo trên release 11:25: 99/100 mã không đổi; EVF cf_core +2 → −3, v4.18 20,31 → 12,57, quyết định giữ NEUTRAL.
- **Ranh giới:** Không đổi trọng số, gate hay `SCORING_VERSION`. `FORMULA_VERSION` 3.3.7 → 3.3.8, `calculation_version` 2.4.3 → 2.4.4. Release cũ không có `trade-tape.jsonl` nên ra `tape_missing`. Tape không đọc Gen 6, vnstock hay FHSC.
- **Rủi ro:** Mất kết nối stream giữa phiên làm các mã có giao dịch trong lúc mất bị `tape_incomplete` tới hết ngày, vì SSI không phát lại tick. Tỷ lệ này phải đo từ 22/12 trước khi tính 30 phiên. Job tape chạy gần trần 6 giờ của GitHub (09:05→14:50, timeout 355 phút).
- **Promote:** Sau ≥30 phiên có đủ `tape_scored`, so forward IC của từng biến thể với production. Mỗi chu kỳ promote đúng 1 biến thể.

## ADR-017 — Đưa insider v2 và depth_wall từ trade tape thẳng vào production SSI, không shadow (2026-12-21)
- **Trạng thái:** ACCEPTED (2026-12-21). Owner yêu cầu "không shadow, đưa vào production và deploy Vercel luôn, để tôi đối chiếu Gen 6 và SSI sau khi hoàn thiện". Quyết định này **đè lên** quy tắc shadow-first ≥30 phiên của CLAUDE.md §2.4, giống tiền lệ ADR-011.
- **Quyết định:**
  1. `signals.insider` production = định nghĩa v2 của ADR-016: cửa sổ 90 ngày theo ngày thực hiện (chưa thực hiện thì lấy ngày bắt đầu đăng ký). Rỗng có xác nhận phân trang và "có công bố nhưng ngoài cửa sổ" = 0. Lỗi hoặc không rõ = thiếu.
  2. `signals.depth_wall` production = wall tính từ tape SSI V3 cùng phiên. Chỉ dùng khi `depth_tape_status = tape_scored` (tape đủ 100% khối lượng, ≥30 lệnh chủ động). Ngược lại dùng wall cũ; wall cũ trống vì FHSC trả phiên T-1.
  3. Định nghĩa cũ, trùng hợp đồng Gen 6, được giữ làm điểm đối chứng để owner so SSI với Gen 6: `legacy_signals`, `score_trade_legacy` + `decision_legacy` (cả hai signal cũ), `score_trade_legacy_insider`, `score_trade_legacy_depth`, `_legacy*_delta`. Các trường `score_trade_shadow_*` của ADR-016 bỏ; chúng chưa từng được ghi ở lượt production nào.
  4. Dòng điểm ghi `signal_definition_version = ssi-signal-defs-2` và `signal_definitions`. `signal_contract_version` giữ `gen6-ssi-signal-v1` vì tập 17 signal và trọng số không đổi. `calculation_version` 2.4.4 → 2.5.0.
- **Gen 6:** giữ định nghĩa cũ làm benchmark. Từ release SSI đầu tiên chạy code này, lệch insider/depth_wall giữa SSI và Gen 6 là **có chủ đích**. Để so công bằng, đặt `score_trade_legacy`/`decision_legacy` của SSI cạnh `score_trade`/`decision` của Gen 6.
- **Tác động đo được** (release `20261221T072708Z-4aa48cfd`, 14:25, 100 mã; định nghĩa mới so với cũ): v4.18 đổi quyết định 5 mã (ANV NEUTRAL→SELL; BWE, HCM BUY→NEUTRAL; MSN, VCI STRONG BUY→BUY). v4.17 đổi 8 mã, v4.19 đổi 5 mã. Insider: 25 mã vẫn thiếu cho tới lượt daily đọc đủ trang. depth_wall: release này thu bằng code cũ nên chưa có tape. Tape 21/12 vào muộn (11:53), nên lượt đầu có depth_wall production là intraday 22/12 09:25.
- **Rủi ro:** Chưa có bằng chứng forward IC cho hai định nghĩa mới. Forward bucket của v4.17/v4.18/v4.19 trộn định nghĩa cũ (trước 21/12 tối) với định nghĩa mới, nên khi đọc IC phải tách theo `signal_definition_version`. Nếu IC xấu đi, revert bằng git và dùng `score_trade_legacy` để so.
- **Cập nhật 30/12/2026 (ADR-073):** cách đếm ở điểm 1 tính một giao dịch hai lần, lúc đăng ký và lúc có kết quả. Từ `ssi-signal-defs-7`, mỗi giao dịch đếm một lần, theo kết quả. Cửa sổ 90 ngày và cách hiểu dữ liệu rỗng giữ nguyên.


## ADR-018 — Gen 6 và SSI chấm trên cùng một observation: SSI thu, Gen 6 tính riêng trên raw của SSI (2026-12-21)
- **Trạng thái:** ACCEPTED (2026-12-21). Owner yêu cầu: "thiết lập cơ chế cùng thời điểm cho cả hai bản; mục tiêu cuối cùng là SSI và Gen 6 giống nhau, từ đó bỏ dần Gen 6. Giữ hai bản song song nhưng độc lập về run, có thể cùng nguồn dữ liệu (SSI, Finhay) nhưng tính toán riêng." Quyết định này **thay** bất biến 1 và 5 của [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](../GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md) (Gen 6 tự thu qua vnstock) và quy tắc chọn batch "giàu chỉ báo nhất" của Gen 6.
- **Bối cảnh (đo 21/12):** Dashboard Gen 6 kẹt ở batch 10:55 trong khi ledger Gen 6 đã có 11:35, 13:35, 14:36. Lý do: bộ chọn xếp số mã → tổng độ phủ → giờ, và batch 10:55 có `s_ff_net` 99/100 so với 71, 91, 90 ở các batch sau. Mỗi batch thiếu một nhóm mã khác nhau, tức nguồn vnstock chập chờn chứ không phải mã thiếu cố định. Gen 6 tự thu lúc xx:35, SSI lúc xx:25, nên `/api/dashboard-parity` luôn báo `INPUT_DRIFT`. Ngày 15/12, ngay cả khi cùng nhãn phút, 33/97 mã vẫn khác giá vì hai collector chạy ở hai thời điểm thật khác nhau.
- **Quyết định:**
  1. **Một nguồn thu.** Mỗi chu kỳ, `unified_raw_gen6_ssi.yml` chạy SSI trước. SSI thu trực tiếp SSI + Finhay (FHSC), lưu release raw bất biến lên `main`, rồi đẩy `raw_release_id` của chính run đó thành artifact `ssi-raw-release`. Bước này `continue-on-error`, nên không bao giờ chặn SSI.
  2. **Hai run tính riêng.** Job `gen6` chạy sau job `ssi` với `if: always()`. Nó dispatch một run `gen6_e2e_production.yml` riêng với `raw_release_id` đó. Gen 6 đọc raw qua `vnstock6_raw_adapter` và tính bằng code `vnstock_quant` + profile của chính nó (`input_layer = shared_provider_raw`, `snap_time` = `market_snap_time` của release). Gen 6 không gọi `ssi_raw_features` hay `ssi_independent_pipeline`; SSI không đọc gì của Gen 6.
  3. **Gen 6 vẫn sống khi SSI lỗi.** Nếu SSI không tạo được raw, Gen 6 tự thu qua vnstock như cũ, gắn nhãn native. Nó không bao giờ được coi là cùng observation.
  4. **Dashboard Gen 6 đi theo observation của SSI.** Trong ngày mới nhất: batch shared-raw mới nhất thắng; native chỉ dùng khi ngày đó không có batch shared nào. Thời điểm luôn thắng độ phủ, nên chỗ trống hiện thành null thay vì bị che bởi một snapshot cũ hơn.
  5. **So sánh đúng nghĩa.** Từ ADR-017, SSI production dùng insider/depth_wall mới có chủ đích. Mọi bộ so parity (`validate_gen6_ssi_parity.py`, `/api/dashboard-parity`) đặt Gen 6 cạnh **bản legacy** của SSI: `legacy_signals`, `score_trade_legacy`, `score_hold_legacy`, `decision_legacy`, `confidence_legacy`, `n_supergroups_aligned_legacy`. Báo cáo ghi `ssi_comparison_basis` và số lệch theo từng signal. SSI thêm ba trường legacy cho hold/confidence/aligned (`calculation_version` 2.5.0 → 2.5.1); production không đổi.
  6. Sau mỗi run Gen 6 trên raw chung, bước đọc-only đo parity cùng release và ghi `comparison/gen6-ssi-shared-<cadence>.json`. Kết quả không chặn bên nào.
- **Tiêu chí bỏ Gen 6:** cùng release, ≥10 phiên liên tiếp (gồm intraday, daily và ít nhất 1 weekly) có 0 lệch signal, score, decision và display trên cả ba profile, với Gen 6 đặt cạnh bản legacy của SSI. Mọi lệch còn lại phải được giải thích bằng định nghĩa đã ghi ADR. Khi đạt, ghi ADR tắt Gen 6.
- **Đánh đổi:**
  - Mất phép thử chéo nguồn "vnstock vs SSI trực tiếp". Việc này nằm ngoài mục tiêu "tính giống nhau" và vẫn còn ở nhánh native fallback.
  - Gen 6 publish muộn hơn khoảng một vòng SSI (≈15 phút) mỗi chu kỳ.
  - Gen 6 phụ thuộc SSI về dữ liệu, nhưng không phụ thuộc về run.
- **Ranh giới:** không đổi trọng số, gate, `SCORING_VERSION` hay định nghĩa signal của Gen 6. Retry Gen 6 trên cùng raw giờ là calculation-only thật, nên mục "replay native Gen 6" trong pending được đóng bởi chính cơ chế này.

### ADR-018 phụ lục A — BCTC của Gen 6 ở chế độ raw (2026-12-21 tối)
- **Trạng thái:** ACCEPTED (2026-12-21). Owner: "theo cách tối ưu nhất… luôn bám theo yêu cầu từ đầu" (SSI ưu tiên; Gen 6 để so sánh và tính ngược; cùng nguồn nhưng tính riêng).
- **Bằng chứng:**
  - **SSI đã khớp `vnstock_quant`.** Trên 100 mã, tỷ số BCTC của SSI trùng tuyệt đối với Gen 6 native: ROE, ROA, biên gộp, biên ròng, thanh toán hiện hành, D/E, tăng trưởng doanh thu, tăng trưởng lợi nhuận đều 100/100; CFO và chất lượng dòng tiền 99/100, chỉ EVF lệch do phân ngành. Công thức BCTC của SSI đã được tính ngược đúng theo Gen 6.
  - **Lệch parity đến từ adapter raw.** Toàn bộ chỗ lệch (`fund_core` 100, `growth_core` 40, `cf_core` 13) là do Gen 6 raw không dùng `vnstock_quant` mà dùng `shared_normalization` cũ (số dư trung bình năm, dòng đầu tiên gặp).
  - **Không gọi được `fa.ratios` mỗi chu kỳ.** Probe CI (run 50802783891) cho thấy gói `vnstock_quant` bản Cộng đồng giới hạn **30 phép tính/ngày** (`QUANT_TRIAL_EXHAUSTED`). Trên 30 mã tính được từ raw, ROE/ROA trống 30/30 vì raw thiếu dòng mà thư viện cần.
- **Quyết định:**
  1. **Raw mode dùng lại kết quả native khi cùng kỳ.** BCTC theo quý của Gen 6 vẫn do chính `vnstock_quant` tính, trong lần refresh native hằng tuần. Lần refresh này chạy cả trong chu kỳ shared-raw và chỉ khi publish. Chu kỳ shared-raw **dùng lại** kết quả đó khi kỳ báo cáo trong raw release trùng kỳ đã tính (`raw_fundamental_check.status = same_period`). Nếu khác kỳ hoặc chưa có kết quả native thì để null, ghi lý do `gen6_native_bctc_period_mismatch` hoặc `gen6_native_bctc_native_unavailable`. Không dùng số của kỳ khác.
  2. **Raw mode không ghi đè giá trị native.** Lệnh `fundamentals --raw-release-id` không còn ghi đè giá trị hay metadata refresh của cache native. Nó chỉ gắn lineage raw và kết quả kiểm kỳ. Trước đây lệnh này ghi đè cache bằng kết quả `shared_normalization`, làm hỏng cache `vnstock_quant` và buộc lần refresh native sau phải tính lại 100 mã, vượt quota.
  3. **Gen 6 phân "Tài chính cá nhân" vào nhóm tài chính**, giống SSI từ ADR-017. Chỉ EVF được tính lại một lần ở refresh native kế tiếp, tốn 1 lượt quota.
- **Kết quả mô phỏng trên release 14:25 ngày 21/12:** kỳ khớp 100/100. `fund_core` khớp SSI 100/100 (trước 0/100), `growth_core` 100/100 (trước 60/100), `cf_core` 99/100 (EVF khớp sau refresh native kế tiếp).
- **Đánh đổi:** trong mùa công bố BCTC, nếu FHSC có báo cáo quý mới giữa tuần, Gen 6 để null phần BCTC của mã đó cho tới lần refresh native kế tiếp; SSI vẫn chấm. Chấp nhận được vì Gen 6 là benchmark, và null minh bạch hơn số lệch kỳ.


## ADR-019 — Regime thị trường live theo VNINDEX hôm nay so với đóng cửa hôm qua; BCTC Gen 6 hằng ngày (2026-12-21 tối)
- **Trạng thái:** ACCEPTED (2026-12-21). Owner: "vnindex: tính lại theo concept trước kia: intraday hôm nay giảm so với đóng cửa hôm qua là downtrend, tăng là uptrend, có thể tham chiếu bản cũ"; "BCTC: tôi muốn update mỗi ngày sau 15h"; "vnstock của tôi là bản silver, nên có thể gọi vnstock_quant mỗi lần". Tiền lệ "không shadow" của ADR-017 áp dụng.
- **Bằng chứng:**
  - Endpoint VNINDEX ngày của SSI (`/api/v3/data/ohlc`, 1D) **không có bar của phiên đang mở**. Ba release intraday (18/12 14:26, 21/12 09:26, 21/12 14:27) đều chỉ có bar tới phiên trước; release daily 18/12 23:32 mới có bar 18/12. Vì vậy `vnindex_as_of` của SSI intraday luôn là T-1, và regime hiện tại (EMA20/50 trên giá đóng cửa trước, cả hai bên) không phản ánh thị trường hôm nay.
  - Bản cũ (v4.16–v4.18, `utils/regime_v42.classify_regime_op2`, nối qua `steps/v2f_step_snapshot.py` → `market_regime_live`) so **VNINDEX trong phiên với đóng cửa hôm qua** mỗi run.
  - Đo lại 40 phiên gần nhất (lịch sử VNINDEX SSI tới 18/12): regime mới khác regime EMA ở 25/40 phiên. Cụ thể: DOWNTREND→SIDEWAYS 11, DOWNTREND→UPTREND 5, RECOVERY→SIDEWAYS 7, RECOVERY→UPTREND 1, RECOVERY→DOWNTREND 1.
  - **Đính chính phụ lục A của ADR-018.** Lỗi `QUANT_TRIAL_EXHAUSTED` (30/30, "Bản Cộng đồng") trong probe run 50802783891 là do bước probe chạy **không có `VNSTOCK_API_KEY` và không gọi `verify_vnstock_account`**. Env của bước chỉ có HOME/RUN_CADENCE/…; bước verify trong cùng job sau đó báo `tier: silver`. Refresh native cùng ngày (run 50758222686, đã đăng nhập) tính `fa.ratios` cho 100/100 mã (`updated 100, failed 0`). Kết luận "quota 30/ngày" là sai. Phần "ROE/ROA trống 30/30 khi tính từ raw" vẫn đúng, nên quy tắc dùng lại kết quả native cùng kỳ vẫn giữ.
- **Quyết định:**
  1. **Regime live (cả SSI và Gen 6, mỗi bên tự tính, ADR-018).**
     - Gọi `t` = VNINDEX hiện tại so với đóng cửa hôm qua (%, làm tròn 2 số như bản cũ) và `y` = đóng cửa hôm qua so với phiên trước đó.
     - Nếu |biến động 20 phiên| ≤ 2% thì **SIDEWAYS**, xét trước mọi điều kiện khác.
     - Nếu `t` và `y` cùng chiều: cùng tăng là **UPTREND**, cùng giảm là **DOWNTREND**.
     - Nếu đảo chiều: |t| > |y| thì theo chiều hôm nay, ngược lại là **SIDEWAYS**.
     - Index không sinh RECOVERY/DEEP_DOWN, giống v4.16+.
     - Mức "hiện tại" lấy từ bar ngày đúng `signal_date` nếu có (run daily/weekly), nếu không thì lấy bar 5 phút mới nhất của phiên. Nếu không có mức hiện tại thì dùng quy tắc EMA cũ, ghi `regime_method = prior_close_ema_fallback`.
     - Mức hiện tại được đổi sang đơn vị điểm chỉ khi đúng một hệ số trong 1, 1/1000, 1000 cho mức nằm trong ±15% so với hôm qua; nếu không thì coi như không có.
  2. **Thu VNINDEX 5 phút trong run intraday.** Thêm endpoint raw `index_ohlcv_intraday` (`market/vnindex-ohlcv-intraday.jsonl`), cùng API `/api/v3/data/ohlc` với cổ phiếu. Endpoint là tùy chọn: lỗi không chặn release.
  3. **Bằng chứng ghi kèm mỗi dòng:** `vnindex_live_close/as_of/source`, `vnindex_prev_close`, `vnindex_chg_pct_today/yesterday`, `vnindex_return_20d_live`, `market_regime_live`, `market_regime_reason`, `regime_method`. SSI: `calculation_version` 2.5.1 → 2.6.0, feature `ssi-raw-features-3.4.0`. Gen 6: `regime_method` đổi từ `prior_close_only` sang `live_index_op2` hoặc `prior_close_ema_fallback`.
  4. **Không giữ hysteresis 2 run của bản cũ.** Hysteresis cần trạng thái nối giữa các run, còn hai pipeline độc lập phải ra cùng kết quả trên cùng một raw release. Regime vì vậy có thể đổi giữa hai run liền nhau. **Không ghép breadth** (more_bearish A/D của v4.17), vì owner mô tả regime theo VNINDEX. Đây là lựa chọn có thể bật lại sau, mỗi lần một thay đổi.
  5. **BCTC hằng ngày sau 15h.**
     - SSI đã thu BCTC FHSC ở mọi run daily (23:30 ICT, `ssi_direct_collector._specs`).
     - Gen 6 nay refresh BCTC native ở cả run daily: `fundamentals --check-updates` dò chữ ký báo cáo FHSC và chỉ chạy `vnstock_quant.fa` cho mã có báo cáo mới.
     - Run weekly (Chủ nhật) vẫn tính lại toàn bộ. Cả hai đều sau khi xác thực tài khoản Silver.
- **Không đổi:** trọng số, gate, ngưỡng, `SCORING_VERSION`. Regime live là hợp đồng regime gốc của v4.18, nên đây là khôi phục, không phải profile mới.
- **Rủi ro:** gate và `mkt_context` đổi theo regime, nên điểm và quyết định của cả hai bên đổi từ lượt đầu chạy code này. Khi đọc forward IC, tách theo `regime_method`. SSI trả VNINDEX 5 phút qua `/api/v3/data/ohlc` (**đã kiểm**: probe chỉ đọc, run 50815908524, 21/12 có 48 bar từ 09:15 tới 14:45, đơn vị điểm). Nếu lượt nào thiếu, intraday dùng quy tắc EMA (fallback có ghi nhãn), còn daily/weekly vẫn có regime live từ bar ngày.

### ADR-019 phụ lục A — Đơn vị VNINDEX của Gen 6 chế độ raw; SSI dùng thanh khoản chính thức như Gen 6 (2026-12-21 22:30 ICT)
- **Trạng thái:** ACCEPTED, thuộc yêu cầu owner "chuẩn hoá đơn vị của ssi giống gen 6". Sửa lỗi nhất quán, không đổi trọng số/gate/`SCORING_VERSION`.
- **Bằng chứng (lượt chạy live đầu tiên sau ADR-019, release `20261221T144319Z-6ce946b9`, run 50824807922):**
  - Regime: SSI và Gen 6 cùng `live_index_op2`, DOWNTREND 100/100 (t −1,50%, y −0,32%, c20 −4,15%). Parity: quyết định lệch 0, tín hiệu lệch 1 (EVF `cf_core`), hiển thị lệch 103 mỗi profile.
  - **Lỗi đơn vị Gen 6:** adapter raw chia giá index cho 1.000 như giá cổ phiếu, nhưng raw SSI của VNINDEX đã là điểm. Gen 6 ghi `vnindex_close` 1,64333 (SSI 1643,33). Lượt này còn ghi đè **toàn bộ 755 dòng** `output/market/vnindex.json` sang nghìn điểm (bản weekly 10:08 UTC còn 0 dòng lỗi). `normalize_vnindex_points` không sửa được vì cần ≥50 dòng điểm làm mốc. Regime không sai vì chỉ dùng tỷ lệ.
  - **103 lệch hiển thị** = 100 `adtv_bil` + 1 `ff_intra_ratio` (VJC) + 2 dòng tiền (EVF):
    - `adtv_bil`: Gen 6 lấy giá trị khớp lệnh chính thức của phiên (`session_stats.total_match_value`, ACB 118,637605 tỷ). SSI lấy tổng close × volume của 46 nến 5 phút (118,542615 tỷ).
    - VJC: khối ngoại bán ròng 524,8 tỷ, phần lớn qua thoả thuận (533 tỷ), trong khi GTGD khớp lệnh chỉ 165,9 tỷ. Gen 6 bỏ tỷ lệ khi |tỷ lệ| > 1. SSI ghi −3,16.
    - EVF: cache BCTC Gen 6 tính lúc 08:46 UTC, trước khi Gen 6 xếp "Tài chính cá nhân" vào nhóm tài chính. Luật `has_current_financial_formula` đã ép tính lại EVF ở lượt `--check-updates` kế tiếp (daily 23:30). Không cần sửa code.
- **Quyết định:**
  1. Adapter Gen 6 chỉ đổi VND → nghìn đồng cho `ohlcv` và `ohlcv_intraday` (`KVND_PRICE_ENDPOINTS`). Index giữ nguyên điểm.
  2. `normalize_vnindex_points` sửa mọi dòng có cả OHLC trong khoảng 0,5–5, không cần mốc. VNINDEX chưa bao giờ ở mức 0,5–5 điểm. Lượt raw kế tiếp tự ghi lại cache bằng điểm.
  3. SSI `adtv_bil`/`session_turnover_bil` ưu tiên `total_value`/`total_match_value`/`matched_value` của session stats đúng ngày (`liquidity_source = SSI_SESSION_STATS`, `turnover_quality = exact`), giống Gen 6. Nến 5 phút chỉ là dự phòng.
  4. SSI `ff_intra_ratio` theo định nghĩa Gen 6: khối ngoại ròng / GTGD phiên, |tỷ lệ| > 1 thì để trống.
  5. Feature `ssi-raw-features-3.4.1`. `calculation_version` giữ 2.6.0 vì không trường nào ở đây vào điểm.
- **Đo trên release 14:45 (tính lại cục bộ):** SSI `adtv_bil` khớp Gen 6 100/100 (trước 0/100), `ff_intra_ratio` 100/100 (trước 99/100). RSI/OBV/MACD/CMF/regime live không đổi 100/100. Gen 6 sau sửa: VNINDEX 1618,66 điểm, regime vẫn DOWNTREND `both_sessions_down`; cache 755 dòng về điểm, còn 0 dòng nghìn điểm.

## ADR-020 — Tường thanh khoản dùng cả băng giao dịch thiếu một phần, khi phần thiếu được đếm chính xác (2026-12-22 03:00 ICT)
- **Trạng thái:** ACCEPTED. Owner: "đề xuất hướng xử lý tối ưu nhất và triển khai… nếu thiếu các phiên thì xem xét khả năng loại 1 vài phiên nhưng vẫn giữ các data thu được làm input". Đi thẳng production theo tiền lệ ADR-017, không shadow.
- **Bằng chứng (release daily `20261221T163159Z-29439aa2`):**
  - `depth_wall` bị loại 100/100 mã ở cả SSI và Gen 6. Tất cả đều `tape_incomplete`: độ phủ khối lượng trung vị 62%, thấp nhất 22%, cao nhất 95%.
  - Băng giao dịch không mất tick (`missed_volume` 0, `inconsistent` 0), nhưng 100/100 mã có `pre_join_volume` > 0. Tick đầu nằm trong 13:00–13:18, phần trước khi vào phiên chiếm 38,3% khối lượng.
  - Nguyên nhân là ngày rollout: bộ thu tape merge lúc 11:48 (PR #144), lượt đầu chạy tay lúc 11:52. Việc đưa tape vào release merge lúc 14:37 (PR #146), production lúc 15:55 (PR #147). Lịch n8n 09:05 bật lúc 11:52 (đã kiểm: active, ICT, input dừng 14:50, 345 phút, persist). Các run intraday không lỗi phần SSI (7/7 thành công).
  - Mẫu số theo định nghĩa cũ không có cùng ngày: SSI `session_stats` để số lệnh của ngày T bằng 0 trong ngày; FHSC `active_session` lúc 23:31 vẫn là 18/12. Gen 6 vì vậy 0% từ 14/12 (03–11/12: 44–66%).
- **Quyết định:**
  1. **Cách tính mới.** Một dòng tape thiếu một phần vẫn được dùng (`tape_partial_scored`, `depth_tape_quality = partial`) khi thoả đủ:
     - (a) khối lượng ghi được + khối lượng trước khi vào phiên + khối lượng mất do đứt kết nối = khối lượng luỹ kế của sàn, đúng tới từng cổ phiếu;
     - (b) không có tick sai số liệu hoặc thiếu luỹ kế;
     - (c) phần ghi được phủ ≥ 50% khối lượng phiên (`TAPE_MIN_PARTIAL_COVERAGE`);
     - (d) có ≥ 30 lệnh khớp chủ động (như cũ).
     Cỡ lệnh trung bình chỉ lấy từ các lệnh ghi được. **Phần thiếu bị bỏ, không ước lượng bù.** Tape đủ thì vẫn là `tape_scored`.
  2. Bằng chứng mới mỗi dòng: `depth_tape_quality`, `depth_tape_pre_join_volume`, `depth_tape_missed_volume`, `depth_tape_first_tick_at`, `depth_tape_min_coverage`.
  3. Dashboard (`web/lib/interpret.ts`) nêu đúng lý do khi bị loại: % khối lượng ghi được, giờ bắt đầu, ngưỡng. Thôi hiển thị nhãn cũ "thiếu cỡ lệnh trung bình" chung chung. Khi được chấm, hiện tường theo tape, cỡ lệnh trung bình và độ phủ.
  4. Phiên bản: `ssi-signal-defs-3` (`depth_wall` = `ssi_v3_trade_tape_same_session_accounted_min50pct`), calc 2.7.0, feature `ssi-raw-features-3.5.0`. Gen 6 giữ định nghĩa cũ (ADR-018). Parity so với bản đối chứng legacy của SSI nên không đổi.
- **Mô phỏng trên release daily 21/12:**
  - 85/100 mã được chấm (trước 0/100); 15 mã vẫn loại vì dưới 50%.
  - Điểm tường: 0 có 45 mã, +1 có 16, −1 có 10, +2 có 10, −2 có 3, +3 có 1.
  - Quyết định đổi: v4.18 có 2 mã (CII BUY→STRONG BUY, SAB NEUTRAL→BUY); v4.17 có 3 mã (KDH BUY→NEUTRAL, MSN NEUTRAL→BUY, POW BUY→STRONG BUY). v4.19 không đổi vì không dùng extras.
  - SJS: cỡ lệnh trung bình 376 cp, tường mua 2.300 cp @31,70 (6,1 lần), không có tường bán trong ±2%, điểm 0.
- **Rủi ro:**
  - Cỡ lệnh lấy từ một phần phiên có thể lệch so với cả phiên (cỡ lệnh ATO/buổi sáng khác buổi chiều). Ngưỡng 50% giới hạn mức lệch. Theo dõi forward IC tách theo `depth_tape_quality`.
  - Run daily vẫn đo tường trên sổ lệnh sau ATC (15:00:01). Chưa đổi; cần ADR riêng.

## ADR-021 — BCTC giữ trong lượt daily sau nửa đêm, có hạn chót để không chạm phiên giao dịch (2026-12-22 08:00 ICT)
- **Trạng thái:** ACCEPTED. Owner nêu "BCTC nên run sớm đầu ngày để ko ảnh hưởng đến các intraday run khác", rồi chốt phương án "A kèm C" sau khi xem số liệu.
- **Bằng chứng (đo 21–22/12):**
  - Intraday 09:25–14:25 **không tải BCTC**: release intraday (vd. `20261221T144319Z-6ce946b9`, `20261221T072708Z-4aa48cfd`) không có thư mục `fundamental/`; bước BCTC của Gen 6 chỉ chạy cho cadence daily/weekly.
  - Lượt daily 23:30: SSI thu toàn bộ (gồm BCTC) 23:31–00:03 ICT (31,7 phút, run 50846645387). Gen 6 tính BCTC 00:07–02:02 ICT (115 phút, run 50853627172). Cách lượt tape 09:05 hơn 7 giờ.
  - Weekly Chủ nhật 07:15: Gen 6 tính lại toàn bộ 104 phút (run 50758222686); không có phiên.
  - Mỗi engine có một hàng đợi chung mọi cadence (`ssi-e2e-production`, `gen6-e2e-production`), nên BCTC chỉ ảnh hưởng intraday nếu lượt daily kéo quá 09:25.
  - Job Gen 6 có giới hạn 240 phút. Trước ADR này, BCTC kéo dài thì cả job bị huỷ và lượt đó không công bố điểm.
- **Phương án đã cân nhắc:**
  - A. Giữ BCTC ở lượt daily (chạy sau nửa đêm). SSI và Gen 6 đọc BCTC cùng lúc nên không lệch kỳ (ADR-018). Sau PR #154 lượt kiểm hằng ngày chỉ tải lại mã có báo cáo mới.
  - B. Tách BCTC sang lượt riêng khoảng 06:00. Bắt được báo cáo công bố trong đêm, nhưng gần lượt 09:05 hơn, phải tách khỏi lượt daily của SSI và thêm trigger n8n; nếu chỉ dời Gen 6 thì lượt 23:30 có kỳ mới ở SSI mà Gen 6 chưa có, nên Gen 6 tạm bỏ BCTC mã đó và lệch parity. Không chọn.
  - C. Chốt chặn cho A: hạn chót trong bước BCTC.
- **Quyết định (A kèm C):**
  1. Lịch n8n giữ nguyên (daily 23:30, weekly Chủ nhật 07:15).
  2. `refresh_fundamental_cache(max_minutes=…)` / CLI `--max-minutes`: hết hạn thì không bắt đầu mã mới; mã chưa tới lượt giữ BCTC cũ với trạng thái `deferred_deadline`, lượt daily sau sẽ bắt lại (chữ ký cũ ≠ chữ ký mới). Mã đang chạy được làm xong, nên vượt tối đa vài phút.
  3. Workflow Gen 6: daily `--check-updates --max-minutes 200`; weekly full `--max-minutes 190` (sau bước thử 3 mã); bước cắt cứng `timeout-minutes: 210`, trong giới hạn 240 phút của job. Lượt daily vì vậy kết thúc muộn nhất khoảng 04:05 ICT và vẫn tính điểm, công bố.
  4. `fundamental-status.json` ghi `max_minutes`, `elapsed_minutes`, `deadline_reached`, `counts.deferred_deadline`; bước raw giữ các trường này trong `native_refresh`.
- **Rủi ro:** lượt nào chạm hạn thì các mã có kỳ BCTC mới nhưng bị hoãn sẽ tạm thiếu BCTC ở Gen 6 (đúng như khi lệch kỳ, `gen6_native_bctc_period_mismatch`) tới lượt daily sau. SSI không bị ảnh hưởng vì SSI tự tính BCTC từ raw.

## ADR-022 — Gen 6 tự tính insider/depth_wall theo định nghĩa production; cổng 10 phiên 0 lệch trước khi bỏ Gen 6 (2026-12-22)
- **Trạng thái:** ACCEPTED. Owner chọn "a và b" sau khi xem báo cáo độ đầy đủ và mức đồng bộ ngày 22/12. Giống ADR-017, không có shadow: mục đích là để hai engine so được với nhau trên bản chạy thật.
- **Bằng chứng (release daily `20261221T163159Z-29439aa2`, trước khi sửa):**
  - Tính theo cùng định nghĩa (bản legacy của SSI so với Gen 6), cả 17 tín hiệu, điểm và khuyến nghị khớp 100% trên cả 3 profile.
  - Trên bản chạy thật chỉ 15/17 tín hiệu khớp: insider khớp 20/100 mã, depth_wall khớp 15/100. Khuyến nghị khớp 93 (v4.17), 94 (v4.18) và 97 (v4.19) mã; điểm lệch trung vị 1,06, lớn nhất 8,19.
  - Nguồn lệch insider:
    - 27 mã có giao dịch trong cửa sổ 90 ngày, nhưng Gen 6 đếm cả lịch sử nên ra số khác.
    - 24 mã chỉ có giao dịch cũ: SSI chấm 0, Gen 6 vẫn đếm.
    - 28 mã đã xác nhận rỗng: SSI chấm 0, Gen 6 bỏ trống.
  - Nguồn lệch depth_wall: Gen 6 có 0/100 mã vì mẫu số cũ không có số liệu cùng ngày (ADR-020), trong khi SSI chấm được 85 mã nhờ tape.
- **Phương án đã cân nhắc:**
  - A. Lấy kết quả so cùng định nghĩa làm cổng, đếm 10 phiên 0 lệch. Không tốn công, nhưng hai định nghĩa mới không có bản thứ hai kiểm chéo.
  - B. Gen 6 tự tính hai định nghĩa mới. Có kiểm chéo độc lập và bản chạy thật cũng so được, nhưng tốn công cho phần code sẽ bỏ.
  - C. Tắt Gen 6 ngay. Gọn nhất, nhưng chưa có phiên nào 0 lệch và forward chưa đủ 30 phiên.
- **Quyết định (A và B):**
  1. **Gen 6 tự tính (B).** `scripts/vnstock6_signal_definitions.py` là code riêng, không import SSI. Gen 6 đọc cùng envelope raw `insider_deal` và `trade_tape` mà SSI đọc. Chỉ khi một dòng thị trường lấy từ raw release, Gen 6 mới:
     - chấm `s_insider` theo cửa sổ 90 ngày (xác nhận rỗng hoặc không có giao dịch trong cửa sổ = 0, lỗi hoặc không rõ = trống);
     - chấm `s_depth_wall` theo tape (đủ phiên, hoặc thiếu nhưng phần thiếu được đếm chính xác và phủ ≥ 50%, ≥ 30 lệnh). Tape không chấm được thì dùng tường cũ.
     Dòng Gen 6 ghi `signal_definition_version = gen6-signal-defs-2` và `signal_definitions` dùng đúng tên định nghĩa của SSI (hợp đồng dữ liệu, không phải import code). Dòng Gen 6 tự thu (native) vẫn khai báo định nghĩa cũ `gen6-signal-defs-1`.
  2. **View legacy của Gen 6:** `legacy_signals`, `score_trade_legacy`, `score_hold_legacy`, `decision_legacy`, `confidence_legacy`, `n_supergroups_aligned_legacy`, `legacy_contract` (ADR-022). Cùng bộ trường như SSI.
  3. **Parity** (`validate_gen6_ssi_parity.py`, `/api/dashboard-parity`):
     - Hai engine khai báo cùng định nghĩa: so bản chạy thật với bản chạy thật, đồng thời so legacy với legacy. So thêm bằng chứng `insider_90d_*` và `depth_tape_*`.
     - Khai báo khác nhau (dữ liệu cũ): so như ADR-018.
     - Báo cáo có `basis_mismatch_counts` tách theo từng cách so.
  4. **Cổng bỏ Gen 6 (A):** `scripts/gen6_retirement_gate.py` ghi mỗi lần đo một dòng append-only vào `output/history/vnstock6/parity/gen6-ssi-parity.jsonl`, rồi tóm tắt ra `comparison/gen6-retirement-gate.json`.
     - Một phiên được tính "sạch" khi mọi lần đo trong phiên có 0 lệch (tín hiệu, điểm, khuyến nghị, hiển thị), có so theo bản chạy thật, và lượt daily đã đo.
     - Phiên đang mở (chưa tới daily) không được tính và không cắt chuỗi.
     - Cần 10 phiên liên tiếp.
     - Cổng **chỉ báo cáo**: việc chuyển dashboard mặc định sang SSI và tắt Gen 6 vẫn do owner quyết.
  5. Sổ được ghi ngược 2 lần đo ngày 21/12 (intraday 14:45 và daily). Cả hai đều lệch và so theo cách cũ, nên chuỗi bắt đầu từ 0.
- **Kiểm chứng trước merge:**
  - **Chạy lại Gen 6 cục bộ trên release daily 21/12** (300 dòng): 17/17 tín hiệu, điểm trade và hold, khuyến nghị, độ tin cậy và số nhóm cùng chiều đều khớp SSI production 100%. 16 trường bằng chứng `insider_90d_*`/`depth_tape_*` khớp 100%. View legacy tính lại ra đúng các con số Gen 6 đã công bố.
  - **Release intraday 21/12** (`20261221T144319Z-6ce946b9`): 3.000/3.000 phép so tín hiệu và bằng chứng khớp.
  - **Parity đầu-cuối** (file dashboard Gen 6 dựng lại so với SSI 3.5.1 build cục bộ): tín hiệu, điểm và khuyến nghị lệch 0 trên cả 2 cách so × 3 profile. Còn 6 lệch hiển thị: giá vào/cắt lỗ/chốt lời của VSC (v4.17) và SAB (v4.18). Hai mã này chuyển sang BUY theo định nghĩa mới, nhưng sổ Gen 6 cũ không lưu mức giá cho mã không phải BUY. Đây là giới hạn của cách dựng lại; khi chạy thật, pipeline tự tính các mức giá này cho mọi mã BUY.
  - **Chạy thử Gen 6 trên GitHub** (`publish=false`, release daily 21/12, `vnstock_quant` thật):
    - Lần 1 ([#50944764867](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/50944764867)) dừng ở cổng chất lượng dashboard: 510 lỗi = 85 mã × 3 profile × 2. Cổng chỉ nhận bộ bằng chứng depth kiểu cũ, trong khi 85 mã giờ chấm từ tape. Đã sửa `validate_vnstock6_candidate.py`: tường chấm từ tape phải có bộ bằng chứng riêng của tape (cỡ lệnh TB > 0, lệnh khớp đầu tiên cùng phiên, có thời điểm thu, điểm tường của tape = `s_depth_wall`). Trên 300 dòng 21/12: còn 0 lỗi.
    - Lần 2 ([#50945960649](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/50945960649)) thành công. Parity: tín hiệu, điểm, khuyến nghị lệch 0 trên cả 2 cách so (production và legacy) × 3 profile; theo dõi drift PASS. Lệch hiển thị 100 mỗi profile (1 trường mỗi mã): nhãn nguồn sổ lệnh `FHSC_RAW_SESSION_CACHE` (Gen 6) so với `FHSC` (bản SSI công bố trước PR #154). Lượt SSI kế tiếp sẽ dùng nhãn mới.
- **Tác động lên Gen 6 production (release 21/12):** khuyến nghị Gen 6 đổi đúng bằng số mã đang lệch với SSI: 7 mã (v4.17), 6 (v4.18), 3 (v4.19). `SCORING_VERSION` giữ nguyên như ADR-017. Forward IC của Gen 6 tách được theo `signal_definition_version`.
- **Rủi ro:**
  - Từ khoá phân loại bán: Gen 6 có thêm chữ "bán" có dấu, SSI thì không. Dữ liệu FHSC hiện chỉ dùng `TRADE_BUY`/`TRADE_SELL`/`TRANSFER_*`/`GIFT_*`, nên hôm nay không có khác biệt. Nếu FHSC đổi nhãn, parity sẽ báo lệch; khi đó sửa SSI theo hướng thêm từ khoá.
  - Gen 6 chỉ dùng sổ lệnh "cùng phiên" (kiểm ngày của dòng và ngày lấy). SSI dùng sổ lệnh đã được bộ đọc raw giới hạn cùng phiên. Trên dữ liệu 21/12 hai cách cho cùng kết quả; nếu có ca biên, parity sẽ báo.

## ADR-023 — Lượt daily dùng sổ lệnh chụp trước giờ đóng cửa (lượt 14:25), bỏ qua lượt chạy lại buổi tối (2026-12-22)
- **Trạng thái:** ACCEPTED. Owner chọn "thực hiện all task bạn đề xuất" ngày 22/12, trong đó có phương án B ("cố định sổ của lượt 14:25"). Không chạy shadow, giống ADR-017/022.
- **Bối cảnh:** release daily không tự lấy sổ lệnh. Bộ đọc raw dùng chung (`ssi_raw_store.read_endpoint_with_fallback`, cả SSI và Gen 6 đều gọi) lấy sổ của release mới nhất trong cùng phiên. Vì vậy giờ của sổ phụ thuộc vào lịch chạy:
  - **Ngày thường** (16, 17, 18/12): sổ của lượt 14:25, chụp lúc 14:31–14:41, trong giờ khớp lệnh đóng cửa ATC.
  - **Ngày có lượt chạy lại buổi tối** (21/12, release `20261221T144319Z-6ce946b9`, thu lúc 21:43): sổ chụp lúc 15:00–15:33, sau khi đóng cửa. Sổ này chỉ còn các lệnh không khớp, không còn hiệu lực. Đây là rủi ro đã ghi ở ADR-020.
- **Phương án đã cân nhắc:**
  - A. Giữ nguyên. Không tốn công, nhưng không tái lập được: cùng một ngày sẽ ra kết quả khác nhau tùy có chạy lại hay không.
  - **B. Chỉ dùng sổ chụp trước 14:45 (chọn).** Tái lập được, không gọi thêm API. Ngày thường cho đúng kết quả như hiện tại. Đổi lại, sổ lấy trong giờ ATC chứ không phải giờ khớp lệnh liên tục.
  - C. Lượt daily tự lấy sổ sau đóng cửa. Cùng thời điểm với tape cuối phiên, nhưng sổ sau ATC đã hết hiệu lực, và phải gọi FHSC thêm 100 lần.
- **Quyết định:**
  1. Khi một release không có sổ lệnh của mã (lượt daily, hoặc lượt intraday bị thiếu mã), bộ đọc chỉ nhận sổ của release cùng phiên nếu thời điểm chụp ≤ 14:45 ICT của ngày phiên. Thời điểm chụp là `updated_at` của dòng sổ; dòng không có `updated_at` thì dùng thời điểm lấy (`fetched_at`). Sổ chụp sau 14:45 bị bỏ qua và bộ đọc tìm tiếp release cũ hơn. Không có sổ nào hợp lệ thì mã không có sổ, và tường không được chấm (`missing_order_book`). Không dùng sổ sau đóng cửa thay thế.
  2. Nhãn `resolution_policy` của sổ dùng lại đổi từ `same_session_ssi_cache` thành `same_session_open_book`. Nhãn hiển thị `FHSC_RAW_SESSION_CACHE` giữ nguyên.
  3. Sổ của chính release (lượt intraday tự lấy) không bị ảnh hưởng.
  4. Lượt weekly (Chủ nhật) vẫn tự lấy sổ của nó, nên không thuộc phạm vi ADR này.
- **Kiểm chứng (chạy lại bộ đọc trên release thật, cũ so với mới):**

  | Release daily | Bộ đọc cũ | Bộ đọc mới |
  |---|---|---|
  | 16/12 `20261216T163154Z-4e8e55cc` | lượt 14:25, sổ 14:32–14:40 | giống bộ đọc cũ |
  | 17/12 `20261217T163204Z-9199f473` | lượt 14:25, sổ 14:32–14:41 | giống bộ đọc cũ |
  | 18/12 `20261218T163206Z-c0cf85fb` | lượt 14:25, sổ 14:35–14:41 | giống bộ đọc cũ |
  | 21/12 `20261221T163159Z-29439aa2` | **chạy lại 21:43, sổ 15:00–15:33** | **lượt 14:25 (`20261221T072708Z-4aa48cfd`), sổ 14:31–14:41** |

  Test mới trong `tests/test_ssi_raw_store.py` (3 ca) không qua trên bộ đọc cũ và qua trên bộ đọc mới.
- **Tác động:**
  - SSI và Gen 6 đọc cùng một hàm, nên parity không đổi.
  - Lịch sử không chấm lại. Quy tắc áp dụng từ lượt daily 22/12.
  - Ngày thường không đổi kết quả (3/3 ngày kiểm). Chỉ ngày có lượt chạy lại sau đóng cửa mới đổi.
- **Rủi ro:** nếu lượt 14:25 trễ quá 14:45 mà không có lượt nào khác trong phiên, lượt daily sẽ không có sổ, và tường bị loại khỏi điểm thay vì dùng sổ sau đóng cửa. Dashboard sẽ hiện lý do `missing_order_book`.

## ADR-024 — Nâng Gen 6 lên vnstock 6.0.4, vnstock-oapi 0.1.5, vnstock_quant 1.3.0 (2026-12-22 13:20 ICT)
- **Trạng thái:** ACCEPTED. Owner yêu cầu "update vnstock luôn" ngày 22/12, không chờ cổng 10 phiên sạch. Không chạy shadow vì kết quả đo bên dưới không đổi.
- **Bối cảnh:** Gen 6 đang ghim `vnstock==6.0.0`, `vnstock-oapi==0.1.1`, `vnstock_quant==1.0.0`. Trên kho vnstocks.com (đọc ngày 22/12) bản mới nhất là `vnstock` 6.0.4, `vnstock-oapi` 0.1.5, `vnstock_quant` 1.3.0. Bản 1.0.0 tự in cảnh báo "Đã có bản vnstock_quant mới". Rủi ro chính: bản mới đổi giá trị chỉ báo của Gen 6, làm lệch so với SSI và làm hỏng cổng 10 phiên (ADR-022).
- **Phương án đã cân nhắc:**
  - A. Chờ cổng 10 phiên sạch (sớm nhất khoảng 06/01/2027) rồi mới nâng. Giữ cổng sạch tuyệt đối, nhưng chạy bản cũ thêm 2 tuần, trái yêu cầu của owner.
  - **B. Đo bản cũ và bản mới trên cùng dữ liệu, chỉ nâng nếu kết quả không đổi (chọn).** Nhanh, có bằng chứng. Nếu có lệch thì dừng lại và báo owner.
  - C. Nâng thẳng, không đo. Nhanh nhất, nhưng không biết chỉ báo có đổi hay không.
- **Đo trên GitHub Actions** (máy phiên này không tới được vnstocks.com):
  - Script mới `scripts/diag_vnstock_upgrade.py` dựng hai môi trường riêng: bản ghim cũ và bản mới nhất. Hai môi trường cùng `pandas` 3.1.2 và `numpy` 2.4.6, nên chỉ có các gói vnstock khác nhau. Script tính:
    - (1) chỉ báo kỹ thuật Gen 6 trên OHLC đã lưu;
    - (2) 6 tỷ số BCTC bằng `vnstock_quant.fa` trên BCTC FHSC của release `20261222T042653Z-d278f2c9`;
    - (3) hàm làm mới BCTC hằng ngày, tải BCTC trực tiếp từ FHSC qua vnstock.

  | Phép đo (run) | Phạm vi | Kết quả |
  |---|---|---|
  | Chỉ báo kỹ thuật (50980002402) | 128 mã × 8 chỉ báo: EMA20/50/200, RSI14, ATR14, OBV, ADX14, Supertrend | lệch 0, không mã nào phải dùng phép tính dự phòng |
  | Tỷ số BCTC trên dữ liệu đã lưu (50980002402) | 97 mã × 6 tỷ số; chữ ký BCTC | lệch 0; chữ ký đổi 0/97 |
  | BCTC tải trực tiếp, lần 1 (50980002402) | 5 mã | VCB lỗi `VNSTOCK_SOURCE_NETWORK` ở bản mới; 4 mã còn lại lệch 0 |
  | BCTC tải trực tiếp, lần 2, có thử lại (50982978375) | 14 mã × 12 trường (6 tỷ số, điểm cơ bản, tăng trưởng, dòng tiền) | lệch 0. Lỗi mạng ở lần thử đầu xảy ra ở **cả hai bản** (bản cũ: BVH, HPG; bản mới: SSI) và hết sau một lần thử lại, nên lỗi VCB là lỗi mạng tạm thời, không do bản mới |
  | Unit test Gen 6 trên bản mới | 61 test (raw adapter, pipeline, quant) | đều qua |
  | Gen 6 chạy thử, không publish (50980005535), release 11:25 | 99 mã × 3 profile | ứng viên `PASS_DEGRADED`, cảnh báo giống production. Parity với SSI: lệch 0 tín hiệu, điểm, khuyến nghị và giá trị hiển thị, trên cả hai cách so |

- **Một điểm khác duy nhất:** chữ ký BCTC tải trực tiếp của ACB đổi (1/14). Nguyên nhân: ở lần tải đầu, bản 6.0.0 không lấy được taxonomy từ vnstocks.com (`VNSTOCK_TAXONOMY_UNAVAILABLE`). Thư viện khi đó dùng taxonomy VAS rút gọn, chỉ có dòng cấp 1. Số dòng ACB vì vậy giảm: bảng cân đối 1.876 thay vì 5.226, lưu chuyển tiền tệ 469 thay vì 3.283, kết quả kinh doanh 1.072 thay vì 1.608. Hiện tượng này xảy ra ở bản 6.0.0 trong cả 2 lần đo, và không xảy ra ở bản 6.0.4. Tỷ số vẫn giống nhau, vì các tỷ số chỉ dùng dòng cấp 1.
- **Quyết định:**
  1. Ghim `vnstock==6.0.4`, `vnstock-oapi==0.1.5` và `vnstock_quant==1.3.0` trong mọi workflow Gen 6. Đổi cache key thành `vnstock-gen6-6.0.4-oapi0.1.5-quant1.3.0-…` để môi trường được dựng lại. `debug.yml` giữ bản preview riêng.
  2. Nhãn phiên bản trong output (`calculation_version`, `version` của `technical_indicators` và `fa`) là nhãn của code Gen 6, không phải bản thư viện. Giữ nguyên, để cache BCTC và bộ kiểm ứng viên không bị coi là dữ liệu mới.
  3. Thêm workflow `vnstock6_upgrade_probe.yml` (chỉ chạy tay, chỉ đọc) cho các lần nâng sau. Bản ghim được đọc thẳng từ `gen6_e2e_production.yml`, nên chỉ cần sửa ở một chỗ.
- **Tác động:**
  - Điểm, tín hiệu và khuyến nghị không đổi trên dữ liệu đo, nên cổng 10 phiên (ADR-022) giữ nguyên quy tắc. Mỗi phiên vẫn được đo như cũ.
  - Lần chạy đầu với cache key mới mất thêm khoảng 5 phút để cài môi trường.
  - Lần làm mới BCTC đầu tiên có thể thấy chữ ký đổi ở các mã từng bị lấy bằng taxonomy rút gọn. Khi đó hệ thống tính lại, nhưng giá trị không đổi.
  - SSI không dùng vnstock, nên không bị ảnh hưởng.
- **Rủi ro:** lỗi mạng FHSC tạm thời vẫn có ở cả hai bản. Lượt làm mới BCTC giữ giá trị cũ khi lỗi, và `gen6_failed_bctc_retry.yml` chạy lại các mã lỗi.

## ADR-025 — Đưa lại vào điểm các phần bản v4 cũ có dùng; thêm định giá và số tuyệt đối BCTC để hiển thị (2026-12-22)
- **Trạng thái:** ACCEPTED. Owner yêu cầu ngày 22/12: "đối chiếu cách scoring cũ xem có dùng để tính ko (4.3, 4.17, 4.19), nếu có thì đưa vào luôn". Không chạy shadow, theo chỉ đạo trước đó của owner ("không shadow đưa vào production").
- **Bối cảnh:** kiểm kê ở audit §12 cho thấy SSI và Gen 6 đã có dữ liệu cho một số chỉ báo nhưng chưa chấm. Đối chiếu từng chỉ báo với scorer cũ:
  - `steps/v2f_step_scoring_v4.py`: v4.3 tại `99c3ed4`, v4.17 tại `695371f`, v4.18 tại HEAD;
  - v4.19-shadow: `config/scoring/v4.19-shadow.json` và `scripts/materialize_shadow_scoring.py`;
  - các hàm dùng chung: `utils/v2f_registry.py`, `utils/ff_intraday.py`, `utils/of_buy_pressure.py`, `steps/v2f_step_snapshot.py`.

  | Chỉ báo | Bản cũ dùng thế nào | Phiên bản | Quyết định |
  |---|---|---|---|
  | Khối ngoại tăng/giảm tốc (`ff_trend`, `ff_acceleration`) | ±5 cộng vào `ff_score` trước khi quy về thang ±6 | v4.3 đến v4.19 | **Đưa vào** |
  | `vol_ratio_h` (khối lượng phiên so với TB20) | 5 bậc: >2 thì +3; >1,5 thì +1; <0,5 thì −3; <0,7 thì −1. Chỉ vào nhóm Sức bật của điểm HOLD (span 3) | v4.3 đến v4.19 | **Đưa vào** |
  | Cờ khối ngoại gom/xả trong phiên | ±3, điểm cộng TRADE | v4.3, v4.17, v4.18. v4.19 không có | **Đưa vào** (profile có extras) |
  | Áp lực mua theo số lệnh khớp | ±4, điểm cộng TRADE | v4.3, v4.17, v4.18. v4.19 không có | **Đưa vào** (profile có extras) |
  | Chốt chặn extras | Điểm cộng (đồng thuận, cờ khối ngoại, áp lực mua) không được tạo ra BUY hay STRONG BUY khi điểm lõi chưa đủ ngưỡng | v4.7 trở đi (v4.17, v4.18) | **Đưa vào** |
  | P/E, P/B trong `fund_core` | Bậc P/E và P/B cùng ROE, D/E, thay cho bộ 6 tỷ số hiện tại | v4.3 đến v4.19 | **Chưa đổi, chờ owner chọn** (xem bên dưới) |
  | Định giá thị trường (P/E, P/B của VNINDEX theo phân vị 5 năm) trong `context` | Nhân với trạng thái thị trường | v4.3 đến v4.19 | Không làm: SSI/FHSC không có dữ liệu; chỉ ảnh hưởng HOLD 5% |
  | RSI, MACD, Stochastic, OBV, CMF, MFI, EMA cắt, ADTV, room ngoại, vốn hóa, EPS | Không chấm (registry v3 bỏ từ 04/07/2026, hoặc không bao giờ có) | — | Chỉ hiển thị |

- **Định nghĩa đưa vào.** Hai engine dùng cùng định nghĩa, mỗi engine tự viết code riêng.
  1. `ff_net` = bậc khối ngoại 5/20 phiên như cũ, cộng thêm 5 khi xu hướng và gia tốc cùng dương, trừ 5 khi cùng âm. Kẹp trong ±15 rồi quy về thang ±6.
     - Xu hướng: hệ số góc bình phương tối thiểu của giá trị ròng theo ngày, tính trên 20 phiên.
     - Gia tốc: trung bình 5 phiên trừ trung bình 20 phiên.
     - Cả hai tính bằng tỷ đồng, làm tròn 2 chữ số. Cần ít nhất 5 phiên.
  2. `vol_ratio_h`: 5 bậc như cũ. Nhóm Sức bật của HOLD:
     - profile có extras: (`dist_52w` + `trend_st` + `vol_ratio_h`) / 11;
     - v4.19: (`dist_52w` + `vol_ratio_h`) / 7.

     Điểm TRADE không đổi.
  3. Cờ khối ngoại trong phiên: +3 khi ròng ≥ 10 tỷ và ≥ 8% giá trị khớp, −3 cho chiều ngược lại. Chỉ tính khi đã qua ≥ 35% thời gian khớp lệnh liên tục:
     - thời gian khớp lệnh liên tục là 09:15–11:30 và 13:00–14:30;
     - trong giờ nghỉ trưa, tỷ lệ giữ ở 0,6.
  4. Áp lực mua: tỷ lệ lệnh mua chủ động trên băng giao dịch SSI cùng phiên, tính theo số lệnh. Từ 0,55 trở lên thì +4; từ 0,45 trở xuống thì −4. Chỉ tính khi đủ 3 điều kiện:
     - băng đủ phiên, hoặc phần thiếu được giải thích đủ (cùng quy tắc với `depth_wall`);
     - có ít nhất 50 lệnh;
     - khối lượng phiên ≥ trung bình 20 phiên.
  5. Chốt chặn, áp dụng trên điểm lõi (6 nhóm, trước mọi điểm cộng):
     - STRONG BUY khi điểm lõi < 50 thì hạ xuống BUY;
     - BUY khi điểm lõi < 25 thì hạ xuống NEUTRAL.
  6. Feed ghi rõ: `score_trade_core`, `trade_extras_points`, `ff_intra_flag_pts`, `of_bp_pts`, `of_buy_ratio`, `session_fraction`, `extras_guard`.
     - Đóng góp 6 nhóm + đồng thuận + điểm cộng = `score_trade`. Bot Zalo kiểm đúng đẳng thức này.
     - v4.19 không có extras nên ghi 0.
  7. Nhãn định nghĩa: SSI `ssi-signal-defs-4`, Gen 6 `gen6-signal-defs-3`; hai engine khai cùng tên định nghĩa (`ff_net`, `vol_ratio_h`, `trade_extras`). IC forward tách theo nhãn này (E9.9). Tên profile giữ nguyên.
- **Phần A, chỉ hiển thị, không vào điểm:**
  - vốn hóa = giá × số cổ phiếu niêm yết (`listed_share`);
  - P/E và EPS tính trên LNST công ty mẹ 4 quý gần nhất. P/E giữ dấu: công ty lỗ có P/E âm;
  - P/B và giá trị sổ sách mỗi cổ phiếu tính trên vốn chủ công ty mẹ của quý gần nhất;
  - room ngoại còn lại: lấy phiên gần nhất có số liệu, vì session-stats chỉ có số cuối ngày; feed ghi kèm ngày;
  - số tuyệt đối BCTC: doanh thu 4 quý, LNST công ty mẹ 4 quý, tổng tài sản, vốn chủ.
- **Đo trên lượt 22/12 14:25** (release `20261222T072720Z-2535f89b`, SSI dựng lại bằng code mới, so với bản đang phục vụ):

  | | v4.17 | v4.18 | v4.19 |
  |---|---|---|---|
  | Khuyến nghị đổi / 100 | 10 | 17 | 11 |
  | Chiều đổi | BUY→NEU 4, SELL→NEU 3, NEU→BUY 2, NEU→SELL 1 | BUY→NEU 7, SB→BUY 5, NEU→BUY 4, SELL→SS 1 | NEU→SELL 3, BUY→NEU 3, SB→BUY 2, BUY→SB 1, NEU→BUY 1, SELL→NEU 1 |
  | Số mã MUA (cũ → mới) | 31 → 29 | 60 → 57 | 43 → 41 |
  | Chốt chặn kích hoạt | BUY→NEU 5 | BUY→NEU 4, SB→BUY 4 | — |

  - `ff_net` đổi ở 83/100 mã.
  - Cờ khối ngoại khác 0 ở 19 mã; áp lực mua khác 0 ở 30 mã.
  - `vol_ratio_h` mới: 0 ở 61 mã, +1 ở 7, +3 ở 2, −1 ở 17, −3 ở 13.
  - Điểm HOLD đổi ở mọi mã. Mức đổi trung bình 3,75 điểm (v4.17/v4.18) và 4,27 điểm (v4.19), lớn nhất 24,35.
  - Trường mới: vốn hóa, P/E, P/B, EPS, doanh thu, LNST, tổng tài sản, vốn chủ 100/100. Room ngoại 98/100: GVR và HT1 bị SSI trả trống.
  - Đẳng thức cộng điểm đúng ở 300/300 dòng.
  - **Gen 6 trên cùng release** (chạy thử, không publish):
    - run 51025604007: Gen 6 bằng code mới qua bước kiểm (test ADR-025 chạy với vnstock thật) và bộ kiểm ứng viên. So với SSI đang phục vụ (tính bằng code cũ), khuyến nghị lệch 10/17/11 mã, đúng bằng số mã SSI tự đổi.
    - run 51026723492: SSI được dựng lại bằng cùng code nhánh, ngay trong job. Parity **PASS, 0 lệch** tín hiệu, điểm, khuyến nghị và giá trị hiển thị: 100 mã × 3 profile × 2 cách so. Bước dựng lại này đã bị gỡ khỏi workflow sau lần đo, vì job Gen 6 không được gọi code tính của SSI (hợp đồng ADR-018).
  - SSI dựng lại trên release daily 21/12 (`20261221T163159Z-29439aa2`) chạy xong cho 100 mã.
- **Câu hỏi còn mở cho owner: P/E, P/B trong `fund_core`.** Mô phỏng trên cùng lượt 14:25, số khuyến nghị đổi trên 100 mã:
  - công thức cũ (bậc P/E, P/B, ROE, D/E thay cho 6 tỷ số hiện tại): 19 / 15 / 35 mã (v4.17 / v4.18 / v4.19). Bỏ ROA, biên lợi nhuận và thanh toán hiện hành khỏi điểm;
  - lai (giữ trung bình hiện tại, thêm 2 thành phần bậc P/E, P/B): 10 / 7 / 5 mã;
  - chỉ hiển thị (đang làm): 0.
- **Tác động:**
  - Lịch sử không chấm lại; quy tắc áp dụng từ lượt merge.
  - Parity: hai engine đổi cùng lúc, cùng định nghĩa. Bộ kiểm so thêm các trường mới (`V4_RESTORED_*`) khi cả hai cùng khai `trade_extras`, nên cổng 10 phiên (ADR-022) giữ quy tắc cũ.
  - Phiên 22/12: 5 lượt intraday đo theo định nghĩa cũ, lượt daily đo theo định nghĩa mới. Phiên vẫn sạch nếu mọi lượt lệch 0.
- **Rủi ro:**
  - Cờ khối ngoại dùng giá trị ròng gồm cả thỏa thuận, chia cho giá trị khớp lệnh. Mã có giao dịch thỏa thuận lớn dễ đạt ngưỡng 8%, giống cách bản cũ tính.
  - Áp lực mua phụ thuộc băng giao dịch đủ phiên. Băng hỏng thì ra 0, không ra số sai.

## ADR-026 — P/E và P/B vào điểm Cơ bản (`fund_core`) theo phương án lai, cả SSI và Gen 6 (2026-12-22)
- **Trạng thái:** ACCEPTED. Owner chọn ngày 22/12: "ok phương án theo bạn đề xuất" (phương án lai của câu hỏi mở trong ADR-025). Không chạy shadow, theo chỉ đạo "không shadow đưa vào production".
- **Định nghĩa** (`fund_core: six_ratio_mean_plus_pe_pb_bands_v4`). Hai engine cùng định nghĩa, mỗi engine tự viết code riêng.
  - Giữ 6 thành phần tỷ số hiện tại, mỗi phần trong khoảng −1..1: ROE, ROA, biên gộp, biên ròng, thanh toán hiện hành, D/E.
  - Thêm 2 thành phần lấy bậc điểm của bản v4 cũ (`steps/v2f_step_scoring.py`), chia cho mức tối đa để về −1..1:

    | P/E (4 quý) | Điểm cũ | Thành phần | | P/B | Điểm cũ | Thành phần |
    |---|---|---|---|---|---|---|
    | 0 < P/E < 10 | +10 | 1,0 | | 0 < P/B < 1 | +5 | 1,0 |
    | < 15 | +7 | 0,7 | | ≤ 2 | +3 | 0,6 |
    | ≤ 25 | +3 | 0,3 | | ≤ 3 | 0 | 0 |
    | > 25 | −5 | −0,5 | | > 3 | −3 | −0,6 |
    | Lỗ (P/E < 0) | −5 | −0,5 | | Vốn chủ âm (P/B < 0) | −5 | −1,0 |
    | Không có hoặc = 0 | — | bỏ qua | | Không có hoặc = 0 | — | bỏ qua |

  - `fund_core` = trung bình các thành phần có số × 8, làm tròn 4 chữ số. Thiếu thành phần nào thì bỏ thành phần đó khỏi trung bình.
- **Đầu vào P/E, P/B ở mỗi engine:**
  - SSI: `pe_ttm`, `pb` có sẵn trong feed từ ADR-025 (giá SSI × số cổ phiếu niêm yết, chia LNST công ty mẹ 4 quý hoặc vốn chủ công ty mẹ quý gần nhất).
  - Gen 6 tự đọc từ cùng release raw, bằng code riêng (`vnstock6_v4_scoring.valuation_inputs`, `vnstock6_raw_adapter.reference_listed_shares`):
    - LNST công ty mẹ: cộng 4 quý báo cáo gần nhất, không yêu cầu 4 quý liền nhau (cùng quy tắc với SSI, khác `_quarterly_ttm` của Gen 6);
    - vốn chủ công ty mẹ: quý gần nhất trừ lợi ích cổ đông không kiểm soát cùng quý; ngân hàng dùng vốn chủ tổng;
    - số cổ phiếu niêm yết: danh sách mã trong release;
    - giá: giá đóng cửa mới nhất mà Gen 6 dùng chấm điểm.
  - Gen 6 tính lúc chấm điểm, không ghi vào cache BCTC. Lý do: thêm trường vào cache buộc tính lại cả 100 mã (khoảng 2 giờ) và không chạy thử được trước khi merge.
  - Khi kỳ BCTC của Gen 6 khác release (`raw_fundamental_check` khác `same_period`), Gen 6 bỏ cả P/E, P/B cùng với phần BCTC còn lại, như quy tắc cũ.
  - Gen 6 chạy riêng không có release raw (chế độ native) thì không có P/E, P/B: `fund_core` chỉ gồm 6 tỷ số.
- **Nhãn:** SSI `ssi-signal-defs-5`, tính toán 2.9.0; Gen 6 `gen6-signal-defs-4` (legacy `gen6-legacy-signal-defs-3`), tính toán 1.3.0. IC forward tách theo nhãn này (E9.9).
- **Đo trên lượt 22/12 14:25** (release `20261222T072720Z-2535f89b`). Cùng dòng chỉ báo, chấm bằng code ADR-025 (đã merge) và code ADR-026:

  | | v4.17 | v4.18 | v4.19 |
  |---|---|---|---|
  | Khuyến nghị đổi / 100 | 7 | 5 | 7 |
  | Chiều đổi | BUY→NEU 3, NEU→BUY 3, NEU→SELL 1 | BUY→SB 3, NEU→BUY 2 | BUY→SB 3, SELL→NEU 2, NEU→BUY 2 |
  | Mã đổi | BMP, GAS, OCB, TCB, VIB, VPI, VPL | EVF, GEX, SHB, TCB, TPB | CTG, HSG, NAB, PVT, TCB, TCH, VCG |
  | MUA + MUA MẠNH (cũ → mới) | 29 → 29 | 57 → 59 | 41 → 43 |
  | MUA MẠNH (cũ → mới) | 0 → 0 | 16 → 19 | 4 → 7 |
  | BÁN + BÁN MẠNH (cũ → mới) | 5 → 6 | 7 → 7 | 21 → 19 |

  - P/E và P/B có ở 100/100 mã; không mã nào có P/E hay P/B âm ở lượt này.
  - Bậc P/E: < 10 ở 51 mã, 10–15 ở 20, 15–25 ở 15, > 25 ở 14. Bậc P/B: < 1 ở 36 mã, 1–2 ở 41, 2–3 ở 12, > 3 ở 11.
  - `fund_core` tăng ở 72 mã, giảm ở 28. Giảm nhiều nhất −1,84 (MCH); tăng nhiều nhất +4,40 (EVF), sau đó OCB, VIB, TPB, BID.
  - Dịch chuyển `score_trade` trung bình: +1,80 / +1,67 / +2,42 điểm; khoảng −7,4 đến +12,5.
  - Mô phỏng trước khi code (tính trên code trước ADR-025) ra 10 / 7 / 5. Số đo lại trên code ADR-025 là 7 / 5 / 7.
  - **Gen 6 trên cùng release** (run 51032502452, chạy thử, không publish):
    - bước kiểm chạy 85 test với vnstock thật, gồm `tests.test_fund_core_valuation`: OK; bộ kiểm ứng viên `PASS_DEGRADED` (mức thường lệ: tự doanh trễ, turnover ước tính), 300/300 dòng có điểm cơ bản;
    - SSI dựng lại trong job bằng cùng code nhánh ra v4.19 MUA 43 / BÁN 19, đúng số đo cục bộ ở trên;
    - parity **PASS, 0 lệch** tín hiệu, điểm, khuyến nghị và giá trị hiển thị (gồm 6 trường định giá): 100 mã × 3 profile × 2 cách so. Bước dựng lại SSI trong job chỉ dùng cho lần đo này và đã gỡ trước khi mở PR (hợp đồng ADR-018).
- **Rủi ro:**
  - Ngân hàng tăng điểm nhiều nhất: P/E, P/B thấp, trong khi 6 tỷ số cũ cho ngân hàng điểm âm (D/E cao, ROA thấp). Bản v4 cũ cũng chấm P/E, P/B như vậy.
  - P/E dùng giá trong phiên: lượt intraday và lượt daily của cùng ngày có thể khác bậc khi giá nằm sát ngưỡng.
- **Tác động:**
  - Lịch sử không chấm lại; áp dụng từ lượt merge.
  - Parity: bộ kiểm so thêm `listed_shares`, `market_cap_bil`, `pe_ttm`, `pb`, `net_profit_ttm`, `equity_parent_latest` khi cả hai engine khai `fund_core` lai.
  - Dashboard: mục "Định giá & BCTC" ghi "P/E, P/B vào điểm Cơ bản" khi định nghĩa của dòng nói vậy (đọc từ `signal_definitions`, không hardcode).
  - Bot Zalo (`CGhTm7NrZfXcIAPB`): dòng CƠ BẢN và chú thích phần BCTC đọc `signal_definitions.fund_core` của dòng; chạy thử có ghim dữ liệu (execution 5458) đúng; publish bản `ab52001d`.

## ADR-027 — Giữ bậc chấm hiện tại cho tín hiệu giá và điểm đồng thuận; không khôi phục bậc v4 cũ (2026-12-22)

- **Bối cảnh:** mục 13.2 của audit liệt kê phần bản v4 cũ chấm khác hiện tại. Đọc lại code cũ (`steps/v2f_step_scoring_v3.py`, bộ hàm v4 dùng chung; `utils/v2f_registry.py`; `steps/v2f_step_scoring_v4.py`) thấy mục này thiếu 5 dòng và ghi ngược 1 dòng:
  - `willr_mr`: bản cũ 7 bậc (≤ −90 → +6, ≤ −80 → +4, ≤ −60 → +2, ≥ −10 → −6, ≥ −20 → −4, ≥ −40 → −2); hiện tại 3 bậc (≤ −80 → +6, ≥ −20 → −6);
  - `bb_mr`: bản cũ 5 bậc (< 0,1 → +5, < 0,2 → +3, > 0,9 → −5, > 0,8 → −3); hiện tại 3 bậc (≤ 0,2 → +5, ≥ 0,8 → −5);
  - `overext_ema`: bản cũ 7 bậc theo % cách EMA200 (±3 / ±2 / ±1 ở ngưỡng 15 / 8 / 3%); hiện tại liên tục (−% ÷ 10 × 3, chặn ±3);
  - `rs_reversal`: bản cũ theo tỷ số (1 + lợi suất mã) ÷ (1 + lợi suất VNINDEX) 20 phiên, ±4 ngoài 0,7 / 1,3 và ±2 ngoài 0,9 / 1,1; hiện tại liên tục theo hiệu số (−hiệu ÷ 10 × 4);
  - `dist_52w`: bản cũ theo % cách đỉnh 52 tuần (> −2% → +4, > −8% → +2); hiện tại theo vị trí trong biên 52 tuần (≥ 0,8 → +4, ≥ 0,65 → +2);
  - `of_phasefix`: registry cũ chỉ chấm ở TRADE; SSI và Gen 6 hiện chấm ở cả TRADE và HOLD. Bản trước của mục 13.2 ghi ngược.
- **Bằng chứng** (`scripts/diag_v4_band_ic.py`, chỉ đọc, chạy lại được). Đo trên hai giai đoạn độc lập:
  - sổ cái v4.18 production cũ 17/09–10/11/2026 (3.900 mã-ngày; lợi suất từ `v2f_outcomes_v4`);
  - sổ cái SSI `ssi-v4.18-independent` 13/11–22/12/2026 (2.600 mã-ngày; lợi suất gắn bằng chính `attach_outcomes` của SSI trên release hiện hành).
  - Hai bên chạy đúng code thật, không chép tay: bản cũ là `FN_TABLE` của `steps/v2f_step_scoring_v3.py`; bản hiện tại là `independent_signals` của SSI, đọc giá trị chỉ báo thô lưu trong sổ cái. Trên sổ cái cũ, hàm cũ chạy lại ra đúng điểm production đã lưu ở 16.800/16.800 dòng.
  - Hai phần không có hàm cũ để gọi nên dựng lại từ mã nguồn cũ: bậc tăng trưởng v2.3 (`steps/v2f_step_scoring.py`, rồi gọi `sc_growth` thật); neo cơ bản của `deep_dd` trên dòng SSI (SSI không có `finance_score_fund`, dùng `fund_core` quy đổi sang thang ±18).
  - IC là trung bình theo ngày của tương quan hạng giữa tín hiệu và lợi suất 5 phiên sau; mỗi mã lấy snapshot cuối ngày; bỏ ngày có dưới 30 mã.

  | Tín hiệu | Sổ cái cũ (26 ngày): bậc cũ / hiện tại | Sổ cái SSI (13 ngày): bậc cũ / hiện tại | Đọc |
  |---|---|---|---|
  | `willr_mr` | −0,158 / −0,152 | +0,027 / +0,026 | Ngang ở cả hai giai đoạn |
  | `bb_mr` | −0,076 / −0,070 | +0,021 / +0,019 | Ngang |
  | `overext_ema` | −0,006 / −0,004 | +0,028 / +0,028 | Ngang |
  | `rs_reversal` | −0,093 / −0,064 | +0,062 / +0,059 | Ngang |
  | `deep_dd` | −0,009 / −0,027 | +0,024 / +0,060 | Ngang; giai đoạn SSI hiện tại nhỉnh hơn |
  | `dist_52w` | +0,000 / −0,023 | +0,049 / +0,067 | Hơn kém ngược chiều giữa hai giai đoạn |
  | Nhóm Hồi quy giá (5 tín hiệu) | −0,097 / −0,090 | +0,032 / +0,049 | Ngang |
  | `growth_core` | Không đo được (sổ cái cũ không lưu số thô) | +0,011 / +0,017 | Ngang |
  | Điểm đồng thuận ±5 | −0,060 / +0,018 (29 ngày) | +0,081 / +0,043 (19–20 ngày) | Hơn kém ngược chiều giữa hai giai đoạn |
  | `of_phasefix` ở HOLD, 20 phiên | — / +0,032 (19 ngày) | Chưa có lợi suất 20 phiên | Không phân biệt được với 0 |

  - Sai số chuẩn 0,02–0,06. Chênh lớn nhất là điểm đồng thuận trên sổ cái cũ (khoảng 2 sai số chuẩn, hiện tại tốt hơn), nhưng giai đoạn SSI lại nghiêng về bản cũ. Ở 3 và 10 phiên, kết luận không đổi.
- **Tác động nếu khôi phục** (mô phỏng trên lượt 22/12 14:25, release `20261222T072720Z-2535f89b`: 6 tín hiệu giá theo bậc cũ, đồng thuận kiểu cũ, bỏ `of_phasefix` khỏi HOLD):

  | | v4.17 | v4.18 | v4.19 |
  |---|---|---|---|
  | Khuyến nghị đổi / 100 | 10 | 29 | 3 |
  | MUA + MUA MẠNH (cũ → mới) | 29 → 24 | 59 → 47 | 43 → 42 |
  | MUA MẠNH (cũ → mới) | 0 → 0 | 19 → 7 | 7 → 5 |
  | Dịch chuyển `score_trade` trung bình | −3,5 | −5,0 | −0,9 |

- **Quyết định:** giữ định nghĩa hiện tại; SSI và Gen 6 đang dùng chung các định nghĩa này. Khôi phục sẽ đổi gần 1/3 khuyến nghị v4.18 mà bậc cũ không thắng ở tín hiệu nào trên cả hai giai đoạn; điểm đồng thuận hơn kém ngược chiều giữa hai giai đoạn nên không có cơ sở đổi.
- **Tăng trưởng (`growth_core`):** trên sổ cái SSI, bậc cũ và hàm liên tục ngang nhau. Thêm một lý do chưa áp bậc cũ: SSI không có doanh thu YoY cho 32 mã tài chính (ngân hàng 18, chứng khoán 12, bảo hiểm nhân thọ 1, tài chính cá nhân 1), trong khi bản cũ có (lấy tổng thu nhập hoạt động hoặc thu nhập lãi thuần). Áp bậc cũ khi thiếu doanh thu sẽ cắt điểm tăng trưởng tối đa của nhóm này từ 5 xuống 2. Giữ hàm liên tục (trung bình các phần có số).
- **Định giá VNINDEX trong `context`:** vẫn không làm được (SSI/FHSC không cung cấp); chỉ ảnh hưởng HOLD 5%.
- **Quan sát (không đổi gì):** IC đổi dấu theo giai đoạn. Nhóm Hồi quy giá: −0,09 ở 09–11/2026, +0,05 ở 11–12/2026. `score_trade` v4.18: −0,076 (sai số chuẩn 0,039, 29 ngày) rồi +0,059 (0,044, 20 ngày). Chưa có cơ sở đổi trọng số; lịch kiểm IC theo nhãn định nghĩa (E9.9, 29/12) đo tiếp trên dữ liệu SSI.
- **Giới hạn:** mỗi giai đoạn 13–29 ngày; sai số chuẩn lớn so với chênh lệch. Kết luận "ngang" chỉ đúng cho hai mẫu này.
- **Tác động:** không đổi điểm, nhãn định nghĩa, code chấm, dashboard hay bot. Thêm `scripts/diag_v4_band_ic.py`; sửa mục 13.2 của `docs/INDICATOR_AUDIT_20261221.md`.

## ADR-028 — IC forward của SSI và Gen 6 tính lại từ sổ cái của từng engine; Gen 6 đo lợi suất đóng cửa–đóng cửa (2026-12-22)

- **Bối cảnh** (owner yêu cầu "update IC" ngày 22/12; kiểm trên dữ liệu thật):
  - Trang `/ic` (Gen 6, nguồn mặc định) đọc Supabase `v4_ic_metrics`. Bảng này dừng ở 10/11/2026 và chỉ có 6 version cũ (v2.3, v4.1, v4.8, v4.17, v4.18, v4.19-shadow); không có v6.4.x. Mục D của danh sách pending ghi "không trang nào hiển thị `v4_*`" là sai với trang này.
  - `output/serving/vnstock6/current/ic.json` rỗng: bước serving Gen 6 chép IC của serving v4 cũ (10/11) rồi lọc theo version v6, nên còn 0 dòng.
  - Trang `/ssi/ic` chỉ có Pearson gộp của điểm tổng và IC theo nhóm định nghĩa (E9.9); 4 mục báo "chưa có": IC theo factor, theo chỉ báo, theo ngành, IC biên.
  - **Lỗi lợi suất Gen 6:** `evaluate()` chia giá đóng cửa trong `output/ohlc` (đã điều chỉnh lại sau sự kiện quyền) cho giá snapshot lúc phát tín hiệu (chưa điều chỉnh). Trên 2.600 dòng cuối ngày của v6.4.18, 86 dòng (3,3%) có giá gốc lệch hơn 3% so với giá đóng cửa cùng ngày trong chuỗi nến, tập trung ở 7 mã có sự kiện quyền: SJS +56,6%, VPX +45,0%, BID +18,0%, SIP +10,0%, MSB +8,0%, VHC +6,5%, VNM +3,7%. Sổ outcome có 4.301 giá trị lợi suất ghi khác nhau giữa hai lần đánh giá cùng một dự báo; 1.955 lệch hơn 1 điểm %. Ví dụ BID (dự báo `v6.1-availability`, tín hiệu 11/11, giá 32,45; giá đóng cửa cùng ngày trên chuỗi nến hiện tại 27,51): lợi suất 3 phiên −2,47% ở lần đánh giá 27/11, −17,32% ở lần 21/12. SSI không bị lỗi này vì `attach_outcomes` lấy gốc là giá đóng cửa ngày tín hiệu trong cùng release.
- **Quyết định:**
  1. Thêm `scripts/forward_ic_snapshot.py` (chỉ thư viện chuẩn). Giữ nguyên phương pháp của evaluator chính thức: mỗi mã lấy dòng cuối ngày; Spearman trong từng ngày (≥ 5 mã); trung bình theo ngày, chỉ công bố khi có ≥ 3 ngày đã có kết quả. Tính cho điểm tổng và 6 nhóm nhân tố, 17 chỉ báo, từng ngành; IC biên (hồi quy đa biến đã khử trung bình theo ngày) chuyển từ `analyze_marginal_ic.py` sang thư viện chuẩn để SSI không cần numpy. Module không mở file; mỗi engine tự đưa sổ cái của mình vào.
  2. SSI: `ssi_independent_pipeline.build` ghi thêm các bảng này vào `output/serving/ssi/current/ic.json` (giữ `versions`, `cohorts`), horizon 3/5/10, từ chính các dòng SSI. Module mới nằm trong ranh giới SSI (`validate_ssi_standalone`).
  3. Gen 6: `materialize_vnstock6_serving.py` tính từ `output/history/vnstock6/{predictions,outcomes}` và ngành trong `output/vnstock6/fundamental-factors.json` (dữ liệu tham chiếu của Gen 6). Bỏ việc chép IC v4 cũ.
  4. Gen 6 `evaluate()`: gốc lợi suất là giá đóng cửa ngày tín hiệu trên cùng chuỗi nến, như SSI. Cả 42.334 dự báo Gen 6 đều có nến ngày tín hiệu, nên không mất dòng nào. Lượt Gen 6 kế tiếp ghi lại giá trị đúng vào file outcome tháng hiện hành (ghi đè theo `pred_id`). File 2026-11 giữ bản cũ; bộ đọc lấy dòng sau cùng, tức bản đúng.
  5. Web: `/ic` (Gen 6) đọc file IC của Gen 6; version chính lấy từ `primary_version` do pipeline ghi, không hardcode. Supabase `v4_*` chỉ còn là đường dự phòng, có ghi chú khi phải dùng. `/ssi/ic` hiện cùng các bảng. Hai trang dùng chung `web/components/ic-snapshot-view.tsx`; web không tính IC.
- **Kiểm chứng tương đương** (sổ cái Gen 6 v6.4.18, cùng đầu vào):
  - IC theo nhân tố: khớp tuyệt đối với `export_ic_to_supabase.compute_ic_rows` (chênh 0, cùng n);
  - IC theo ngành: 144 dòng, khớp tuyệt đối với `export_ic_industry_to_supabase.compute_rows`;
  - IC biên: hệ số, t-stat và R² khớp bản numpy;
  - IC đơn biến trong bảng biên chênh tối đa 0,202. Lý do: bản numpy xếp hạng các giá trị bằng nhau theo thứ tự ngẫu nhiên, còn bản mới dùng hạng trung bình như `_spearman` chính thức. Tín hiệu chấm theo bậc nên có rất nhiều giá trị bằng nhau.
- **Số liệu chạy thử** (dữ liệu tới 22/12, trước lượt daily tối 22/12; IC 5 phiên, số ngày trong ngoặc):

  | | SSI v4.18 | Gen 6 v6.4.18 (lợi suất cũ → đã sửa) |
  |---|---|---|
  | Điểm tổng, 3 phiên | +0,036 (22) | +0,038 → +0,040 (23) |
  | Điểm tổng, 5 phiên | +0,059 (20) | +0,060 → +0,058 (21) |
  | Điểm tổng, 10 phiên | +0,131 (15) | +0,151 → +0,157 (16) |
  | Cơ bản, 5 phiên | +0,044 (20) | +0,075 → +0,092 (21) |
  | Tăng trưởng, 5 phiên | +0,083 (17) | +0,047 → +0,065 (21) |
  | Hồi quy giá, 5 phiên | +0,012 (20) | +0,023 → +0,017 (21) |

  - Sửa lợi suất làm IC 3 phiên của điểm tổng v6.4.19-shadow tăng từ +0,030 lên +0,050, của v6.4.17 từ +0,031 lên +0,046.
  - SSI và Gen 6 v4.18 cho IC điểm tổng 5 phiên gần như bằng nhau (+0,059 và +0,058).
- **Giới hạn:** mỗi version mới có 15–23 ngày có kết quả; sai số chuẩn khoảng 0,03–0,04 (ADR-027). IC theo ngành có nhiều ô dưới 30 quan sát; trang ghi rõ chỉ để tham khảo. Đây là đo forward, không phải backtest. Không đổi trọng số hay ngưỡng.
- **Tác động:** không đổi điểm, quyết định hay nhãn định nghĩa. Sổ outcome Gen 6 được ghi lại cho các dự báo bị ảnh hưởng, nên trang Mua/Phân tích của Gen 6 (expectancy, kết quả) cũng dùng lợi suất đúng. Từ lượt daily 22/12 23:30, SSI và Gen 6 ghi IC mới ở mỗi lượt.

## ADR-029 — Doanh thu YoY cho nhóm tài chính ở SSI và Gen 6; mốc −10/−25 của SSI theo v4 cũ (2026-12-22)

- **Bối cảnh** (owner: "đề xuất hướng tối ưu nhất cho toàn bộ và triển khai"; làm theo phương án Claude đề xuất):
  - Điểm Tăng trưởng = trung bình hai phần (doanh thu YoY, LNST YoY), mỗi phần giới hạn ở ±25%, nhân 5.
  - SSI đang bỏ doanh thu YoY của nhóm tài chính (`ssi_normalization.py`), vì đường vnstock của Gen 6 không có chuỗi doanh thu tương đương. Hệ quả: 32 mã (ngân hàng 18, chứng khoán 12, bảo hiểm nhân thọ 1, tài chính cá nhân 1) chỉ được chấm bằng LNST. Lượt daily Gen 6 22/12 cũng báo `single_input_growth_symbols` = 32.
  - Bản v4 cũ (`steps/step_finance_scan.py`, `_REVENUE_IDS`) lấy dòng doanh thu theo ngành trước: doanh thu thuần bảo hiểm, tổng thu nhập hoạt động, thu nhập lãi thuần, rồi mới đến doanh thu thuần.
  - FHSC đã trả dòng này trong cùng BCTC: ngân hàng `tongthunhaphoatdong`, chứng khoán `doanhthuhoatdong`. Cả hai đã nằm trong ánh xạ `IS_NET_REVENUE`. Ví dụ VCB quý 3/2026: 25.431 tỷ, so với 18.052 tỷ cùng kỳ, tức +40,9%.
  - Mốc quyết định: SSI xếp đúng −10 vào SELL và đúng −25 vào STRONG SELL (`<=`). Bản v4 cũ (`điểm >= mốc`) và Gen 6 xếp −10 vào NEUTRAL, −25 vào SELL. Sổ SSI (6.200 dòng) chưa có dòng nào đúng −10 hay −25, nên chưa từng gây lệch; sửa để không lệch về sau.
- **Quyết định:**
  1. SSI tính doanh thu YoY cho mọi ngành (bỏ ngoại lệ nhóm tài chính).
  2. Gen 6 tự đọc dòng doanh thu từ BCTC FHSC của chính release dùng chung, bằng code của mình (`statement_revenue_growth`: quý gần nhất so với cùng quý năm trước, cần đủ 5 quý), rồi tính lại `growth` cho nhóm tài chính. Nhánh này chỉ chạy khi kỳ BCTC hai bên khớp (`same_period`), như P/E, P/B ở ADR-026.
  3. Hai engine khai cùng `growth_core = revenue_profit_yoy_mean_all_sectors_v4`. Nhãn mới: `ssi-signal-defs-6`, `gen6-signal-defs-5`, legacy `gen6-legacy-signal-defs-4`; calculation 2.10.0 (SSI) và 1.4.0 (Gen 6). Khi cả hai khai định nghĩa này, parity so thêm `growth_revenue_yoy` và `growth_profit_yoy`.
  4. SSI `_decision`: mỗi mốc thuộc nhóm phía trên (dùng `<` cho SELL và STRONG SELL), giống v4 cũ và Gen 6.
  5. Đưa thẳng vào production, không chạy shadow, như ADR-025/026 (owner đã chọn "không shadow"). Chu kỳ này có 2 thay đổi; thay đổi mốc chưa ảnh hưởng dòng nào trong lịch sử.
- **Đo tác động** (release daily `20261222T114711Z-6086b1c3`; SSI chấm lại bằng code mới, so với bản đã publish):

  | Version | Mã đổi điểm | Điểm tăng trung bình | Khuyến nghị đổi |
  |---|---|---|---|
  | v4.17 | 24 | +1,76 | 3: BSI SELL→NEUTRAL, OCB NEUTRAL→BUY, VCB NEUTRAL→BUY |
  | v4.18 | 24 | +1,64 | 5: BSI STRONG SELL→SELL, FTS NEUTRAL→BUY, MSB SELL→STRONG SELL, STB NEUTRAL→BUY, VCB BUY→STRONG BUY |
  | v4.19-shadow | 24 | +3,66 | 6: ACB NEUTRAL→BUY, BSI SELL→NEUTRAL, DSE STRONG SELL→SELL, FTS SELL→NEUTRAL, STB STRONG SELL→SELL, VPX STRONG SELL→SELL |

  - Cả 24 mã đổi điểm đều thuộc nhóm tài chính; 8 mã tài chính còn lại không đổi điểm. v4.19-shadow đổi nhiều nhất vì trọng số Tăng trưởng 0,35 (v4.18: 0,10).
  - Ví dụ STB: doanh thu +17,2%, LNST −53,6%. Điểm Tăng trưởng đổi từ −1,00 (chỉ có LNST) thành −0,16. Điểm tổng v4.19-shadow đổi từ −43,93 lên −13,03.
- **Gen 6 chạy thử** (run 51063334678; `publish=false`; cùng release; SSI dựng lại bằng cùng code trong bước tạm, bước này đã xóa trước khi mở PR):
  - 95 test đạt; candidate `PASS_DEGRADED`, giống lượt production cùng release;
  - `single_input_growth_symbols` giảm từ 32 xuống 0;
  - parity trên định nghĩa production: 3 version × 100 mã, 0 lệch điểm, 0 lệch khuyến nghị, 0 lệch tín hiệu, 0 lệch giá trị hiển thị (đã gồm hai trường YoY mới).
- **Giới hạn:** với ngân hàng và công ty chứng khoán, "doanh thu" là tổng thu nhập hoạt động, khác doanh thu bán hàng của doanh nghiệp sản xuất; cách này theo đúng bản v4 cũ. Mã có dưới 5 quý BCTC vẫn chỉ được chấm bằng LNST.
- **Tác động:** đổi điểm Tăng trưởng của nhóm tài chính và nhãn định nghĩa ở cả hai engine. Dashboard và bot hiển thị doanh thu YoY từ chính dòng dữ liệu, nên không cần sửa giao diện. Theo ADR-022, cổng bỏ Gen 6 vẫn đếm phiên sạch khi hai engine cùng định nghĩa.

## ADR-030 — Biến động riêng thấp chạy thử song song ở SSI; chưa đưa vào điểm thật (2026-12-22)

- **Bối cảnh** (owner: "review các chỉ báo đã có nhưng chưa dùng, chưa có nhưng có thể tính và đề xuất đưa vào scoring phù hợp"; làm theo phương án Claude đề xuất):
  - Rà toàn bộ trường trong feed SSI (161 trường bằng chứng) và các chỉ báo tính được từ dữ liệu đã thu. Đo IC bằng hai nguồn:
    - sổ forward SSI: 26 phiên, dòng cuối mỗi ngày, Spearman theo ngày;
    - backtest 2 năm giá SSI: 496 phiên, 100 mã. Theo nguyên tắc 5, backtest chỉ là giả thuyết.
  - Bằng chứng chi tiết ở audit §16. Chỉ một ứng viên qua cả ba lớp kiểm: biến động riêng 60 phiên.
    - Đây là mức dao động mỗi phiên của riêng mã sau khi trừ phần đi theo VNINDEX.
    - Mã ít biến động riêng tăng tốt hơn mã biến động mạnh: IC5 2 năm −0,067 (t −3,54); đúng chiều ở 3/4 nửa năm đủ dữ liệu (2025H1 bằng 0).
    - Gần như không trùng với nhóm Hồi phục đang có điểm (tương quan hạng −0,04).
    - Cộng thử ±4 vào điểm trade làm IC forward tăng ở mọi version:
      - sổ SSI: v4.18 IC5 từ 0,049 lên 0,062;
      - sổ v4 cũ tháng 7–11/2026: v4.18 từ −0,113 lên −0,091.
  - Lý do chưa đưa thẳng vào điểm thật:
    1. Ứng viên được chọn ra từ khoảng 25 chỉ báo trên cùng một tập mã, nên có rủi ro chọn trúng do may.
    2. Hiệu ứng chỉ còn một nửa khi so trong cùng ngành (IC5 −0,028, t −1,71).
    3. Sổ forward SSI mới có 14–21 ngày.
    4. ADR-029 vừa đổi điểm thật hôm nay; nguyên tắc 4 là mỗi chu kỳ một thay đổi.
    5. Đổi điểm thật ở riêng SSI sẽ làm parity với Gen 6 lệch và đặt lại cổng bỏ Gen 6 (đang 1/10).
- **Quyết định:**
  1. SSI tính `idio_vol_60` cho mọi mã (calculation 2.11.0, `ssi-raw-features-3.7.0`), kèm `beta_60`, `idio_vol_pairs`, `idio_vol_as_of`. Cách tính:
     - chỉ dùng 60 phiên đã đóng cửa trước ngày tín hiệu, nên mọi lượt trong một phiên ra cùng số;
     - hồi quy lợi suất mã theo lợi suất VNINDEX; lấy độ lệch chuẩn phần dư, đơn vị %/phiên;
     - cần ít nhất 40 cặp; bỏ cặp nào giá đổi quá 50% trong một phiên (lỗi đơn vị hoặc sự kiện doanh nghiệp).
  2. Điểm thử `score_trade_lowvol`:
     - ≤ 1,5%/phiên được +4; > 2,0% bị −4; ở giữa 0;
     - cộng vào điểm lõi, nên chốt chặn extras coi đây là điểm lõi;
     - ghi kèm `decision_lowvol`, `low_vol_points`, `_lowvol_delta` và `shadow_contract` (`production_effect: false`).
     - Mốc 1,5/2,0 là số tròn gần mốc chia ba của 2 năm (1,42/1,95). IC theo bậc gần như không đổi khi dời mốc (t từ 3,3 đến 4,1 ở 4 cách chia).
     - ±4 bằng cờ áp lực mua đang có. Mức này làm đổi 8–11/100 khuyến nghị thử ở lượt 22/12.
  3. `score_trade`, `decision`, tín hiệu, nhân tố, nhãn định nghĩa và parity với Gen 6 giữ nguyên.
     - Chạy lại release `20261222T143200Z-062ea9c3` bằng code mới: 300/300 dòng giữ nguyên điểm và khuyến nghị.
     - Gen 6 không cần sửa.
  4. `ic.json` của SSI có thêm mục `shadow`: IC của điểm thật và điểm thử trên cùng mã cùng ngày, số ngày điểm thử tốt hơn, và IC của chính `idio_vol_60`. Trang `/ssi/ic` hiện mục này; chi tiết từng mã hiện dòng "Chạy thử, chưa tính vào điểm".
  5. **Điều kiện đưa vào điểm thật** (một chu kỳ riêng, nhãn định nghĩa mới), đọc trên sổ forward SSI kể từ lượt đầu có trường mới. Cả năm điều kiện:
     - ở v4.17 và v4.18, có ít nhất 30 ngày có kết quả D+5;
     - IC5 của điểm thử cao hơn điểm thật ít nhất 0,005;
     - điểm thử tốt hơn ở ít nhất 55% số ngày;
     - IC5 của `idio_vol_60` âm;
     - nếu Gen 6 còn chạy, Gen 6 phải có cùng định nghĩa trước khi đưa vào.

     Sớm nhất khoảng đầu tháng 2/2027. Nếu không đạt, bỏ điểm thử và giữ trường làm bằng chứng.
- **Giới hạn:**
  - Một nửa hiệu ứng đến từ ngành: mã ít biến động thường là ngân hàng và tiện ích.
  - Hiệu ứng có thể đảo chiều trong pha thị trường tăng mạnh, khi mã biến động cao dẫn sóng: 2025H1 không có hiệu ứng.
- **Tác động:**
  - Không đổi điểm và khuyến nghị đang dùng; không đổi cổng bỏ Gen 6.
  - Dashboard thêm một bảng ở `/ssi/ic` và một dòng trong chi tiết mã.
  - Phát hiện kèm theo: nhóm Hồi phục (trọng số 0,50 ở v4.18) gần như không dự báo được, cả forward (IC5 +0,007, 21 ngày) lẫn 2 năm (−0,011, t −0,39). Ghi nhận để xét ở một chu kỳ sau, chưa sửa (E9.26).

## ADR-031 — Cảnh báo khi pipeline lỗi, thu tape thành 2 ca, lưu trữ workflow bỏ hoang (2026-12-23)

- **Bối cảnh** (owner: "ok làm 1,2" sau bản review repo 23/12; nhóm 1 là các việc nhanh):
  - n8n chỉ kích hoạt pipeline: mỗi lượt gọi xong trong khoảng 1–2 giây (45/47 lượt thành công từ 15/12), nên n8n báo thành công không có nghĩa pipeline chạy xong. Không workflow production nào có bước báo lỗi. Từ 16/12 đến 22/12, Gen 6 lỗi khoảng 11 trong khoảng 50 lượt mà không ai được báo.
  - Job thu tape 22/12 chạy 345,3 phút. Workflow tự đặt giới hạn 355 phút; GitHub giới hạn mỗi job 6 giờ ([GitHub docs](https://docs.github.com/en/actions/reference/limits)). Tape chỉ được commit một lần lúc 14:50, nên job hỏng buổi chiều làm mất cả tape buổi sáng.
  - 33 file workflow; 14 file không chạy lần nào trong 30 ngày (API GitHub Actions, đọc 23/12).
- **Quyết định:**
  1. `pipeline_failure_alert.yml` (`workflow_run: completed`) theo dõi 5 workflow production: unified, SSI e2e, Gen 6 e2e, trade tape, Pages Zalo.
     - Lượt trên `main` lỗi (`failure`, `timed_out`, `startup_failure`): mở một issue `[Pipeline lỗi] <file> (<cadence>)`, nhãn `pipeline-failure`, có @mention owner. Nếu issue cùng tên đang mở thì chỉ thêm comment, không mở issue trùng.
     - Lượt thành công kế tiếp của cùng workflow và cùng cadence: comment rồi đóng issue. Intraday và daily tách riêng vì lỗi khác nhau (Gen 6 16–22/12: intraday native 2/21, daily 4/14).
     - Chỉ dùng `GITHUB_TOKEN` với quyền `issues: write`; checkout thưa (chỉ file script) để mỗi lượt chạy vài giây. Không đọc hay in secret.
  2. Thu tape thành 2 ca (`ssi_trade_tape.yml` gọi `ssi_trade_tape_leg.yml` hai lần). Lịch n8n và input giữ nguyên.
     - Ca sáng dừng lúc `split_at_ict` (mặc định 11:35, sau khi phiên sáng đóng 11:30), ghi trạng thái để nối tiếp (`--interim`, `final: false`) rồi commit.
     - Ca chiều checkout đầu nhánh, đọc tiếp `state.json` của ca sáng và ghi bản chốt phiên (`final: true`). Một ngày vẫn chỉ có một sổ tape và một bản chốt.
     - Mỗi ca bị giới hạn 290 phút thu và 300 phút cho cả job. Lịch chuẩn: ca sáng khoảng 150 phút, ca chiều khoảng 195 phút.
     - Ca chiều chạy cả khi ca sáng lỗi. Khi đó nó vào muộn và luật đủ dữ liệu chặt sẵn có đánh dấu các mã bị thiếu.
     - Lượt chạy tay chỉ trong buổi sáng (giờ dừng trước giờ tách) là một ca duy nhất và có bản chốt.
     - Mốc chụp snapshot 09:22/10:22/11:22 thuộc ca sáng; 13:22/14:22 thuộc ca chiều. `select_tape` không đổi: bản trạng thái giữa phiên (`final: false`) không bao giờ được chọn làm bản chốt.
  3. Chuyển 13 workflow không chạy trong 30 ngày, không được n8n đang bật hay test nào gọi tới, sang `.github/workflows-archive/` (README ghi ngày chạy cuối và cách khôi phục). Giữ `vnstock6_upgrade_probe.yml` vì có lịch kiểm 06/01/2027.
  4. Bật chặn mật khẩu đã bị lộ của Supabase (advisor `auth_leaked_password_protection`): **không làm được trên gói hiện tại.** Tổ chức Supabase đang ở gói Free, trong khi tài liệu Supabase ghi tính năng này "available on the Pro Plan and above" ([Supabase docs](https://supabase.com/docs/guides/auth/password-security)). App đăng nhập bằng email và mật khẩu (`signInWithPassword`). Việc owner có thể làm trên gói Free: tăng độ dài tối thiểu và yêu cầu đủ loại ký tự trong Auth → Providers → Email. Thiết lập này áp dụng cho mọi app dùng chung project.
- **Kiểm chứng:**
  - 11 test cảnh báo, 7 test mới cho tape (ca, nối tiếp, chặn input lạ), actionlint sạch.
  - Chạy thử cảnh báo ở chế độ chỉ đọc trên repo thật: lượt tape 22/12 giả định lỗi → `open` issue `ssi_trade_tape.yml`.
  - Chạy thử 2 ca trên nhánh trước giờ giao dịch 23/12 (ghi ở PR).
- **Tác động:** không đổi điểm, khuyến nghị, nguồn dữ liệu hay lịch n8n. Owner nhận thông báo GitHub khi workflow production lỗi.

## ADR-032 — Sổ danh mục giấy: làm theo khuyến nghị có thắng thị trường sau phí không (2026-12-23)

- **Bối cảnh:**
  - IC chỉ đo điểm có xếp đúng thứ tự lợi suất hay không, chưa đo làm theo khuyến nghị có lời sau phí không.
  - Bản review 23/12, trên sổ SSI với dòng cuối mỗi ngày, cho thấy lời D+5 của rổ BUY so với trung bình cả rổ mã là −0,24% (v4.17, feed Zalo), +0,075% (v4.18) và −0,42% (v4.19-shadow, mặc định dashboard SSI).
  - Một lần mua rồi bán tốn khoảng 0,3–0,4%:
    - phí môi giới 0,10–0,15% mỗi chiều ([KIS](https://kisvn.vn/en/san-pham-dich-vu/dich-vu-chung-khoan/chung-khoan-co-so/transaction-fee), [Vietcap](https://www.vietcap.com.vn/en/user-guides/service-fees));
    - thuế 0,1% khi bán ([Vietstock](https://en.vietstock.vn/2025/08/short-term-traders-highlight-risk-from-securities-tax-change-37-619275.htm)).
  - Lợi suất D+5 tính mỗi ngày nên các ngày liền nhau trùng 4/5 dữ liệu; 21 ngày chỉ là khoảng 4 khoảng độc lập. Research khuyên đặt ngưỡng chặt:
    - Harvey, Liu & Zhu (2016): khi thử nhiều nhân tố, cần t > 3 ([NBER](https://nber.org/papers/w20592));
    - McLean & Pontiff (2016): lợi thế giảm 26% ngoài mẫu ([RePEc](https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32)).
- **Quyết định:** `scripts/paper_portfolio.py` (chỉ đọc, không mở file, không tính lại điểm) ghi mục `paper_portfolio` vào `ic.json` của SSI ở mỗi lượt chạy. Trang `/ssi/ic` hiện bảng tương ứng.
  - Dòng dữ liệu: `daily_last`, theo luật IC chính thức. Một ngày được tính khi ít nhất 20 mã đã có kết quả `ret_{h}d`. Kỳ hạn D+3, D+5, D+10.
  - Rổ: `buy` (mọi BUY/STRONG BUY, chia đều tiền) và `top_quintile` (20% điểm `score_trade` cao nhất, chỉ để so sánh cách chọn theo thứ hạng điểm). So với trung bình chia đều của mọi mã được chấm hôm đó.
  - Cách tính phí: mỗi ngày mở một phần vốn giữ h phiên, thay phần mở h ngày trước. Phí của phần đó = tỷ lệ mã phải đổi (một chiều) × chi phí một lần mua rồi bán.
    - Chi phí một lần mua rồi bán lấy từ `config/paper_portfolio.json`: 0,15% phí mỗi chiều + 0,1% thuế = 0,40%.
    - Ở những ngày đầu, khi phần cũ nằm ngoài mẫu, tính đổi toàn bộ rổ.
  - Lời ròng = lời của rổ − lời trung bình − phí. Thêm t Newey–West với h−1 độ trễ, tỷ lệ ngày thắng và số khoảng độc lập (số ngày chia h).
  - Dưới 20 khoảng độc lập (D+5 cần khoảng 100 phiên), dòng ghi `insufficient` và dashboard hiện "Chưa đủ": số chỉ để theo dõi, không dùng để kết luận.
- **Số đầu tiên** (sổ SSI 13/11–22/12, chạy local trên release `20261222T163220Z-9e7a4d1d`; mọi dòng đều "chưa đủ mẫu"):

  | Version | Rổ BUY D+5: lời gộp / phí / lời ròng | t | 20% điểm cao nhất D+5 lời ròng |
  |---|---|---|---|
  | v4.17 | −0,24% / 0,30% / −0,54% | −2,0 | −0,33% |
  | v4.18 | +0,08% / 0,22% / −0,14% | −0,8 | +0,14% |
  | v4.19-shadow | −0,42% / 0,19% / −0,61% | −6,2 | −0,62% |

  Lời gộp khớp số của bản review (−0,238 / +0,075 / −0,424).
- **Không làm trong ADR này:** không đổi version mặc định, ngưỡng BUY hay trọng số (mỗi chu kỳ một thay đổi, forward trước backtest). Cách chọn theo thứ hạng chỉ là cột tham chiếu.
- **Tác động:** `ic.json` của SSI có thêm mục `paper_portfolio`; `/ssi/ic` có thêm một bảng. Điểm, khuyến nghị và IC chính thức giữ nguyên.

## ADR-033 — Tab Phân tích: kết quả TP/SL, MFE/MAE và tương quan chỉ báo do Python tính cho cả hai engine (2026-12-23)

- **Bối cảnh** (kiểm 10 tab dashboard ngày 23/12, bản build production local ghim commit `a7d78234a`, Playwright 1280 px và 390 px):
  - Hôm nay, Lịch sử, IC, Mua của cả hai engine đều đồng bộ: cùng lượt 11:25, cùng release `20261223T042703Z-4d2b9d57`, `/api/dashboard-parity` 0 lệch.
  - Tab Phân tích của cả hai engine trống: "Đã đủ outcome 0", thanh TP/SL toàn "chờ", MFE/MAE "—", tương quan "0 chỉ báo".
  - Nguyên nhân Gen 6:
    1. Sổ outcome Gen 6 (`vnstock6_native_pipeline.evaluate`) chỉ có `ret_1/3/5/10d`, thiếu `t0_close`, `mfe_pct`, `mae_pct`, nên 1.746/1.746 dòng có `std_outcome` rỗng.
    2. Lượt intraday đọc số "cũ" từ `output/serving/current`, nhưng workflow Gen 6 không commit thư mục này. Mỗi lượt intraday vì vậy xoá tương quan và độ bền mà lượt daily vừa tính. Ví dụ: commit daily `24bc23ab4` có 112 tương quan và 60–66 dòng độ bền; lượt intraday sau đó còn 0 và 0.
    3. Bảng kỳ vọng lợi suất và IC theo ngành ở tab Mua luôn rỗng vì dòng outcome không có `decision`.
  - Nguyên nhân SSI: tab Phân tích được dựng bằng TS từ `history` với mọi outcome null và tương quan rỗng; Lịch sử bỏ `regime`.
- **Quyết định:**
  - Module trung lập `scripts/signal_outcome_analysis.py`. Hai engine gọi chung module này, nhưng mỗi engine dùng dòng và chuỗi giá của mình:
    - SSI dùng nến của raw release hiện tại (`load_release_ohlc`, đúng nến mà `attach_outcomes` dùng). Tính 0 dòng Gen 6.
    - Gen 6 dùng `output/ohlc/{mã}.json`, đúng nến mà `evaluate` của Gen 6 dùng.
  - Chọn dòng: `daily_last` theo luật IC chính thức, nên tab Phân tích và tab IC đếm cùng một tập tín hiệu. Bản v4 cũ lấy BUY muộn nhất trong ngày; khác biệt này có chủ ý.
  - Định nghĩa giữ nguyên bản v4 (migration `0034`, `v2f_step_eval_predictions.py`):
    - giá gốc = giá đóng cửa ngày tín hiệu trên chuỗi nến của engine;
    - chuẩn +6% / −4% và +3% / −3% trong 16 ngày lịch sau ngày tín hiệu; cùng một nến chạm cả hai thì tính SL;
    - MFE/MAE trên 10 phiên đầu; chỉ chốt khi đủ 10 phiên;
    - kết quả theo mức riêng (tp2 / tp1 / sl / open) từ entry, tp1, tp2, stop của chính tín hiệu;
    - tương quan cần n ≥ 30, tách theo chất lượng hoặc trạng thái thị trường cần n ≥ 20.
  - Biến dùng cho tương quan: 6 nhân tố lệnh trade, 6 nhân tố nắm giữ, 17 tín hiệu `s_*`, 4 biến cấp dòng và các chỉ báo không phụ thuộc mức giá. Bỏ mức giá tuyệt đối (EMA, Bollinger, Supertrend, ATR, đỉnh/đáy 52 tuần, giá sổ lệnh, VN-Index), số cổ phiếu và số tiền tuyệt đối. Chạy thử, các biến này chiếm đầu danh sách SSI với tương quan +0,43 chỉ vì phân biệt mã giá cao với mã giá thấp.
  - Đầu ra:
    - SSI: `output/serving/ssi/current/analysis/{version}.json`. Kỳ vọng lợi suất trong `buy` thêm MFE/MAE; Lịch sử có thêm `regime`.
    - Gen 6: `output/serving/vnstock6/current/analysis/{version}.json`; `buy.expectancy` và `buy.industryIC` (ngành lấy từ dữ liệu cơ bản của Gen 6) được điền. Tín hiệu BUY có thêm ngành để nhóm theo ngành.
    - Lượt intraday Gen 6 tính lại độ bền BUY từ sổ dự báo gần đây (cửa sổ 21 ngày nằm trong 2 tháng gần nhất), không còn đọc thư mục không được commit.
  - Web chỉ đọc file do Python tính (golden rule 3). Nếu một deployment cũ chưa có file, SSI quay về cách hiển thị lợi suất như trước.
- **Số đầu tiên** (chạy local trên release `20261223T042703Z-4d2b9d57`, chuẩn +6% / −4%):

  | Engine · version | Tín hiệu BUY (ngày) | Đã đủ outcome | TP | SL | Chưa chạm |
  |---|---|---|---|---|---|
  | SSI v4.19-shadow | 820 | 332 | 37 | 175 | 120 |
  | SSI v4.18 | 1.335 | 813 | 119 | 490 | 204 |
  | SSI v4.17 | 483 | 222 | 29 | 119 | 74 |
  | Gen 6 v6.4.19-shadow | 1.218 | 775 | 87 | 474 | 214 |
  | Gen 6 v6.4.18 | 1.466 | 976 | 137 | 580 | 259 |
  | Gen 6 v6.4.17 | 903 | 649 | 97 | 373 | 179 |

  - Đối chiếu SSI: lợi suất 1/3/5/10 phiên khớp `attach_outcomes` ở 2.950/2.950 phép so (v4.18); 63 chênh `t0_close` chỉ do làm tròn 4 chữ số.
  - Thời gian chạy thêm: khoảng 4 giây ở SSI, khoảng 11 giây ở Gen 6.
- **Không làm trong ADR này:** không đổi điểm, khuyến nghị, IC chính thức hay version mặc định. Tương quan trên tab Phân tích chỉ là gợi ý mô tả; IC chính thức vẫn ở tab Chất lượng.

## ADR-034 — Không tự deploy Vercel cho nhánh `claude/**` để giữ dưới hạn mức Hobby 100 lượt/ngày (2026-12-23)

- **Bối cảnh:** lúc 14:43 ICT ngày 23/12, Vercel chặn mọi deployment mới với lý do "Deployment rate limited — retry in 24 hours". Đếm 24 giờ trước đó (22/12 07:50Z → 23/12 07:43Z) có đúng **100 deployment**, tức trần gói Hobby:
  - theo nhánh: main 49; `claude/epic-cray-x15vma` 42; `claude/busy-bohr-tnzggz` 9;
  - theo trạng thái: 40 READY, 60 CANCELED. Các bản CANCELED là commit không đụng `web/` hay `output/serving`, bị `ignoreCommand` huỷ, nhưng vẫn bị tính vào hạn mức;
  - hậu quả: commit Gen 6 lượt 14:25 (`data: publish Gen6 vnstock intraday … 20261223T0727…`) không lên production. Production dừng ở commit SSI 14:25, nên `/api/dashboard-parity` báo FAIL `input_observation_mismatch` (Gen 6 13:35, SSI 14:25) cho cả 3 profile.
- **Quyết định:** `web/vercel.json` thêm `git.deploymentEnabled: {"claude/**": false}`.
  - Push lên nhánh `claude/**` không còn tạo deployment preview; main vẫn deploy như cũ.
  - Việc kiểm build ở PR do workflow "Web quality gate" (`web_ci.yml`) đảm nhận: lint, typecheck và `next build` trên mọi PR đụng `web/`. Kiểm giao diện vẫn làm bằng bản build local ghim commit, rồi kiểm production sau merge.
  - Ước lượng: bớt khoảng 51/100 lượt/ngày theo số 24 giờ trên. Main còn khoảng 49 lượt/ngày, dưới trần.
- **Đo sau khi bị chặn (23/12):**
  - Push sau cấu hình mới (`2835644b1`, nhánh `claude/epic-cray-x15vma`) không tạo deployment nào.
  - Hạn mức không nhả theo kiểu "24 giờ trượt, chỉ đếm bản đã tạo". Lúc 07:55Z (merge PR #181) và 08:16Z (tạo deployment production qua API) Vercel vẫn trả 402 `api-deployments-free-per-day`, `retryAfter` 86.400 giây. Theo cách đếm trên, lúc đó chỉ còn 100 rồi 97 bản trong 24 giờ.
  - Chưa phân biệt được hai khả năng: lượt bị chặn cũng bị đếm, hay khoá cứng 24 giờ (đến khoảng 07:43Z ngày 24/12). Không gọi thử dồn dập; chỉ thử lại theo lịch.
  - Production đứng ở commit `a57ac31c0`: SSI 14:25 có, Gen 6 13:35, parity FAIL `input_observation_mismatch`. Khi được deploy lại: deploy commit `2bb194f48` (đã gồm Gen 6 14:25 và PR #181), hoặc commit main mới nhất có đụng `web/` hay `output/serving`.
  - Kết quả: hạn mức nhả trong khoảng 08:16Z–08:52Z. Lúc 08:52Z commit `3c62e278d` (ADR-035) đã tạo được deployment nhưng bị huỷ vì không đụng `web/`, nên slot đầu bị một bản CANCELED dùng mất, đúng rủi ro nêu trên. 10:44Z tạo deployment production `2bb194f48` qua API: READY lúc 10:47Z; `/api/dashboard-parity` PASS ở cả 3 profile (cùng lượt 14:25, release `20261223T072706Z-65224474`, 0 lệch); 0 lỗi runtime trong 1 giờ.
- **Chưa làm (để ngỏ):** commit dữ liệu trên main không đụng `web/` hay `output/serving` (tape, raw release, ảnh Zalo) vẫn tạo bản CANCELED, khoảng 26 lượt/ngày. Muốn bớt thêm phải sửa workflow pipeline (gộp commit hoặc đổi nhánh dữ liệu), cần owner duyệt. **Owner quyết 23/12: không nâng gói Pro**, giữ Hobby (100 lượt/ngày); production chờ Vercel nhả hạn mức.

## ADR-035 — Nền tính toán riêng của SSI: spec, đáp án mẫu đóng băng và thư viện chuẩn Python (2026-12-23)

- **Bối cảnh:**
  - Gen 6 sẽ bị bỏ; Gen 6 tính chỉ báo, đặc tính, rủi ro, tỷ số tài chính bằng `vnstock_quant`. Tài khoản tài trợ
    (Silver) hết hạn **21/03/2027**; sau đó có thể không chạy được gói nữa.
  - SSI cần tự tính và **tự kiểm** được các con số này mà không cần vnstock.
  - Giấy phép `vnstock_quant` ("Custom (Personal Use)") cấm sao chép, sửa, phân phối lại phần mềm và cấm dịch ngược.
- **Quyết định (phương án C, owner duyệt 23/12):**
  1. **Spec** viết bằng lời của dự án (`foundation/quant/spec/`), dẫn chuẩn công khai (TA-Lib, bài báo gốc, CFA,
     chuẩn mực kế toán VN). Không chép code, cấu hình hay văn bản tài liệu của nhà cung cấp.
  2. **Golden**: chạy API công khai của gói trên **đúng dữ liệu SSI** trong CI, đóng băng đầu vào và đáp án vào
     `foundation/quant/golden/vnstock_quant-1.3.0/` (manifest ghi sha256). Không dịch ngược lõi biên dịch.
  3. **Thư viện** `scripts/ssi_quant/` chỉ dùng thư viện chuẩn Python, nằm trong danh sách runtime SSI
     (`validate_ssi_standalone.py` chặn import vnstock). Map trường FHSC do SSI tự viết (`fhsc_fields.py`).
  4. **Test so khớp** `tests/test_ssi_quant_parity.py` chạy offline trong `source_boundary_ci` (Python 3.11). Mỗi khác
     biệt còn lại được liệt kê kèm nguyên nhân và **đếm chính xác**; test báo lỗi nếu khác biệt mới xuất hiện hoặc
     khác biệt cũ biến mất.
  5. Khi bản tham chiếu lệch vì **không đọc được** một dòng dữ liệu SSI, SSI giữ định nghĩa đúng ý nghĩa kinh tế (và
     đúng với mô tả công bố của chính bản tham chiếu), test kiểm phần số học bằng cách bỏ các dòng đó khỏi đầu vào.
  6. Kết quả không được phụ thuộc phiên bản Python: xếp hạng trên giá trị tính ra dùng dung sai `1e−12`;
     `features` cộng bằng `math.fsum`.
  7. Workflow chụp golden và hai workflow dò danh mục **chỉ chạy tay** (`workflow_dispatch`); job chụp tự bỏ qua trên
     `main` và chỉ commit `foundation/quant/golden/**` vào nhánh được chọn. Sửa script hay map trường không còn
     tự kích hoạt chụp lại.
- **Kết quả** (golden chụp 23/12 07:33 UTC trên release `20261223T062701Z-42d04f5e`; 0 lỗi chụp):

  | Nhóm | Khớp | Khác biệt đã biết |
  |---|---|---|
  | TA 106 chỉ báo, 125 biến thể × 9 mã × 756 phiên | 124/125 biến thể mọi điểm | `bbwp` 1 điểm ở VNM, 1 ở BVH (xếp hạng hòa) |
  | Hành vi giá 6 | 6/6 | — |
  | Features 43 cột (trừ `hurst_rs`) + profile | 42/43 cột; profile 2.949/2.952 ô | MWG phiên +6,790% (198 điểm); VHM hòa thật (1 ô); `hurst_rs` chưa khớp |
  | Risk 33 + phụ × 9 mã × 2 khung | mọi điểm | — |
  | FA 114 tỷ số × 100 mã × 8 biến thể (226.134 điểm) | 100/114 tỷ số mọi điểm với đầu vào đủ; số học 222.466 điểm | dòng không đọc được (tiền gửi có kỳ hạn, liên kết, NHNN/liên ngân hàng), thuế, số dư đầu năm |
  | Điều chỉnh giá | 1.184/1.184 ô | — |

  - Phát hiện phụ: `ttm` quý 4 phải đọc số năm; trị tuyệt đối áp lên tổng 4 quý (không phải từng quý); ngày định giá
    hồ sơ `vn` = cuối kỳ kế tiếp + 14 ngày; DSO dùng phải thu thương mại ngắn hạn (FHSC không tách phải thu dài hạn thương mại).
  - Bản tham chiếu chỉ dùng số cổ phiếu từ một ngày riêng cho từng mã, không suy ra được từ đầu vào; test đọc ngày
    đó từ đáp án (`Book.shares_since`).
- **Không làm trong ADR này:**
  - Không đổi điểm, khuyến nghị, IC chính thức hay version. Code chấm điểm SSI (`ssi_raw_features.py`) vẫn khởi tạo
    EMA bằng giá đầu và `TR_0 = H − L`, khác chuẩn TA-Lib của thư viện. Muốn đổi sang định nghĩa thư viện = một thay đổi
    scorer: đo IC, shadow ≥ 30 phiên, mỗi chu kỳ một thay đổi (golden rule 4).
  - Chưa tính lại 61 mẫu nến `CDL_*`, 41 hàm danh mục, 5 hàm vi cấu trúc, `hurst_rs` (wave 2). Đáp án đã đóng băng nên
    làm được sau 21/03/2027.
  - Ghi chú: cách đọc giấy phép ở đây là của dự án, **không phải tư vấn pháp lý**.

## ADR-036 — Nền tính toán SSI đợt 2: backtest, danh mục, vi cấu trúc, 61 mẫu nến; giữ nguyên EMA/ATR của điểm (2026-12-23)

- **Bối cảnh:** ADR-035 để lại ba việc: E10.5 (rà đáp án còn thiếu trước hạn tài trợ 21/03/2027), E10.6 (đợt 2),
  E10.7 (có nên đổi EMA/ATR của điểm SSI sang định nghĩa thư viện). Owner giao làm tiếp đến khi xong (23/12).
- **E10.5 — rà đáp án còn thiếu:**
  - Mọi biến thể chỉ báo SSI và Gen 6 đang dùng đã có trong golden (Gen 6 gọi `vnstock_quant` cho EMA 20/50/200,
    RSI 14, ATR 14, OBV và 6 tỷ số FA theo quý; ADX, Supertrend là code tự viết).
  - Khoảng trống: nhóm **backtest** (17 công cụ) chưa có đáp án nào; nhóm danh mục mất giá trị của phần tử lồng
    nhau (ví dụ `black_litterman.posterior_cov`) do hàm đóng gói. Đã thêm chế độ **chụp bổ sung trên đầu vào đóng
    băng** (`inputs_source = frozen`, `golden/README.md` §4) và chụp lại `portfolio` + `backtest` lúc
    2026-12-23T10:47:51Z (run 51312742765): 47 và 51 đáp án, 0 lỗi, mọi giá trị có mặt.
  - Không chụp: biểu phí công ty chứng khoán (dữ liệu nhà cung cấp, không phải công thức), DSL chiến lược, quét
    tham số, walk-forward (SSI không dùng). Monte Carlo chỉ giữ làm tham khảo (không tái lập được bộ sinh số ngẫu nhiên).
- **E10.6 — đợt 2 (thư viện chuẩn Python, khớp golden):**

  | Phần | File | Khớp |
  |---|---|---|
  | `hurst_rs` (cửa sổ 126, 252) | `features.py` | mọi điểm; features 44/45 cột, profile 3.093/3.096 ô (3 ô khác biệt cũ) |
  | Vi cấu trúc 5 hàm | `micro.py` | 9/9 đáp án |
  | Danh mục, đo lường lợi nhuận, định giá | `portfolio.py` | 47/47 đáp án (tối ưu giải chính xác bằng tập ràng buộc hoạt động) |
  | 61 mẫu nến `CDL_*` | `cdl.py` | mọi ô, 14.318 tín hiệu; 0 lệch với TA-Lib trên 300 chuỗi giả lập và bộ mẫu hiếm |
  | Biên độ trần/sàn, Deflated Sharpe | `backtest.py` | 139/139 sự kiện; 27/27 DSR |
  | Máy chạy backtest tài khoản tiền mặt VN | `backtest.py` | 12/12 lượt (3 mã × 4 cấu hình): mọi ô giao dịch, equity, lợi suất ngày, 68 khóa tổng kết; pháp y 29/30 khóa |

  - Mẫu nến theo chuẩn TA-Lib (mã nguồn mở BSD-3): golden của bản tham chiếu bằng đúng đầu ra TA-Lib; `cdl.py`
    viết lại độc lập và kiểm bằng gói TA-Lib cài ngoài repo, không đưa mã nguồn TA-Lib vào repo.
  - Luật backtest suy ra từ đáp án (spec `backtest.md`): lệnh ở giá mở cửa phiên sau; giá mua làm tròn lên, giá bán làm
    tròn xuống bước giá; lô 100; phí 0,15% mỗi chiều, thuế bán 0,1%; tiền bán về sau 3 phiên; bán trước T+2 khớp ở giá
    đóng cửa T+2; SQN tính trên lợi suất giao dịch.
  - Khác biệt ghi nhận, không khớp: `avg_exit_efficiency_pct` (chưa tìm ra định nghĩa của bản tham chiếu; SSI dùng
    định nghĩa riêng, test bỏ qua qua `UNMATCHED`); văn bản cảnh báo đơn vị giá (SSI dùng mã riêng, test so số lượng).
    Luật chặn lệnh ở phiên khóa trần/sàn và vị thế còn mở cuối kỳ chưa có trường hợp trong golden.
  - `tests/test_ssi_quant_parity.py` 15 test, qua trên Python 3.11 và 3.13; `validate_ssi_standalone` 35 file runtime.
- **E10.7 — giữ nguyên EMA/ATR của điểm SSI (không đổi scorer).** Đo trên nến golden: ATR 14, RSI 14, EMA 20/50, MACD,
  OBV của code điểm và của thư viện lệch ≤ 7e−13 khi đủ lịch sử; EMA200 lệch tối đa 6,83e−4 giá, làm `overext_ema` lệch
  tối đa 0,0117 điểm (thang ±3, FPT 21/08/2026); EMA200 của VN-Index lệch 1,28e−6, không đổi trạng thái `close < EMA200`
  trong 120 phiên gần nhất; 2 lần đổi dấu `EMA50 > EMA200` không vào điểm. Lợi ích nhỏ hơn chi phí một chu kỳ
  shadow ≥ 30 phiên, nên đóng E10.7, không mở thay đổi scorer.
- **Không làm:** không đổi điểm, khuyến nghị, IC chính thức hay version; mọi phần đợt 2 chưa vào điểm production
  (muốn dùng: đo IC, shadow ≥ 30 phiên, một thay đổi mỗi chu kỳ).

## ADR-037 — Dashboard mặc định SSI độc lập (4.19-shadow), giữ Gen 6 để đối chiếu; không nâng Supabase Pro (2026-12-23)

- **Bối cảnh:** E9.10 (chuyển dashboard mặc định sang SSI, n8n `engine=ssi`) chờ owner sau cổng E9.7. Cổng đang 2/10:
  phiên 22/12 (7 lần đo) và 23/12 (6 lần đo) đều 0 lệch tín hiệu, điểm, quyết định và hiển thị ở cả 3 profile.
  E9.30 (chặn mật khẩu bị lộ) cần gói Pro. Owner quyết 23/12: "Chuyển sang mặc định ssi 4.19 nhưng vẫn giữ gen 6 để
  đối chiếu, ko chuyển supabase pro".
- **Quyết định:**
  1. Trang vào mặc định là `/ssi/today`: trang gốc `/`, sau đăng nhập khi không có `next`, logo, nút "Về trang tín
     hiệu" và sau đăng xuất (`web/lib/default-route.ts`). Trong SSI, profile mặc định là `ssi-v4.19-shadow-independent`,
     trùng `config/ssi_independent.json` `version`.
  2. Gen 6 giữ nguyên: n8n vẫn `engine=both`; `/today`, `/buy`, `/phan-tich`, `/history`, `/ic` vẫn là Gen 6; parity và
     cổng ADR-022 vẫn đếm. Nút chuyển engine đặt "SSI độc lập" trước "Thế hệ 6".
  3. Supabase giữ gói Free. E9.30 đóng, không bật chặn mật khẩu bị lộ. Không tự đặt thiết lập thay thế trên gói Free
     (độ dài, loại ký tự) vì áp cho mọi app trong project dùng chung; owner có thể yêu cầu sau.
  4. Vá chuyển hướng ra ngoài qua `?next=` ở `/login` và `/auth/callback`: chỉ nhận đường dẫn nội bộ một dấu "/",
     chặn `//host`, URL tuyệt đối, `@host` ghép sau origin, ký tự điều khiển, khoảng trắng và `\`.
- **Khác E9.10 gốc:** phần n8n `engine=ssi` (bỏ Gen 6 khỏi lịch chạy) không làm; chỉ xét khi cổng đủ 10/10 và owner
  quyết bỏ Gen 6.
- **Không làm:** không đổi điểm, ngưỡng, version hay IC. Ảnh Zalo vẫn đọc feed SSI V4.17. Tab IC Gen 6 vẫn đánh dấu
  `v6.4.18` là bản chính, theo `config/vnstock6.json`.
- **Còn mở:** web chọn profile SSI mặc định bằng hằng số `SSI_PRIMARY_SCORING_VERSION`
  (`web/lib/ssi-independent.ts`), cùng giá trị với config SSI. Nếu đổi config SSI thì phải đổi cả hằng số; nên chuyển
  sang đọc `primary_version` trong serving metadata SSI ở một chu kỳ sau.

## ADR-038 — `ssi_quant` thành thư viện gọi theo mã: registry, danh mục tri thức và tab "Thư viện chỉ báo" (2026-12-23)

- **Bối cảnh:** sau ADR-035/036, `scripts/ssi_quant/` có 10 module khớp golden nhưng muốn dùng một chỉ báo phải biết
  module, tên hàm, thứ tự đối số và tự dựng dữ liệu SSI. Owner yêu cầu cơ chế "cần chỉ báo nào thì gọi hoặc tra trên
  knowledge base sẵn có" (B) và một tab trên dashboard hiện tại (C), dùng lâu dài.
- **Quyết định:**
  1. **Registry** `scripts/ssi_quant/registry.py`: mỗi hàm một mã `nhóm.tên` (`ta.rsi`, `fa.RT_PRT_ROE`,
     `cdl.CDL_MORNINGSTAR`…). API `catalog()`, `describe()`, `compute()`, `compute_many()`; lỗi có mã
     (`SSI_QUANT_UNKNOWN/PARAM/INPUT/NOT_IMPLEMENTED`) và gợi ý mã gần đúng. CLI `python -m scripts.ssi_quant`
     (`list`, `describe`, `compute`, `catalog --write|--check`).
  2. **Danh mục tri thức** `foundation/quant/catalog.json` sinh từ ba nguồn, không sửa tay: code (tham số và mặc định đọc
     từ chữ ký hàm, cột đầu ra và phiên đầu có giá trị đo trên chuỗi mẫu 400 phiên cố định), spec (định nghĩa, đơn vị,
     chuẩn công khai, mức phổ biến, link mục), golden (mức khớp và nguyên nhân lệch). Không có dấu thời gian nên sinh
     lại cho ra cùng file (giống nhau trên Python 3.11 và 3.13). `tests/test_ssi_quant_catalog.py` (17 test, trong
     `source_boundary_ci`) báo lỗi khi file cũ hơn code, khi spec thiếu định nghĩa hay lệch mặc định với code, khi
     golden có đáp án không thuộc hàm nào, hoặc khi file production nào import thư viện.
  3. **Bộ nạp dữ liệu SSI** `scripts/ssi_quant/data.py` (`ssi_data(symbol, release=None, as_of=None)`): nến ngày, VN-Index
     cùng ngày, BCTC 5 endpoint, mẫu báo cáo, số cổ phiếu; mặc định release mới nhất và luôn ghi `release_id` để tái lập.
     `as_of` cắt BCTC theo ngày kết thúc kỳ (chưa mô phỏng độ trễ công bố).
  4. **Tab "Thư viện chỉ báo"** (`/thu-vien`, `/thu-vien/[id]`): chỉ đọc `catalog.json` trên nhánh `main` qua
     raw.githubusercontent (Data Cache 5 phút; `vercel.json` không build lại khi chỉ `foundation/` đổi), không tính lại
     công thức nào bằng TS. Danh sách: tìm không dấu, lọc theo nhóm, mức khớp golden, nơi dùng (Gen 6 đang gọi, có trường
     production, chưa có); bộ lọc nằm trên URL. Chi tiết: định nghĩa, cách gọi Python/CLI, tham số, cột đầu ra, đối chiếu
     golden, nơi dùng, link spec. Đường dẫn cố định cho cả hai engine (không gắn `/ssi`), toggle engine không tô khi ở tab;
     từ tab, các mục menu khác dẫn về engine mặc định (`DEFAULT_DASHBOARD_PATH`, hiện là SSI theo ADR-037).
- **Số liệu danh mục (23/12):** 434 mục so với 422 hàm của bản tham chiếu (thêm biến thể và hàm phụ trợ của SSI).
  Trạng thái: 419 đã có, 2 có một phần (`backtest.PROFILES`, `EXECUTION`), 7 chưa làm, 6 không cần. Mức khớp: 394 khớp
  golden mọi điểm, 18 lệch có giải thích, 7 kiểm gián tiếp, 1 chỉ tham khảo, 8 chưa có golden, 6 không áp dụng.
  10/10 hàm Gen 6 đang gọi từ `vnstock_quant` (EMA, RSI, ATR, OBV, 6 tỷ số FA) đã khớp golden trong SSI.
- **Kiểm:**
  - Python: `test_ssi_quant_parity` + `test_ssi_quant_catalog` + `test_validate_ssi_standalone` 35 test qua;
    `validate_ssi_standalone` 38 file runtime.
  - Ví dụ trong README chạy trên release `20261223T113107Z-60358c94`: HPG 754 phiên, ROE 2026-Q3 0,1969, Sharpe 0,205.
  - Web (local, catalog phục vụ tại chỗ): luồng desktop 35/36 bước, bước còn lại là chờ trang stream xong, đã kiểm
    riêng; luồng mobile 7/7; 0 lỗi console; lỗi nguồn và sai schema hiện thông báo tiếng Việt.
  - Hiển thị: 1280/1024/390 px, sáng và tối, 0 tràn ngang.
  - Menu owner (giả lập email dài + mục Cấu hình): vừa khung 1024–1920 px sau khi dưới 2xl giảm padding mục menu 10→8 px,
    mục Thư viện dùng nhãn ngắn và email giới hạn 96 px. Trước đó mục mới làm thiếu 79 px ở 1024 và 63 px ở 1280.
- **Sửa số liệu ADR-036:** vi cấu trúc có **8** đáp án (không phải 9) — đếm lại theo file golden; README, spec và test
  đã sửa. ADR-036 giữ nguyên vì append-only.
- **Không làm:** không đổi điểm, khuyến nghị, IC chính thức hay version; mọi mục vẫn ở giai đoạn nghiên cứu
  (`usage.stage = research`). Còn mở: chụp golden cho 4 hàm `planned` có thể cần (`backtest.run_portfolio`, `sweep`,
  `walk_forward`, `portfolio.fund_investor`) trước hạn tài trợ — chờ duyệt.

## ADR-039 — Web đọc danh sách và bản chính profile SSI từ dữ liệu pipeline, không ghi cứng (2026-12-23)

- **Bối cảnh:** ADR-037 còn mở một món nợ kỹ thuật: web ghi cứng tên 3 profile SSI và bản mặc định ở 3 file
  (`web/lib/ssi-independent.ts`, `web/lib/scoring-versions.ts`, `web/app/api/dashboard-parity/route.ts`), trái quy tắc 2
  của CLAUDE.md. Bước kiểm dữ liệu đòi đúng 3 tên cũ, nên khi pipeline đổi tên hay thêm profile (ví dụ 4.19 hết shadow)
  web từ chối cả dữ liệu mới lẫn bản dự phòng đóng gói (pipeline ghi đè `web/data/ssi-independent-dashboard.json`
  mỗi lượt). Không CI nào chạy khi chỉ sửa `config/ssi_independent.json`.
- **Bằng chứng (chạy thử local 23/12, dữ liệu commit `bca49fa7b`, server dữ liệu giả lập):** đổi
  `ssi-v4.19-shadow-independent` → `ssi-v4.19-independent` (bản chính) và thêm `ssi-v4.20-shadow-independent`.
  Code cũ: tab Hôm nay SSI báo "Không đọc được metadata scoring version", 4 tab Mua, Lịch sử, IC, Phân tích báo
  "Có lỗi khi hiển thị trang". Code mới: 10/10 trang hiện đủ 4 profile theo thứ tự pipeline, mặc định bản chính mới,
  `?version=` mở được profile mới; parity PASS 3 cặp, profile chỉ có ở SSI liệt kê riêng. Trên dữ liệu thật, code mới
  và code cũ cho kết quả giống nhau ở 10 trang và parity.
- **Quyết định:**
  1. `web/lib/ssi-profiles.ts`: danh sách và bản chính lấy từ `primary_version` + `scoring_versions` của bundle
     pipeline. Web chỉ kiểm hình dạng tên (`ssi-v<số>[.<số>…][-<nhãn>…]-independent`, tối đa 64 ký tự, tối đa 12
     profile, không trùng, bản chính nằm trong danh sách). Hình dạng này cũng chặn tên lạ đi vào đường dẫn file serving.
  2. Nhãn hiển thị tự sinh từ tên; 3 nhãn hiện có giữ nguyên chữ.
  3. Cặp Gen 6 ↔ SSI ở `/api/dashboard-parity` lấy từ `reference_profile` pipeline SSI ghi cho từng profile, chỉ ghép
     khi Gen 6 có bản đó; profile chưa có bản Gen 6 nằm ở `unpaired_ssi_profiles`, không tính là lệch.
  4. `npm test` (Node test runner, 8 test) chạy trong web CI. Web CI chạy thêm khi `config/ssi_independent.json` hoặc
     `config/vnstock6.json` đổi.
- **Không làm:** không đổi điểm, ngưỡng, IC, version hay pipeline Python. Danh sách bản Gen 6 và bản lịch sử trong
  `web/lib/scoring-versions.ts` vẫn cố định (Gen 6 sẽ bỏ sau cổng 10/10). `scripts/validate_gen6_ssi_parity.py` vẫn có bảng
  ghép Gen 6 ↔ SSI riêng; khi đổi profile SSI thì đổi cùng PR scorer.

## ADR-040 — Production SSI gọi `ssi_quant` qua file khai báo `config/ssi_features.json`, chạy kép 10 phiên, giữ nguyên số (2026-12-24)

- **Bối cảnh:** sau ADR-038, `ssi_quant` khớp golden và gọi được theo mã, nhưng production SSI
  (`scripts/ssi_raw_features.py`) vẫn tự tính mọi chỉ báo bằng code riêng. Gen 6 thì gọi `vnstock_quant`. Owner muốn SSI
  có luồng tương tự: production gọi thư viện của chính SSI, và thêm chỉ báo mới chỉ bằng một dòng khai báo. Owner chốt
  3 điều: (A) giữ nguyên số — không đổi điểm, không cần shadow 30 phiên, không reset bucket IC; (A) chuyển đủ bộ chỉ
  báo kỹ thuật + 6 tỷ số FA, kèm cơ chế gọi; (A) chạy kép 10 phiên trước khi bỏ code cũ.
- **Đo trước khi làm (30 phiên × 100 mã = 3.000 lần, release 23/12):** mặc định thư viện (chuẩn TA-Lib) lệch production
  ở EMA200 tới 0,32 giá (1,16%), làm `overext_ema` đổi ở 1.472/3.000 lần (tối đa 0,29 điểm thang ±3). Các chỉ báo còn lại
  lệch ≤ 1,9e−4 do quy ước biên (khởi tạo EMA/MACD, TR phiên đầu của ATR, RSI khi không lỗ, Williams %R/Stochastic khi
  đi ngang, CMF thiếu cửa sổ, ADX kiểu Wilder). Kết luận: phải gọi thư viện với **tham số quy ước của production**, không
  dùng mặc định.
- **Quyết định:**
  1. **Tham số quy ước trong thư viện, mặc định giữ chuẩn golden:** `ta.ema`/`ta.macd` `seed="sma"|"first"`, `ta.atr`
     `first_tr`, `ta.rsi`/`ta.willr`/`ta.stoch` `flat_value`, `ta.cmf` `min_periods`, `ta.adx` `method="talib"|"rma"`.
     Mặc định không đổi nên 394 đáp án golden vẫn khớp mọi điểm. `data.book_from_statements` + `latest_ratio` dựng sổ BCTC
     theo quý tới quý tín hiệu; `fhsc_fields.expand` đọc thêm dạng mỗi bản ghi một khoản mục (bản khởi tạo lịch sử).
  2. **File khai báo `config/ssi_features.json` (spec `ssi-features-1.0.0`)**, mỗi dòng: trường, mã thư viện, tham số,
     cột đầu ra, số phiên tối thiểu, loại dữ liệu (`bars`, `index_bars`, `statements`), giai đoạn
     (`research`/`shadow`/`production`) và vai trò (`score`, `regime`, `levels`, `evidence`). 25 trường production: 16 chỉ
     báo kỹ thuật, EMA20/50/200 VN-Index, 6 tỷ số FA (luật ngành của production giữ nguyên: ngân hàng không có biên ròng,
     bảo hiểm/tài chính cá nhân không có biên gộp và biên ròng). Tham số lạ, giai đoạn lạ, trường trùng, mã chưa làm đều
     bị chặn khi nạp.
  3. **Cầu nối duy nhất `scripts/ssi_feature_engine.py`:** chỉ file này được import thư viện trong production (test chặn
     file khác). Lỗi của thư viện thành giá trị trống + ghi lỗi, không làm hỏng lượt chạy.
  4. **Chạy kép (`parity.mode = dual_run`):** mỗi lượt tính cả thư viện và code cũ; lệch quá 1e−9 tương đối thì dùng số
     code cũ, ghi vào `quant_parity` (mỗi dòng, `dashboard.json`, `metadata.json`) và in `::error title=SSI quant parity
     (ADR-040)::` thành cảnh báo đỏ trên GitHub Actions. Sau 10 phiên sạch, PR riêng (E12.2) đổi sang `library_only` và
     xóa code cũ.
  5. **Chỉ báo mới:** thêm một dòng `stage: shadow` (bắt buộc vai trò `evidence`). Pipeline tính, lưu ở `shadow_features`
     từng dòng và đưa vào bảng so sánh shadow để đo IC, **không vào điểm**. Vào điểm khi ≥ 30 phiên + owner duyệt, cùng PR
     scorer mới (quy tắc 4 CLAUDE.md).
  6. `FORMULA_VERSION` 3.7.0 → 3.8.0 (đã kiểm: IC forward và danh mục giấy không gom theo version này). Tên profile giữ
     nguyên → không reset bucket forward.
  7. Danh mục tri thức: giai đoạn mỗi hàm lấy từ file khai báo (`ta.ema` … `fa.RT_LEV_DE` là `production`); tab Thư viện
     hiện nhãn "SSI đang gọi" cho các hàm này, "SSI tự tính" cho trường còn tính bằng code riêng (beta, biến động riêng).
- **Kiểm (24/12):**
  - Chạy thử toàn pipeline trên release `20261223T163225Z-883807df`, code `main` cũ và code mới trên 2 bản sao repo:
    `score_trade`, `decision`, `score_hold` **0 khác biệt** ở 3 profile × 100 mã; sổ dự báo 300 dòng 0 khác biệt. Khác
    biệt còn lại là chuỗi version, mốc giờ, hai trường mới và sai số làm tròn ≤ 1,8e−15 tương đối (ADX, ATR, RSI, mức
    dừng/chốt lời). Thời gian 50,6 s → 53,1 s.
  - Quét lịch sử 25 release 04/12–23/12 (mỗi release 2.203 phép so): 23 release **0 lệch** (50.603 phép so); phần kỹ thuật
    0 lệch ở cả 25.
  - Ngoại lệ đã biết: 2 release đầu (`20261204T062637Z-1678480a`, `20261207T022626Z-e3ad8d5e`) đọc BCTC từ bản khởi tạo
    lịch sử dạng mỗi bản ghi một khoản mục. Sau khi thư viện đọc được dạng này còn 101 lệch: D/E 77 (code cũ ưu tiên
    khoản vay, dạng này có dòng vay còn FHSC thì không; thư viện dùng tổng nợ/vốn chủ như trên dữ liệu hiện tại), biên
    gộp/ròng 12 + 12 (công ty chứng khoán: bản khởi tạo không có dòng doanh thu thuần mà thư viện đọc). Chạy kép giữ số
    cũ nên điểm không đổi. Production hiện chỉ nhận BCTC dạng FHSC nên không gặp lại; E12.2 phải giữ ngoại lệ này
    (hoặc ghi rõ không hỗ trợ chấm lại 2 release này) trước khi xóa code cũ.
  - Python: 309 test của CI qua (thêm `test_ssi_feature_engine` 15 test: khớp ở 20 độ dài lịch sử 1–400 phiên, giá đi
    ngang, khối lượng 0, lệch thì giữ số cũ, trường shadow không vào điểm, tham số mặc định không đổi, BCTC thật của
    ngân hàng/bảo hiểm/chứng khoán/doanh nghiệp); `py_compile` + AST 10 file; `catalog --check`;
    `validate_ssi_standalone` 40 file runtime.
- **Không làm:** không đổi điểm, trọng số, ngưỡng, profile hay IC chính thức. Beta và biến động riêng 60 phiên chưa
  chuyển (thư viện chưa có hàm đúng định nghĩa production). Chưa xóa code cũ (E12.2).

## ADR-041 — Release SSI gắn dữ liệu khớp lệnh theo ngày phiên thị trường, không theo ngày lịch (2026-12-24)

- **Sự cố (24/12):** lượt daily chạy tay lúc 07:28 ICT (trước giờ mở phiên) có ngày phiên thị trường là 23/12, nhưng
  collector xin dữ liệu khớp lệnh theo ngày lịch `query_end` = 24/12. Kết quả: 100/100 mã `empty` → `tape_missing`.
  - SSI chấm độ sâu bằng sổ lệnh lúc 07:30 thay cho dữ liệu khớp lệnh (trái định nghĩa production của ADR-017/022).
    Lượt này ghi đè sổ dự báo 23/12 và serving: `depth_wall` đổi ở 32 mã, `prop_5d` 34 mã; khuyến nghị đổi 6/4/5 mã
    ở v4.19/v4.18/v4.17.
  - Gen 6 dùng sổ lệnh lưu từ phiên trước và bị bước kiểm chất lượng của chính nó chặn (300/300 dòng sai,
    `same_session_raw_cache`). Chặn như vậy là đúng.
  - Không liên quan ADR-040: chạy kép trên lượt này sạch (2.203 phép so, 0 lệch).
- **Quyết định (owner duyệt 24/12):**
  1. Collector gọi `trade_tape_envelopes` **sau** khi đã xác định phiên thị trường, với
     `trading_date = market_signal_date`. Lượt trong giờ và lượt 23:30 không đổi gì (ngày phiên = ngày lịch). Lượt trước
     giờ mở phiên (daily chạy tay buổi sáng, weekly sáng Chủ nhật) nhận bản chốt phiên của phiên trước.
  2. Khôi phục bản 23/12 về lượt chính thức 23:32 (release `20261223T163225Z-883807df`), PR #201: 120 file
     do lượt sáng ghi được trả về đúng bản `97c6f99` (sổ dự báo 23/12, serving SSI, con trỏ raw `current.json`,
     `calculation-status`, bản dự phòng web). Release thô `20261224T003021Z-f032474f` giữ lại làm bằng chứng
     (kho thô chỉ ghi thêm).
  3. Quy trình: chạy tay daily ngay chỉ trong khung 15:00–24:00 ICT; ngoài khung chờ lượt n8n. Lý do: bản ghi chính thức
     của một phiên là lượt tối của phiên đó; chạy lại buổi sáng còn đổi số theo dữ liệu FHSC cập nhật muộn (ví dụ
     `prop_5d`) dù dữ liệu khớp lệnh đã đúng.
  4. Không sửa bộ kiểm của Gen 6.
- **Bằng chứng:**
  - Chạy lại tra dữ liệu khớp lệnh trên kho thật với mốc giờ của lượt sáng 24/12: theo ngày lịch 24/12 thì 100/100
    `empty`; theo ngày phiên 23/12 thì 100/100 `success`, đều là `session_final`.
  - Test mới `CollectorTapeSessionTests` (2 test): trượt trên code cũ (`'2026-12-22' != '2026-12-21'`), qua trên code mới.
  - 297 test CI; `validate_ssi_standalone` 40 file.
- **Phạm vi:** lượt weekly sáng Chủ nhật cũng chạy trước giờ mở phiên và cũng ghi lại sổ dự báo của thứ Sáu. Sổ 18/12,
  11/12, 04/12 mang release weekly (`20261220T001646Z-c0e65ded`, `20261213T001652Z-e661d559`,
  `20261206T001625Z-aedbfaf9`). Khi đó độ sâu production còn đọc sổ lệnh (dữ liệu khớp lệnh vào điểm từ 21/12), nên
  không lệch định nghĩa. Từ weekly 27/12, nếu chưa có thay đổi này thì sẽ gặp đúng lỗi của 24/12. Còn mở (owner
  quyết): weekly có nên ghi lại sổ dự báo của phiên thứ Sáu hay không. Đây là hành vi có từ trước, chưa đổi ở đây.

## ADR-042 — Chụp ngay đáp án các hàm chiến lược còn "chưa làm" và dựng bản SSI (2026-12-24)

- **Bối cảnh:** ADR-038 để 7 hàm của bản tham chiếu ở trạng thái "chưa làm" (`portfolio.fund_investor`,
  `backtest.run_portfolio`, `sweep`, `walk_forward`, `eval_rule_dsl`, `check_rule_dsl_causality`, `monte_carlo`) và ghi
  hạn chụp 14/03/2027 (gói tài trợ hết 21/03/2027). Owner hỏi vì sao phải chờ. Không có lý do: hạn chỉ là mốc cuối.
- **Quyết định:** chụp ngay trên đầu vào đóng băng (không đổi các nhóm cũ), rồi dựng bản SSI bằng thư viện chuẩn.
  - Nhóm golden `strategy` (46 đáp án) và `strategy_runs` (21 lượt chạy đơn đủ bảng giao dịch, để truy lệch tới
    từng lệnh), 0 lỗi; khoảng 100 lượt trên hạn mức 1.000/ngày của gói silver.
  - Bản SSI: `backtest.eval_rule_dsl`, `check_rule_dsl_causality`, `sweep`, `walk_forward`, `run_portfolio`,
    `portfolio.fund_investor`. Định nghĩa trong `foundation/quant/spec/backtest.md` §5–§7, `portfolio.md` §4.
  - Khớp: `fund_investor` 4/4; bảng luật 52/57 (5 bảng của mã SSI lệch 2 phiên vì giá đóng cửa bằng đúng SMA20, bản
    tham chiếu dùng tổng trượt nên lệch 1 ulp); kiểm nhân quả 18/18; quét tham số 12/12 lượt mọi dòng và DSR;
    walk-forward 4/4 mọi fold; danh mục 6/9 tình huống mọi ô.
- **Luật của `run` mà đáp án mới ghim lại** (golden cũ không có trường hợp nào). Đây là sửa thư viện, chưa dùng trong
  điểm production:
  - Giá khớp kẹp trong biên độ sàn–trần. Ví dụ SSI 09/03/2026: mở cửa sát sàn, làm tròn xuống ra 23.400, dưới
    sàn 23.450.
  - `t2_blocked_sells` đếm mỗi lần mở/đóng cửa bị từ chối.
  - Lệnh mua trong lúc lệnh bán chờ T+2 tính là mua thiếu tiền.
  - Lệnh còn mở báo P&L sau phí mua, để trống các cột phí bán/MFE/MAE.
  - `max_drawdown_recovery_bars` có giá trị.
  - `limit_hit_ratio` của hồ sơ HNX/UPCoM dùng biên độ của hồ sơ.
  - Hai bộ `run` cũ (12 lượt) vẫn khớp mọi ô.
- **Chưa làm, đã chụp đáp án** (báo lỗi rõ, không đoán):
  - `run_portfolio` với `rebalance`/`rotational`: lô FIFO, điều chỉnh theo kỳ.
  - Dừng lỗ, chốt lời, giữ tối đa N phiên trong `run`/`sweep`.
  - `monte_carlo` chỉ để tham khảo (phụ thuộc bộ sinh số ngẫu nhiên).
- **Hệ quả:**
  - Danh mục 434 mục: 425 đã có, 1 chưa làm, 21 lệch có giải thích.
  - `test_ssi_quant_parity` thêm `StrategyParity` (5 test), với danh sách lệch đếm chính xác.
  - Điểm production không đổi: các hàm này chưa có trong `config/ssi_features.json`.


## ADR-043 — Mỗi phiên một bản chốt: lượt thu sau của phiên đã đóng không ghi đè sổ dự báo; cổng bỏ Gen 6 bỏ qua phiên mất lượt daily (2026-12-24)

- **Trạng thái:** ACCEPTED. Owner duyệt 24/12 ("làm hết cho đến khi xong, không cần tôi phê duyệt") sau báo cáo rà soát
  luồng intraday/daily/weekly. Không đổi công thức điểm, nên không cần shadow.
- **Vấn đề:** bước kiểm `ssi_serving_freshness` cho ghi khi mốc quan sát *bằng* mốc đang hiển thị. Mọi lượt thu sau giờ
  đóng cửa mang cùng mốc "phiên X, 15:00", nên lượt chạy sau luôn ghi đè sổ của phiên X.
  - Đã xảy ra 4 lần: weekly sáng Chủ nhật ghi đè sổ thứ Sáu 04/12, 11/12, 18/12; daily chạy tay 07:28 ngày 24/12 ghi
    đè sổ 23/12 (ADR-041).
  - Sắp xảy ra: weekly 27/12 (ghi đè 25/12); ngày lễ 01/01/2027 n8n vẫn chạy 5 lượt intraday và 1 lượt daily, mô phỏng
    trên `derive_market_session` thật: cả 6 lượt mang mốc "31/12 15:00".
  - Hệ quả: sổ dự báo dùng cho forward IC không ổn định; riêng thứ Sáu mang tự doanh của chính ngày đó, các ngày khác chỉ
    có tự doanh của phiên trước (7/7 sổ daily).
- **Quyết định:**
  1. **Quy tắc ghi** (`decide()` trong `scripts/ssi_serving_freshness.py`, dùng chung cho SSI và Gen 6):

     | Tình huống | Kết quả | `reason` |
     |---|---|---|
     | Chưa có serving | Ghi | `first_publish` |
     | Mốc quan sát mới hơn | Ghi | `newer_market_observation` |
     | Mốc cũ hơn | Không ghi | `older_market_observation` |
     | Bằng mốc, serving đang là chính release này (tính lại) | Ghi | `same_release_retry` |
     | Bằng mốc, release thu trong chính ngày phiên (giờ ICT), ví dụ 23:30 thay lượt tối sớm hơn | Ghi | `same_day_recollection` |
     | Bằng mốc, owner bật `rewrite_final_session` | Ghi | `owner_requested_final_session_rewrite` |
     | Bằng mốc, thu vào ngày khác (weekly, ngày lễ, chạy lại buổi sáng) | Không ghi | `session_already_final` |

     Ngày thu lấy từ `collected_at` (hoặc `created_at`) của manifest, không có thì từ mã release, đổi sang giờ ICT.
     Release thô của lượt không ghi vẫn được lưu (kho thô chỉ ghi thêm), lượt intraday sau đó vẫn dùng dữ liệu chậm của nó.
  2. **Gen 6 theo cùng quy tắc** (`scripts/gen6_serving_freshness.py`, đọc serving của chính Gen 6; Gen 6 đọc module SSI,
     SSI không đọc Gen 6). Bước kiểm chạy trước mọi lệnh gọi vnstock. Khi không ghi, Gen 6 bỏ cài môi trường, BCTC,
     tính điểm, đo parity, ghi cổng và publish. Lượt Gen 6 tự thu (không có release chung) không có mốc để so, giữ như cũ.
  3. **Parity:** nếu dashboard của một engine không có dòng nào của release này (engine đó giữ bản chốt), báo cáo ghi
     `NOT_COMPARABLE` kèm lý do (`SSI_SERVING_FROM_OTHER_RELEASE`/`GEN6_SERVING_FROM_OTHER_RELEASE`) và không báo lỗi.
     Cổng không ghi báo cáo này vào sổ (không phải một lần đo).
  4. **Cổng bỏ Gen 6, phương án C** (bổ sung ADR-022): phiên đã qua mà lượt daily không được đo (daily lỗi hoặc không
     chạy) nhưng mọi lần đo intraday đều sạch thì được bỏ qua: không tính vào chuỗi, không cắt chuỗi, liệt kê trong
     `skipped_sessions_without_daily`. Phiên có lệch vẫn cắt chuỗi. Vẫn cần đủ 10 phiên có daily.
  5. **Quyền tính lại có chủ đích:** input `rewrite_final_session` (mặc định tắt) ở `unified_raw_gen6_ssi.yml`, chuyển
     tiếp cho cả SSI và Gen 6. Chỉ bật khi owner muốn thay bản chốt bằng một lượt thu mới.
  6. Khép câu hỏi còn mở của ADR-041: weekly **không** ghi lại sổ thứ Sáu. Quy trình "chạy tay daily chỉ trong
     15:00–24:00 ICT" vẫn nên giữ, nhưng giờ code đã chặn ghi đè nếu lỡ chạy ngoài khung.
- **Bằng chứng (chạy quy tắc mới trên trạng thái serving thật lấy từ lịch sử git):**

  | Tình huống thật | SSI | Gen 6 |
  |---|---|---|
  | Serving 23/12 bản 23:32, lượt 07:28 ngày 24/12 | Không ghi (`session_already_final`) | Không ghi |
  | Serving 18/12 bản daily, weekly 20/12 | Không ghi | Ghi (`newer_market_observation`): daily 18/12 của Gen 6 đã lỗi, serving Gen 6 còn ở 14:35 |
  | Serving 23/12 bản 18:31, daily 23:32 | Ghi (`same_day_recollection`) | Ghi (Gen 6 còn ở 14:25) |
  | Serving 23/12 bản 23:32, tính lại chính nó | Ghi (`same_release_retry`) | Ghi |

  Dòng 2 là lý do cần mục 3: không có `NOT_COMPARABLE`, lần đo đó sẽ báo lệch giả và cắt chuỗi cổng.
  Cổng trên sổ thật không đổi: 2/10 (22/12, 23/12), 24/12 đang mở.
- **Kiểm thử:** 18 test mới (quy tắc ghi 9, Gen 6 4, cổng 4, parity 1) và 2 test hợp đồng workflow; bộ test CI 320 test
  qua; `validate_ssi_standalone` 40 file.

## ADR-044 — Shadow đường cong khối lượng trong phiên và đo độ ổn định khuyến nghị intraday (2026-12-24)

- **Trạng thái:** ACCEPTED (shadow, không đổi điểm production). Owner duyệt 24/12 cùng ADR-043.
- **Vấn đề:** `of_phasefix` quy đổi khối lượng đang có ra khối lượng cả phiên bằng tỷ lệ kỳ vọng theo giờ
  (`FRACTION_ANCHORS`). Đo trên 77 lượt intraday thật (02–23/12, 16 phiên, ≥ 97 mã mỗi lượt): giữa phiên, tỷ lệ thật
  thấp hơn đường cong. Trung vị lúc 13:3x là 0,56, đường cong đặt khoảng 0,69. Hệ quả: trong phiên có 20,9% dòng bị
  chấm −4, trong khi cuối ngày chỉ 9,8%.
  - Đã kiểm và bác bỏ giả thuyết "nến ngày trễ". Lượt intraday không có nến ngày của hôm nay: khối lượng hôm nay là
    tổng nến 5 phút (`merge_ohlcv_rows`), nên độ lệch nằm ở chính đường cong.
- **Quyết định:**
  1. Đường cong mới (`config/ssi_volume_curve_shadow.json`, `ssi-volume-curve-2026-12-23-v1`) do
     `scripts/ssi_volume_curve_fit.py` dựng lại được từ kho thô. Cách dựng: trung vị theo mã của (tổng nến 5 phút lượt
     đó thấy) / (khối lượng cả ngày), rồi lấy trung vị theo các lượt cùng khung giờ. 09:15 = 0, nghỉ trưa phẳng,
     14:55 = 1. Mốc: 09:35 0,072 · 10:35 0,280 · 11:25 0,394 · 13:35 0,564 · 14:25 0,921.
  2. Shadow chỉ đổi `of_phasefix`. Mỗi dòng có thêm `of_phasefix_curve_shadow`, `score_trade_curve_shadow`,
     `decision_curve_shadow`, `_curve_shadow_delta` và `curve_shadow_contract` (`production_effect: false`).
     Ở mốc 15:00 hai đường cong đều bằng 1, nên dòng daily không khác.
  3. Code production chỉ được tách hàm (`curve_fraction`, `phase_points`), số không đổi. Test so với code cũ trên mọi
     phút 08:20–15:59 và 11 mức khối lượng.
  4. **Ảnh chụp intraday:** mỗi lượt publish ghi một dòng gọn cho mỗi cặp (release, profile) vào
     `output/history/ssi-independent/intraday/<ngày>.jsonl`, chỉ ghi thêm, khoảng 70 KB mỗi phiên. Lý do: sổ dự báo
     chỉ giữ bản chốt, khuyến nghị intraday mất khi daily chạy.
  5. **Độ ổn định:** `output/serving/ssi/current/intraday-stability.json` so từng lượt intraday với bản chốt 15:00 cùng
     phiên, theo profile và khung giờ. Các chỉ số: khuyến nghị trùng, tỷ lệ BUY intraday còn BUY lúc chốt, tỷ lệ BUY
     lúc chốt đã hiện ở khung giờ đó, `of_phasefix` trùng. Có cả production và shadow. Tính trên 20 phiên gần nhất.
  6. **Nạp ngược** từ lịch sử git của serving (`scripts/ssi_intraday_snapshot_backfill.py`, `source =
     git_history_backfill`):
     - Bỏ phiên có lượt intraday chạy bằng phiên bản code khác bản chốt (01, 03, 04, 07, 09, 15, 21, 22/12).
     - Điểm shadow chỉ dựng khi tính lại đúng điểm, khuyến nghị và `of_phasefix` production của dòng đó: 12.062/12.282
       dòng.
     - Giữ 9 phiên: 02, 08, 10, 11, 14, 16, 17, 18, 23/12.
- **Kết quả đến nay:**

  | Thước đo | Production | Shadow |
  |---|---|---|
  | Ngoài mẫu (dựng trên 02–11/12, kiểm 14–23/12, 41 lượt): dải `of_phasefix` trùng cuối ngày | 51,0% | 53,0% |
  | Ngoài mẫu: tỷ lệ dòng −4 (cuối ngày 8,7%) | 22,1% | 17,3% |
  | Trong mẫu, 9 phiên nạp ngược, v4.18: khuyến nghị trùng bản chốt | 73,2% | 72,9% |
  | Trong mẫu, v4.18: BUY intraday còn BUY lúc chốt | 87,8% | 86,7% |
  | Trong mẫu, v4.19: khuyến nghị trùng bản chốt | 87,1% | 87,2% |

  Kết luận: đường cong mới bớt thiên âm ở tín hiệu, nhưng **chưa** làm khuyến nghị ổn định hơn. Lúc 09:xx chỉ 29% dòng
  có dải `of_phasefix` trùng cuối ngày: khối lượng từng mã đầu phiên dao động quá mạnh để dự báo cả ngày. Không đề xuất
  đưa vào production trừ khi forward ≥ 30 phiên cho kết quả khác.
- **Phát hiện kèm theo, chưa sửa** (một thay đổi mỗi chu kỳ): `vol_ratio_h` so khối lượng *chưa hết phiên* với trung
  bình 20 phiên *trọn ngày*. Kết quả: −3 ở 97–98/100 mã lúc 09:35 (23/12, 24/12), trong khi cuối ngày chỉ 21/100.
  Tín hiệu này chỉ vào điểm HOLD, không vào khuyến nghị.

## ADR-045 — Nhãn "Tạm tính" trong phiên, mốc rà soát bản mặc định và so sánh chọn theo thứ hạng (2026-12-24)

- **Trạng thái:** ACCEPTED (chỉ hiển thị và đo lường, không đổi điểm hay nhãn production). Owner duyệt 24/12 cùng ADR-043.
- **Vấn đề:**
  - **(Y1)** Trong phiên, 25–39 trên 100 khuyến nghị còn đổi trước khi chốt. Dashboard lại không phân biệt lượt intraday với bản chính thức.
  - **(Y2)** Bản mặc định v4.19 có IC D+5 âm (−0,011, 14 phiên) trong khi v4.18 dương (+0,038, 22 phiên). Mẫu quá nhỏ để đổi, nhưng chưa có mốc nào nói khi nào xét lại.
  - **(Y3)** Rổ BUY chiếm 25–49 mã trên 100. Chưa có chỗ so trực tiếp cách chọn theo nhãn với cách chọn theo thứ hạng.
- **Quyết định:**
  1. `intraday-stability.json` (ADR-044) có thêm khối `current`, do Python ghi: lượt vừa công bố là gì, có phải `provisional` không, thuộc khung giờ nào.
     - Trang SSI Hôm nay và Mua chỉ hiện nhãn **Tạm tính** khi `current.provisional = true`.
     - Kèm theo là ba tỷ lệ của đúng khung giờ đó, theo từng bản: BUY giữ đến cuối, trùng bản chốt, BUY cuối ngày đã hiện. Tỷ lệ chỉ hiện khi đủ `min_days_to_show` (5) phiên đo.
     - Web không tự so giờ, không tự tính tỷ lệ. Thiếu file hoặc sai schema thì ẩn khối, trang vẫn chạy.
  2. `ic.json` có khối `version_review` (`scripts/ssi_version_review.py`):
     - **Mốc 1 · rà soát IC:** mọi bản có ≥ 30 phiên IC D+5, theo nguyên tắc shadow ≥ 30 phiên.
     - **Mốc 2 · kết luận thống kê:** rổ BUY và rổ 20% điểm cao nhất có ≥ `min_independent_windows` (20) khoảng D+5 không chồng nhau.
     - Ngày ước tính đếm theo ngày làm việc, chưa trừ nghỉ lễ.
     - `automatic_action = null`: không có gì tự đổi, owner quyết.
  3. **Chọn theo thứ hạng:** dùng lại rổ `top_quintile` của sổ danh mục giấy (ADR-032, cùng phí, cùng chuẩn so sánh) thay vì tạo thước đo mới. Khối review đặt cạnh nhau lời ròng rổ BUY, lời ròng rổ 20% và chênh lệch giữa hai rổ.
- **Số đo lúc áp dụng (24/12, D+5):**

  | Bản | IC | Phiên IC | Lời ròng BUY | Lời ròng 20% | Chênh | Khoảng độc lập |
  |---|---|---|---|---|---|---|
  | v4.19 (mặc định) | −0,011 | 14/30 | −0,59% | −0,60% | −0,01 điểm % | 2/20 |
  | v4.18 | +0,038 | 22/30 | −0,17% | +0,12% | +0,29 điểm % | 4/20 |
  | v4.17 | +0,024 | 14/30 | −0,56% | −0,34% | +0,21 điểm % | 2/20 |

  Ước tính mốc 1 là 15/01/2027, mốc 2 là 23/04/2027. Chưa đủ mẫu để kết luận, nên không đổi bản mặc định.
- **Độ ổn định khung 11h** (9 phiên, ADR-044): BUY giữ đến cuối là 97% (v4.19), 87% (v4.18), 79% (v4.17).

## ADR-046 — Trang SSI: một bản bundle dùng chung trong bộ nhớ, chỉ gửi trường màn hình đọc, trang 404 đúng mã (2026-12-24)

- **Trạng thái:** ACCEPTED (chỉ web, không đổi điểm, nhãn hay dữ liệu pipeline). Owner duyệt 24/12, gói A của báo cáo QA SSI.
- **Vấn đề** (đo 24/12 trên bản build production chạy local, dữ liệu thật của repo):
  - **Đọc đi đọc lại bundle.** Data Cache của Next từ chối mục trên 2 MB, mà bundle SSI nặng 11 MB (1,1 MB khi nén). Mỗi trang SSI vì vậy tải lại file, rồi đọc và kiểm lại nó 9–16 lần. Một lần mở `/ssi/today`, kèm 4 tab trình duyệt tải trước, là 5 lần tải và 62 lần đọc lại.
  - **Gửi thừa dữ liệu.** Mỗi dòng điểm trên trang Hôm nay mang 278 trường, màn hình chỉ đọc 125.
  - **Link hỏng trả HTTP 200** kèm câu tiếng Anh, vì khung chờ của cả dashboard làm máy chủ gửi mã 200 trước khi biết tín hiệu có tồn tại không. Lỗi mạng khi đọc sổ cũng bị báo là "không tìm thấy".
- **Quyết định:**
  1. **Bundle giữ trong bộ nhớ máy chủ** (`web/lib/ssi-bundle-loader.ts`): mặc định dùng bản đi kèm lần deploy, chỉ kiểm schema một lần.
     - Tối đa mỗi 60 giây, đọc `output/serving/ssi/current/metadata.json` (2 KB, pipeline ghi cùng commit với bundle). Main có bản mới hơn thì mỗi tiến trình máy chủ tải đúng một lần, mọi lượt xem trên đó dùng chung.
     - Mạng lỗi, bản hỏng, hay CDN còn giữ bản cũ thì tiếp tục dùng bản tốt gần nhất. Kết nối treo bị cắt sau 3 giây (metadata) và 8 giây (bundle).
     - Bản dùng chung chỉ được đọc, không sửa tại chỗ. Đã thử khóa cứng dữ liệu rồi mở 22 đường dẫn: 0 lỗi.
  2. **Danh sách trường cho trình duyệt** (`web/lib/display-fields.ts`), áp cho Hôm nay, Mua và Phân tích của SSI. Danh sách này cũng là kiểu dữ liệu của bảng, nên đọc một trường chưa khai báo thì CI báo lỗi ở bước typecheck. Dữ liệu trên máy chủ và `/api/dashboard-parity` vẫn đủ trường.
  3. **404 đúng mã, tiếng Việt.** Các trang tab và khung chờ chuyển vào nhóm `app/(dashboard)/(tabs)`; ba trang chi tiết nằm ngoài nhóm nên trả được mã 404. Đọc sổ thất bại thì hiện trang lỗi (HTTP 500), không báo nhầm là không tồn tại. Nút "Thử lại" ở trang lỗi trước đây chỉ vẽ lại bản lỗi trong trình duyệt, nay xin máy chủ dựng lại trang (thử 4 lần sau khi sổ hồi phục: trước 0/4, nay 4/4 ra tín hiệu).
- **Kết quả** (cùng máy, cùng dữ liệu; thời gian là trung vị):

  | Trang | Máy chủ dựng trang | HTML | Tải bundle mỗi trang |
  |---|---|---|---|
  | `/ssi/today` | 2.365 → 205 ms | 6,11 → 1,60 MB | 1 → 0 |
  | `/ssi/buy` | 1.817 → 72 ms | 1,18 → 0,37 MB | 1 → 0 |
  | `/ssi/phan-tich` | 1.294 → 70 ms | 0,79 → 0,58 MB | 1 → 0 |
  | `/ssi/history` | 1.702 → 182 ms | 1,12 → 1,14 MB | 1 → 0 |
  | `/ssi/ic` | 1.218 → 96 ms | 0,66 → 0,64 MB | 1 → 0 |

  Mở `/ssi/today` bằng trình duyệt: 8,8 → 0,4 giây. So HTML từng khối giữa bản cũ và bản mới, mở mọi ô của mọi mã ở cả 3 profile: nội dung giống hệt.
- **Đánh đổi:**
  - Trong lúc chờ Vercel build bản mới, số mới trên main đến trang chậm thêm tối đa 60 giây so với trước.
  - Mở thẳng một link chi tiết thì trình duyệt chờ trang dựng xong, không có khung xám. Bấm từ danh sách thì như cũ.
- **Không làm:** tách nhỏ bundle ở pipeline; lọc trường cho trang Gen 6 (`/today` 3,59 MB).

## ADR-047 — Sổ SSI trước 22/12: nhãn BUY của v4.17 và v4.18 theo luật cũ, giữ nguyên, không chấm lại (2026-12-24)

- **Trạng thái:** ACCEPTED (ghi nhận, không đổi code hay dữ liệu). Owner duyệt 24/12, gói A của báo cáo QA SSI.
- **Bối cảnh:** ADR-025 (22/12) thêm chốt chặn cho v4.17 và v4.18: điểm cộng không được tự tạo ra BUY hay STRONG BUY khi điểm lõi chưa đủ ngưỡng. Tên hai bản giữ nguyên, nên trong sổ, cùng một tên bản có hai luật gắn nhãn, ranh giới là phiên 22/12.
- **Số đo** (24/12, 6.800 dòng, 28 phiên; tính lại bằng code hiện tại từ chính tín hiệu và điểm cộng đã lưu):
  - 0 dòng lệch điểm. 126 dòng cùng điểm nhưng khác nhãn: 83 BUY → NEUTRAL, 43 STRONG BUY → BUY.
  - Tất cả nằm trong 23 phiên từ 16/11 đến 21/12, code 1.0.0–2.7.0. Từ 22/12 (code 2.11.0): 0 dòng. v4.19 không có điểm cộng nên không bị.
  - Rổ mua sẽ mất 58/536 dòng ở v4.17 (10,8%) và 25/1.406 dòng ở v4.18 (1,8%).

  | Rổ BUY hơn/kém trung bình toàn bộ mã, sau phí (sổ danh mục giấy, ADR-032) | D+3 | D+5 | D+10 |
  |---|---|---|---|
  | v4.17: sổ → nếu theo luật mới | −0,40% → −0,35% | −0,56% → −0,47% | −0,96% → −0,66% |
  | v4.18: sổ → nếu theo luật mới | −0,20% → −0,20% | −0,17% → −0,17% | +0,11% → +0,13% |

  IC và rổ 20% điểm cao nhất không đổi, vì cả hai chỉ dùng điểm. Mọi dòng trong bảng vẫn "chưa đủ mẫu".
- **Quyết định:**
  1. **Không chấm lại.** Sổ ghi đúng khuyến nghị đã công bố lúc đó; cột "nếu theo luật mới" chỉ là giả định.
  2. Khi rà soát bản mặc định (ADR-045, mốc 1 ước tính 15/01/2027): so các bản bằng IC và rổ 20%. Rổ BUY của v4.17 phải đọc kèm bảng trên, hoặc chỉ tính từ phiên 22/12.
  3. Lọc ranh giới bằng `calculation_version` của từng dòng: trong sổ, 2.7.0 trở về trước là luật cũ, 2.11.0 trở đi là luật mới, không có dòng nào ở giữa.
- **Bài học cho lần sau:** đổi luật gắn nhãn mà giữ tên bản thì phải ghi ranh giới ngay trong ADR của lần đổi đó.

## ADR-048 — Kho số SSI ghi giờ nhà cung cấp trả lời cho từng mã (2026-12-24)

- **Trạng thái:** ACCEPTED (chỉ ghi nguồn gốc dữ liệu; điểm, nhãn và giờ của bản thu không đổi). Owner duyệt 24/12, gói D của báo cáo QA SSI.
- **Vấn đề:** một lượt trong phiên thu 8–11 phút, nhưng cả 100 mã cùng ghi `fetched_at` là giờ bắt đầu lượt thu. Trong 41 lượt intraday từ 15/12 đến 24/12, 3.983/4.100 sổ lệnh có giờ cập nhật của nhà cung cấp muộn hơn `fetched_at`, có mã muộn 14,8 phút.
- **Quyết định:**
  1. `fetched_at` là giờ nhà cung cấp trả lời cho đúng mã đó, nên không dòng nào trong gói mới hơn giờ này.
     - Câu trả lời nhiều trang lấy giờ của trang cuối; gọi lỗi thì ghi giờ lỗi.
     - `session_stats` dùng lại câu trả lời của `foreign_flow`, nên mang giờ của câu trả lời đó, không phải giờ đọc lại.
  2. `created_at`, `collected_at` và mã bản thu vẫn là giờ bắt đầu lượt thu.
  3. Gói dữ liệu khớp lệnh (`trade_tape`) giữ giờ bắt đầu, vì đó là mốc chặn khi chọn ảnh chụp: không số nào trong gói mới hơn mốc này.
  4. Bản thu cũ là bất biến, không sửa. Trước ADR-048, đọc `fetched_at` là giờ bắt đầu lượt thu.
- **Ai đọc `fetched_at`:**
  - `order_book_observed_at` (ADR-023), chỉ khi sổ lệnh thiếu `updated_at`. Trong 45 bản thu gần nhất, 0/3.500 sổ thiếu.
  - Gen 6 `depth_captured_at` và `depth_snap_time`, chỉ khi mượn sổ lệnh của lượt trước mà không có dữ liệu khớp lệnh. Hiện 100/100 mã có dữ liệu khớp lệnh.
- **Kiểm chứng:** sao chép kho số, thay giờ riêng cho 10.636 gói trong 13 bản thu, rồi tính lại cả SSI và Gen 6 trên bản daily 23/12 và bản 14:25 ngày 24/12. SSI 252.600 ô và Gen 6 25.818 ô, 0 ô lệch.
- **Đo thêm, chưa sửa:** `snap_time` là nến muộn nhất trong 100 mã, nên mã thu sớm bị chấm theo giờ muộn hơn thực tế khoảng 5 phút.
  - Chấm lại 9 lượt 09:25, 10:25, 13:25 của ba phiên 22–24/12 theo giờ riêng của từng mã (ước lượng từ thứ tự thu): mỗi bản có 33/900 dòng đổi điểm, đều tăng, từ +1,7 đến +8,2 điểm. 27 dòng nằm ở một lượt (22/12, 09:25).
  - Khuyến nghị đổi ở 3/900 dòng của v4.19, 3/900 của v4.18, 7/900 của v4.17. Bản chốt cuối ngày không bị, vì mọi mã cùng giờ 15:00.
  - Sửa chỗ này là đổi cách chấm: phải chạy thử ≥ 30 phiên và được duyệt riêng. Từ nay kho số có giờ thật để đo, không phải ước lượng nữa.

## ADR-049 — Web: lọc Lịch sử SSI, đăng nhập xong về đúng link, Hôm nay Gen 6 nhẹ hơn, chuyển trang không còn đứng im (2026-12-24)

- **Trạng thái:** ACCEPTED. Owner duyệt 24/12 (phần việc còn lại sau báo cáo QA SSI). Chỉ đổi web; điểm, nhãn và dữ liệu không đổi.
- **Quyết định:**
  1. **Đăng nhập giữ nguyên link.** `?next=` mang cả phần sau dấu `?`. Trước đây link tín hiệu đã lưu mở ra trang 404 sau khi đăng nhập, vì mất `?date=`. Phía đọc vẫn chỉ nhận đường dẫn nội bộ (`safeNextPath`).
  2. **Lịch sử SSI lọc theo bản, ngày, mã, quyết định trên toàn bộ sổ**, 50 dòng một trang. Trước đây chỉ xem được 200 dòng mới nhất trong 2.900 dòng. Hai engine dùng chung form (`components/history-filters.tsx`) và phép lọc (`lib/history-query.ts`).
  3. **Hôm nay Gen 6 chỉ gửi trường màn hình đọc**, theo cách của ADR-046.
  4. **Thêm nhịp giữ cho chuyển trang** (`components/navigation-heartbeat.tsx`), lý do ở phần dưới.
  5. **Không làm gói B** (tách nhỏ file dữ liệu). Từ ADR-046 máy chủ giữ sẵn một bản dùng chung và chỉ tải lại khi main có bản mới, nên tách file không còn lợi ích đáng kể.
- **Lỗi đứng im khi chuyển trang** (có từ trước, lộ ra khi thử bộ lọc):
  - Hiện tượng: bấm chuyển trang, dữ liệu đã về nhưng trang không đổi, tới khi người dùng làm thêm một thao tác khác.
  - Nguyên nhân: bản React đi kèm Next 15 bỏ mất tín hiệu "dữ liệu đã về" nếu nó đến đúng lúc React đang vẽ (`pingSuspendedRoot`). Có ở Next 15.4.10 đến 15.5.31, đã sửa ở bản đi kèm Next 16.5.3. Sửa đúng một dòng đó trên bản sao của app cũ: 0/38 lần kẹt.
  - Cách chặn: React thử lại phần đang chờ mỗi khi trang có cập nhật mới. Component trên tạo cập nhật đó 10 lần mỗi giây, trong 30 giây sau mỗi lần bấm, chọn hoặc Back.

  | Thao tác (bản build production chạy local, cùng dữ liệu) | Kẹt trước | Kẹt sau |
  |---|---|---|
  | Lọc hoặc đổi bản ở Lịch sử | 36/36 | 0/38 |
  | Lịch sử đang có `?…`, bấm lại chính tab đó | 14/20 | 0/60 |
  | Vừa mở Hôm nay, bấm ngay sang Lịch sử | 6/14 | 0/14 |
  | Mọi lối chuyển trang đã thử trên bản cuối | — | 0/350 |

  - Chi phí: khoảng 1% thời gian máy trên điện thoại chậm 4 lần; khi máy chủ trả lời chậm 3 giây, mức bận không khác bản cũ.
- **Phương án đã cân nhắc cho lỗi đứng im:**
  - Để trình duyệt tải lại trang ở từng nút: đã thử, bỏ. Phải sửa từng nút nên dễ sót, và mỗi lần sang trang tải 466–531 KB thay vì 64–66 KB.
  - Vá file React khi cài đặt: đúng gốc nhưng sửa mã thư viện, dễ mất tác dụng khi nâng bản.
  - Nâng Next 16: đúng gốc, là hướng lâu dài. Bản lớn, cần duyệt và QA riêng. **Nâng xong thì gỡ component này.**
- **Kiểm chứng** (bản cũ và bản mới chạy song song, cùng dữ liệu):
  - Lịch sử: 60 bộ lọc, 112 trang, 16.044 ô trên màn hình khớp sổ gốc tính lại độc lập; 200 dòng đầu mỗi bản giống hệt trước.
  - Hôm nay Gen 6: 308/308 khối (mọi mã, mọi bản, mọi kiểu sắp xếp) giống hệt. HTML 3,59 → 1,37 MB. Lịch sử SSI 1,14 → 0,31 MB.
  - Đăng nhập: link tín hiệu của hai engine và link bộ lọc đều về đúng trang; 5 dạng link dẫn ra trang ngoài đều bị chặn.
  - Ô nhập, URL và danh sách luôn khớp sau Lọc, Xóa lọc, menu, Back, Forward, tải lại trang.
- **Còn lại:** hiếm khi React báo lỗi #418 lúc mở trang trên mạng 4G (bản cũ 1/62 lần, bản mới cũng có); trang tự vẽ lại và hiện đúng. Kiểm lại sau khi nâng Next 16.

## ADR-050 — Web lên Next.js 16.5.3 và React 19.3.1, gỡ nhịp giữ chuyển trang (2026-12-24)

- **Trạng thái:** ACCEPTED. Owner duyệt 24/12 (E13.9). Chỉ đổi web; điểm, nhãn và dữ liệu không đổi.
- **Vì sao:**
  - Bản React đi kèm Next 15 làm trang đứng im khi chuyển tab (ADR-049). Nhịp giữ chỉ chặn tạm, bằng cách chạy thêm 10 lần mỗi giây sau mỗi lần bấm.
  - `npm audit` trên bản cũ báo 13 gói có lỗ hổng, trong đó riêng Next 15.5.25 có 7 cảnh báo (1 nghiêm trọng, 1 cao). Chưa kiểm từng cảnh báo có chạm tới app này không.
- **Quyết định:**
  1. **`middleware.ts` đổi thành `proxy.ts`.** Next 16 luôn chạy cổng đăng nhập bằng Node, trước đây là edge. Số đo trên production ở cuối ADR.
  2. **`/api/revalidate` gọi `revalidateTag(tag, { expire: 0 })`.** Tài liệu Next 16 khuyên dùng `"max"`, nhưng kiểu đó trả số cũ cho lượt xem đầu tiên sau khi pipeline xuất bản.
  3. **Build bằng Turbopack, gốc là cả repo** (`turbopack.root`), vì `lib/company-names.ts` đọc `output/industry_map.json` nằm ngoài `web/`.
  4. **Gỡ `components/navigation-heartbeat.tsx`.**
  5. **Không tắt luật ESLint nào của bản mới.** Sáu component bị luật React mới báo được viết lại, màn hình không đổi: `buy-board`, `price-chart`, `analysis-board`, `quant-library-browser`, `theme-toggle`, `visibility-toggle`. Hai ô thông báo nguồn dữ liệu cũng vậy. `error.tsx` có một ngoại lệ ghi rõ lý do, vì tải lại cả trang ở đó là chủ ý.
  6. **Quy tắc cho công cụ AI chỉ nằm ở `CLAUDE.md`:** `agentRules: false` và `experimental.agentUpgrade: false`, để `next dev` không tự ghi `web/AGENTS.md`.
- **Phương án đã cân nhắc:**
  - Build bằng `--webpack`: không cần khai báo gốc, nhưng mỗi trang kéo theo 21–23 MB tệp máy chủ thay vì khoảng 10 MB.
  - Nâng luôn Recharts 3, TypeScript 7, ESLint 10, `@supabase/ssr` mới: không làm. Đó là các bản lớn khác, và không lỗ hổng nào đang cần chúng.
- **Khác bản cũ, có chủ ý:**
  - Khi máy chủ không dựng được trang, phần "Chi tiết lỗi" ghi tiếng Việt kèm mã tra cứu, thay cho câu tiếng Anh của React.
  - Trang Mua hiện "Đang tải giá…" ngay từ đầu. Trước đây có lúc hiện nhầm "Chưa có dữ liệu OHLC…" trong khi đang tải.
  - Đổi giao diện sáng/tối ở một tab thì các tab đang mở khác đổi theo.
- **Kiểm chứng** (bản cũ và bản mới chạy song song trên máy, cùng dữ liệu):

  | Phép thử | Kết quả |
  |---|---|
  | Nội dung từng khối: mọi mã, mọi bản, mọi kiểu sắp xếp | 1.094/1.094 giống hệt |
  | Ảnh chụp 18 trang ở 1280 và 390 px (sáng, tối), 1024 px (sáng) | 90/90 giống từng điểm ảnh |
  | Chuyển trang khi không còn nhịp giữ: máy tính, điện thoại, 4G | 0 lần kẹt trên khoảng 400 lần bấm |
  | Bộ lọc Lịch sử so với sổ gốc tính lại độc lập | 60 bộ lọc, 15.652 ô, 0 sai |
  | 68 yêu cầu khi bắt đăng nhập, gồm cả header giả mạo | 0 trang lọt qua cổng; link cũ vẫn về đúng trang |
  | Lượt xem ngay sau khi pipeline gọi làm mới | Thấy số mới, sai khóa vẫn trả 401 |
  | Lỗi React #418 khi mở trang trên 4G | 0/30 (bản cũ 1/62) |
  | `npm audit` | 13 → 0 gói có lỗ hổng |

- **Đánh đổi:**
  - Lần mở đầu tiên tải thêm khoảng 30 KB JavaScript đã nén (`/ssi/today` 189 → 218 KB), sau đó trình duyệt giữ lại.
  - Đổi lại, HTML nén của `/ssi/history` 71 → 21 KB, `/ssi/ic` 128 → 49 KB; gói máy chủ của các trang 26,6 → 12,2 MB.
- **Quay lại nếu có sự cố:** revert commit squash của PR này. Web chỉ đọc dữ liệu nên không cần bước nào khác.
- **Kết quả trên production** (24/12, PR #211, `dpl_DvtbE6bF9kHUfpiaNeUgq5hmzLAU` READY lúc 19:07 ICT; kiểm khi chưa đăng nhập):
  - 42 lượt hỏi liên tục trong lúc đổi bản: không lượt nào lỗi. 38 loại yêu cầu giữ nguyên mã trả về và nơi chuyển tới. Parity PASS, 0 lỗi máy chủ.
  - Cổng đăng nhập khi máy chủ đang ấm, đo từ Mỹ: trung vị 276 → 293 ms (50 và 85 lượt). Ở cả hai bản, 33–42% số lượt mất khoảng 680 ms; có sẵn từ trước, chưa tìm nguyên nhân.
  - Lần mở đầu tiên sau khoảng 25 phút không ai dùng: cổng đăng nhập 1.242 ms (bản cũ 1.159 và 1.408 ms), trang `/login` 719 ms (859 và 860), `/api/data-source` 869 ms (1.024 và 1.020). Bản mới chỉ có một mẫu, nên chỉ kết luận là không thấy chậm hơn.
  - Tab mở từ trước khi đổi bản tự tải lại cả trang sang bản mới ở lần bấm đầu (6/6 ca thử trên máy). Khi đó máy chủ ghi `The router state header was sent but could not be parsed`; bỏ qua được.

## ADR-051 — Pipeline dùng lại bản tải repo của lượt trước (gói 2, bước 1) (2026-12-24)

- **Trạng thái:** ACCEPTED. Owner duyệt 24/12 với điều kiện gói 2 giữ đủ dữ liệu quá khứ và hiện tại. Không đổi điểm, nhãn hay dữ liệu.
- **Gói 2 gồm bốn bước, mỗi bước một PR và một ADR:**
  1. Hai workflow production dùng lại bản tải repo của lượt trước (ADR này).
  2. Web đọc số ở commit mới nhất, không dựng lại web mỗi lượt.
  3. File màn hình sang nhánh riêng, chỉ giữ bản mới nhất.
  4. Gắn nhãn lưu trữ rồi gỡ dữ liệu cũ khỏi bản hiện tại.
- **Cổng dữ liệu, kiểm trước khi làm:**

  | Phép thử | Kết quả |
  |---|---|
  | SSI: xóa hết màn hình, `output/serving/current`, sổ cũ và số gốc cũ, dựng lại từ sổ SSI và số gốc SSI | Đủ 164/164 file, chỉ khác giờ tạo |
  | Gen 6: xóa cùng các khu đó và màn hình Gen 6, dựng lại từ sổ Gen 6 | Đủ 315/315 file. Khác giờ tạo, mã bản, và 4.996 dòng Lịch sử mỗi bản nay có đủ kết quả (lỗi có sẵn, sửa ở PR riêng) |

  - Vì vậy sổ cái, số gốc, `output/ohlc` và `output/serving/ssi/history-bootstrap` ở lại nhánh chính với đủ lịch sử. Màn hình là phần dựng lại được từ các thứ đó.
  - Trình dựng Gen 6 hiện dừng nếu thiếu `output/serving/current`; bước 4 phải sửa chỗ này trước khi gỡ.
- **Vì sao có bước 1:** mỗi lượt SSI và Gen 6 tải lại cả repo, 104–136 giây trên máy chủ GitHub, dù mỗi lượt chỉ thêm vài MB.
- **Quyết định:**
  1. Lượt đầu tiên của mỗi ngày cất các đối tượng Git vào kho cache của GitHub Actions. Lượt sau lấy ra, `actions/checkout` chỉ tải phần mới.
  2. Kho chỉ có ba thứ: `objects`, `shallow`, `tip`. Không cất `.git/config` vì file đó giữ token của lượt chạy; test kiểm điều này.
  3. Mỗi Chủ nhật bắt đầu một kho mới, để lượt weekly 07:15 chịu lần tải đầy đủ thay cho lượt 09:25 thứ Hai.
  4. Không có kho, kho hỏng hay GitHub không trả cache thì tải đầy đủ như trước. Mọi bước cache đều không làm hỏng lượt chạy.
  5. SSI và Gen 6 dùng chung kho. Đây là bản sao của repo, không phải dữ liệu Gen 6 đưa cho SSI.
- **Đo trên máy chủ GitHub** (chỉ đọc, không ghi sổ):

  | Tình huống | Lấy kho | Checkout |
  |---|---|---|
  | Chưa có kho, như trước đây | 0 giây | 122 giây |
  | Kho của sáng cùng ngày | 2 giây | 14–15 giây |
  | Kho bị cắt cụt cố ý | 1 giây | 103 giây (tự tải lại từ đầu) |

  - Cây file sau checkout giống hệt nhánh chính (cùng mã băm, 3.569 file, 0 file lệch).
- **Dung lượng cache:** khoảng 190 MB một ngày, trong hạn mức 10 GB. GitHub tự xóa bản không dùng sau 7 ngày.
- **Phương án đã cân nhắc:**
  - Chỉ tải thư mục cần dùng: đã đo, không nhanh hơn vì phải hỏi GitHub thêm nhiều lần.
  - Cất cả `.git`: bỏ, vì mang theo token.
- **Quay lại nếu có sự cố:** revert commit này; workflow trở về cách tải đầy đủ.

## ADR-052 — Web đọc số ở commit mới nhất, không dựng lại web mỗi lượt (gói 2, bước 2) (2026-12-24)

- **Trạng thái:** ACCEPTED (chỉ web; điểm, nhãn và dữ liệu pipeline không đổi). Owner duyệt gói 2 ngày 24/12 (ADR-051).
- **Vấn đề:**
  - Mỗi lần pipeline xuất bản, Vercel dựng lại cả web chỉ để đổi số. Từ lúc có commit đến lúc bản web mới chạy: trung vị 182 giây, từ 147 đến 287 giây (19 lần, 23–24/12).
  - Trong lúc chờ, trang SSI đã có điểm mới nhưng IC, phân tích và biểu đồ còn đọc ở commit cũ.
  - Bản số đi kèm web bị công cụ dựng web của Next 16 làm lệch: 2.898/142.539 số sai ở chữ số thứ 16. Mắt thường không thấy, nhưng không còn đúng từng chữ số với file Python ghi.
- **Quyết định:**
  1. **Hỏi commit rồi mới đọc.** Máy chủ web hỏi GitHub commit mới nhất của nhánh dữ liệu, tối đa 15 giây một lần, mọi lượt xem dùng chung câu trả lời (`web/lib/data-source/branch-heads.ts`). Đây là câu hỏi của `git ls-remote`: không cần token, trả lời 65 byte trong 0,12–0,26 giây, không bị CDN giữ bản cũ như đọc theo tên nhánh (tới 5 phút).
  2. **Một trang, một commit.** Mọi file của một trang được đọc ở đúng commit đó. File ở một commit không bao giờ đổi, nên giữ được lâu và không cần xóa cache.
  3. **Trang SSI theo commit của bundle.** `web/lib/ssi-bundle-loader.ts` chỉ đổi sang commit mới khi bundle ở đó đã tải xong và đúng schema. Điểm, IC, phân tích và biểu đồ vì vậy luôn cùng một lượt chạy. Commit chỉ sửa code thì không tải lại bundle. Trang và API biểu đồ dùng chung một bản trong bộ nhớ.
  4. **Chỉ dựng lại web khi code web đổi.** `ignoreCommand` bỏ qua commit chỉ có số; vẫn dựng lại khi `output/industry_map.json` đổi, vì tên công ty nằm trong bản dựng. `github.autoJobCancelation: false` để commit số đến ngay sau một PR web không hủy lượt dựng của PR đó.
  5. Bỏ hai biến môi trường chỉ dùng để thử trên máy (`GITHUB_REPOSITORY_RAW_BASE_URL`, `GITHUB_MAIN_RAW_BASE_URL`).
- **Khi GitHub trục trặc:**

  | Tình huống | Web làm gì |
  |---|---|
  | Hỏi commit lỗi hoặc treo | Dùng tiếp commit đang có, chờ tối đa 3 giây, 15 giây sau hỏi lại. Máy chủ vừa bật thì đọc theo tên nhánh |
  | Bundle ở commit mới lỗi, treo hay sai schema | Giữ nguyên bản đang có, cả IC và biểu đồ, 15 giây sau thử lại |
  | Máy chủ vừa bật và GitHub hỏng hẳn | SSI hiện bản đi kèm lần dựng web gần nhất, Gen 6 báo lỗi rõ ràng như trước. Có lại là tự lên số mới |
  - Mỗi lần lỗi có một dòng `[data] …` trong nhật ký máy chủ Vercel, để biết GitHub từ chối bao nhiêu lần.
- **Đã thử** (web cũ và web mới chạy cạnh nhau trên cùng dữ liệu thật, GitHub giả lập trả đúng nội dung từng commit):
  - 71 trang và 602 lời gọi biểu đồ giống hệt, 24 ảnh chụp ở 1280 và 390 px giống từng điểm ảnh.
  - Pipeline xuất bản khi web đang chạy: số mới lên trang sau 14,6–15,1 giây. Lượt xem nhận số mới mất 0,2–0,3 giây.
  - Máy chủ vừa bật: lượt mở đầu tiên chậm hơn bản cũ 0,2–0,45 giây vì phải tải bundle. Các lượt sau như cũ.
- **Đánh đổi:**
  - Bản web cũ có thể đọc số do pipeline mới ghi trong 1–3 phút chờ dựng web. PR đổi cấu trúc file phải để web đọc được cả hai cấu trúc.
  - Lùi bản web trên Vercel không còn lùi số. Muốn lùi số thì revert commit số; web theo ngay.
- **Quay lại nếu có sự cố:** revert commit này; lượt xuất bản kế tiếp lại dựng web như trước.

## ADR-053 — Dữ liệu v2/v4 cũ rời bản hiện tại, còn nguyên trong lịch sử Git (gói 2, bước 4) (2026-12-24)

- **Trạng thái:** ACCEPTED. Owner duyệt gói 2 ngày 24/12 với điều kiện giữ đủ dữ liệu quá khứ và hiện tại (ADR-051). Không đổi điểm, nhãn hay số trên web.
- **Vấn đề:** 972 file, 798 MiB trong bản hiện tại là của các bản đã ngừng. Mỗi lần tải đầy đủ repo vẫn kéo theo chúng: 95,6 trên 182,7 MiB nén.

  | Khu | File | Dung lượng | Lần ghi cuối |
  |---|---|---|---|
  | Sổ tín hiệu `v2f_predictions`, `_v3`, `_v4` | 21 | 340,4 MiB | 10/11/2026 (`_v3`: 18/08) |
  | Sổ kết quả `v2f_outcomes*` (9 thư mục) | 31 | 147,0 MiB | 10/11/2026 (`_v3*`: 17/08) |
  | Sổ `predictions`, `predictions_v2`, `performance` | 6 | 9,4 MiB | 24/07/2026 |
  | Màn hình v2/v4: `output/serving/current`, `latest.json` | 731 | 98,0 MiB | 10/11/2026 |
  | Kho số gốc đầu tiên: `output/shared-raw` | 183 | 203,3 MiB | 01/12/2026 |

- **Quyết định:**
  1. Gỡ các khu trên khỏi bản hiện tại của `main`. Không viết lại lịch sử Git, nên không file nào bị xóa.
  2. **Bản lưu trữ là commit `bab9295113e108a9b778c58c8a04b21883f4ddee`**, commit cuối còn đủ, nằm trong lịch sử `main`. ADR-051 dự kiến gắn nhãn; phiên làm việc này không có quyền đẩy nhãn lên GitHub (trả lời 403), và địa chỉ commit làm được đúng việc của nhãn. Owner có thể tự gắn nhãn vào commit này để dễ nhớ.
  3. Trang chi tiết tín hiệu v2/v4 đọc sổ ở commit lưu trữ (`LEGACY_ARCHIVE_REF`).
  4. Trình dựng màn hình Gen 6 chạy được khi không có `output/serving/current`. Trước đây nó dừng, dù thư mục đó không chứa bản Gen 6 nào.
  5. Hai workflow chạy tay chỉ tính lại được từ `output/shared-raw` chuyển vào `.github/workflows-archive/`. Lần chạy cuối của cả hai là 27/11.
  6. `.gitignore` chặn commit lại các khu này do nhầm; test chặn workflow đang dùng gọi tới chúng.
- **Lỗi có sẵn, sửa kèm:** trang chi tiết tín hiệu v2/v4 luôn trả 404, vì mã tín hiệu có dấu `:` mà Next đưa tham số ở dạng mã hóa. Nay mở được.
- **Ở lại `main` với đủ mọi ngày:** sổ SSI, sổ Gen 6, số gốc SSI, `output/ohlc`, `output/serving/ssi/history-bootstrap`, các file màn hình đang dùng.
- **Đã kiểm:**

  | Phép thử | Kết quả |
  |---|---|
  | Tải lại từng file bị gỡ từ GitHub ở commit lưu trữ | 972/972 giống từng byte, 798,1 MiB |
  | Dựng màn hình Gen 6 trong phiên, có và không có dữ liệu cũ | 316/316 file, 0 giá trị khác ngoài giờ tạo |
  | Dựng màn hình Gen 6 cuối ngày, có và không có dữ liệu cũ | 316/316 file, 0 giá trị khác ngoài giờ tạo |
  | Test Python, có và không có dữ liệu cũ | 492 test cùng kết quả ở hai bên; 4 file test cần gói `vnstock_quant` thì chạy trong lượt Gen 6 |
  | Web cũ và web mới trên cùng số | 71 trang và 602 lời gọi biểu đồ giống hệt |
  | Mở 17 tín hiệu cũ của sáu bản v2.3 và v4.x | Nội dung giống hệt khi sổ còn ở bản hiện tại |

- **Lấy lại một thư mục cũ:** hai lệnh ở `docs/DATA_RETENTION.md`; đã chạy thử, khoảng 6 giây cho sổ v2.3.
- **Đánh đổi:**
  - Script phân tích v2/v4 phải lấy lại sổ trước khi chạy.
  - Tải cả lịch sử repo vẫn nặng như trước. Muốn nhẹ hơn phải viết lại lịch sử, tức là mất dữ liệu, nên không làm.
- **Quay lại nếu có sự cố:** revert commit này; mọi file trở về đúng chỗ cũ.

## ADR-054 — File màn hình có nhánh riêng, chạy song song với `main` (gói 2, bước 3, giai đoạn 1) (2026-12-25)

- **Trạng thái:** ACCEPTED. Owner duyệt gói 2 ngày 24/12 (ADR-051). Không đổi điểm, nhãn, dữ liệu hay số trên web.
- **Vấn đề:** màn hình dựng lại được từ sổ cái, nên bản cũ của chúng không có giá trị, nhưng Git giữ lại hết. Hai lượt chốt ngày 24/12 thêm 33,2 MiB nén, trong đó 25,5 MiB (77%) là màn hình; sổ cái và số gốc chỉ 7,3 MiB.
- **Quyết định:**
  1. Hai nhánh mới, `serving-ssi` và `serving-gen6`. Mỗi nhánh chỉ có **một** commit, lượt sau thay cả nhánh, nên không phình.
  2. **Sổ cái và màn hình lên GitHub trong một lần đẩy, hoặc cả hai hoặc không gì cả** (`scripts/serving_branch.py`). Không có lúc nào sổ đã có phiên mới mà màn hình còn thiếu, hay ngược lại.
  3. Nếu một lượt khác vừa thay nhánh thì dừng, không ghi đè.
  4. Nhánh mang theo cài đặt để Vercel không dựng web khi có số mới. File lớn hơn 2 MB có thêm bản nén, vì cache của web từ chối mục trên 2 MB.
- **Đi hai giai đoạn, để lượt chạy trong phiên không phải thử đường mới một mình:**

  | Giai đoạn | `main` | Nhánh màn hình | Web đọc |
  |---|---|---|---|
  | 1 (ADR này) | Vẫn nhận đủ màn hình như cũ | Nhận thêm một bản giống hệt | `main` |
  | 2 (ADR riêng) | Chỉ còn sổ cái, số gốc và một file cho n8n | Nơi duy nhất giữ màn hình | Nhánh màn hình |

  - Ở giai đoạn 1, nếu đẩy nhánh màn hình lỗi thì workflow tự lùi về cách đẩy `main` cũ, có cảnh báo trong lượt chạy.
  - Sang giai đoạn 2 khi các lượt thật cho thấy nội dung hai nơi giống hệt nhau.
- **File phải ở lại `main`:** `output/serving/ssi/current/today/ssi-v4.17-independent.json`. Hai luồng n8n đang chạy (tra cứu một mã và ảnh nhóm qua Zalo) đọc đúng file này trên `main`.
- **Đã thử** (chạy nguyên văn bước "Publish" của hai workflow trên một bản GitHub dựng ở máy, với màn hình thật):

  | Tình huống | Kết quả |
  |---|---|
  | SSI và Gen 6 xuất bản bình thường | 116/116 và 315/315 file giống `main`; mất 2,9–3,7 giây và 6,2–6,8 giây |
  | Có người đẩy vào `main` giữa chừng | Cả hai commit đều còn, màn hình đúng lượt mới |
  | GitHub từ chối nhánh màn hình | Lùi về đẩy `main`, lượt chạy vẫn xanh kèm cảnh báo; lượt sau tự đuổi kịp |
  | Cố ý làm hỏng từng khóa an toàn trong code | Test tương ứng báo đỏ (4/4) |
- **Quay lại nếu có sự cố:** revert commit này; hai nhánh có thể xóa mà không mất dữ liệu.

## ADR-055 — Dashboard đọc màn hình ở nhánh riêng (gói 2, bước 3, giai đoạn 2a) (2026-12-25)

- **Trạng thái:** ACCEPTED (chỉ web; điểm, nhãn và dữ liệu không đổi). Owner duyệt gói 2 ngày 24/12 (ADR-051). Chỉ gộp sau khi một lượt chạy thật cho thấy hai nhánh giống hệt `main`, đúng điều kiện của ADR-054.
- **Vấn đề:**
  - `main` chỉ thôi nhận màn hình được khi không còn trang nào đọc màn hình ở đó.
  - Bản SSI đi kèm web là một file mà pipeline ghi vào `web/` mỗi lượt, nên cũng phải bỏ. Nhưng nó đang là chỗ dựa duy nhất khi máy chủ vừa bật đúng lúc GitHub hỏng. Gen 6 thì không có chỗ dựa nào.
  - Cache của Next từ chối mục trên 2 MB, nên mỗi lần mở Lịch sử Gen 6 là một lần tải lại file 7 MB.
- **Quyết định:**
  1. **Màn hình ở nhánh nào thì đọc ở nhánh đó** (`branchOf` trong `web/lib/data-source/branch-heads.ts`): SSI ở `serving-ssi`, Gen 6 ở `serving-gen6`, phần còn lại ở `main`. Một câu hỏi lấy commit của cả ba nhánh. Test giữ bảng này khớp với script xuất bản.
  2. **Bỏ bản SSI đi kèm web.** Thay vào đó, cache của Next nhớ commit gần nhất đã hỏi được và các file đã đọc ở commit đó. Cache này nằm ngoài máy chủ, nên máy chủ vừa bật vẫn có số, cho cả SSI lẫn Gen 6.
  3. **File lớn đọc qua bản nén** mà pipeline ghi cạnh nó, để cache giữ được.
  4. **Lịch sử SSI đọc từ file riêng của từng bản chấm điểm**, cùng commit với bundle. Bundle giữ lịch sử mọi phiên nên bản nén thêm 24–38 KiB mỗi phiên; để chung thì khoảng 15–25 phiên nữa quá cỡ của cache. File riêng chỉ thêm 4,5 KiB mỗi phiên, tức còn khoảng 300 phiên. Pipeline bỏ phần lịch sử khỏi bundle ở PR sau (E14.7).
- **Khi GitHub trục trặc:**

  | Tình huống | Web làm gì |
  |---|---|
  | Hỏi commit lỗi hoặc treo | Dùng tiếp commit đang có, chờ tối đa 3 giây, 15 giây sau hỏi lại |
  | Bundle ở commit mới lỗi, treo hay sai schema | Giữ nguyên bản đang có, cả IC và biểu đồ, 15 giây sau thử lại |
  | Máy chủ vừa bật và GitHub hỏng hẳn | SSI và Gen 6 hiện số của lượt gần nhất mà trang đó đã được mở |
  | Như trên, và cache cũng trống | Báo lỗi rõ ràng; GitHub chạy lại là tự lên số |
  | Thiếu một nhánh | Chỉ bộ tính của nhánh đó báo lỗi, bộ còn lại chạy bình thường |
- **Đã thử** (web cũ và web mới chạy cạnh nhau trên màn hình thật của lượt 23:30 ngày 24/12, GitHub giả lập có đủ ba nhánh):
  - 71 trang và 602 lời gọi biểu đồ giống hệt, không lệch một chữ số nào. JavaScript và CSS gửi xuống trình duyệt giống từng byte.
  - 9 kịch bản hỏng đúng như bảng trên.
  - Pipeline xuất bản khi web đang chạy: số mới lên trang sau 14,0–14,7 giây; xuất bản SSI không động tới Gen 6.
  - Mở Lịch sử Gen 6 nhiều lần: trước đây lần nào cũng tải lại file 7 MB, giờ chỉ lần đầu tải bản nén 0,8 MB.
  - Lượt mở đầu tiên của máy chủ vừa bật: 1.061 → 758 ms khi cache còn, 1.182 → 1.323 ms khi cache trống. Các lượt sau như cũ. Gói máy chủ của web 53 → 23 MB.
- **Quay lại nếu có sự cố:** revert commit này, miễn là `main` còn nhận màn hình. Sau khi `main` thôi nhận thì phải revert phần đó trước.

## ADR-056 — `main` thôi nhận màn hình (gói 2, bước 3, giai đoạn 2b) (2026-12-25)

- **Trạng thái:** ACCEPTED, chạy trên production từ 15:58 ngày 25/12. Owner duyệt gói 2 ngày 24/12 (ADR-051). Không đổi điểm, nhãn hay dữ liệu.
- **Vấn đề:** dashboard đã đọc màn hình ở hai nhánh riêng, nên bản ghi thêm trên `main` chỉ còn làm repo phình: 77% dung lượng của mỗi lượt chốt ngày.
- **Quyết định:**
  1. **`main` chỉ nhận sổ cái, số gốc, các file trạng thái nhỏ và một màn hình cho n8n** (`output/serving/ssi/current/today/ssi-v4.17-independent.json`). 435 file màn hình rời bản hiện tại; các bản cũ vẫn ở trong lịch sử của `main`.
  2. **Sổ và màn hình lên GitHub trong một lần đẩy, hoặc cả hai hoặc không gì cả.** Bỏ đường lùi "chỉ đẩy `main`" của giai đoạn 1, vì nó sẽ để sổ đi trước màn hình. Nếu đẩy hỏng cả 5 lần thì lượt chạy báo đỏ. Số gốc đã lưu từ trước, nên lượt kế tiếp, hoặc chạy lại đúng bản thu đó, sẽ xuất bản đủ.
  3. **Luật "phiên đã chốt" (ADR-043) đọc phiên đang phục vụ từ sổ cái**, không từ màn hình nữa.
  4. **Gen 6 lấy màn hình mới nhất của cả hai bên về trước khi tính:** của mình để giữ danh sách MUA gần nhất khi một bản chấm không còn mã MUA nào, của SSI để đối chiếu. SSI chỉ cần màn hình Gen 6 cho bước giám sát, và bước này không chặn: SSI vẫn chạy khi Gen 6 tắt hoặc lỗi.
  5. **Dọn hai workflow cũ:** `vnstock6_native_production.yml` (chạy lần cuối 27/11, ghi thẳng màn hình lên `main`, không có luật chốt phiên) vào `workflows-archive/`; bỏ job sửa dữ liệu một lần của ngày 23/11.
- **Ai đang đọc màn hình trên `main`, và sau ADR này ra sao:**

  | Nơi đọc | Sau ADR này |
  |---|---|
  | Dashboard | Hai nhánh màn hình (ADR-055) |
  | Hai luồng Zalo trên n8n | Không đổi, file vẫn ở `main` và cập nhật mỗi lượt |
  | Hai workflow production, web CI | Lấy về bằng `python -m scripts.serving_branch restore` |
  | Quy trình phân tích cổ phiếu (`AGENTS.md`, `docs/STOCK_ANALYSIS_GEN6_SOURCE.md`) | Tài liệu đã đổi sang nhánh `serving-gen6`, đường dẫn file giữ nguyên |
  | Công cụ ngoài repo trỏ thẳng vào `main` | Nhận lỗi 404, không nhận nhầm số cũ; `output/serving/README.md` chỉ chỗ mới |
- **Đã thử** (chạy nguyên văn các bước của hai workflow trên một bản GitHub dựng ở máy, với bản thu và màn hình thật của lượt 23:30 ngày 24/12):

  | Tình huống | Kết quả |
  |---|---|
  | SSI tính trong bản tải không có màn hình | 116/116 file, mọi số giống bản đang phục vụ; chỉ ba giờ dựng trong `ic.json` khác |
  | Gen 6 dựng trong bản tải không có màn hình | 315/315 file, giống như trên; đối chiếu với SSI lệch 0 |
  | Nhánh của Gen 6 hoặc của SSI bị xóa | Gen 6 vẫn xuất bản đủ 315 file và tự tạo lại nhánh của mình; thiếu nhánh SSI thì chỉ bước đối chiếu báo thiếu |
  | GitHub từ chối nhánh màn hình | `main` và nhánh đều giữ nguyên bản trước, lượt chạy báo đỏ |
  | Có người đẩy vào `main` giữa chừng | Cả hai commit đều còn, màn hình đúng lượt mới |
  | Dashboard khi `main` không còn màn hình | 71 trang và 602 lời gọi biểu đồ giống hệt bản đang chạy |
  | Luật "phiên đã chốt" cũ và mới, trên 130 lượt xuất bản từ 12/12 | SSI 402/402 quyết định giống nhau. Gen 6 334/378; 44 chỗ khác đều ở 11 lượt ngày 15–21/12, lúc màn hình Gen 6 đang chậm hơn sổ, tức là sổ đúng |
  | Làm lại trên `main` đã có v5.0 (ADR-058), bản thu 14:25 ngày 25/12 | 120/120 màn hình và sổ 400 dòng giống bản đang phục vụ, trừ giờ tạo file và bảng độ ổn định trong phiên; bảng này đổi vì sổ trong phiên có thêm ba lượt sáng 24/12 (E14.8), bỏ ba lượt đó thì giống hệt. `main` chỉ nhận sổ và file Zalo, nhánh đủ 127 file |
- **Dung lượng:** bản hiện tại của `main` còn 2.279 file, 1.477 MiB (trước đó 2.712 file, 1.597 MiB). Đo trên lịch sử thật, đã nén: tuần 18–25/12 `main` nhận 151,3 MiB, không tính màn hình thì 65,3 MiB, trong đó 12,6 MiB là đáp án mẫu của thư viện chỉ báo chỉ ghi một lần. Phần lặp lại mỗi tuần vì vậy còn khoảng 53 MiB: bản thu số gốc, băng lệnh, ảnh Zalo và hai sổ. Riêng năm lượt trong phiên ngày 25/12, màn hình là 2,9–5,0 MiB mỗi lượt.
- **Cập nhật 02/01/2027 (E14.9), số đo của một tuần thật:** từ 00:43 ngày 26/12 tới 08:40 ngày 02/01, `main` nhận **54,6 MiB** đã nén, tuần 18–25/12 là 151,3. Trong tuần có 4 phiên, một lượt tuần và 6 bản thu của ngày nghỉ 01/01.

  | Khoảng thời gian | MiB |
  |---|---:|
  | Cuối tuần 26–27/12 | 2,0 |
  | Phiên 28/12 | 15,1 |
  | Phiên 29/12 | 13,6 |
  | Phiên 30/12 | 12,0 |
  | Phiên 31/12 | 12,6 |
  | Ngày nghỉ 01/01 tới sáng 02/01 | 2,7 |
  | Cộng từng ngày | 58,0 |
  | Đo một lần cho cả tuần | 54,6 |

  - Đo một lần ra ít hơn cộng từng ngày, vì phần giống nhau giữa các ngày chỉ lưu một lần. Quy ra tuần đủ 5 phiên: thay ngày nghỉ bằng một phiên trung bình (13,3 MiB) rồi nhân với 54,6/58,0, được khoảng **65 MiB**. Hai con số ước trước đây đều lệch: 53 MiB ở dòng trên là thấp, 90 MiB tính ngày 28/12 là cao vì cộng từng lượt đo riêng.
  - GitHub tự báo 1.007.430 KiB lúc 00:50 ngày 26/12 và 1.062.453 KiB lúc 08:40 ngày 02/01, tăng 53,7 MiB, khớp với số đo. Trong tuần, hai nhánh màn hình được thay 33 và 29 lần, cộng lại gần 400 MiB, và phần này không dồn vào con số của GitHub.
  - Nhóm lớn nhất: ảnh Zalo 10,0; băng lệnh 9,3; báo cáo tài chính 8,8; sổ SSI 8,4; sổ Gen 6 5,2; file điểm cho Zalo 2,6. Không nhóm nào tăng đáng kể từ ngày 28/12. Chỗ còn giảm được nằm ở E14.16.
- **Kết quả trên production:** hai lượt chốt ngày đầu tiên theo cách ghi mới, so với lượt cuối theo cách cũ.

  | | 23:30 ngày 24/12 (cách cũ) | 17:15 ngày 25/12 (chạy tay) | 23:30 ngày 25/12 (tự động) |
  |---|---|---|---|
  | `main` nhận thêm, đã nén | 7,0 MiB | 3,6 MiB | 3,3 MiB |
  | Tải repo, SSI / Gen 6 | 95 / 12 giây | 17 / 18 giây | 16 / 16 giây |
  | Từ lúc có màn hình mới tới lúc web hiện số, SSI / Gen 6 | ≤ 11 / ≤ 19 giây | 10 / 16 giây | không đo; web nhận lệnh làm mới sau 8 / 12 giây |
  | Cả lượt, hai bên | 47,2 phút | 47,6 phút | 47,7 phút |
  | Sổ SSI của phiên | 300 dòng, 3 bản | 400 dòng, 4 bản | 400 dòng, 4 bản |

  - Ở cả hai lượt, `main` chỉ nhận sổ cái, số gốc, file trạng thái và file Zalo; mỗi nhánh màn hình có đúng một commit.
  - Các ngày cũ trong sổ không đổi, ngoài 900 kết quả vừa đến hạn, khớp 900/900 với số tính tay từ nến ngày.
  - `/api/dashboard-parity` PASS, log không có lỗi, web 0 lỗi runtime. Chạy code web trên đúng dữ liệu đó ở máy: 32/32 trang mở đúng, 700/700 điểm trên tab Hôm nay khớp sổ.
  - Chưa có lượt trong phiên nào chạy theo cách ghi mới. Lượt đầu tiên là 09:25 ngày 28/12, dùng chung bước xuất bản với lượt chốt ngày (E14.9).
- **Quay lại nếu có sự cố:** revert commit này; web không bị ảnh hưởng vì vẫn đọc hai nhánh, và lượt kế tiếp ghi lại màn hình lên `main`. Muốn revert ADR-055 thì phải revert ADR này trước. Đã dựng thử bản lùi trên `main` ngày 25/12, 386 test đạt. Từ PR #226, có bốn file phải sửa tay:
  - `PROJECT_STATE.md`: giữ bản mới.
  - `tests/test_ssi_independent_pipeline.py`: giữ cả dòng `CONFIG_PATH` lẫn dòng `WEB_DATA`.
  - `output/history/ssi-independent/intraday/2026-12-24.jsonl` và `docs/SSI_DATA_COMPLETENESS_20261225.md`: lấy lại từ `main`. Commit này đã thêm hai phần đó, nên revert sẽ xóa mất 9 dòng sổ bù (E14.8).

## ADR-057 — Thư viện chỉ báo có tên gọi và định nghĩa dễ hiểu (2026-12-25)

- **Trạng thái:** ACCEPTED (chỉ phần chữ và trang web; công thức, điểm và nhãn không đổi). Owner yêu cầu ngày 25/12: chỉ báo đã có trên web nhưng chưa có tên (ví dụ Bollinger) và định nghĩa dễ hiểu hơn.
- **Vấn đề:** trang `/thu-vien` chỉ hiện mã hàm và công thức; 373 trên 434 mục không có tên, chỉ 61 mẫu nến là có. Người không viết code không biết `ta.bbands` là dải Bollinger. Gõ "bollinger" ra 2 mục nhưng không có chính dải Bollinger; gõ "sức mạnh tương đối" (RSI) ra 0; gõ "dòng tiền tự do" ra 2 mục, không mục nào là FCF.
- **Quyết định:**
  1. **Mỗi hàm có bốn phần chữ:** tên thường gọi, tên quốc tế, định nghĩa bằng lời, cách đọc con số. Tham số, đầu vào, cột kết quả và ký hiệu trong công thức cũng có lời giải nghĩa.
  2. **Viết ở một chỗ:** `foundation/quant/spec/glossary.md`. Lệnh sinh danh mục ghép vào `catalog.json`; trang web và lệnh tra cứu cùng đọc file đó. Muốn đổi cách gọi thì chỉ sửa file này, không phải dựng lại web.
  3. **"Cách đọc" là cách hiểu phổ biến trên thị trường.** Trang ghi rõ đây không phải khuyến nghị mua bán và không phải luật chấm điểm của SSI. Hàm nào đang vào điểm thì xem mục "Nơi dùng".
  4. **CI chặn thiếu sót:** thêm hàm mà thiếu tên, thiếu định nghĩa, thiếu nghĩa của tham số, hoặc còn sót dòng của hàm đã bỏ thì test đỏ. Phần chữ chỉ được đọc khi tra cứu, nên sai chữ không làm hỏng lượt tính điểm.
  5. **Danh mục chỉ thêm trường,** giữ `schema_version` 1. Web bản cũ đọc danh mục mới và web bản mới đọc danh mục cũ đều chạy, nên không có khoảng lỗi khi lên bản.
- **Đã thử:**
  - Mở đủ 434 trang chi tiết: trang nào cũng có tên, định nghĩa và cách đọc.
  - Bấm thử tìm, lọc, xem thêm, mở mục, quay lại, tải lại ở 1280 và 390 px: 0 lỗi, 0 tràn ngang.
  - Tìm "bollinger", "nến búa", "roe", "p/e", "sức mạnh tương đối": mục đúng đứng đầu.
  - Danh sách nặng thêm 7,5 KiB khi truyền tải (26,3 → 33,8 KiB), thời gian trả trang như cũ.
- **Sửa kèm:** tham số `d` của `ta.stoch` và `ta.stochrsi` trước đây bị ẩn và bị từ chối khi gọi theo mã, giờ dùng được. Production không truyền tham số này nên không bị ảnh hưởng.
- **Quay lại nếu có sự cố:** revert commit này. Chỉ trang Thư viện và lệnh tra cứu đổi theo.

## ADR-058 — v5.0 chạy thử: 10 chỉ báo trong 5 nhóm, chấm cạnh v4.17–4.19 (2026-12-25)

- **Trạng thái:** ACCEPTED. Owner yêu cầu ngày 25/12: rà chỉ báo của `ssi_quant` chưa có trong điểm, chỉ báo nên bỏ, cách chia nhóm, và tạo bản 5.0. Cùng ngày, sau khi đọc kết quả đo, owner duyệt cho v5.0 chạy song song với các bản đang dùng, đưa ngay lên dashboard, và màn hình nào còn hiện chỉ báo của bản khác thì đổi cho đúng v5.0. Bản chính vẫn là v4.19; điểm và nhãn của v4.17–4.19 không đổi.
- **Vấn đề** (tính lại mọi chỉ báo cho 100 mã trong 501 phiên từ 12/2024 đến 12/2026, chỉ dùng số đã có tại ngày chấm):
  - Ba bản v4 không xếp hạng được cổ phiếu: IC 5 phiên từ −0,004 đến +0,004.
  - Trọng số khai báo khác trọng số thật (phần mà nhóm đóng góp vào chênh lệch điểm giữa các mã trong một phiên). Ở v4.18, Hồi về trung bình khai 50% nhưng thật 75%; ở v4.19, Tăng trưởng khai 35% nhưng thật 68%.
  - Hai nhóm chống nhau: Hồi về trung bình và Bứt phá tương quan thứ hạng −0,64, ngược dấu ở 74% số lượt chấm.
  - `fund_core` thưởng nợ vay cao: thành phần D/E có IC −0,034 (t −2,5), tức chấm ngược.
- **Quyết định:**
  1. **Thêm profile `ssi-v5.0-shadow-independent`**, chấm trên cùng dữ liệu ở mỗi lượt. Công thức nằm ở file riêng `scripts/ssi_v5_scoring.py`; trọng số nằm ở `config/ssi_independent.json`. Lý do chọn từng chỉ báo: `docs/V5_SCORING.md`.
  2. **Profile có nhãn chạy thử (`stage: shadow`).** Trường chạy thử của ADR-040 vốn không được vào điểm. Từ nay một profile chạy thử được chấm bằng trường chạy thử, với điều kiện trường đó khai tên profile trong `used_by`. Profile còn nhãn này không thể là bản chính; test chặn cả hai điều.
  3. **Bản chạy thử không được làm hỏng bản đang dùng.** v5.0 lỗi thì lượt chạy công bố ba bản kia và in cảnh báo. Lịch sử v5.0 nằm ở file riêng, không vào bundle.
  4. **Trên web, v5.0 chỉ thêm chứ không đổi.** Có cột, ô chọn và nhãn "chạy thử" riêng. Danh sách, thứ tự và số đếm của tab Hôm nay mặc định vẫn tính trên các bản đang dùng. Ô "Theo bản" cho xem riêng mã mà một bản chọn, xếp theo điểm của bản đó.
  5. **Màn hình của một bản chỉ hiện thứ bản đó dùng để chấm.** Web nhận ra công thức từ nhóm mà dòng dữ liệu mang (`formulaOf` trong `web/lib/interpret.ts`), không hỏi tên bản. Khi chọn v5.0:
     - Biểu đồ vẽ đỉnh và đáy 52 tuần, đường thẳng 20 phiên và vùng nén giá, thay cho EMA, Supertrend và Bollinger. Mở sẵn 252 phiên, đúng khoảng mà chỉ báo vị trí giá đang nhìn. Hình chỉ để xem; số vào điểm luôn đọc từ pipeline.
     - Danh sách tab Mua hiện P/E và P/B thay cho khối ngoại; sắp được theo P/E, biến động riêng và mức tăng lợi nhuận.
     - Tab Hôm nay bỏ khối 20 số thô của v4 (RSI, MACD, OBV…), còn thanh khoản, ATR và biên 52 tuần. Trang chi tiết tín hiệu hiện 5 nhóm với phần điểm mỗi nhóm góp.
     - Tab Phân tích chỉ xét 10 số thô mà v5.0 chấm, cộng thanh khoản và vốn hóa. Tab Chất lượng (IC) chỉ giải nghĩa nhóm và thuật ngữ của v5.0.
  6. **Lên bản chính là quyết định khác, owner duyệt riêng.** Đề xuất: mốc 30 phiên chỉ để dừng sớm, mốc 100 phiên mới xét lên. Trượt các điều kiện đề xuất trên 501 phiên đã đo: ở 30 phiên, công thức tốt đỗ 61% còn công thức vô dụng đỗ 27%; ở 100 phiên là 84% và 6%. Chi tiết trong `docs/V5_SCORING.md`.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **Cả v5.0 chạy thử cạnh v4** (chọn) | Đo được cả công thức trên số forward; bản đang dùng không bị đụng | Thêm một bản phải theo dõi; số forward cho IC từng chỉ báo nhưng không tách được tác động của từng thay đổi |
  | Sửa v4.18 từng chỉ báo, mỗi chu kỳ một thay đổi | Biết rõ từng thay đổi | Khoảng 15 thay đổi × 30 phiên là gần hai năm |
  | Thay ngay bản chính | Dùng được ngay | Trái quy tắc chạy thử trước; v4.19 từng có IC +0,222 trên mẫu 21 phiên, đo 501 phiên còn +0,004 |
- **Kết quả đo trên quá khứ:** IC 5 phiên +0,092 (t 7,2); riêng từ 01/04/2026 là +0,085 (t 4,7). Nhóm 20% điểm cao nhất lời hơn thị trường 0,36% mỗi 5 phiên sau phí (t 3,8), ba bản v4 lỗ 0,23–0,40%. Rổ BUY chỉ hơn 0,13% (t 1,5), chưa đủ chắc. Lặp lại đúng quy trình chọn mà chỉ dùng số quá khứ thì IC là +0,042 đến +0,057, nên kỳ vọng khoảng +0,04 đến +0,06.
- **Đã thử** (một lượt production đầy đủ trên release `20261225T042539Z-b94e0df6`, code cũ và code mới cạnh nhau):

  | Kiểm tra | Kết quả |
  |---|---|
  | Điểm, nhãn, lịch sử, IC của v4.17–4.19 | Không giá trị nào đổi |
  | v5.0 ngày 25/12, 11:25 | 100/100 mã đủ 10 chỉ báo; 17 STRONG BUY, 35 BUY, 33 NEUTRAL, 9 SELL, 6 STRONG SELL |
  | Tab Hôm nay, 48 cách lọc và sắp xếp | Cùng danh sách, cùng thứ tự |
  | Biểu đồ của v4 và Gen 6, web cũ và web mới, 10 trạng thái bấm × 3 trang | Giống hệt từng ký tự |
  | Hình vẽ của v5.0 so với số pipeline | 100/100 mã khớp đỉnh, đáy, R² và cờ nén; cờ nén khớp ở cả 73.864 phiên-mã |
  | Cố ý làm v5.0 lỗi (test tự động) | Ba bản kia vẫn công bố, có dòng cảnh báo |
  | Code cũ chạy trên sổ đã có dòng v5.0 | Chạy bình thường, công bố ba bản |
  | Web **cũ** đọc dữ liệu có v5.0 | **5 tab SSI báo lỗi**, vì web cũ đòi mọi bản đủ 17 chỉ báo |
- **Kết quả trên production** (25/12, PR #225, `4a0199c`, Vercel READY 15:15 ICT):
  - Lượt đầu tiên có v5.0 công bố lúc 15:18, tính trên bản thu 14:25 đang phục vụ: 400 dòng, không cảnh báo. 300 dòng của v4.17–4.19 không đổi điểm hay nhãn.
  - Hai luồng Zalo trên n8n đọc file cố định của v4.17 nên không bị ảnh hưởng.
  - Diễn tập bằng bản chốt ngày 24/12: kết quả như trên. Mã KDC đứng nguyên giá 20 phiên nên không tính được R²; chỉ báo này bị loại khỏi điểm của mã đó, không tính là 0.
- **Thứ tự lên bản là bắt buộc: web trước, pipeline sau.** Gộp sau khi lượt 14:25 đã công bố (khoảng 14:45) và trước 22:30; chờ Vercel báo READY và mở thử `/ssi/today`; lượt 23:30 là lượt đầu tiên có v5.0. Nếu Vercel lỗi thì revert trước 23:30.
- **Đánh đổi:**
  - **Đây là ngoại lệ của quy tắc "mỗi chu kỳ đúng 1 thay đổi"** (CLAUDE.md): v5.0 đổi cả bộ chỉ báo, nhóm và trọng số cùng lúc. Lý do chấp nhận: v5.0 đứng cạnh, không sửa bản nào đang dùng. Owner đã duyệt ngoại lệ này ngày 25/12.
  - **v5.0 nghiêng về ngân hàng:** 49% rổ 20% điểm cao nhất là ngân hàng, trong khi ngân hàng chiếm 18/100 mã. Khoảng 40% phần lời gộp đến từ việc nghiêng ngành này. So từng mã với đúng ngành của nó thì rổ vẫn lời ròng 0,17% mỗi 5 phiên (t 2,8).
  - Bundle SSI nén từ 980 lên 1.134 KiB. Trần cảnh báo 1.465 KiB sẽ tới sau khoảng 9–14 phiên thay vì khoảng 15/01/2027, nên E14.7 cần làm sớm hơn, trước 07/01/2027.
  - Sổ dự báo mỗi ngày thêm 100 dòng, khoảng 1,2 MB (nén 84 KiB).
- **Quay lại nếu có sự cố:** gỡ `ssi-v5.0-shadow-independent` khỏi `scoring_versions` và `profiles` trong `config/ssi_independent.json`, rồi chạy một lượt tính lại trên bản thu đang phục vụ (khoảng 2,5 phút) hoặc chờ lượt kế tiếp. Không phải đụng tới web; trong lúc chờ, web vẫn hiện màn hình đã công bố. Đã diễn tập ngày 25/12 trên `2592635` với dữ liệu production: 198 test của lượt chạy đạt, 300 dòng của ba bản v4 giống bản đang công bố ở mọi trường, màn hình không còn file nào của v5.0, 5 tab SSI mở được, link cũ trỏ vào v5.0 mở ra v4.19. Đừng revert `4a0199c`: từ khi có ADR-056, lệnh này xung đột ở 5 file. Dòng v5.0 của các ngày trước vẫn ở trong sổ; dòng của đúng ngày đang chạy bị bỏ khi file ngày đó được ghi lại, và còn trong lịch sử Git.

## ADR-059 — v5.0 chấm thêm cung cầu đặt lệnh và dòng tiền trong phiên: 15 chỉ báo, 7 nhóm, đèn "Nhịp trong phiên" (2026-12-25)

- **Trạng thái:** ACCEPTED. Ngày 25/12 owner nêu: khối ngoại và bid/ask trong phiên là chỉ báo quan trọng, v5.0 đang có ít chỉ báo, cần phương án tốt hơn. Trong bốn phương án (A: chỉ thêm đèn; B: chỉ thêm nhóm đặt lệnh; C: cả hai; D: đưa thẳng khối ngoại và bid/ask vào điểm), owner chọn **C và D, sửa thẳng vào bản hiện tại**. Bản hiện tại được hiểu là v5.0 đang chạy thử. Bản chính vẫn là v4.19; điểm và nhãn của v4.17–4.19 không đổi.
- **Vấn đề:** v5.0 không đọc gì từ sổ lệnh và dòng tiền. Ở lượt trong phiên, điểm chỉ đổi theo giá, trong khi khối ngoại, khớp chủ động và bid/ask được thu ở mọi lượt mà không dùng.
- **Quyết định:**
  1. **Nhóm Cung cầu đặt lệnh (20% điểm)** đọc lệnh đặt của các phiên trước: cỡ lệnh mua so với cỡ lệnh bán (10 phiên, ±5) và lượng đặt mua so với lượng khớp (3 phiên, ±3). Nguồn chốt số này vào sáng hôm sau, nên không dùng số của chính ngày chấm.
  2. **Nhóm Dòng tiền trong phiên (10% điểm):** khối ngoại ròng trên giá trị khớp (±3), phần mua chủ động (±2), bid/ask ba mức giá (±1). Phải có khối ngoại và thêm ít nhất một chỉ báo, không đủ thì bỏ cả nhóm. Năm nhóm cũ giữ nguyên tỷ lệ với nhau và nhận 70% còn lại.
  3. **Đèn "Nhịp trong phiên"** là giá trị của nhóm trên: Thuận từ +0,30, Ngược từ −0,30, còn lại Trung tính. Pipeline ghi trường `session_light`; web chỉ đổi thành chữ và màu.
  4. **Sửa v5.0 tại chỗ, không tạo v5.1.** Định nghĩa đổi thành `ssi-v5-signal-defs-2`, tính theo `5.0.1`. Dòng v5.0 chấm theo định nghĩa cũ rời khỏi số forward (`shadow_forward_eligible = false` lúc đo); sổ không bị sửa. Đồng hồ 30 và 100 phiên đếm từ phiên đầu tiên có lượt chốt chấm theo định nghĩa mới.
  5. **Độ tin cậy HIGH cần ít nhất nửa số nhóm cùng hướng:** 4/7 với v5.0, vẫn 3/6 với v4. Nếu giữ ngưỡng 3, số mã HIGH của v5.0 ở lượt 17:15 tăng từ 65 lên 85 chỉ vì có thêm nhóm; với ngưỡng mới là 48.
  6. **Độ ổn định trong phiên của bản chạy thử chỉ so các lượt cùng định nghĩa.** Mỗi dòng snapshot ghi thêm `definitions`.
  7. **Web lấy nhóm từ chính dòng dữ liệu.** Dòng v5.0 chấm trước ADR này vẫn hiện 5 nhóm. Nhóm có chỉ báo nhưng pipeline không tính thì ghi "không tính vào điểm" kèm lý do.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **Cả hai nhóm, 20% và 10%, cộng đèn** (chọn) | Tốt hơn ở cả lượt trong phiên lẫn lượt chốt | Khối ngoại làm IC 5 phiên của lượt chốt giảm 0,003 |
  | Chỉ thêm đèn | Không đụng tới điểm | Khối ngoại và bid/ask không vào điểm, trái ý owner |
  | Khối ngoại 20% điểm | Nặng ký đúng như cảm nhận | IC 5 phiên của lượt chốt giảm từ +0,103 còn +0,084 |
  | Dòng tiền trong phiên 20–30% | Lượt trong phiên nhạy hơn | Xếp hạng 20 phiên xấu đi; ở 30%, lượt chốt giảm 0,016 (t −2,4) |
  | Tạo v5.1 chạy cạnh v5.0 | So được hai công thức trên số forward | Thêm một bản phải theo dõi; owner yêu cầu sửa thẳng. v5.0 mới có một ngày số nên không mất gì đáng kể |
- **Kết quả đo trên quá khứ** (chi tiết ở `docs/V5_SCORING.md`):

  | Phép đo | 10 chỉ báo | 15 chỉ báo |
  |---|---:|---:|
  | Lượt chốt, 501 phiên: IC 5 phiên | +0,092 | +0,104 (chênh t 2,7) |
  | Lượt chốt, 501 phiên: IC 20 phiên | +0,156 | +0,172 (chênh t 2,8) |
  | Rổ BUY hơn thị trường sau 5 phiên, sau phí | +0,13% (t 1,5) | +0,31% (t 3,1) |
  | Lượt trong phiên, 80 phiên: IC tới giá đóng cửa | +0,054 | +0,096 (chênh t 7,4) |
  | Lượt trong phiên, 80 phiên: IC 5 phiên | +0,081 | +0,107 (chênh t 2,8) |

  Hai dòng 501 phiên chưa có nhóm Dòng tiền trong phiên vì nhóm này chưa đủ hai năm số liệu.
- **Đã thử** (dựng trọn một lượt production trên release `20261225T101648Z-5c734815` của lượt 17:15 ngày 25/12):

  | Kiểm tra | Kết quả |
  |---|---|
  | Điểm và nhãn của v4.17–4.19, 300 dòng | Không giá trị nào đổi |
  | Độ phủ của v5.0 | 99/100 mã đủ 15 chỉ báo; VIC thiếu khối ngoại vì giao dịch thỏa thuận lớn hơn giá trị khớp |
  | Nhãn v5.0, 10 → 15 chỉ báo | STRONG BUY 15 → 3, BUY 33 → 33, NEUTRAL 34 → 52, SELL 11 → 10, STRONG SELL 7 → 2; 39 mã đổi nhãn |
  | Đèn lúc 17:15 | 35 Thuận, 46 Trung tính, 18 Ngược, 1 thiếu dữ liệu |
  | Số pipeline so với bộ tính độc lập lúc nghiên cứu | Mọi số hai bên cùng có đều bằng nhau (lệch lớn nhất 5e-07). Đèn lượt 14:25 trùng 100/100 mã; lượt 09:25 trùng 83/98, xem dòng dưới |
  | Mua chủ động ở lượt 09:25 | Bản nghiên cứu bỏ chỉ báo này khi khớp chủ động chưa tới nửa khối lượng, thường do khớp mở cửa ATO. Pipeline vẫn dùng vì sổ khớp lệnh đã đủ. Đo trên 75 lượt 09:xx, hai cách cho IC như nhau (chênh dưới 0,007, \|t\| ≤ 1,8) |
  | Web, dữ liệu mới và dữ liệu đang chạy, 1.280 và 390 px, sáng và tối | 0 lỗi, 0 tràn ngang; đèn trên màn hình trùng số pipeline ở 36/36 mã BUY; v4 và dòng cũ không có đèn |
- **Đánh đổi:**
  - **Ngoại lệ của quy tắc "Bump `SCORING_VERSION`"** (CLAUDE.md): công thức đổi mà tên bản giữ nguyên, theo yêu cầu của owner. Chấp nhận được vì v5.0 đang chạy thử, mới có một ngày trong sổ, và mục 4 đưa các dòng cũ ra khỏi số đo.
  - Hai chỉ báo đặt lệnh được chọn sau khi đã nhìn kỳ kiểm chứng, và dòng tiền trong phiên mới có 80 phiên. Kỳ vọng thực tế vẫn là IC khoảng +0,04 đến +0,06.
  - Nhãn BUY và STRONG BUY ít hơn. Rổ BUY phải thay 37% mỗi 5 phiên, trước là 27%.
  - Bundle SSI nén tăng 17 KiB (1.155 lên 1.172 KiB), nên hạn của E14.7 vẫn là trước 07/01/2027.
- **Quay lại nếu có sự cố:** tắt riêng v5.0 bằng cấu hình như ADR-058, hoặc revert commit của ADR này để về công thức 10 chỉ báo rồi chạy một lượt tính lại.

## ADR-060 — v5.0 đưa Rơi sâu, Chất lượng doanh nghiệp, Tự doanh vào lại điểm và có kế hoạch mua riêng: 19 chỉ báo, 10 nhóm (2026-12-26)

- **Trạng thái:** ACCEPTED. Owner hỏi vì sao v5.0 bỏ ba nhóm này. Trong bốn phương án (A: giữ nguyên; B: rơi sâu vào điểm theo mức rơi của thị trường, tự doanh thành đèn; C: tự doanh 5% điểm; D: đưa cả ba vào lại), owner chọn **B và D, kèm yêu cầu xác định lại công thức và tỷ trọng**. Owner cũng chỉ ra giá mua của v5.0 trùng v4.19 (MSB 15,85). Sửa thẳng vào v5.0 đang chạy thử, không tạo v5.1. Bản chính vẫn là v4.19; điểm, nhãn và các mức giá của v4.17–4.19 không đổi.
- **Vấn đề:**
  - *Rơi sâu bị bỏ sót.* Lần chọn của ADR-058 chỉ nhìn trung bình mọi phiên, ở đó nhóm Hồi về trung bình của v4.17 có IC 5 phiên −0,005. Tách theo mức rơi của VN-Index thì nhóm này đúng khi thị trường thấp hơn đỉnh 60 phiên từ 8% (+0,109, t 3,0) và sai lúc bình thường (−0,031).
  - *Bốn bản dùng chung một giá mua.* `entry` là giá thị trường chép lại; cắt lỗ và chốt lời là 1,5 / 2 / 3 ATR ở mọi bản. Ngày 25/12, 100/100 mã trùng nhau dù điểm khác hẳn: MSB là 10,96 (v4.17), −14,6 (v4.18), 44,55 (v4.19) và 66,06 (v5.0).
- **Quyết định:**
  1. **Rơi sâu, chờ bật lại** đọc lợi nhuận 60 phiên và khoảng cách tới đỉnh 60 phiên của mã, so với trung bình các mã trong cùng lượt. Trọng số theo thị trường: 0 khi VN-Index thấp hơn đỉnh 60 phiên dưới 5%, tăng đều tới 20% điểm khi thấp hơn từ 10%. Mức rơi đọc từ giá đóng cửa phiên trước, nên giống nhau ở mọi lượt trong ngày.
  2. **Chất lượng doanh nghiệp (5%)** là thứ hạng trong 9 nhóm cùng ngành: ngân hàng theo NIM; chứng khoán, bảo hiểm, tài chính cá nhân theo ROE; ngành khác theo số ngày thu tiền và chu kỳ tiền mặt, thiếu thì dùng ROE.
  3. **Tự doanh (5%)** dùng bậc thang 5 phiên của v4, bỏ khỏi điểm khi số cũ quá 3 phiên. Nhóm này cũng là đèn thứ hai cạnh nhãn.
  4. **Bảy nhóm cũ** giữ gần đúng tỷ lệ với nhau, nhận 90% còn lại: 16 / 16 / 13 / 9 / 9 / 18 / 9.
  5. **Kế hoạch mua của v5.0** (khối `trade_plan` trong cấu hình). Mã lên BUY lần đầu ở lượt chốt thì đặt chờ thấp hơn 0,5 ATR trong phiên kế tiếp, không khớp thì mua giá đóng cửa phiên đó. Các trường hợp khác mua giá hiện tại, kể cả mọi mã BUY khi VN-Index thấp hơn đỉnh từ 8%. Cắt lỗ 3 ATR; bán một nửa ở +5 ATR, nửa còn lại ở +8 ATR; giữ nhiều nhất 20 phiên. Mỗi dòng BUY ghi lý do, web đổi lý do thành câu.
  6. **Sửa tại chỗ như ADR-059.** Định nghĩa `ssi-v5-signal-defs-3`, tính theo `5.0.2`. Dòng v5.0 chấm theo định nghĩa cũ rời khỏi số forward; lúc sửa, v5.0 chưa có phiên nào đủ 5 ngày kết quả. Mỗi dòng lưu thêm điểm khi chưa tính Rơi sâu (`score_trade_base`) và phần thật của từng nhóm (`factor_shares`), để sau này so hai cách trên số thật.
  7. **Web không ghi cứng công thức.** Nhóm, phần của nhóm, đèn và kế hoạch mua đều đọc từ dòng dữ liệu; dòng cũ vẫn hiện đúng 5 hoặc 7 nhóm. `web_ci` chạy thêm khi `scripts/ssi_v5_scoring.py` đổi, vì test của web đọc bảng nhóm và lý do mua từ file này.
  8. **Tab Phân tích giữ định nghĩa của ADR-033** (đếm trong 16 ngày lịch, không kiểm lệnh chờ có khớp hay không), vì bảng dùng chung cho mọi bản. Tab có thêm một dòng nói kế hoạch của v5.0 dài hơn cửa sổ đó.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **Rơi sâu theo mức rơi, Chất lượng 5%, Tự doanh 5%** (chọn) | IC 5 phiên +0,104 → +0,117; phiên rơi từ 8% cải thiện rõ nhất | Lượt trong phiên dự báo tới cuối ngày kém hơn (xem Đánh đổi) |
  | Cả ba nhóm với trọng số cố định của v4.17 | Quen thuộc | IC 5 phiên giảm khoảng một phần tư (0,106 còn 0,080, trên mẫu của phép đo đó) |
  | Cả ba nhóm, mỗi nhóm cố định 5% | Đơn giản hơn | Không đổi gì (IC từ −0,002 đến +0,004) |
  | Chất lượng bằng ROE trên mọi ngành | Một công thức cho cả 100 mã | IC âm: −0,009 sau 5 phiên, −0,012 sau 20 phiên |
  | Chờ giá thấp hơn ở mọi lượt BUY | Giá mua luôn khác v4 | Mã đang mạnh chạy mất: STRONG BUY thiệt 0,26% (t −2,4) |
  | Giữ 20 phiên, không cắt lỗ | Lời cao nhất (+1,74%) | Không có điểm dừng khi mã rơi tiếp |
- **Kết quả đo trên quá khứ** (lượt chốt, 501 phiên; chi tiết ở `docs/V5_SCORING.md`):

  | Phép đo | 15 chỉ báo | 19 chỉ báo |
  |---|---:|---:|
  | IC 5 phiên | +0,104 | +0,117 (chênh t 2,4) |
  | IC 20 phiên | +0,172 | +0,187 (chênh t 1,6) |
  | Rổ BUY hơn thị trường sau 5 phiên, sau phí | +0,31% (t 3,1) | +0,40% (t 4,1) |
  | Như trên, riêng phiên VN-Index thấp hơn đỉnh từ 8% | +0,15% (t 1,0) | +0,53% (t 4,1) |
  | Kế hoạch bán, 8.823 lượt BUY, sau phí, so với thị trường | +0,31% (t 2,0) | +1,18% (t 4,2) |

  Gần hết phần tăng đến từ Rơi sâu (+0,013). Chất lượng thêm 0,000; Tự doanh thêm +0,004 (t 0,9) trên 89 phiên có số.
- **Đã thử** (dựng trọn một lượt production trên release `20261225T163054Z-acbdf4d7` của lượt 23:30 ngày 25/12):

  | Kiểm tra | Kết quả |
  |---|---|
  | Điểm và nhãn của v4.17–4.19, bốn phiên 22–25/12 | 1.200/1.200 dòng bằng sổ đã công bố |
  | Độ phủ của v5.0 | 99/100 mã đủ 19 chỉ báo; VIC thiếu khối ngoại vì giao dịch thỏa thuận lớn hơn giá trị khớp |
  | Nhãn v5.0 ngày 25/12, 15 → 19 chỉ báo | STRONG BUY 3 → 1, BUY 33 → 24, NEUTRAL 52 → 59, SELL 10 → 9, STRONG SELL 2 → 7 |
  | MSB ngày 25/12 | 66,06 STRONG BUY → 27,91 BUY: trong 60 phiên mã tăng 20,6% khi trung bình các mã giảm 11,5%. Giá mua 15,85, cắt lỗ 15,00, chốt 17,25 và 18,10 |
  | Code production so với công thức lúc nghiên cứu | 22–24/12: thứ hạng trùng hoàn toàn, 100% nhãn giống; 16–21/12: tương quan từ 0,990 |
  | Các trường hợp mua trên dữ liệu thật tháng 12 | Lệnh chờ xuất hiện tối 17/12 (4 mã) và 18/12 (6 mã); lượt trong phiên sau đó giữ đúng giá chờ, hoặc báo đã về tới giá |
  | Web với dữ liệu 10, 15 và 19 chỉ báo, 1.280 và 390 px, sáng và tối | 0 lỗi, 0 tràn ngang; kế hoạch và phần của từng nhóm trên màn hình trùng số pipeline ở mọi mã BUY; màn hình của v4 không đổi |
- **Đánh đổi:**
  - **Rơi sâu chỉ có ích khi thị trường bật lại thật.** Trong các phiên nhóm có trọng số, VN-Index lên sau đó thì IC tăng thêm 0,061 (t 3,1), xuống thì −0,009. Khoảng 85% lợi ích đến từ hai trong tám đợt rơi. Ở đợt hiện tại (từ 02/10), công thức mới chưa hơn bản 15 chỉ báo: IC 5 phiên 0,121 so với 0,127.
  - **Lượt trong phiên dự báo tới cuối ngày kém hơn:** IC tới giá đóng cửa +0,096 → +0,073 (chênh t −2,7), vì mã đã rơi sâu thường còn yếu tới hết phiên. Từ 3 phiên trở đi không kém. Chấp nhận vì cổ phiếu mua hôm nay phải từ T+2 mới bán được.
  - **Cắt lỗ rộng gấp đôi.** 5% lượt xấu nhất lỗ 10,2% thay vì 6,5%. Muốn chịu lỗ cùng số tiền như trước thì mua một nửa khối lượng.
  - **Giá chờ lợi ít:** 0,15% mỗi lệnh (t 3,0) và chỉ áp dụng khi mã vừa lên BUY ở lượt chốt. Khi thị trường còn rơi từ 8%, giá mua của v5.0 vẫn trùng v4.19; cắt lỗ và chốt lời thì khác.
  - Vẫn là ngoại lệ của quy tắc "Bump `SCORING_VERSION`" và "một thay đổi mỗi chu kỳ", như ADR-059: theo yêu cầu của owner, trên bản đang chạy thử chưa có số forward.
  - Kỳ vọng thực tế vẫn là IC khoảng +0,04 đến +0,06: chín chỉ báo thêm sau và các mốc 5%, 10% đều chọn khi đã nhìn hết dữ liệu.
  - Bundle SSI nén tăng 27 KiB (1.172 lên 1.200 KiB). Hạn của E14.7 vẫn là trước 07/01/2027.
- **Đính chính ADR-058:** câu "`fund_core` thưởng nợ vay cao" ngược chiều. v4 cộng điểm cho **nợ thấp**; IC −0,034 của thành phần D/E nghĩa là trên mẫu đó, mã nợ thấp lại lời kém hơn.
- **Quay lại nếu có sự cố:** tắt riêng v5.0 bằng cấu hình như ADR-058, hoặc revert commit của ADR này để về công thức 15 chỉ báo; cả hai cách đều cần một lượt tính lại trên bản thu đang phục vụ. Chỉ muốn về mức cắt lỗ, chốt lời cũ thì đặt `stop_atr` 1,5, `tp1_atr` 2, `tp2_atr` 3 trong khối `trade_plan`.

## ADR-061 — Bản chạy thử lỗi thì có báo động riêng (2026-12-26)

- **Trạng thái:** ACCEPTED, owner duyệt 26/12. Không đổi cách chấm điểm.
- **Vấn đề:** khi riêng v5.0 lỗi, lượt chạy vẫn công bố v4.17–4.19 và vẫn xanh (ADR-058). Lỗi chỉ nằm trong log của lượt chạy, không ai được báo.
- **Quyết định:**
  1. Khi lượt SSI xanh, `pipeline_failure_alert` đọc thêm các dòng lỗi có tiêu đề của lượt đó. Có dòng "Bản chạy thử bị bỏ khỏi lượt này" thì mở issue `[Bản chạy thử lỗi] ssi_e2e_production.yml (<loại lượt>)`, nhắc owner và chép lý do mà pipeline in ra.
  2. Lỗi lặp lại thì thêm comment vào issue đó. Lượt cùng loại chấm điểm xong mà không còn lỗi này thì issue tự đóng. Lượt không chấm gì (phiên đã chốt) thì không kết luận.
  3. Lượt chạy vẫn xanh, vì điểm của ba bản đang dùng đã lên đủ.
  4. Workflow báo động có thêm quyền **đọc** lượt chạy và dòng lỗi (`actions: read`, `checks: read`). Quyền ghi vẫn chỉ có issue.
- **Đã cân nhắc:** cho lượt chạy đỏ sau khi công bố xong. Không chọn, vì workflow điều phối chờ kết quả lượt SSI nên sẽ đỏ theo: hai issue báo hỏng trong khi điểm v4 vẫn đúng và đủ.
- **Đã thử:** test giữ tiêu đề và tên bước khớp với pipeline. Chạy ở chế độ chỉ đọc trên lượt thật 51871119408 (07:30 ngày 26/12): không mở issue, đúng. Trên GitHub, một nhánh tạm in đúng dòng lỗi mà pipeline sẽ in (không tính, không ghi gì): script nhận ra lỗi và soạn đúng nội dung issue. Lượt thử đã xóa. Nhánh `claude/alert-check-1798247182` vẫn còn vì phiên làm việc không có quyền xóa nhánh; nó không ảnh hưởng gì, xóa lúc nào cũng được.
- **Đính chính 29/12:** ở các lượt theo lịch, báo động này chưa chạy được cho tới ADR-071, vì lượt SSI do lượt mẹ khởi động không gọi được workflow nào khi nó xong. Chưa bỏ sót lần nào: 24 lượt SSI từ khi có v5.0, 0 lượt phải bỏ v5.0.
- **Quay lại nếu có sự cố:** revert commit của ADR này; các báo động khác không đổi.

## ADR-062 — Gói dữ liệu SSI của web không mang lịch sử nữa, file Phân tích có bản nén (2026-12-26)

- **Trạng thái:** ACCEPTED, owner duyệt 26/12 (E14.7, E15.3). Không đổi cách chấm điểm.
- **Vấn đề:** cache của web từ chối file trên khoảng 1.465 KiB. Quá cỡ đó thì mỗi lượt xem phải tải lại từ GitHub, và máy chủ vừa bật đúng lúc GitHub hỏng sẽ không còn số. Hai file SSI dài thêm sau mỗi phiên và sắp chạm mức này:

  | File web đọc | Cỡ ngày 25/12 | Thêm mỗi phiên | Chạm trần sau |
  |---|---:|---:|---:|
  | `dashboard.json`, bản nén, mang lịch sử của ba bản v4 | 1.200 KiB | 13–15 KiB | 18–20 phiên |
  | `analysis/ssi-v4.18-independent.json`, bản không nén (thấy thêm khi làm E14.7) | 919 KiB | khoảng 34 KiB | khoảng 16 phiên |
- **Quyết định:**
  1. `dashboard.json` bỏ mọi khối `history`. Từ ADR-055 web đã đọc lịch sử ở `history/<bản>.json` cùng commit.
  2. Pipeline ghi thêm bản nén của `analysis/*.json`, và tab Phân tích của SSI đọc bản nén.
  3. Gen 6 không đổi (owner 25/12: chỉ cần SSI đủ dữ liệu).
- **Đã thử** (dựng trọn một lượt production trên release `20261225T163054Z-acbdf4d7`, rồi chạy web trên gói cũ và gói mới):

  | Kiểm tra | Kết quả |
  |---|---|
  | Sổ ngày 25/12 | 400/400 dòng bằng sổ đã công bố |
  | 120 file màn hình, so từng giá trị | Ngoài giờ chạy, chỉ khác phần `history` không còn trong `dashboard.json` |
  | `dashboard.json`, bản nén | 1.200 → 775 KiB; phần còn lại là số của phiên mới nhất nên không dài thêm theo phiên |
  | File Phân tích của v4.18 mà web đọc | 919 → 132 KiB |
  | 485 trang và API của web, gói cũ so với gói mới | Cùng nội dung |
- **Đánh đổi:** bản nén của Phân tích và Lịch sử vẫn dài thêm khoảng 5 KiB mỗi phiên, còn hơn 250 phiên nữa mới chạm trần. Pipeline in cảnh báo nếu có file nén vượt mức. Từ lúc web mới chạy tới lượt chấm kế tiếp chưa có bản nén của Phân tích, nên tab này tạm thiếu TP/SL; chạy một lượt tính lại ngay sau khi merge là đủ.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Web bản trước đọc được cả hai dạng gói.

## ADR-063 — Lượng đặt mua của v5.0 gồm cả giao dịch thỏa thuận: giữ công thức, sửa lời giải thích (2026-12-26)

- **Trạng thái:** ACCEPTED, owner duyệt 26/12. Không đổi điểm, nhãn và mức giá của bản nào.
- **Vấn đề:** web giải thích điểm cộng của chỉ báo Lượng đặt mua là "còn nhiều lệnh mua chưa được khớp". Câu này sai với mã vừa có thỏa thuận lớn: SSI cộng khối lượng thỏa thuận vào số đặt mua, còn số khớp chỉ tính khớp lệnh trên sàn. SJS ngày 23/12 đặt mua 1.366.760 cổ phiếu, trong đó 1.340.000 là thỏa thuận, khớp trên sàn 13.400, nên tỷ lệ 3 phiên thành 214 lần.
- **Quyết định:**
  1. Giữ công thức của nhóm Cung cầu đặt lệnh.
  2. Mọi chỗ trên web giải thích chỉ báo này, và `docs/V5_SCORING.md`, ghi rõ số đặt mua gồm cả thỏa thuận. Tab Chất lượng (IC) thêm cách nhận ra: từ 5 lần trở lên hầu hết là do thỏa thuận.
- **Đã đo:**

  | Phép đo | Kết quả |
  |---|---|
  | Số đặt mua có gồm thỏa thuận không | Có, ở cả 1.502 lượt mã–phiên có ghi thỏa thuận (02/11–24/12/2026) |
  | Tỷ lệ từ 5 lần trở lên | 194 lượt; ở 191 lượt, thỏa thuận chiếm hơn nửa phần vượt mức trung tính |
  | Chấm thử lượt chốt 25/12 khi trừ thỏa thuận | Số mã được cộng hết ở chỉ báo này từ 28 còn 11; 10 mã đổi nhãn, trong đó 6 mã rời BUY |
  | IC 5 phiên của v5.0 khi trừ thỏa thuận | −0,001 trên 501 phiên (t −1,5); −0,004 từ 04/2026 (t −2,4) |

- **Đã cân nhắc:**
  - Trừ thỏa thuận ra khỏi số đặt mua: đúng với tên gọi hơn, nhưng xếp hạng kém đi như bảng trên.
  - Tách thành chỉ báo riêng: mã vừa có thỏa thuận lớn hơn trung bình 1,12% sau 20 phiên, nhưng t mới 1,5.
- **Giới hạn của phép đo:** SSI chỉ ghi riêng số thỏa thuận từ 02/11/2026. Trước đó phải ước lượng từ các phiên có lệnh đặt hai bên cùng lớn bất thường.
- **Xem lại:** so hai cách trên số forward ở E15.14.
- **Quay lại nếu có sự cố:** revert commit của ADR này.

## ADR-064 — v5.0 đủ chủ đề của v4.17 và có thêm nhóm Thanh khoản: 27 chỉ báo, 12 nhóm (2026-12-26)

- **Trạng thái:** ACCEPTED. Owner yêu cầu 26/12: "đưa các chỉ báo vào (thanh khoản...)", nguyên tắc là đủ chỉ báo và tối ưu nhất. Sửa thẳng vào v5.0 đang chạy thử, không tạo v5.1. Bản chính vẫn là v4.19; điểm, nhãn và các mức giá của v4.17–4.19 không đổi.
- **Vấn đề:**
  - *Còn thiếu chủ đề.* So với v4.17, v5.0 chưa có tường thanh khoản, mức thanh khoản của mã, giao dịch nội bộ và chiều của Supertrend. Số phiên giá sàn, Hurst và tỷ lệ phiên tăng giá mới chỉ được ghi lại để quan sát (E15.5).
  - *Bid/Ask trong phiên so sai mốc.* Nó so phần chờ mua với 50%, trong khi có mã lúc nào cũng dày một bên. Vì vậy sau 20 phiên nó đi ngược chiều (IC −0,043, t −2,5).
- **Quyết định:**
  1. **Nhóm mới Thanh khoản (9%):** Vòng quay cổ phiếu, so với mã đứng giữa danh sách; và Khối lượng co lại, 20 phiên so với 120 phiên của chính mã. Mã **ít** người giao dịch được cộng, ngược với chỉ báo khối lượng của v4, vì trên dữ liệu những mã này lời hơn về sau.
  2. **Nhóm mới Giao dịch nội bộ (3%):** số lần mua trừ số lần bán trong 90 ngày.
  3. **Thêm vào nhóm cũ:** Số phiên giá sàn và Tỷ lệ phiên tăng giá vào Rủi ro thấp; Hurst và Supertrend vào Chất lượng xu hướng; Tường thanh khoản vào Dòng tiền trong phiên.
  4. **Bid/Ask và Tường thanh khoản so với mức thường của chính mã**, là trung vị 10 phiên trước, cần ít nhất 4 phiên. Pipeline đọc sổ lệnh thô của các phiên đó trong repo, chỉ lấy sổ chụp lúc thị trường mở cửa như ADR-023.
  5. **Trọng số:** Rủi ro thấp 14, Định giá 12, Chất lượng xu hướng 13, Tăng trưởng lợi nhuận 6, Chất lượng doanh nghiệp 4, Vị trí giá 52 tuần 8, Cung cầu đặt lệnh 17, Thanh khoản 9, Tự doanh 4, Giao dịch nội bộ 3, Dòng tiền trong phiên 10. Rơi sâu vẫn 0–20% theo mức rơi của thị trường. Điểm nhân thêm 1,2 (`score_scale`) để số mã từ BUY trở lên giữ như trước (18,5 so với 18,0 mã mỗi phiên); thứ hạng không đổi.
  6. **Kế hoạch mua giữ nguyên** (đo lại trên 9.030 lượt BUY của danh sách mới): cắt lỗ 3 ATR, chốt 5 và 8 ATR được +1,41% mỗi lượt sau phí so với thị trường (t 5,3).
  7. **Sửa tại chỗ như ADR-059 và ADR-060.** Định nghĩa `ssi-v5-signal-defs-4`, tính theo `5.0.3`. Dòng v5.0 chấm theo định nghĩa cũ rời khỏi số forward; lúc sửa, v5.0 chưa có phiên nào đủ 5 ngày kết quả.
  8. **Web không ghi cứng công thức.** Nhóm, phần của nhóm và số điểm từng nhóm góp vào đều đọc từ dòng dữ liệu; dòng cũ vẫn hiện đúng 5, 7 hoặc 10 nhóm. Biểu đồ của v5.0 có thêm đường Supertrend ở chế độ Nâng cao.
  9. **Để ngoài:** dòng tiền kinh doanh, nợ vay, thanh toán hiện hành, ROE và ROA trên mọi ngành, biên lợi nhuận, tăng trưởng doanh thu và EBIT, khối ngoại ròng nhiều phiên. Thêm bất kỳ thứ nào thì xếp hạng kém đi (bảng dưới).
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **Thêm tám chỉ báo, hai nhóm mới, đặt lại trọng số** (chọn) | IC 5 phiên +0,117 → +0,130; nhận ra mã yếu tốt hơn | Nhãn đổi nhiều hơn trong ngày: 8,7% số mã giữa hai lượt, trước là 6,4% |
  | Lấy đủ y như v4.17, kể cả dòng tiền kinh doanh, nợ vay, ROA, biên lợi nhuận, doanh thu | Không thiếu tên nào | Mỗi thứ làm IC giảm 0,002 đến 0,004 sau 5 phiên và 0,003 đến 0,008 sau 20 phiên |
  | Tường thanh khoản theo công thức v4 | Giống v4 | IC của nhóm Dòng tiền trong phiên giảm 0,003 (t −3,4) |
  | Bỏ Giao dịch nội bộ, vì đứng một mình nó không dự báo được | Bớt một nhóm | Thiếu một chủ đề; IC kém đi 0,002 đến 0,003 trên 207 phiên có số |
  | Dòng tiền trong phiên 12% thay vì 10% | IC tới cuối phiên tăng thêm 0,003 | Cứ 100 mã BUY thì 11 mã mất nhãn ngay lượt sau, thay vì 9 |
  | Rơi sâu tối đa 25–30% thay vì 20% | IC 5 phiên +0,002 đến +0,003 (t 1,3) | Phụ thuộc thêm vào việc thị trường có bật lại hay không |
- **Kết quả đo trên quá khứ** (lượt chốt, 501 phiên; chi tiết ở `docs/V5_SCORING.md`):

  | Phép đo | 19 chỉ báo | 27 chỉ báo |
  |---|---:|---:|
  | IC 5 phiên | +0,117 | +0,130 (chênh t 2,8) |
  | IC 20 phiên | +0,187 | +0,213 (chênh t 2,8) |
  | Rổ BUY hơn thị trường sau 5 phiên, sau phí | +0,40% (t 4,1) | +0,53% (t 5,5) |
  | Như trên, riêng chín tháng gần nhất (từ 04/2026) | +0,64% | +0,62% |
  | 20% mã điểm thấp nhất so với trung bình sau 5 phiên, từ 04/2026 | −0,39% | −0,63% (chênh t −2,8) |
  | Lượt trong phiên: IC tới giá đóng cửa / 5 phiên | +0,073 / +0,120 | +0,091 (chênh t 4,8) / +0,136 (chênh t 2,5) |

  Phần tăng nhiều nhất đến từ nhóm Thanh khoản: gỡ ra thì IC giảm 0,006 sau 5 phiên (t −1,4) và 0,019 sau 20 phiên (t −2,6).
- **Đã thử** (dựng trọn một lượt production trên release `20261225T163054Z-acbdf4d7` của lượt 23:30 ngày 25/12):

  | Kiểm tra | Kết quả |
  |---|---|
  | v4.17–4.19 có đổi không | Không. 300/300 dòng ngày 25/12 giữ nguyên điểm, nhãn và các mức giá; chỉ tên phiên bản của bộ số đầu vào đổi từ 3.10.0 sang 3.11.0. 6.800 dòng của các phiên trước không đổi một byte nào |
  | v5.0 có đủ số không | 100 mã có điểm, 99 mã đủ 27 chỉ báo. VIC thiếu khối ngoại trong phiên vì giao dịch thỏa thuận lớn hơn giá trị khớp |
  | Nhãn v5.0 ngày 25/12, 19 → 27 chỉ báo | STRONG BUY 1 → 2, BUY 24 → 18, NEUTRAL 59 → 66, SELL 9 → 6, STRONG SELL 7 → 8; 83/100 mã giữ nhãn |
  | Code production so với bản nghiên cứu | Phiên 24/12: 100/100 mã cùng điểm |
  | Thời gian tính một lượt | 124 giây, trước là 116 giây |
  | Test | 645 test Python, 63 test web, kiểm kiểu, lint và build đều đạt |
  | Web trên dữ liệu mới | 11 màn hình ở 1280 và 390 px, sáng và tối: 0 tràn ngang, 0 lỗi. Nhãn, hai đèn, kế hoạch mua và phần của từng nhóm khớp số pipeline ở cả 20 mã BUY. Dòng cũ 10 nhóm vẫn hiện đúng |
- **Đánh đổi:**
  - **Phía mua chưa khá hơn gần đây.** Trong chín tháng gần nhất, rổ BUY và nhóm 20% điểm cao nhất lời ngang bản 19 chỉ báo; phần tốt lên nằm ở chỗ nhận ra mã yếu.
  - **Nhãn đổi nhiều hơn trong ngày.** 91% mã BUY còn BUY ở lượt sau, trước là 94%.
  - **Nhãn Tin cậy CAO hiếm hơn:** cần 6 nhóm cùng chiều, trước là 5. Lượt chốt 25/12 có 15 trong 20 mã BUY trở lên đạt, trước là 23 trong 25.
  - **Rơi sâu quyết định nhiều hơn phần điểm của nó.** Khi chiếm đủ 20% điểm, nó quyết định trung bình 36% chênh lệch điểm giữa các mã (trước là 28%); riêng 25/12 là 49% (trước là 42%). E15.10 theo dõi tiếp.
  - **Giá trị của sổ lệnh hết nhanh.** Tới lượt sau mới mua thì IC 1 phiên của Bid/Ask còn +0,011 và của Tường thanh khoản +0,014, nên mỗi chỉ báo chỉ nhận 1 trong 7 điểm của nhóm.
  - **Điểm Thanh khoản cao không có nghĩa là dễ mua bán.** Trong 15 mã điểm cao nhất, 12% số lượt giao dịch dưới 5 tỷ một phiên (trước là 10%).
  - **Cần giữ sổ lệnh thô ít nhất 15 phiên** (`docs/DATA_RETENTION.md`).
  - Vẫn là ngoại lệ của quy tắc "Bump `SCORING_VERSION`" và "một thay đổi mỗi chu kỳ", như ADR-059: theo yêu cầu của owner, trên bản đang chạy thử chưa có số forward.
  - **Kỳ vọng thực tế vẫn là IC khoảng +0,04 đến +0,06.** Lần này đã thử khoảng 200 cách tính và chọn khi đã nhìn hết dữ liệu, nên phần tăng lên +0,130 chưa chắc giữ được.
- **Quay lại nếu có sự cố:** tắt riêng v5.0 bằng cấu hình như ADR-058, hoặc revert commit của ADR này để về công thức 19 chỉ báo; cả hai cách đều cần một lượt tính lại trên bản thu đang phục vụ.

## ADR-065 — Có điểm chốt từ khoảng 19:05, lượt 23:30 vẫn là số cuối; giữ Gen 6 chạy song song (2026-12-26)

- **Trạng thái:** ACCEPTED, owner duyệt 26/12 (E14.10 phương án C, E9.10, E12.3). Không đổi cách chấm điểm.
- **Vấn đề:** điểm chốt của ngày chỉ có vào khoảng 00:05. Bốn ngày 22–25/12, lượt chạy đầu buổi tối (16:59 đến 18:47) đã nhận đúng nến, khối ngoại, băng lệnh và báo cáo tài chính mà lượt 23:30 nhận. Ngoài ra, còn bỏ ngỏ việc tắt Gen 6 khi cổng 10 phiên đạt.
- **Quyết định:**
  1. **n8n chạy lượt chốt hai lần mỗi ngày giao dịch, 18:30 và 23:30.** Lượt 23:30 thay số của lượt 18:30 (`same_day_recollection`, ADR-043) và là số chính thức của phiên. Mọi lịch khác giữ nguyên.
  2. **Giữ Gen 6, n8n giữ `engine=both`.** Cổng 10 phiên khớp liên tiếp (E9.7) vẫn đo để biết hai bên còn khớp, nhưng không còn là điều kiện để tắt.
  3. **Gen 6 cần gói vnstock Silver, hết hạn 10:43 ngày 21/03/2027** (log của lượt 51819054175). Owner gia hạn trước ngày đó. Hồi 18–20/12 tài khoản tụt về gói miễn phí thì lượt Gen 6 lỗi, trong khi SSI không dùng gói này.
  4. **Chuyển beta và biến động riêng 60 phiên sang thư viện chung (E12.3)** làm cùng đợt bỏ code cũ (E12.2), sớm nhất 07/01/2027, vì yêu cầu là điểm không đổi nên không gấp.
- **Đã cân nhắc** cho giờ chốt:

  | Phương án | Được | Mất |
  |---|---|---|
  | **Thêm 18:30, giữ 23:30** (chọn) | Có điểm sớm khoảng 5 giờ, số cuối vẫn đủ dữ liệu | Mỗi ngày chạy thêm khoảng 50 phút; `main` nặng thêm khoảng 17 MiB một tuần |
  | Giữ 23:30 | Không đổi gì | Tới 00:05 mới có điểm |
  | Dời hẳn về 18:30 | Có điểm sớm, chỉ một lượt | Số ra buổi tối phải đợi hôm sau. Ngày 24/12, tự doanh của 52 mã về sau lượt đầu làm đổi 15/300 khuyến nghị |
- **Đã thử:** bản n8n đang chạy là `c77ed511-482c-4875-a03e-b43cfb7cbb24`, đã đọc lại: trigger daily có đủ hai mốc, bốn trigger đều hoạt động. Bốn tối 22–25/12 đã có lượt sớm rồi tới lượt 23:30, SSI và Gen 6 vẫn khớp 0 lệch. Lượt 18:30 tự động đầu tiên là 28/12.
- **Đánh đổi:** từ 19:05 tới khoảng 00:05, tự doanh của ngày, giao dịch nội bộ và báo cáo tài chính công bố buổi tối có thể chưa vào điểm.
- **Quay lại nếu có sự cố:** trên n8n, đưa bản `f6386ec1-46c1-47a9-a254-6752837b9e57` (chỉ có 23:30) chạy lại.
- **Đính chính 29/12:** n8n không còn giữ bản cũ này, lịch sử của workflow chỉ liệt kê bản đang chạy. Muốn quay lại thì đặt trigger theo bản export trong Git ở commit `f00ee44c7`; các bước ở `n8n/README.md`.

## ADR-066 — Theo dõi bốn chỉ báo quen dùng mà v5.0 chưa có, chưa chấm điểm (2026-12-26)

- **Trạng thái:** ACCEPTED, owner duyệt 26/12 (phương án A). Điểm, nhãn và mức giá của mọi bản không đổi.
- **Vấn đề:** owner hỏi chỉ báo nào tốt theo lý thuyết, được dùng nhiều mà v5.0 chưa có. Trong 70 chỉ báo quen dùng đã đo, bốn chỉ báo dưới đây đáng xem nhất. Nhưng thêm từng cái vào v5.0 thì IC trên quá khứ chỉ đổi 0,001 đến 0,003, mức có thể do may rủi. Cần số về sau mới quyết được.
- **Quyết định:**
  1. **Mỗi lượt tính bốn chỉ báo cho đủ 100 mã** và ghi vào `shadow_features` của từng dòng sổ. Không bản nào chấm điểm bằng chúng.

     | Chỉ báo | Cách tính | Chỗ dự kiến trong v5.0 |
     |---|---|---|
     | Đà giá ngắn | Trung bình thứ hạng của bốn số: sức mạnh so với VN-Index 63 phiên, giá so với trung bình 50 phiên, vị trí trong kênh giá 55 phiên, MACD chia cho giá | Nhóm riêng 5%, chỉ khi thị trường yên; giảm dần và về 0 khi Rơi sâu chiếm đủ 20% |
     | P/S thấp so trong ngành | Doanh thu 4 quý chia vốn hóa, xếp hạng trong nhóm ngành | Định giá, 2 điểm |
     | P/E theo lãi bình quân 5 năm | Lãi ròng bình quân 5 năm tài chính gần nhất chia vốn hóa | Định giá, 2 điểm |
     | MAX thấp | Mức tăng của phiên mạnh nhất trong 21 phiên | Rủi ro thấp, 2 điểm |

  2. **Chỗ và trọng số dự kiến ghi trong code từ trước phiên đầu tiên** (`WATCHED` trong `scripts/ssi_watched_indicators.py`), để lúc xét không chọn lại theo kết quả.
  3. **Mỗi lượt đo với lợi nhuận về sau**, ghi vào `ic.json`, mục `watched_indicators`: IC đứng một mình, tách lúc thị trường yên và lúc rơi; IC của v5.0 khi không có và khi có chỉ báo.
  4. **Điều kiện để trình owner** (`REVIEW` trong code): đủ 30 phiên có kết quả 5 phiên; ở cả mốc 5 và 10 phiên, IC đứng một mình lớn hơn 0 và IC của v5.0 không kém đi. Đà giá ngắn chỉ đếm phiên thị trường yên (VN-Index thấp hơn đỉnh 60 phiên dưới 5%).
  5. **Lỗi ở phần này không chặn lượt chấm.** Giá trị hoặc bảng đo để trống, log của lượt chạy có một dòng cảnh báo.
  6. **Đưa vào điểm là việc riêng, cần owner duyệt.** Khi đó v5.0 đếm lại số phiên từ đầu.
- **Đã đo trên quá khứ** (lượt chốt, 501 phiên; IC đứng một mình ở mốc 5 / 20 phiên, trong ngoặc là t):

  | Chỉ báo | IC đứng một mình | IC 5 phiên của v5.0 khi thêm (nền +0,1300) | IC 20 phiên (nền +0,2134) |
  |---|---|---:|---:|
  | Đà giá ngắn | Lúc yên +0,054 (2,2) / +0,032 (1,0); lúc rơi −0,062 (−1,6) / −0,081 (−3,1) | +0,1318 (0,8) | +0,2112 (−0,7) |
  | P/S trong ngành | +0,033 (2,8) / +0,061 (2,7); từ 04/2026 còn +0,001 / −0,001 | +0,1317 (1,4) | +0,2162 (1,8) |
  | P/E 5 năm | +0,041 (2,6) / +0,073 (3,3), mới có 181 phiên từ 31/03/2026 | +0,1307 (1,7) | +0,2148 (2,2) |
  | MAX | +0,041 (2,6) / +0,084 (3,4) | +0,1314 (1,0) | +0,2152 (0,8) |
  | Cả bốn cùng lúc | | +0,1354 (2,4) | +0,2174 (1,0) |

  Mức +0,1354 của cả bốn chọn ra sau khi đã nhìn hết dữ liệu, nên chưa phải lý do để đưa vào điểm. Giá trị từng mã nằm trong sổ, nên lúc xét vẫn đo được mọi cách ghép.
- **30 phiên chỉ loại được chỉ báo hỏng rõ.** Trượt điều kiện ở trên qua mọi cửa sổ của quá khứ, số cửa sổ đạt là:

  | Số phiên | Đà giá ngắn | P/S | P/E 5 năm (bản cộng 20 quý, đủ 501 phiên) | MAX | Chỉ báo ngẫu nhiên đặt cùng chỗ |
  |---:|---:|---:|---:|---:|---:|
  | 30 | 46% | 53% | 40% | 53% | 24–35% |
  | 60 | 33% | 62% | 49% | 70% | 23–35% |
  | 90 | 26% | 72% | 59% | 74% | 21–30% |

  Vì vậy đạt ở mốc 30 phiên thì nên đợi tới khoảng 60 phiên mới đưa P/S và MAX vào điểm. Đà giá ngắn không tách được khỏi ngẫu nhiên kể cả sau 90 phiên.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Theo dõi cả bốn, chưa chấm điểm** (chọn) | Điểm và nhãn không đổi; có số thật để quyết | Đợi ít nhất 30 phiên; đưa vào điểm lúc đó thì v5.0 đếm lại từ đầu |
  | B. Đưa MAX, P/S và đà giá ngắn vào điểm ngay | IC 5 phiên +0,130 → +0,135; v5.0 mới đếm một phiên nên đổi lúc này gần như không mất gì | Rổ 20 mã điểm cao nhất chỉ lời thêm 0,06 điểm % sau 5 phiên, từ 04/2026 là 0 |
  | C. Đưa cả 23 chỉ báo quen dùng vào, chiếm 20% điểm | Đủ mặt chỉ báo quen thuộc | IC 5 phiên +0,130 → +0,124 |
- **Đã thử** (dựng lại lượt chốt 25/12, bản thu `20261225T163054Z-acbdf4d7`, bằng code cũ và code mới):

  | Kiểm tra | Kết quả |
  |---|---|
  | Điểm, nhãn, thứ hạng, từng tín hiệu, kế hoạch mua | 0/400 dòng khác nhau; 28 phiên còn lại trong sổ không đổi |
  | Khớp bản nghiên cứu, phiên 24/12 | Đà giá ngắn, P/S và MAX cùng thứ hạng ở mọi mã. P/E 5 năm giống 0,947, vì pipeline chỉ tải báo cáo năm còn bản nghiên cứu cộng 20 quý |
  | Phép đo mỗi lượt so với bản nghiên cứu, 120 phiên cũ | IC bằng nhau tới 4 chữ số; phần đổi của v5.0 lệch nhiều nhất 0,0001 |
  | Lượt trong phiên 14:27 ngày 24/12 so với lượt chốt | Thứ hạng giống từ 0,977 (đà giá ngắn) tới 1,000 (MAX) |
  | Thời gian tính và dung lượng | 59 và 57 giây, coi như bằng nhau; gói web nén 811 → 843 KB (trần 1.500); sổ mỗi ngày thêm 102 KB |
- **Trên production** (PR #236, tính lại cùng bản thu lúc 20:29 ngày 26/12): so với sổ trước khi gộp, 0/400 dòng đổi điểm, nhãn, thứ hạng, tín hiệu hay kế hoạch mua. Bốn chỉ báo có số ở 100, 100, 98 và 100 mã; log không có cảnh báo, web PASS, không lỗi. Phiên 25/12 là phiên đầu tiên có số.
- **Sửa ngay sau lượt đầu:** đà giá ngắn xếp hạng trung bình của bốn thứ hạng. Cùng bốn số đó mà cộng theo thứ tự khác thì Python 3.11 cho kết quả lệch ở chữ số cuối, nên hai mã đồng hạng bị tách ra. Phiên 25/12 có 4 cặp như vậy, mỗi mã lệch 0,01. Nay làm tròn trung bình trước khi xếp hạng. Dựng lại bằng Python 3.11, bản mà production dùng, thì sổ giống hệt production, trừ đúng 8 mã này.
- **Đánh đổi:**
  - **Đồng hồ của đà giá ngắn chưa chạy.** Lượt chốt 25/12, VN-Index thấp hơn đỉnh 60 phiên 11,4%.
  - **TAL và VPL chưa có P/E 5 năm**, vì mới có 4 và 3 năm báo cáo.
  - Trong phiên chưa có nến VN-Index của ngày, nên sức mạnh so với VN-Index dùng mức đóng cửa gần nhất. Mọi mã dùng chung một mức nên thứ hạng không đổi.
  - Web chưa có bảng cho phần theo dõi này; số nằm trong `ic.json` trên nhánh `serving-ssi`.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Điểm không phụ thuộc vào phần này.

## ADR-067 — Giao diện riêng cho công thức v5: "Bàn giao dịch" (2026-12-29)

- **Trạng thái:** ACCEPTED, owner chọn 26/12: hướng A, chỉ áp dụng cho v5.0, v4 giữ nguyên. Công thức, điểm, nhãn, mức giá, dữ liệu và lịch chạy không đổi.
- **Vấn đề:** ở v5.0, tab Mua cao gần hai màn hình (1.647 px trên màn 900 px), nên chart, kế hoạch mua và 12 nhóm điểm không bao giờ hiện cùng lúc. 90% chữ chỉ cỡ 10–11 px, 17% chữ nhạt dưới mức đọc rõ. Trên điện thoại, chữ trong chart co còn dưới 4 px. Màu xanh và đỏ vừa chỉ giá, vừa chỉ điểm, vừa chỉ nhóm.
- **Quyết định:**
  1. **Bản nào chấm theo công thức v5 thì mở trong giao diện mới**: 5 tab SSI, trang chi tiết tín hiệu, và Thư viện khi mở từ bản đó. v4.17–4.19, Gen 6 và Cấu hình giữ nguyên. Web nhận ra công thức từ các nhóm điểm trong dòng dữ liệu (`formulaOf`), không từ tên bản, nên bản mới cùng công thức tự có giao diện này.
  2. **Giữ nguyên nội dung.** Chart nến và các lớp vẽ, nút chọn số phiên, mốc BUY, giá mua, cắt lỗ, hai mức chốt, lời giải thích: cùng số, cùng cách tính. Chỉ đổi cách bày: danh sách mã, chart, kế hoạch mua và 12 nhóm điểm nằm trên một màn hình; trên điện thoại xếp thành một cột. Ô "Tạm tính" của lượt trong phiên luôn ghi số của bản đang xem, ba bản kia nằm trong phần gập. Tên đường đỉnh và đáy 52 tuần tự chọn chỗ (ngoài đường, trong đường, hay ngay trên đường) để không vạch giá nào chạy qua chữ.
  3. **Mỗi màu một nghĩa.** Xanh lá và đỏ: giá, tiền, mua, bán. Xanh dương: giá mua. Điểm, đóng góp và IC: màu mực. Vàng: bản chạy thử và cảnh báo. Tím: ngày báo BUY.
  4. **Hai giao diện chung một đường dữ liệu.** `ssi-aligned-dashboard.tsx` và `today-page-view.tsx` vẫn là nơi đọc số, chỉ rẽ nhánh lúc vẽ. Phép tính dùng chung nằm ở `web/lib` (`chart-payload`, `signal-results`, `ic-read`, `quant-view`, `history-query`), mỗi phép tính một nơi.
  5. **Khung nằm trong trang, không nằm trong layout.** `desk.css` ẩn đầu trang dùng chung khi trang có `data-desk`, nên trang v4 và Gen 6 không phải đổi gì. Mọi quy tắc trong `desk.css` bắt đầu bằng `.desk`.
  6. **Bản đang xem đi theo địa chỉ** (`?version=`) qua mọi tab. Cookie `desk-version` chỉ nhớ tên bản v5 xem gần nhất, để khung chờ vẽ đúng đầu trang; không dùng để chọn bản.
  7. **Phông Encode Sans đặt trong repo** (58 KB, giấy phép OFL), chỉ tải khi mở giao diện mới.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Bàn giao dịch, chỉ cho v5.0** (chọn) | Danh sách, chart lớn, kế hoạch mua và 12 nhóm điểm trên một màn; đủ nút chọn số phiên và lớp vẽ | Cần màn rộng; hai giao diện phải nuôi song song |
  | B. Tường chart | So 20 mã cùng lúc | Chart nhỏ, không bật tắt lớp, phải bấm mới thấy giá mua |
  | C. Phiếu lệnh | Rõ nhất cho một mã | Khó so các mã với nhau, không có nút chọn số phiên và lớp vẽ |
  | A cho mọi bản | Một giao diện, dễ bảo trì | Đổi cả màn hình owner đang dùng hằng ngày với v4 |
- **Đã đo** (v5.0, số chốt ngày 28/12, cùng một cách đo ở bản cũ và bản mới):

  | | Trước | Sau |
  |---|---:|---:|
  | Tab Mua, chiều cao trang trên máy tính | 1.647 px | 1.199 px |
  | Tab Mua, chiều cao chart: máy tính / điện thoại | 261 / 240 px | 380 / 380 px |
  | Tab Mua, chữ nhỏ hơn 12 px | 90% | 0 |
  | Tab Mua, chữ nhạt dưới mức đọc rõ (tương phản dưới 4,5) | 17% | 0 |
  | Tab Mua, số ô có viền | 158 | 3 |
  | Tab Hôm nay, 26 mã BUY: máy tính / điện thoại | 3.433 / 4.272 px | 1.154 / 2.844 px |
  | Tab Chất lượng (IC): máy tính / điện thoại | 3.429 / 4.949 px | 1.871 / 4.788 px |

  Tab Phân tích dài hơn trước (1.102 → 2.101 px) vì có thêm danh sách các mã đang chờ kết quả, kèm giá mua, cắt lỗ và hai mức chốt. Danh sách tự gập lại khi v5.0 có kết quả đầu tiên, khoảng 05/01/2027.
- **Đã thử** (bản build production chạy ở máy, trên số thật: chốt ngày 25/12, chốt ngày 28/12 và lượt trong phiên 09:25 ngày 29/12):

  | Kiểm tra | Kết quả |
  |---|---|
  | v4.17, v4.18, v4.19, Gen 6, Thư viện, trang chi tiết: chụp bản cũ và bản mới rồi so từng điểm ảnh. 58 màn và thao tác, mỗi cái 5 kiểu: máy tính và điện thoại, nền sáng và nền tối, thêm khung 1.100 px | 290/290 giống nhau ở cả ba bộ số: chốt 25/12, chốt 28/12, lượt 09:25 ngày 29/12; làm lại ở số chốt 28/12 sau lần sửa cuối, vẫn 290/290. Vài cảnh lệch tới 19 điểm ảnh, mỗi điểm dưới 3/255, mắt không thấy được; vẫn tính là giống. Ba lần chụp lệch lúc đầu là do trình duyệt: chụp lại mỗi cảnh 10 lần thì chính bản cũ cũng ra đúng hai kiểu ảnh đó |
  | Bấm thử từng tab của giao diện mới, đối chiếu con số với file của pipeline | Chốt 28/12: Mua 260, Hôm nay 1.332, Lịch sử 121, Phân tích 284, IC 55, Thư viện 36. Lượt 09:25 và 11:25 ngày 29/12: mỗi lượt 2.058. Tất cả 0 sai |
  | Số giả lập: v5.0 đã có kết quả; mới có vài phiên | IC 74 phép thử, 0 sai; Phân tích hiện đúng từng giai đoạn |
  | Ô "Tạm tính" khi bản đang xem chưa đo, đo chưa đủ phiên và đo đủ phiên | 90 phép thử, 0 sai |
  | Chữ đè, chữ cụt ở 320, 360, 390, 768, 1.024, 1.280 và 1.440 px | 0 |
  | Vạch giá chạy qua tên đường 52 tuần, 88 chart BUY của bốn lượt, 5 khoảng phiên | 0 trên 176 tên (trước khi sửa: 7/21 chart của lượt 11:25 ngày 29/12 bị). Ở khoảng mặc định 252 phiên, tên không che nến nào; ở khoảng "Tất cả" 10 tên còn đè lên một ít nến vì chart kín chỗ |
  | Tên đường 52 tuần tràn khỏi chart hoặc chạm nhãn giá, điện thoại 320 tới 412 px | 0 trên 1.686 lần hiện |
  | Trang rộng hơn máy ở điện thoại 320 tới 390 px, kể cả giá ba chữ số và lúc đã đăng nhập | 0 trên 479 màn |
  | Đã đăng nhập, người xem và chủ tài khoản | 104 phép thử, 0 sai |
  | 237 địa chỉ cố tình viết sai | Trả lời giống hệt bản cũ, không chuỗi nào lọt vào trang |
  | `npm test` | 107, thêm 44 |
- **Cách đo cần nhớ:** trang có rộng hơn điện thoại hay không phải so với bề rộng thật của máy. Trên điện thoại giả lập, `innerWidth` giãn theo trang nên che mất lỗi; đo theo cách đó thì 53/156 màn hỏng vẫn được tính là đạt. Cả 53 màn đã sửa.
- **Chưa thử được:** Safari trên iPhone và Mac, vì máy thử chỉ có Chromium. Hai chỗ Safari hay khác đã viết sẵn: ô nhập trên điện thoại dùng chữ 16 px để máy không tự phóng to trang, và mũi tên mặc định của phần gập được ẩn đi.
- **Đánh đổi:**
  - **Nuôi hai giao diện.** Đổi một con số hay một câu dùng chung thì phải xem ở cả hai.
  - **Các tab SSI của v4 tải thêm 44 KB ở lần mở đầu** (288 → 332 KB nén: 34 KB script, 10 KB CSS), vì hai giao diện chung một địa chỉ. Trình duyệt giữ lại cho các lần sau. Phông chữ mới không tải ở v4.
  - **Đầu trang đổi kiểu** khi chuyển qua lại giữa v5.0 và bản khác.
  - Mở trang chủ vẫn vào bảng Hôm nay chung của bốn bản. Muốn vào giao diện mới thì chọn SSI v5.0 ở ô "Theo" của bảng này, hoặc ở ô chọn bản của các tab khác.
- **Thấy trong lúc làm, chưa đổi:** dòng "Từ ngày báo đã đạt +3%" dưới chart tính cả giá cao và thấp của chính phiên báo, tức là giá có trước lúc báo. Lượt chốt 28/12, dòng này hiện ở 24/26 mã BUY của v5.0 và 30/50 mã của v4.19 mà chưa có phiên nào sau ngày báo. Giao diện mới giữ đúng cách tính cũ; sửa hay không là việc E15.20. Đã sửa ở ADR-069.
- **Quay lại nếu có sự cố:** revert PR của ADR này. Chỉ có `web/` thay đổi, pipeline và dữ liệu không dính tới. Cookie `desk-version` còn sót lại thì bản cũ không đọc.

## ADR-068 — Tự soát dữ liệu SSI sau mỗi lượt, thiếu là báo ngay (2026-12-29)

- **Trạng thái:** ACCEPTED, owner duyệt 29/12 ("cách tối ưu nhất và dùng lâu dài"). Không đổi điểm, nhãn và mức giá của bản nào.
- **Vấn đề:** báo động sẵn có (ADR-031, ADR-061) chỉ kêu khi một lượt chạy lỗi. Hai kiểu thiếu sau không làm lượt nào lỗi nên không ai được báo:
  1. **Nguồn bỏ trống mà vẫn trả lời bình thường.** FHSC bỏ 11 phiên tự doanh; chỉ dò tay ngày 25/12 mới thấy (E14.8).
  2. **Lượt chưa từng chạy.** 13:25 ngày 29/12, GitHub nhận lệnh của n8n nhưng để đó 45 phút, tới 14:10 mới bắt đầu.
- **Quyết định:**
  1. **Một việc riêng, chỉ đọc** (`ssi_data_check.yml`, `scripts/ssi_data_check.py`) chạy ngay sau mỗi lượt SSI. Nó không chặn việc đăng điểm, không ghi gì vào repo và không chạm tới điểm. (Đính chính tối 29/12: sau các lượt theo lịch thì chưa tự chạy được cho tới ADR-071.)
  2. **Bốn câu hỏi, đi theo đường của dữ liệu.** Ngưỡng nằm trong `config/ssi_data_check.json`:

     | Chỗ soát | Coi là thiếu khi |
     |---|---|
     | Lượt chạy | Quá giờ hẹn 25 phút (trong phiên), 45 phút (chốt) hoặc 50 phút (tuần) mà chưa có số mới |
     | Nguồn (18 nguồn đang thu) | Một phiên trống ở quá 5 mã (lượt trong phiên) hoặc quá 2 mã (lượt chốt); một mã trống từ 3 trong 10 phiên; số trong phiên đứng quá 20 phút giao dịch (băng lệnh: 60); băng lệnh hụt quá 1% khối lượng; nguồn chưa được thu lại từ phiên gần nhất |
     | Sổ điểm | Phiên mới nhất thiếu dòng, điểm hoặc khuyến nghị; một tín hiệu bị bỏ ở quá 10 mã lúc chốt (80 mã trong phiên); kết quả đã đến hạn mà chưa ghi; phiên đã qua không có dòng hoặc không có bản chốt |
     | Màn hình | Cũ hơn sổ điểm |

  3. **Không đòi số mà nguồn chưa công bố.** Đo trên mọi bản thu cuối ngày: nến 5 phút, sổ lệnh, băng lệnh và khối ngoại FHSC có ngay trong phiên; nến ngày, VN-Index, khối ngoại SSI và thống kê đặt lệnh có từ khoảng 17:00; tự doanh và mua bán chủ động có vào sáng hôm sau.
  4. **Lịch phiên lấy từ chính số liệu:** một ngày là phiên khi ít nhất hai nguồn có số ở quá nửa số mã. Nhờ vậy ngày lễ không bị báo thiếu, và một nguồn không tự che được chỗ trống của mình.
  5. **Báo bằng một issue duy nhất**, `[Dữ liệu SSI] Đang thiếu số`: nhắc owner đúng một lần cho mỗi chỗ thiếu mới, ghi kèm việc cần làm, tự cập nhật và tự đóng khi hết thiếu. Khóa của nguồn hết hạn (đã xảy ra với FHSC từ chiều 09/12 tới tối 10/12) thì chờ lượt sau không hết, nên issue chỉ thẳng chỗ thay khóa. Chỗ thiếu mà nguồn không bao giờ bù thì lúc đóng issue nói rõ là vẫn chưa có số.
  6. **Giờ chạy và danh sách bản chấm không khai lại lần thứ hai:** đọc từ bản chép lịch n8n trong repo và từ `config/ssi_independent.json`. Bước soát tự nó mà lỗi thì `pipeline_failure_alert` báo như các workflow khác.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Việc riêng sau mỗi lượt SSI, chỉ đọc** (chọn) | Bước soát có lỗi cũng không hỏng lượt chấm; thấy được cả lượt chưa từng chạy | Thêm một workflow, mỗi lần khoảng 1 phút |
  | B. Thêm vào cuối lượt SSI | Không thêm workflow | Không thấy lượt chưa chạy; lỗi của bước soát làm lượt chấm báo hỏng |
  | C. Hiện trên web | Thấy ngay trên trang | Chỉ biết khi mở web, không nhắc được ai |
- **Đã thử trên số thật:**

  | Phép thử | Kết quả |
  |---|---|
  | Soát lại 134 bản thu từ 02/12 tới 14:25 ngày 29/12 | Báo đúng các lỗi đã biết: SSI lỗi khối ngoại và thống kê đặt lệnh 02/12; khóa FHSC hết hạn từ chiều 09/12 tới tối 10/12; FHSC chặn vì gọi quá nhiều 03–13/12; báo cáo tài chính lỗi 06–08/12, riêng bảng cân đối tới 18/12; các phiên tự doanh bị bỏ; băng lệnh hụt 38% ngày 21/12. Phiên tự doanh 03/12 sẽ được báo lúc 15:06 ngày 04/12, tức sớm hơn 21 ngày. Có hai chỗ báo thừa, chỉ ở bản thu cũ: giao dịch nội bộ trước 22/12 (bộ thu khi đó chưa ghi lời xác nhận "không có giao dịch" của nguồn) và báo cáo tài chính 14–18/12 (khi đó một tuần mới thu một lần). **15 bản thu từ 17:16 ngày 25/12: 0 chỗ thiếu** |
  | Soát lại sổ điểm ở 88 lượt công bố từ 14/12 | Từ 22/12 không báo gì. Trước đó chỉ báo chuyện có thật: phiên 15/12 không có bản chốt, `depth_wall` trống ở 100/100 mã khi chưa có băng lệnh, `insider` trống ở 26/100 mã |
  | Tải về như trong workflow, từ một bản sao trống | 41 file dữ liệu, 9 giây tải và 2 giây soát (repo đầy đủ tải mất hơn một phút) |
- **Giới hạn:**
  - **Lượt bị kẹt chỉ được thấy khi có ai gọi bước soát**, vì lượt chưa chạy thì không có gì kết thúc để gọi nó. Lịch của GitHub chỉ là lưới cuối: 279 lần chạy theo lịch trong repo này trễ trung vị 243 phút, chỉ 3 lần trễ dưới 30 phút. Muốn biết trong vòng nửa giờ thì n8n phải gọi thêm bước này; đó là đổi lịch n8n đang chạy nên chờ owner duyệt (E14.12). Đã làm ở ADR-070.
  - Đổi giờ trên n8n thì sửa bản chép `n8n/shared-raw-ssi-fhsc-schedule.json` cùng lúc.
  - Gen 6 không nằm trong bước soát này (owner 25/12: chỉ cần SSI đủ dữ liệu).
- **Quay lại nếu có sự cố:** tắt workflow "SSI data check" trên GitHub hoặc revert commit của ADR này. Không lượt chấm nào phụ thuộc vào nó.

## ADR-069 — Dòng "Từ ngày báo" và tên chỉ báo khối lượng của v4 nói đúng thứ chúng đo (2026-12-29)

- **Trạng thái:** ACCEPTED, owner duyệt 29/12 (E15.16 và E15.20). Chỉ đổi một dòng dưới chart và vài chỗ chữ trên web. Công thức, điểm, nhãn, mức giá, dữ liệu và lịch chạy không đổi.
- **Vấn đề 1: dòng "đã đạt +3%", "đã thủng −3%" dưới chart của tab Mua** (E15.20). Dòng này lấy giá cao nhất và thấp nhất từ `signal_date`. Nhưng mỗi lượt chấm lại mọi mã, nên `signal_date` luôn là phiên mới nhất. Dòng này vì vậy chỉ nói giá đã dao động bao nhiêu trong chính phiên đang xem, phần lớn là trước lúc báo. Lượt chốt 28/12, nó hiện ở 147/203 dòng BUY của bốn bản SSI.
- **Quyết định 1:**
  1. **Ngày báo là phiên đầu của chuỗi BUY đang chạy:** đếm lùi từ phiên mới nhất, dừng ở phiên không BUY. Nhãn của một phiên là nhãn ở lượt cuối của phiên đó.
  2. **Chỉ tính giá từ phiên kế tiếp**, so với giá đóng cửa của phiên báo, cùng mốc với tab Lịch sử. Mã vừa báo thì chưa có dòng này.
  3. **Dòng ghi rõ ngày:** "Từ ngày báo 25/12 đã đạt +3%". Rê chuột thì thấy giá cao nhất hoặc thấp nhất và giá mốc.
  4. Hai giao diện dùng chung một phép tính, `web/lib/buy-streak.ts`.

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Tính từ phiên đầu của chuỗi BUY** (chọn) | Trả lời đúng câu người xem cần: từ lúc báo tới nay giá đã đi tới đâu | Mã giữ BUY lâu có mốc xa, xa nhất là 13/11, phiên đầu tiên có trong sổ |
  | B. Giữ `signal_date`, chỉ bỏ giá của phiên báo | Sửa ít nhất | Không mã nào còn dòng này, vì sau `signal_date` chưa bao giờ có phiên nào |
  | C. Bỏ hẳn dòng này | Đơn giản nhất | Mất thông tin owner đang xem |
- **Vấn đề 2: tên "Order flow (áp lực lệnh)" của `of_phasefix`** (E15.16; v4.17–4.19 và Gen 6). Web giải thích là "lệnh mua chủ động" hoặc "lệnh bán chủ động". Công thức chỉ lấy khối lượng tới giờ chụp, quy ra cả phiên, rồi so với bình quân 4 phiên trước; nó không biết bên nào chủ động. Lượt chốt 28/12, v4.18 cộng điểm cho 32 mã, trong đó 26 mã có số lệnh mua chủ động ít hơn số lệnh bán chủ động.
  - **Số in bên cạnh còn trái với điểm khi đang trong phiên:** "KL theo pha" là số thô chưa quy ra cả phiên. Lúc 09:25 ngày 29/12, 46 mã được cộng điểm thì 45 mã hiện số âm, như BSR hiện −86,65% mà được +4 điểm.
- **Quyết định 2:**

  | | Trước | Sau |
  |---|---|---|
  | Tên | Order flow (áp lực lệnh) | Khối lượng so với 4 phiên trước |
  | Khi cộng hoặc trừ điểm | lệnh mua chủ động / lệnh bán chủ động | quy ra cả phiên, khớp nhiều hơn hẳn / khớp ít hơn hẳn |
  | Số in bên cạnh | KL theo pha −86.65% | KL tới giờ chụp bằng 13.3% bình quân 4 phiên trước |

  Đổi ở mọi chỗ web nhắc tới chỉ báo này: nhóm Dòng tiền, bảng hướng dẫn đọc ở tab Mua, bảng IC, bảng giải nghĩa và bảng tương quan. "Áp lực mua theo số lệnh khớp" (`of_bp_pts`) là thước đo khác, tính đúng từ lệnh mua và bán chủ động, nên giữ tên.
- **Đã kiểm** (bản build production chạy ở máy, trên số thật của lượt 14:25 ngày 29/12 và lượt chốt 28/12):

  | Phép thử | Kết quả |
  |---|---|
  | Đọc dòng "Từ ngày báo" của mọi mã BUY trên màn hình, đối chiếu với phép tính riêng bằng Python từ sổ gốc; bốn bản SSI và ba bản Gen 6 | 713/713 dòng khớp, cả chữ lẫn số |
  | So ngày báo với `consecutive_buy_days` của pipeline; bốn bản SSI, 381 mã | 0 mã trái nhau: 260 mã trùng đúng ngày; 121 mã giữ BUY suốt cửa sổ của pipeline (15 phiên) nên chỉ kiểm được là ngày báo không muộn hơn đầu cửa sổ |
  | Mức gốc của `of_vol_spike_pct`: tính lại từ khối lượng từng phiên, cả hai engine, bốn lượt | Khớp bình quân 4 phiên trước ở 800/800 dòng; so với riêng phiên liền trước thì 0/800 |
  | v4.17–4.19, Gen 6, Thư viện, trang chi tiết: che phần chữ đã duyệt rồi so từng điểm ảnh với bản cũ; 58 màn, mỗi màn 5 kiểu | 290/290 giống nhau. Ba cảnh phải chụp tới lần thứ ba mới trùng, và lần chạy trước đó là ba cảnh khác: nhiễu của trình duyệt như đã ghi ở ADR-067 |
  | v5.0: che dòng "Từ ngày báo" rồi so với bản cũ; 13 màn, mỗi màn 5 kiểu | 65/65 giống nhau |

  | Bốn bản SSI | Mã BUY | Trước: có dòng này | Sau: có dòng này | Vừa báo, chưa có dòng |
  |---|---:|---:|---:|---:|
  | Lượt chốt 28/12 | 203 | 147 | 155 | 29 |
  | Lượt 14:25 ngày 29/12 | 178 | 92 | 155 | 10 |
- **Chưa kiểm:** Safari và iPhone (ở đây chỉ có Chromium).
- **Thấy trong lúc làm:** Gen 6 ghi 2–3 dòng cùng giờ 15:00 cho một phiên khi có nhiều lượt chốt, và file chart xếp dòng mới nhất lên trước. Bản thử đầu tiên lấy nhầm lượt cũ ở ba mã (SHB, VCB, MWG); web nay lấy dòng gặp trước khi trùng giờ. Pipeline không đổi.
- **Quay lại nếu có sự cố:** revert PR của ADR này. Chỉ có `web/` thay đổi.

## ADR-070 — n8n gọi bước soát đúng giờ, lượt bị bỏ quên được báo trước lượt sau (2026-12-29)

- **Trạng thái:** ACCEPTED, owner duyệt 29/12 (E14.12). Chỉ thêm giờ gọi bước soát chỉ đọc của ADR-068. Giờ của các lượt chấm, điểm, nhãn, mức giá và dữ liệu không đổi.
- **Vấn đề:** bước soát chạy khi một lượt SSI kết thúc (ở các lượt theo lịch thì chỉ từ ADR-071). Lượt chưa từng chạy thì không có gì kết thúc, nên chỗ thiếu chỉ lộ ra ở lượt sau: hơn một giờ với lượt 13:25, hơn một ngày với lượt chốt tối thứ Sáu. Lịch riêng của GitHub không thay được vì trễ trung vị 243 phút (ADR-068).
- **Quyết định:**
  1. **Thêm nhánh thứ năm vào flow n8n đang chạy** (`RPjyobbCgj9dcOLM`): trigger "Data check ICT" và node "Dispatch SSI data check", gọi `ssi_data_check.yml`. Bốn nhánh cũ giữ nguyên từng tham số.
  2. **Mỗi lượt có đúng một lần gọi**, 2–3 phút sau khi số của lượt đó đến hạn:

     | Lượt chạy | Số đến hạn sau | n8n gọi soát | Lượt mất được báo sau |
     |---|---:|---|---:|
     | Thứ 2–6: 09:25, 10:25, 11:25, 13:25, 14:25 | 25 phút | 09:52, 10:52, 11:52, 13:52, 14:52 | 27 phút |
     | Thứ 2–6: chốt 18:30 | 45 phút | 19:18 | 48 phút |
     | Thứ 2–6: chốt 23:30 | 45 phút | 00:18 hôm sau | 48 phút |
     | Chủ nhật 07:15 | 50 phút | 08:07 | 52 phút |

  3. **Giờ soát buộc vào giờ chạy bằng test.** Thêm hay đổi giờ một lượt mà quên giờ soát của nó thì `tests/test_ssi_data_check.py` báo lỗi.
  4. **Lịch của GitHub (10:05 và 19:25) giữ lại làm lưới cuối**, cho lúc chính n8n hoặc khóa của nó hỏng.
  5. **Gọi không được thì thử lại**, tối đa 3 lần, cách nhau 5 giây. Gọi thừa cũng không sao: bước soát chỉ đọc và chỉ nhắc owner một lần cho mỗi chỗ thiếu.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Thêm nhánh vào flow đang chạy** (chọn) | Một flow giữ lịch, một bản chép trong repo; giờ soát nằm cạnh giờ chạy nên test buộc được vào nhau | Tắt cả flow thì lần gọi này cũng tắt; khi đó chỉ còn lịch của GitHub, trễ khoảng 4 giờ |
  | B. Flow riêng cho bước soát | Báo được cả khi flow chính bị tắt | Trái quy tắc "chỉ một flow giữ lịch"; thêm một bản chép phải giữ khớp |
  | C. Giữ như ADR-068 | Không đụng n8n | Lượt mất vẫn chỉ lộ ra ở lượt sau |
- **Đã thử:**

  | Phép thử | Kết quả |
  |---|---|
  | Chạy đúng hàm soát trên lịch sử thật ở 57 giờ gọi, từ 17/12 tới 14:52 ngày 29/12 | 0 lần báo nhầm: 56 lần đủ, 1 lần "đang chạy, chờ" lúc 13:52 ngày 29/12 vì lượt thay thế vừa được chạy tay lúc 13:49 |
  | Cũng 13:52 hôm đó, nếu không ai chạy tay | Báo ngay: "GitHub nhận lệnh lúc 13:25 nhưng chưa bắt đầu chạy" |
  | Bỏ hẳn một lượt: 10:25, 18:30, 23:30, Chủ nhật 07:15 | Báo ở lần gọi kế tiếp: 10:52, 19:18, 00:18, 08:07 |
  | Ngày lễ rơi vào ngày thường: lấy câu trả lời thật của nguồn hôm Chủ nhật 27/12 đặt vào một thứ Hai nghỉ, đủ 7 lần gọi | 0 lần báo. Bỏ mất một lượt trong ngày nghỉ đó thì vẫn báo |
  | Đồng hồ n8n: 37 lần chạy của flow từ 22/12 | Lần nào cũng bắt đầu cách giờ hẹn không quá 0,3 giây |
  | Gọi thử nhánh mới trên n8n, 17:26 ngày 29/12 | GitHub nhận lệnh; bước soát chạy xong sau 25 giây, kết luận "Dữ liệu SSI đủ", không mở issue |
  | Lần gọi theo giờ đầu tiên, 19:18:00 ngày 29/12, cho lượt chốt 18:30 | Soát xong lúc 19:18:25: đủ 18 nguồn và bốn bản chấm, không mở issue |
  | Lần gọi 00:18:00 ngày 30/12, cho lượt chốt 23:30 | Soát xong lúc 00:18:23: đủ 18 nguồn và bốn bản chấm, không mở issue |
- **Giới hạn:**
  - Bước soát cũng chạy trên GitHub, nên GitHub kẹt toàn bộ thì nó kẹt theo. Hôm 29/12 chỉ lượt 13:25 bị kẹt: hai lượt khác tạo lúc 13:27 và 13:49 chạy ngay.
  - **Khóa GitHub mà n8n dùng hết hạn lúc 00:00 ngày 02/06/2027** (GitHub ghi trong câu trả lời của lần gọi thử). Từ lúc đó mọi lệnh của n8n bị từ chối: không lượt nào chạy, bước soát cũng không được gọi, chỉ còn lịch của GitHub báo. Phải thay khóa trước ngày này (E14.13).
  - Cũng theo câu trả lời đó, GitHub ngừng phiên bản API `2022-11-28` mà năm node đang dùng vào 10/03/2028.
- **Quay lại nếu có sự cố:** khôi phục bản n8n `c77ed511-482c-4875-a03e-b43cfb7cbb24`, hoặc chỉ tắt node "Data check ICT". Không lượt chấm nào phụ thuộc vào nhánh này.
- **Đính chính 29/12:** bản `c77ed511…` không còn trong lịch sử n8n, nên chỉ còn cách tắt node, hoặc đặt lại theo bản export trong Git ở commit `274934fba`; các bước ở `n8n/README.md`.

## ADR-071 — Bước soát và báo động riêng của v5.0 nghe theo lượt mẹ, vì lượt con không gọi được bước sau (2026-12-29)

- **Trạng thái:** ACCEPTED. Sửa cho hai việc owner đã duyệt chạy đúng như đã hứa: báo động riêng của v5.0 (ADR-061) và bước soát sau mỗi lượt (ADR-068). Chỉ đụng hai workflow chỉ đọc; workflow chấm điểm, giờ chạy, điểm, nhãn và dữ liệu không đổi.
- **Vấn đề:** cả hai được viết để chạy khi một lượt SSI kết thúc. Nhưng n8n gọi lượt mẹ (`unified_raw_gen6_ssi.yml`), rồi lượt mẹ mới khởi động lượt SSI bằng `GITHUB_TOKEN`. GitHub không cho lượt khởi động theo cách đó gọi workflow nào khi nó xong (quy tắc chống chạy vòng lặp, có trong tài liệu của GitHub). Tối 29/12 thấy rõ: lượt chốt 18:30 có SSI xong lúc 19:05 mà không bước soát nào chạy theo. Đọc nhật ký của mọi lần báo động từ 23/12:

  | Lượt vừa xong | Ai khởi động | Số lượt | Gọi được bước sau |
  |---|---|---:|---:|
  | SSI | lượt mẹ | 37 | 0 |
  | Gen 6 | lượt mẹ | 36 | 0 |
  | SSI | người chạy tay | 7 | 7 |
  | Lượt mẹ, băng lệnh, bước soát | n8n hoặc người | 45 | 44 (nhật ký của lần còn lại không đọc được) |

- **Hậu quả tới nay:**
  - Bước soát chưa lần nào tự chạy sau một lượt theo lịch. Từ 17:26 ngày 29/12, n8n gọi nó theo giờ (ADR-070) nên lượt nào cũng được soát.
  - Báo động riêng của v5.0 không thể kêu ở các lượt theo lịch từ 26/12. Chưa bỏ sót lần nào: 24 lượt SSI từ khi có v5.0, 0 lượt phải bỏ v5.0.
  - Báo động "lượt chạy lỗi" (ADR-031) vẫn đúng: lượt con lỗi thì lượt mẹ lỗi theo, và lượt mẹ gọi được (issue #200 ngày 24/12).
  - Không thấy sớm hơn vì khi nghiệm thu, cả hai được thử bằng lượt chạy tay, mà lượt chạy tay thì gọi được.
- **Quyết định:**
  1. **`ssi_data_check.yml` nghe thêm lượt mẹ.** Vẫn nghe lượt SSI, cho lúc có người chạy tay.
  2. **`pipeline_failure_alert.py` tìm lượt SSI mà lượt mẹ đã khởi động** (do GitHub Actions khởi động, trong thời gian lượt mẹ chạy, cùng loại trong phiên, chốt hay tuần), rồi đọc nó như ADR-061. Lượt mẹ đỏ vì Gen 6 thì vẫn đọc.
  3. **Test giữ quy tắc:** workflow nào chờ một lượt con thì phải chờ cả lượt mẹ của nó.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Nghe lượt mẹ** (chọn) | Chỉ sửa hai workflow chỉ đọc | Lượt mẹ còn chờ Gen 6, nên muộn hơn lượt SSI khoảng 4 phút trong phiên và 13 phút lúc chốt (trung vị của 43 lượt) |
  | B. Lượt SSI tự gọi hai bước này lúc xong | Chạy ngay khi SSI xong | Phải sửa workflow chấm điểm và cho nó thêm quyền khởi động workflow khác |
  | C. Lượt mẹ khởi động lượt con bằng khóa riêng | Hết hẳn giới hạn của GitHub | Thêm một khóa phải giữ và gia hạn; khóa hết hạn thì mọi lượt dừng |
- **Đã thử** trên 48 lượt mẹ thật từ 22/12, chế độ chỉ đọc:
  - Lượt SSI mà code tìm ra trùng với mã ghi trong nhật ký lượt mẹ ở 47/47 lượt có nhật ký, kể cả hai lượt vốn không có lượt SSI con. Lượt thứ 48 là lượt 13:25 bị kẹt ngày 29/12, bị hủy nên không còn nhật ký; lượt tìm ra được tạo 2 giây sau khi lượt mẹ đó bắt đầu làm việc.
  - Không lượt nào làm mở issue, đúng với việc v5.0 chưa lỗi lần nào.
- **Đã chạy thật** sau lượt chốt 23:30 ngày 29/12. Lượt mẹ xong lúc 00:17:39; hai giây sau, cả hai bước tự khởi động:
  - Bước soát ([52573038161](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/52573038161)) kết luận đủ 18 nguồn và bốn bản chấm lúc 00:18:03.
  - Báo động ([52573038110](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/52573038110)) đọc đúng lượt SSI con 52564231537 và ghi nhận v5.0 không lỗi.
  - Không issue nào được mở.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Bước soát vẫn được n8n gọi theo giờ.

## ADR-072 — Phép so Gen 6 và SSI dùng một danh sách số chung, so thêm 52 số và ghi rõ đã so những gì (2026-12-29)

- **Trạng thái:** ACCEPTED (owner duyệt 29/12). Chỉ đổi bước đo và phần web hiển thị phép so. Công thức, điểm, nhãn, mức giá, dữ liệu và giờ chạy không đổi. Phép so vẫn chỉ báo cáo, không chặn việc đăng điểm (ADR-022), và SSI vẫn không phụ thuộc Gen 6.
- **Câu hỏi của owner:** kết quả so SSI với Gen 6 dựa vào toàn bộ chỉ báo hay chỉ các chỉ báo đưa vào điểm?
- **Kiểm trên code và số thật của lượt 18:30 ngày 29/12:**
  - Mỗi mã được so 113 mục: 17 tín hiệu, điểm, nhãn và các số khác. Còn 52 số mà hai bên cùng đưa ra nhưng chưa so, gồm EMA, Bollinger, ADX, Supertrend, đỉnh/đáy 52 tuần, khối ngoại và tự doanh 5–20 phiên, VN-Index.
  - 52 số đó có thể sai mà không ai biết. Cố ý sửa sai trên bản sao: 7/7 số đang so bị báo, 13/13 số chưa so lọt với "0 lệch".
  - Web có danh sách chép tay riêng và đã tụt lại: thiếu 23 số mà bước đo so từ 22/12 (P/E, P/B, vốn hóa, tăng trưởng, điểm cộng dòng tiền).
  - Không nơi nào ghi một lần đo so bao nhiêu mục, nên danh sách hẹp đi cũng không thấy được.
- **Quyết định:**
  1. **Một danh sách duy nhất: `config/gen6_ssi_parity.json`.** Bước đo Python, `/api/dashboard-parity` và trang `/vnstock6` cùng đọc file này. Mỗi số nằm trong một nhóm có tên tiếng Việt, kèm điều kiện được so nếu có.
  2. **So mọi số mà hai bên cùng đưa ra:** 165 mục mỗi mã. 33 mục hai bên cùng có mà không phải kết quả tính (mã, ngày, tên bản, ghi chú nguồn…) nằm trong phần `not_compared` kèm lý do.
  3. **Mỗi lần đo ghi phạm vi vào sổ:** số mục, số phép so, mục nào trống, mục nào bị bỏ qua vì điều kiện, tên từng mục lệch, và số mới mà hai bên cùng đưa ra nhưng chưa có trong danh sách. Số mới đó hiện thành dòng cảnh báo trên web, không tính là lệch.
  4. **Trang `/vnstock6` nói rõ đã so những gì** theo từng nhóm. Bảng phiên có thêm cột "Số mục so".
- **Ngưỡng riêng cho ADX: 0,01** (các số khác 0,000001). Hai bên bắt đầu phép làm mượt ADX theo hai cách: Gen 6 lấy giá trị đầu tiên, SSI lấy trung bình 14 giá trị đầu. Phần chênh tắt dần theo số phiên, đo trên giá thật của 100 mã:

  | Số phiên có giá | 60 | 125 | 150 | 250 | 300 |
  |---|---:|---:|---:|---:|---:|
  | Chênh ADX lớn nhất | 5,45 | 0,060 | 0,010 | 0,000018 | 0,0000006 |

  Web hiện ADX hai chữ số lẻ, nên chênh dưới 0,01 là làm tròn. Mã mới lên sàn dưới khoảng 150 phiên vẫn bị báo lệch, vì khi đó người xem thấy hai con số khác nhau thật.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | A. Giữ nguyên | Không tốn công | "0 lệch" không bao gồm 52 số |
  | **B. So mọi số hai bên cùng đưa ra, một danh sách chung** (chọn) | Bắt được cả sai số nhỏ; web và bước đo không thể lệch danh sách | Phải sửa cả bước đo lẫn web |
  | C. So cả 434 mục của thư viện `ssi_quant` | Phủ rộng nhất | Gen 6 không tính phần lớn các mục này; công thức đã được so riêng với `vnstock_quant` (ADR-035) |
- **Đã thử:**

  | Phép thử | Kết quả |
  |---|---|
  | Bước đo mới trên số thật 18:30 ngày 29/12 | 165 mục, 55.508 phép so (trước 40.056), 0 lệch, 0 số chưa xếp loại |
  | Cố ý sửa sai lần lượt từng mục | 157/157 mục có số bị báo, đúng tên. 8 mục còn lại trống ở cả hai bên nên không có gì để sửa |
  | Đo lại 30 lượt "sạch" cũ còn đủ số gốc (12 lượt kia không giữ đủ) | 30/30 vẫn sạch, 1.627.483 phép so, 0 lệch. Chuỗi 6/10 phiên không bị ảnh hưởng |
  | API trên web với số thật, rồi với 9 số bị sửa | Số thật: đạt, 165 mục. Bị sửa: báo lệch đúng tên; ADX chênh 0,004 được bỏ qua, chênh 0,02 bị báo. Riêng `total_score` của SSI không bị web báo vì web hiện điểm giao dịch ở chỗ đó; bước đo Python đọc số gốc nên vẫn bắt được |
  | Trang `/vnstock6` ở 1280 và 390 px, sáng và tối, bốn tình huống: có phạm vi, chưa có, có cảnh báo, thiếu file danh sách | 0 tràn ngang, 0 lỗi trình duyệt; thiếu file thì trang nói rõ là chưa đọc được |
- **Giới hạn:**
  - v5.0 không được so vì Gen 6 không có bản này; trang nói rõ điều đó.
  - 8 mục sổ lệnh kiểu cũ (`depth_bid_price`…) trống ở cả hai bên trong mọi lượt đã đo lại.
  - "0 lệch" nghĩa là hai bên ra cùng con số từ cùng dữ liệu, không nói bên nào dự báo tốt hơn.
  - Các dòng sổ ghi trước hôm nay giữ nguyên, nên các phiên đó hiện "—" ở cột "Số mục so".
- **Kết quả trên production** (29/12, PR #247, `e9fa2b20f`, Vercel READY 21:32 ICT): owner cho chạy ngay một lượt Gen 6 trên số gốc của lượt 18:30, lượt [52561622306](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/52561622306), 23:16–23:28. Dòng sổ đầu tiên có ghi phạm vi: PASS, 165 mục, 55.508 phép so (51.722 phép có số, phần còn lại trống ở cả hai bên), 0 lệch, 0 số chưa xếp loại. API trên production tự tính lại, cùng kết quả. Sổ điểm Gen 6 của ngày giữ nguyên 1.800 dòng, chỉ đổi giờ kiểm báo cáo tài chính.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Các dòng sổ đã ghi vẫn đọc được vì phần thêm vào chỉ là trường mới.

## ADR-073 — Mỗi giao dịch nội bộ đếm một lần, theo kết quả; sửa cùng lúc ở SSI và Gen 6 (2026-12-30)

- **Trạng thái:** ACCEPTED. Owner chọn ngày 30/12: sửa ngay ở cả hai bản. Quyết định này bỏ qua quy tắc chạy thử 30 phiên của CLAUDE.md §2.4, như ADR-017. Trọng số, ngưỡng khuyến nghị, nguồn số và giờ chạy không đổi.
- **Vấn đề:** chỉ báo "số lần mua trừ số lần bán trong 90 ngày" đang đếm bản tin, không đếm giao dịch. FHSC công bố một giao dịch hai lần, lúc đăng ký và lúc có kết quả, thành hai dòng riêng.
  - Ngày 29/12: đếm 313 lần trong khi thật ra có 225 giao dịch. 88 lần thừa nằm ở 27 mã: 84 bản đăng ký đã có kết quả, 3 kết quả ghi không mua bán cổ phiếu nào, 1 kết quả đăng lại.
  - Ví dụ, đếm cũ → đúng: TAL mua 30 → 15; VCB mua 3 → 2; HPG mua 2, bán 3 → mua 1, bán 1; BVH bán 2 → 0, vì người đăng ký bán tới 18/11 đã không bán cổ phiếu nào.
  - Phép đối chiếu Gen 6 với SSI không thấy lỗi này vì hai bên đếm giống nhau.
- **Kiểm trên số gốc** (1.366 bản tin của 73 mã trong 12 tháng):
  - 885 bản tin có ghi kỳ đăng ký. Gộp theo mã, người và kỳ thì được 547 giao dịch, không giao dịch nào có hai bản đăng ký, nên cách ghép này không nhập nhầm hai giao dịch làm một.
  - 6 giao dịch có kết quả khác bản đăng ký về chiều hoặc số cổ phiếu. Ví dụ ở SSB, hai bản ghi đăng ký mua mà kết quả là bán.
  - 34 kết quả không ghi số cổ phiếu. Số nắm giữ trước và sau bằng nhau ở cả 31 bản có đủ hai số, tức là đăng ký rồi không giao dịch. Ngược lại, khi kết quả có ghi số cổ phiếu thì số nắm giữ đổi đúng bằng số đó ở 862/866 bản.
  - 7 kết quả bị đăng lại: 6 bản cùng ngày, chiều và số cổ phiếu (NLG, SBT, SSB, TCH), trong đó bản của SBT ngày 07/10 thiếu kỳ đăng ký; 1 bản của BWE chỉ khác ngày, số nắm giữ trước và sau y như nhau.
- **Quyết định:**
  1. **Một giao dịch đếm một lần.** Các bản tin của cùng một người trong cùng kỳ đăng ký là một giao dịch. Kết quả không ghi kỳ thì nhận ra bằng ngày, chiều và số cổ phiếu. Bản tin không có tên người thì không ghép.
  2. **Có kết quả thì theo kết quả** về chiều, ngày và số cổ phiếu. Chưa có kết quả thì bản đăng ký vẫn được đếm như trước.
  3. **Đăng ký rồi không giao dịch thì không đếm.**
  4. **Chỉ dùng bản tin có ngày không sau ngày tín hiệu,** để chấm lại ngày cũ không nhìn thấy kết quả về sau.
  5. **SSI và Gen 6 mỗi bên một đoạn code riêng** nhưng khai cùng tên định nghĩa, nên phép đối chiếu vẫn so bản chạy thật với bản chạy thật và chuỗi phiên sạch không bị ngắt. Bản đối chứng cũ, đếm toàn bộ lịch sử (`legacy_signals`), giữ nguyên.
  6. **Nhãn:** SSI `ssi-signal-defs-7`, tính toán 2.12.0, `ssi-raw-features-3.13.0`; v5.0 `ssi-v5-signal-defs-5`, tính toán 5.0.4; Gen 6 `gen6-signal-defs-6`, tính toán 1.5.0.
  7. **Web:** "Không có giao dịch nội bộ trong 90 ngày (gần nhất …)" thành "Không có lần mua, bán nội bộ nào trong 90 ngày (công bố gần nhất …)". Câu cũ sẽ tự mâu thuẫn ở BVH: có công bố ngày 18/11 nhưng không có lần mua bán nào.
- **v5.0 đếm lại từ đầu,** như ADR-059, 060 và 064: dòng của ba phiên 25, 28 và 29/12 rời khỏi số forward, phiên đầu tiên được tính là 30/12. Mỗi mốc dời ba phiên: 30 phiên có kết quả 5 phiên khoảng 24/02/2027, cũng là mốc của bốn chỉ báo theo dõi; 100 phiên khoảng đầu tháng 6/2027. Hai ngày 05/02 và 14/05 ghi trước đây còn thiếu 5 phiên chờ kết quả đầu tiên và ngày nghỉ. v4.17–4.19 không đếm lại; IC của chúng có thêm nhóm riêng theo `signal_definition_version`.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Sửa ngay ở cả hai bản** (chọn) | Điểm đúng với tên chỉ báo; hai bản vẫn khớp nhau | Bỏ qua quy tắc 30 phiên; v5.0 mất 3 phiên |
  | B. Ghi song song 30 phiên rồi quyết | Đúng quy tắc | Điểm sai tới khoảng giữa tháng 2/2027; sửa lúc đó thì v5.0 mất hơn 30 phiên |
  | C. Để nguyên | Không tốn công | Mã nào có kết quả công bố thì bị đếm đôi |
  | Chỉ ghép khi chiều và số cổ phiếu cũng giống nhau | Khóa ghép chặt hơn | Bỏ sót 6 giao dịch có kết quả khác bản đăng ký, các kết quả đăng lại, và vẫn đếm giao dịch không xảy ra |
- **Đã thử:**

  | Phép thử | Kết quả |
  |---|---|
  | Đếm bảy phiên 21–29/12 bằng ba đoạn code viết riêng: SSI, Gen 6 và một bản đếm độc lập | Giống nhau ở 700/700 ô (mã × phiên) |
  | Chấm lại sáu phiên 22–29/12 bằng code cũ | Trùng sổ 2.100/2.100 dòng, nên cách chấm lại là đúng |
  | Chấm lại sáu phiên đó bằng code mới | v4.17, v4.18, v4.19: mỗi bản 44/600 dòng đổi điểm, nhiều nhất 6,62 / 1,78 / 3,03 điểm. v5.0 (ba phiên có trong sổ): 32/300 dòng, nhiều nhất 3,20 điểm. Điểm chỉ đổi ở mã có số đếm đổi |
  | Chấm lại Gen 6 bằng code Gen 6, 1.800 dòng | Từ tín hiệu đã công bố ra đúng điểm đã công bố 1.800/1.800; với cách đếm mới thì điểm, điểm giữ, khuyến nghị và độ tin cậy trùng SSI 1.800/1.800 |

- **Khuyến nghị sẽ khác nếu các phiên đó đếm đúng:**
  - v4.17: OCB 23/12 (NEUTRAL → BUY).
  - v4.18: HDB 23/12 (NEUTRAL → BUY).
  - v4.19: HDB 23/12 (NEUTRAL → BUY); HPG 22, 24 và 28/12 (BUY → STRONG BUY).
  - v5.0: MSB 25/12 (NEUTRAL → BUY); SJS 28/12 (SELL → NEUTRAL).
  - Đây là phép tính thử. Sổ dự báo giữ nguyên các dòng đã ghi.
- **Đếm đúng có dự báo tốt hơn không?** Đo trên quá khứ, từ 30/03 đến 29/12/2026, 100 mã, xếp hạng theo điểm của v5.0 cho chỉ báo này:

  | IC sau | Số phiên | Đếm cũ | Đếm đúng | Chênh (t) |
  |---|---:|---:|---:|---:|
  | 5 phiên | 185 | +0,001 | +0,010 | +0,010 (2,2) |
  | 10 phiên | 180 | −0,002 | +0,010 | +0,013 (2,0) |
  | 20 phiên | 170 | −0,004 | +0,011 | +0,014 (1,9) |

  Đếm đúng xếp hạng tốt hơn một chút. Đứng một mình thì chỉ báo vẫn không dự báo được (t từ 0,4 đến 0,7), đúng như ADR-064 đã ghi. Số forward mới quyết định.
- **Giới hạn:**
  - Ngày của kết quả là ngày giao dịch, còn bản tin có thể tới trễ vài ngày. Phép đo trên quá khứ vì thế lạc quan như nhau ở cả hai cách đếm.
  - Bản đăng ký đã hết kỳ mà không bao giờ có kết quả vẫn được đếm: 7 bản trong 12 tháng.
  - Kết quả ghi kỳ khác với bản đăng ký thì thành hai giao dịch.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Khi đó v5.0 lại phải đếm từ đầu.
- **Cập nhật 30/12, lượt chạy thật đầu tiên** (09:25, bản thu `20261230T022552Z-59cb184d`, lượt mẹ [52662603407](https://github.com/vn99instrumental-web/vnstock-cron-v2.0/actions/runs/52662603407)): đạt.
  - Đủ 99 mã đã khớp lệnh × 4 bản chấm ở SSI và × 3 bản ở Gen 6, nhãn mới đúng ở cả hai bên. SJS chưa có lệnh nào nên không có dòng.
  - Số lần mua, bán nội bộ trong sổ bằng bản đếm độc lập ở mọi mã, cả hai bên.
  - Phép đối chiếu: PASS, 165 mục, 0 lệch.
  - Dòng v5.0 của 25, 28 và 29/12 đã rời số forward. Điểm, khuyến nghị và nhãn trong sổ cũ không đổi.

## ADR-074 — Đo kế hoạch mua trên lượt BUY thật, đọc được ngay khi chưa đủ phiên (2026-12-30)

- **Trạng thái:** ACCEPTED, owner yêu cầu 29/12 ("hoàn thiện tab phân tích không cần đợi đủ phiên"). Đóng E15.11. Điểm, nhãn và mức giá của mọi bản không đổi.
- **Vấn đề:** tab Phân tích chỉ đếm lời lỗ trong 16 ngày lịch, không kiểm lệnh chờ có khớp, không bán theo T+2 và không trừ phí. Kế hoạch của v5.0 kéo dài 20 phiên, nên "chưa chạm" ở tab đó chưa nói được kế hoạch có lời hay không.
- **Quyết định:**
  1. **Mỗi lượt SSI đi lại mọi lượt BUY và STRONG BUY ở lượt chốt** của từng bản, trên cùng nến SSI, bằng `scripts/trade_plan_outcomes.py`. Kết quả nằm trong file Phân tích của bản đó, khối `plan_outcomes`, trên nhánh `serving-ssi`.
  2. **Luật đi lệnh, giống nhau cho mọi cách mua bán:**

     | Bước | Luật |
     |---|---|
     | Mua | Lệnh chờ (v5.0, vừa lên BUY ở lượt chốt): phiên sau giá thấp nhất chạm mức chờ thì khớp, ở giá mở cửa nếu mở thấp hơn, không thì ở mức chờ; không chạm thì mua giá đóng cửa phiên đó. Mọi trường hợp khác: mua giá đóng cửa phiên tín hiệu |
     | Bán sớm nhất | Phiên thứ 2 sau phiên mua (T+2) |
     | Cắt lỗ, chốt lời | Mức tính lại từ giá mua. Mở cửa vượt mức thì bán ở giá mở cửa. Một phiên chạm cả cắt lỗ và chốt lời thì tính cắt lỗ |
     | Chốt nửa | Chạm mức chốt 1 thì bán nửa; từ phiên sau, cắt lỗ của nửa còn lại dời về giá mua |
     | Hết hạn | Hết số phiên tối đa của kế hoạch thì bán phần còn lại giá đóng cửa |
     | Phí | 0,4% một vòng mua bán, đọc từ `config/paper_portfolio.json` |
     | So thị trường | Trừ mức tăng trung bình của cả rổ mã (mỗi mã như nhau), từ giá đóng cửa phiên tín hiệu tới ngày bán từng phần |

  3. **Các cách mua bán đem so.** Mức ATR đọc từ `config/ssi_independent.json` và từ code, web không ghi cứng.

     | Bản | Cách so |
     |---|---|
     | v5.0 | Kế hoạch của bản (chờ giá, 3 / 5 / 8 ATR); mua ngay với 3 / 5 / 8 ATR; mua ngay với mức cũ 1,5 / 2 / 3 ATR; mua ngay rồi giữ 20 phiên |
     | v4.17–v4.19 | Kế hoạch của bản (mua ngay, 1,5 / 2 / 3 ATR, không làm tròn bước giá); mua ngay với mức của v5.0; mua ngay rồi giữ 20 phiên |

  4. **Đọc được ngay, không đợi đủ phiên.** Lượt chưa bán xong tính theo giá đóng cửa gần nhất. Bảng có hai nhóm cột: "Lượt đã đóng" và "Tính cả lượt đang giữ". Dưới 100 lượt đã đóng thì web ghi rõ "Mẫu còn nhỏ, số dưới đây là tạm tính".
  5. **Python tính mọi con số**, kể cả tỷ lệ bị cắt lỗ và t-stat theo ngày tín hiệu. Web chỉ lọc trường, đặt câu và hiển thị (`web/lib/plan-outcomes.ts`). File chỉ giữ 400 lượt mới nhất; bảng tổng tính trên mọi lượt.
  6. **Hai giao diện, cùng một nguồn số:** v4.17–v4.19 hiện ở đầu "Góc tổng thể" và trong "Từng mã" (`web/components/plan-outcomes.tsx`). v5.0 hiện ở đầu tab Phân tích của Bàn giao dịch, kể cả lúc còn chờ kết quả 5 phiên (`web/components/desk/plan-outcomes.tsx`, dựng ở server).
  7. **Lỗi ở phần đo không chặn lượt chấm.** Khối để trống, web ẩn bảng, log có một dòng cảnh báo `Kế hoạch mua chưa đo được ở lượt này`.
- **Số đầu tiên** (dựng lại bằng code này trên bản thu chốt `20261229T163055Z-8bab12b4`, nến tới 29/12; "hơn thị trường" là lời sau phí trừ mức tăng của rổ trong cùng khoảng giữ, trong ngoặc là t-stat theo ngày tín hiệu):

  | Bản | Cách mua bán | Lượt | Đã đóng | Bị cắt lỗ (trong lượt đã đóng) | Lời TB, tính cả lượt đang giữ | Hơn thị trường |
  |---|---|---:|---:|---:|---:|---:|
  | v4.19 | 1,5 / 2 / 3 ATR (kế hoạch của bản) | 1.026 | 783 | 90% | −2,96% | −0,89% (−9,2) |
  | v4.19 | 3 / 5 / 8 ATR | 1.026 | 526 | 92% | −4,79% | −1,00% (−8,3) |
  | v4.19 | Giữ 20 phiên | 1.026 | 115 | — | −5,69% | −1,11% (−9,0) |
  | v4.18 | 1,5 / 2 / 3 ATR | 1.319 | 1.017 | 81% | −2,43% | −0,58% (−3,8) |
  | v4.17 | 1,5 / 2 / 3 ATR | 678 | 485 | 86% | −2,46% | −0,63% (−3,7) |
  | v5.0 | Kế hoạch của bản (3 / 5 / 8 ATR) | 71 | 1 | — | −0,16% | −0,64% (3 ngày) |
  | v5.0 | 1,5 / 2 / 3 ATR | 71 | 9 | — | −0,44% | −0,92% (3 ngày) |
  | v5.0 | Giữ 20 phiên | 71 | 0 | — | −0,07% | −0,56% (3 ngày) |

  - **Đọc thế nào:**
    - Rổ 100 mã giảm trung bình 2,07% trong cùng các khoảng giữ của kế hoạch v4.19. Phần lớn mức lỗ là do thị trường tháng 12.
    - Ba bản v4 vẫn kém rổ sau phí, ở cả ba cách bán.
    - Cách bán sát (1,5 / 2 / 3 ATR) kém rổ ít nhất, nhưng ba cách chỉ cách nhau khoảng 0,2 điểm %.
  - **Lượt đã đóng nghiêng về lượt bị cắt lỗ sớm**, nên đọc cột "tính cả lượt đang giữ".
  - **t-stat tính theo ngày tín hiệu cao hơn thực tế**, vì các khoảng giữ của ngày liền nhau chồng lên nhau.
  - **v5.0 chưa có lệnh chờ nào:** 71/71 lượt là "thị trường giảm sâu, mua ngay".
- **Đã kiểm:**

  | Phép thử | Kết quả |
  |---|---|
  | 22 test Python | Qua: T+2, mở cửa vượt mức, chốt nửa, dời cắt lỗ, cùng phiên chạm hai mức, hết hạn, lệnh chờ khớp và không khớp, làm tròn bước giá, so thị trường từng nửa, lọc lượt, lỗi không chặn lượt chấm |
  | So tay với nến, 4 lượt thật | Khớp tới 4 chữ số: BCM cắt lỗ 27/11, BWE chốt cả hai mức, GVR chốt nửa rồi hòa vốn, BCM giữ 20 phiên |
  | Cả pipeline SSI, code main có và không có thay đổi này, cùng bản thu | 400/400 dòng sổ giống hệt ở mọi trường. File Phân tích chỉ thêm khối `plan_outcomes`, khoảng 28 KB nén mỗi bản v4 và 5 KB cho v5.0 |
  | Web chạy ở máy trên số vừa dựng; v4.19 và v5.0; 1280 và 390 px; sáng và tối | Số trên màn hình khớp file Python; không tràn ngang; không lỗi console; bảng từng lượt cuộn trong khung riêng |
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Đo mỗi lượt, hiện số tạm kèm nhãn mẫu nhỏ** (chọn) | Owner thấy ngay; số tự đầy dần; đổi kế hoạch thì đo lại mà không cần sửa code | Số đầu dễ bị đọc quá tay, nên web ghi rõ mẫu nhỏ và tách hai nhóm cột |
  | B. Chỉ hiện khi đủ 100 lượt đã đóng | Không ai đọc nhầm số tạm | v5.0 phải đợi vài tuần; owner yêu cầu không đợi |
  | C. Tính trên web bằng TypeScript | Không đổi pipeline | Trái luật một nguồn số; web không có sẵn nến SSI |
- **Đánh đổi:**
  - Lượt trong phiên chưa có nến của ngày. Vì vậy lượt đang giữ tính theo giá đóng cửa phiên trước, và lượt của phiên chưa đóng cửa ghi "chưa tính".
  - 295 lượt cũ của v4.18 không có ATR nên không đo được.
  - Đây là kết quả theo dõi trên tín hiệu đã phát, không phải backtest. Nhưng mới khoảng 23 phiên, và đều nằm trong một đợt giảm.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Điểm, nhãn và mức giá không phụ thuộc vào phần này.

## ADR-075 — Trợ lý AI phân tích cổ phiếu đọc số SSI; Gen 6 chạy tiếp để đối chiếu (2026-12-30)

- **Trạng thái:** ACCEPTED. Owner quyết ngày 30/12: đổi sang SSI, Gen 6 vẫn chạy song song để xem đối chiếu trên dashboard. Chỉ đổi tài liệu hướng dẫn. Code, điểm, lịch chạy, dashboard và hai flow Zalo (đã đọc SSI từ 22/12) không đổi.
- **Vấn đề:** từ 17/11, `AGENTS.md`, `README.md` và `docs/STOCK_ANALYSIS_GEN6_SOURCE.md` bảo trợ lý AI lấy số kỹ thuật từ Gen 6 v6.4.18. Từ 23/12 dashboard mở SSI v4.19 trước tiên (ADR-037). Cùng một mã, trợ lý và dashboard vì thế hay nói hai khuyến nghị khác nhau:

  | Lượt chốt | Khác khuyến nghị | Khác phía (mua / giữ / bán) | Mua đối bán |
  |---|---:|---:|---|
  | 22/12 | 64/100 mã | 45 | 7 |
  | 23/12 | 75 | 59 | 11 |
  | 24/12 | 62 | 41 | 6 |
  | 25/12 | 53 | 40 | 7 |
  | 28/12 | 71 | 46 | 5 |
  | 29/12 | 60 | 47 | 8: CTS, DIG, KOS, NLG, PDR, STB, VCG, VIX |
  | Cộng | 385/600 (64%) | 278 (46%) | 44 (7%) |

  Nguyên nhân là hai **bản chấm** khác nhau, không phải hai engine lệch nhau: cùng bản v4.18 thì SSI và Gen 6 ra khuyến nghị giống nhau ở 600/600 dòng.
- **Quyết định:**
  1. SSI là nguồn duy nhất cho điểm, khuyến nghị, chỉ báo và mức giá trong bài phân tích cổ phiếu. Quy trình ở `docs/STOCK_ANALYSIS_SOURCE.md`.
  2. Bản chấm chính đọc từ `primary_version` trong `metadata.json` ở mỗi lần, không ghi cứng. Đổi bản chính trên SSI thì trợ lý tự theo.
  3. Gen 6 chạy song song như cũ: n8n gọi cả hai, mỗi lượt đều so 165 mục (ADR-072), kết quả ở trang `/vnstock6`. Trợ lý chỉ đọc Gen 6 khi được hỏi hai bên có khớp không. Vì vậy gia hạn vnstock Silver trước 21/03/2027 (E9.39) vẫn là việc phải làm.
  4. Không đọc được SSI thì nói thẳng là không đọc được. Không lấy Gen 6 hay file V4 cũ thay vào.
  5. `docs/STOCK_ANALYSIS_GEN6_SOURCE.md` còn lại một trang chỉ đường, vì có thể còn trợ lý lưu đường dẫn đó. `CLAUDE.md` có thêm một dòng, vì Claude Code chỉ đọc file này.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Trợ lý đọc bản chính của SSI** (chọn) | Trợ lý và dashboard nói cùng một khuyến nghị; không phụ thuộc gói vnstock | File lớn hơn, xem giới hạn thứ nhất |
  | B. Giữ Gen 6 v6.4.18 | Không phải sửa gì | Khác dashboard ở 64% số dòng; hết gói Silver là hết số |
  | C. Đọc cả hai rồi tự chọn | Nhiều thông tin hơn | Hai khuyến nghị cho một mã, trợ lý phải tự phán đoán |

- **Đã kiểm trên lượt 09:25 ngày 30/12,** làm theo tài liệu mới như một trợ lý chỉ có link tải thẳng:
  - 99/99 dòng của bản chính bằng sổ cái về điểm, khuyến nghị và giá. Điểm bằng tổng điểm các nhóm cộng điểm thưởng ở cả 99 dòng.
  - Ra đúng kết quả cho mã STRONG BUY (HPG, BCM), NEUTRAL (VCB), SELL (DIG, VCK), mã chưa khớp lệnh (SJS) và mã ngoài danh sách (AAA).
  - Mọi tên trường trong tài liệu đều có trong file thật; lệnh mẫu chạy được; không link nào hỏng.
  - Giao đoạn chữ ở mục 9 cho một trợ lý AI chỉ có công cụ đọc web: đọc đúng cả ba mã ACB, HPG, VRE. Nhưng phải đọc 8 lần, mất 89 giây, vì mỗi lần công cụ chỉ trả về khoảng 40.000 trên 1,59 triệu ký tự.
  - Gen 6 vẫn chạy và khớp SSI ở chính lượt đó (165 mục, 0 lệch); dashboard trả PASS.
- **Giới hạn đã biết:**
  - **GitHub contents API trả nội dung rỗng cho file quá 1.048.576 byte.** `today/` của bản chính SSI là 1.592.218 byte nên bị rỗng; của Gen 6 v6.4.18 là 1.010.280 byte nên vẫn đọc được. Link tải thẳng và bản checkout đọc được cả hai. Mới đo trên chính API này; phần kết nối GitHub có sẵn trong ChatGPT hay Claude thì chưa thử.
  - Trợ lý đọc web vội vàng có thể dừng ở đoạn đầu rồi nói "không có mã này". Tài liệu và đoạn chữ để dán đã dặn đọc tiếp. Cách sửa tận gốc cho cả hai giới hạn là đăng thêm một file nhỏ cho mỗi mã (E9.44, chờ owner vì đổi pipeline).
  - Hướng dẫn đã lưu sẵn trong ChatGPT, Claude… nằm ngoài repo. Owner tự thay bằng đoạn ở mục 9 của tài liệu mới.
  - Điểm của bản chính chưa chứng minh được là dự báo được giá (IC 5 phiên −0,006 trên 18 phiên). Tài liệu buộc bài phân tích nói rõ điều này.
- **Quay lại nếu có sự cố:** revert commit của ADR này.
- **Cập nhật 02/01/2027:** E9.44 đã làm (ADR-082): mỗi mã có một file nhỏ kèm mục lục có sẵn link, và đoạn chữ để dán đã đổi theo. Đoạn của ngày 30/12 vẫn đọc được số, chỉ chậm hơn.

## ADR-076 — v5.0: ô "Chọn tất cả" trên chart, và phần "Vì sao … điểm" tô xanh đỏ kèm số của từng chỉ báo (2026-12-31)

- **Trạng thái:** ACCEPTED. Owner yêu cầu ngày 31/12 (E15.21). Chỉ đổi cách hiện trong giao diện của v5.0 (ADR-067). Công thức, điểm, nhãn, mức giá, dữ liệu và lịch chạy không đổi. v4.17–4.19 và Gen 6 giữ nguyên.
- **Vấn đề:**
  - Chart v5.0 có bảy lớp vẽ nhưng chỉ bật được theo hai bộ: "Đơn giản" bốn lớp, "Nâng cao" sáu lớp. Muốn xem đủ phải bấm thêm từng nút. v4 có ô "Chọn tất cả".
  - Bấm vào một nhóm điểm thì số đo, câu giải thích và điểm cùng một màu mực, vì ADR-067 dành xanh và đỏ cho giá và dòng tiền. Phải đọc dấu của từng số mới biết chỉ báo nào kéo điểm lên, chỉ báo nào kéo xuống. Số của chỉ báo thì nằm lẫn trong câu.
  - Ở màn laptop, bấm vào nhóm mà không thấy chi tiết: cửa sổ 1280×720 px có 2 trong 3 nhóm đo thử nằm hẳn ngoài khung nhìn.
- **Quyết định:**
  1. Ô "Chọn tất cả" đứng ngay sau hai bộ có sẵn và làm đúng như v4: đánh dấu thì bật cả bảy lớp, bỏ dấu thì tắt hết. Bấm từng nút thì ô tự đổi theo. Sang mã khác vẫn giữ lựa chọn.
  2. Trong phần "Vì sao … điểm", xanh là được cộng điểm, đỏ là bị trừ, xám là không cộng không trừ. Áp dụng cho thanh và số của 12 nhóm, và cho nền, câu đọc, số điểm của từng chỉ báo. Luôn có dấu +/− và hình ▲▼– đi kèm, nên người khó phân biệt xanh đỏ vẫn đọc được. Màu theo con số hiện ra: điểm làm tròn thành 0,00 thì để xám. Phần này thay cho mục 3 của ADR-067, nơi điểm và đóng góp chỉ dùng màu mực; tổng điểm và IC vẫn giữ màu mực.
  3. Số đo viết thành cặp, số in đậm, đứng trước câu đọc: "P/B = 1,18", "ADX = 48,66", "Bán ròng 5 phiên = 642,09 triệu". Kèm khoảng đo hay ngày của số khi tên chỉ báo chưa nói: "tới phiên 29/12", "quý 3/2026".
  4. Các số lấy từ đúng những trường mà câu của bảng Hôm nay đang dùng (`V5_MEASURES` trong `web/lib/interpret.ts`), không tính lại điểm. Test so hai cách viết trên mọi mã của lượt mới nhất, nên không thể lệch nhau.
  5. Bấm vào nhóm nào cũng thấy ngay chi tiết của nó. Khung từ 821 đến 1240 px mở chi tiết ngay dưới nhóm, như điện thoại. Màn rộng hơn giữ bảng dưới chart và trang tự cuộn vừa đủ.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Tô cả ô theo dấu của điểm, số đo thành cặp in đậm** (chọn) | Nhìn một lượt là thấy cái nào tốt, cái nào xấu; số luôn đứng đầu dòng nên dễ dò | Xanh và đỏ trong phần này có thêm một nghĩa, ghi ở đầu `desk.css` |
  | B. Chỉ tô số điểm | Ít màu nhất | Vẫn phải dò cột bên phải từng dòng, số của chỉ báo vẫn lẫn trong câu |
  | C. Mang nguyên khối của v4 sang | Không phải vẽ mới | Số vẫn lẫn trong câu; chữ 10–11 px, dưới mức tối thiểu 12 px của ADR-067 |

- **Đã kiểm** trên lượt chốt 23:30 ngày 30/12:
  - Số: mở trang của cả 100 mã, dò 3.668 con số cùng màu, hình và điểm của 2.700 dòng chỉ báo với file của pipeline, bằng công thức viết lại từ trường gốc. 23.736 phép so, 0 sai.
  - Chỗ không được đổi: chụp bản cũ và bản mới rồi so từng điểm ảnh, mỗi cảnh 5 kiểu (máy tính, điện thoại, sáng, tối, khung 1.100 px). v4.17–4.19, Gen 6, Thư viện và trang chi tiết: 290/290 giống nhau. Các tab Hôm nay, Lịch sử, IC, Phân tích và Thư viện của v5.0 lúc chưa mở mã nào: 35/35 giống nhau. Đưa thêm tab Mua của v5.0 vào để thử phép so: báo khác cả 5/5, đúng như phải thế.
  - Bấm thử: ô "Chọn tất cả" đúng ở 320, 390, 1024 và 1440 px, bằng chuột và bàn phím. Bấm lần lượt đủ 12 nhóm ở tab Mua và trang một tín hiệu (mười cỡ cửa sổ mỗi nơi), ở ngăn bên của tab Hôm nay (ba cỡ): lần nào chi tiết cũng nằm trong khung nhìn. Riêng cửa sổ thấp 390×664 px, nhóm dài nhất (sáu chỉ báo) thấy 95%, phải cuộn thêm một chút.
  - Chữ ở tab Mua, trang một tín hiệu và tab Hôm nay: không chỗ nào dưới 12 px, không chỗ nào có độ tương phản dưới 4,5, không tràn ngang từ 320 px, ở cả nền sáng và nền tối.
- **Giới hạn đã biết:** chỉ thử được trên Chromium. Safari và iPhone thật chưa thử.
- **Quay lại nếu có sự cố:** revert commit của ADR này.


## ADR-077 — v5.0: chọn một nhóm điểm thì chart chỉ vẽ thứ nhóm đó đo, cạnh mức giữa của nó (2026-12-31)

- **Trạng thái:** ACCEPTED. Owner yêu cầu ngày 31/12 (E15.22). Chỉ đổi cách hiện ở tab Mua của v5.0 (ADR-067). Công thức, điểm, nhãn, mức giá, dữ liệu và lịch chạy không đổi. v4.17–4.19 và Gen 6 giữ nguyên.
- **Vấn đề:** bấm vào một nhóm ở "Vì sao … điểm" chỉ đổi phần chữ, chart vẫn vẽ kế hoạch mua. Trong 27 chỉ báo của v5.0, chart chỉ có lớp vẽ cho 4 (Supertrend, nén giá, đường thẳng 20 phiên, vị trí 52 tuần). 23 chỉ báo còn lại có số nhưng không có hình để so.
- **Quyết định:**
  1. Chọn nhóm nào thì chart chỉ còn nến, giá đang xem và thứ nhóm đó đo. Entry, chốt lời, cắt lỗ, dấu BUY và các lớp của nhóm khác ẩn hết.
  2. Mọi hình so với cùng một mốc: **mức giữa**, là mức mà điểm đổi từ cộng sang trừ. Nét đứt là mức giữa, nét liền màu mực là mã đang xem, xanh là phía được cộng, đỏ là phía bị trừ. Mức giữa đọc từ định nghĩa pipeline gửi kèm từng dòng (`signal_definitions`), không ghi cứng trong web. Riêng sáu bậc điểm của vị trí 52 tuần không có trong định nghĩa nên web giữ một bản, chỉ dùng khi tên định nghĩa khớp, và có test so với code Python.
  3. Cách vẽ theo loại số mà nhóm có:

     | Loại số | Nhóm | Cách vẽ |
     |---|---|---|
     | Đổi ra được giá | Định giá | Vạch giá mà tại đó P/E và P/B vừa bằng mức giữa; xanh là vùng rẻ, đỏ là vùng đắt |
     | | Rơi sâu | Đường giá nếu đi như trung bình các mã, kẻ từ 60 phiên trước và từ đỉnh 60 phiên; phần tô là chỗ giảm sâu hơn |
     | | Vị trí 52 tuần | Sáu vùng giá, mỗi vùng ghi số điểm; tô nền số điểm của vùng mà giá đang ở |
     | Có số từng phiên | Chất lượng xu hướng | Supertrend, đường thẳng 20 phiên, vùng nén trên nến; ADX và Choppiness ở hai khung dưới |
     | | Thanh khoản | Cột khối lượng, bình quân 20 phiên của mã và hai mức giữa |
     | | Rủi ro thấp | Cột giá đổi mỗi phiên, dải biến động riêng của mã đặt trong hai vạch mức giữa |
     | Theo quý | Tăng trưởng lợi nhuận | Tô hai quý được so, cột phần trăm so với cùng kỳ |
     | So với mã khác | Chất lượng doanh nghiệp | Các mã cùng ngành xếp từ kém nhất tới tốt nhất, cột đậm là mã đang xem |
     | Chỉ có một số cho cả khoảng | Cung cầu đặt lệnh, Dòng tiền trong phiên, Tự doanh, Giao dịch nội bộ | Tô xám đúng các phiên được đo, mỗi chỉ báo một thước chạy từ bị trừ hết tới được cộng hết |

  4. Mỗi khung chỉ có một trục số. Khối lượng, ADX, Choppiness và phần trăm nằm ở khung riêng dưới giá, chung trục ngày.
  5. Màn hình rộng: bấm nhóm thì chart lớn đổi, bấm lại hoặc bấm "Đơn giản" thì về kế hoạch mua. Cột kế hoạch mua và 12 nhóm đứng yên cạnh chart khi cuộn, nên bấm lần lượt từng nhóm vẫn thấy chart; trước đó cửa sổ 1366×657 px chỉ thấy vài phần trăm chart khi bấm các nhóm cuối danh sách. Điện thoại và khung hẹp: chart của nhóm mở ngay dưới nhóm vừa chạm, chart kế hoạch mua ở trên không đổi. Cả hai có ô chọn nhóm cạnh nút "Đơn giản/Nâng cao". Sang mã khác vẫn giữ nhóm đang xem.
  6. Web dựng lại đường ADX, Choppiness và các mức của từng phiên từ nến chỉ để có hình (`web/lib/chart-shapes.ts`, `web/components/desk/group-lens.ts`). Con số ghi trên màn hình vẫn là số của pipeline.
  7. Chỉ báo chưa có số thì không có thước, và các phiên của nó không tô. Cả nhóm chưa có số thì chart chỉ còn nến. Đã gặp thật ngày 31/12: SSI chưa trả số lệnh đặt của phiên 30/12 nên "Lượng đặt mua so với lượng khớp" trống ở cả 100 mã, mà bản đầu vẫn tô ba phiên của nó (sửa ở PR #258).
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Mỗi nhóm một hình riêng trên chart, thứ khác ẩn đi** (chọn) | Mỗi lần chỉ một câu hỏi: mã này đang ở phía nào của mức giữa, xa bao nhiêu | Phải nhớ đang xem nhóm nào, nên tên nhóm luôn hiện ở ô chọn và dòng chữ dưới chart |
  | B. Giữ chart kế hoạch mua, chỉ làm đậm lớp vẽ liên quan | Ít đổi nhất | 23 trong 27 chỉ báo không có lớp vẽ nào để làm đậm |
  | C. Thêm một chart nhỏ cho từng chỉ báo | Không mất chart kế hoạch mua | 27 hình nhỏ, không nối được với phiên và giá; điện thoại phải cuộn rất dài |

- **Đã kiểm** trên lượt chốt 23:30 ngày 30/12, trừ chỗ ghi khác:
  - Số: đường ADX và Choppiness web dựng lại khớp số của pipeline trên 100 mã ở hai lượt (30/12 và 13:30 ngày 31/12), lệch nhiều nhất 7e-14. Số phiên tăng, đứng giá, giá sàn, mức giảm từ đỉnh và vị trí 52 tuần khớp hoàn toàn.
  - Hình: 30 mã BUY × 13 hình (12 nhóm và kế hoạch mua) ở 390, 1100 và 1440 px, 1.983 phép kiểm nhãn tràn, đè nhau hay thiếu số, 0 sai. Làm lại trên lượt web thật đang hiện lúc đưa lên (14:25 ngày 31/12, 25 mã, SSI chưa trả số lệnh đặt của phiên 30/12 nên nhóm Cung cầu đặt lệnh chỉ còn một chỉ báo): 1.002 phép kiểm, 0 sai.
  - Bấm: lần lượt 12 nhóm ở mười cỡ cửa sổ, bằng chuột và bàn phím, lần nào cũng thấy chart và dòng nhóm vừa bấm (1.013 phép kiểm). Toàn tab Mua (chọn mã, sắp xếp, lọc, phóng to, kéo, hai ngón, "Chọn tất cả"): 600 phép kiểm, 0 sai. Thanh cuộn chiếm chỗ như trên Windows: không tên nhóm nào xuống dòng.
  - Chữ trên 12 hình: nhỏ nhất 12 px, độ tương phản thấp nhất 4,51 ở nền sáng và 6,51 ở nền tối.
  - Chỗ không được đổi, so từng điểm ảnh bản cũ và bản mới: v4.17–4.19, Gen 6, Thư viện và trang chi tiết 290/290 giống nhau; các tab khác của v5.0 lúc chưa mở mã nào 35/35; chart kế hoạch mua của v5.0 trên máy tính 16/16.
- **Giới hạn đã biết:**
  - Năm nhóm (đặt lệnh, dòng tiền trong phiên, tự doanh, nội bộ, lợi nhuận) mới có một số cho cả khoảng, vì file chart của pipeline chỉ có giá và khối lượng. Muốn vẽ từng phiên, từng quý thì pipeline phải ghi thêm chuỗi số vào file đó (E15.23; đã làm ở ADR-078).
  - Đường ADX và Choppiness của các phiên trước tính trên giá đã điều chỉnh hiện tại.
  - Chỉ thử được trên Chromium. Safari và iPhone thật chưa thử.
- **Quay lại nếu có sự cố:** revert commit của ADR này.

## ADR-078 — v5.0: file chart có thêm chuỗi số từng phiên, từng quý của năm nhóm chỉ có một số, và chart vẽ chúng thành cột (2026-12-31)

- **Trạng thái:** ACCEPTED. Owner duyệt ngày 31/12 (E15.23, phương án A). Chỉ để vẽ. Công thức, điểm, nhãn, mức giá, sổ điểm, nguồn thu và lịch chạy không đổi.
- **Vấn đề:** ADR-077 cho mỗi nhóm một hình, nhưng đặt lệnh, dòng tiền trong phiên, tự doanh, nội bộ và lợi nhuận mới có một số cho cả khoảng: file chart chỉ có giá và khối lượng. Nhìn hình không biết số đó do phiên nào, giao dịch nào tạo ra.
- **Quyết định:**
  1. `charts/<MÃ>.json` thêm khóa `series`, gồm ba danh sách xếp từ cũ tới mới. Số nào chưa có thì bỏ trống, không ghi 0:

     | Danh sách | Mỗi dòng | Từ đâu |
     |---|---|---|
     | `sessions`: mọi phiên thị trường từ phiên đầu tiên có số (khoảng 32 phiên) | `order_size_ratio` cỡ lệnh mua so với bán, `buy_demand_ratio` lượng đặt mua so với khớp, `foreign_net_share` khối ngoại mua ròng trên giá trị khớp, `proprietary_net_bil` tự doanh mua ròng (tỷ đồng) | Số gốc của chính lượt đó |
     | | `active_buy_share` tỷ lệ mua chủ động | Sổ điểm, đúng số đã chấm ở lượt cuối của phiên; có từ 25/12/2026 |
     | `insider_deals`: các ngày có giao dịch nội bộ trong 90 ngày | Số giao dịch mua, bán của ngày đó, không kèm tên người | Số gốc, mỗi giao dịch một lần (ADR-073) |
     | `profit_quarters`: 5 quý gần nhất | Lợi nhuận sau thuế, tỷ đồng | Đúng dòng báo cáo mà `growth_profit_yoy` so |

  2. Số của một phiên và số vào điểm dùng chung một hàm (`_placed_orders`, `_window_deals`, `foreign_intraday_ratio`), nên hình không thể lệch với điểm vì hai chỗ tính hai kiểu.
  3. `FORMULA_VERSION` không đổi, vì không số nào vào điểm đổi.
  4. Một mã lỗi khi dựng danh sách thì chart của mã đó có `series` trống và nhật ký lượt chạy có một dòng cảnh báo. Lượt chạy, điểm và nhãn không dừng.
  5. File chart ghi gọn, bỏ thụt dòng như file Phân tích: 100 file từ 12,6 MB còn 8,7 MB dù có thêm số. Mỗi lần mở một mã, web tải thêm khoảng 0,8 KB (gói nén từ 14,8 lên 15,7 KB).
  6. Web vẽ các số đó thành cột ở khung dưới giá, chung trục ngày với nến. Cột đậm là phần vào điểm, cột nhạt là để so:

     | Nhóm | Khung dưới giá | Cột đậm |
     |---|---|---|
     | Cung cầu đặt lệnh | Hai khung: cỡ lệnh mua so với bán; lượng đặt mua so với khớp | 10 phiên và 3 phiên ngay trước phiên này |
     | Dòng tiền trong phiên | Hai khung: khối ngoại mua ròng, % giá trị khớp; mua chủ động, % khối lượng khớp | Riêng phiên này |
     | Tự doanh | Mua ròng từng phiên, tỷ đồng | 5 phiên gần nhất có số |
     | Giao dịch nội bộ | Số lần mua vẽ lên, số lần bán vẽ xuống, đúng ngày thực hiện (chưa có kết quả thì ngày bắt đầu đăng ký) | Cả 90 ngày |
     | Tăng trưởng lợi nhuận | Lợi nhuận của 5 quý; vạch đứt kẻ ngang mức cùng kỳ | Quý mới nhất và quý cùng kỳ |

  7. Ở bốn nhóm đầu, cột mọc từ mức giữa: lên và xanh là được cộng, xuống và đỏ là bị trừ. Vạch liền là con số đã vào điểm, kẻ đúng trên các phiên của nó. Chỉ báo nào có cột thì thôi thước. Tự doanh và nội bộ vẫn giữ thước vì chấm theo tổng của cả khoảng; Bid/Ask và tường thanh khoản chỉ có số lúc chụp nên cũng giữ thước.
  8. Trục dọc đặt theo điểm, không theo số lớn nhất. Mức được đủ điểm luôn nằm trong khung, nên chênh lệch nhỏ thì trông nhỏ. Hai phía cùng một tỷ lệ. Phiên đột biến bị cắt ngọn và có vết cắt, để các phiên khác không bị ép dẹp.
  9. File chart chưa có `series` thì web vẽ như ADR-077, nên không phải chạy lại lượt cũ. Chỉ tab Mua của v5.0 đổi.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Pipeline ghi thêm vào file chart** (chọn) | Số do Python tính, cùng hàm với điểm; web chỉ vẽ; không gọi thêm nguồn | Phải sửa pipeline |
  | B. Web tự tính từ số gốc | Không sửa pipeline | Tính lại công thức bằng TS, trái nguyên tắc một nguồn chân lý; phải tải nhiều file lớn |
  | C. File riêng cho từng mã | Không đụng file chart | Thêm 100 file, thêm một lần tải mỗi khi mở mã |

- **Đã kiểm** trên hai lượt thật, 14:25 ngày 31/12 và 23:30 ngày 30/12:
  - Số pipeline ghi khớp số vào điểm ở đủ 100 mã của cả hai lượt, 0 lệch: cỡ lệnh 10 phiên, đặt mua 3 phiên, khối ngoại của phiên, tự doanh 5 phiên, số lần nội bộ mua và bán, tăng trưởng lợi nhuận.
  - Tỷ lệ khối ngoại của 16 phiên 10–31/12 so với sổ điểm: 15 phiên khớp hết. Riêng 15/12 khác, vì hôm đó sổ chỉ có lượt trong phiên 14:25, còn hình lấy số cuối phiên.
  - Code cũ và mới chạy trên cùng hai lượt: sổ điểm giống từng byte (65 file), mọi file màn hình khác giống từng byte trừ giờ tạo, nến trong 200 file chart giữ nguyên. Thời gian chạy bằng nhau (60 giây).
  - Cột trên màn hình: đủ 100 mã × 5 nhóm ở 390 và 1440 px, chạm 4–5 phiên trên mỗi hình, số hiện ra bằng số trong file chart; không nhãn nào đè nhau hay tràn, 0 sai. Một test làm lại phép gộp trên mọi mã: các cột đậm ra đúng con số đã chấm.
  - Chỗ không được đổi, so từng điểm ảnh bản cũ và bản mới: bảy nhóm còn lại và kế hoạch mua 960 hình; v4.17–4.19, Gen 6, Thư viện và các tab khác 325 cảnh; trang chi tiết, chart kế hoạch mua ở từng chế độ 72 cảnh; năm nhóm này khi file chart chưa có `series` 750 hình. Tất cả giống hệt.
  - Hai phép so nhóm ở trên (960 và 750 hình) chỉ chụp chart lớn, bỏ sót chart của nhóm mà điện thoại hiện ngay dưới tên nhóm. Đã so bù tối 31/12 ở 390 px, sáng và tối: 400 cảnh của bảy nhóm còn lại, 250 cảnh của năm nhóm khi file chart chưa có `series`. Tất cả giống hệt.
  - Lượt thật đầu tiên có số này, 18:30 ngày 31/12: 100/100 file chart có chuỗi số, 0 lệch với số đã chấm; soi lại năm nhóm của đủ 100 mã trên số thật, 1.000 hình, 0 sai. Lần soi này lộ một lỗi có từ ADR-077, đã sửa cùng ngày: trên điện thoại, chữ dài như "Mua ròng 890,50 triệu" lấn ra khỏi thước (15 mã ở 390 px, 52 mã ở 375 px). Bản sửa cho bên có chữ dài lấy đủ chỗ của nó, và bỏ hai chữ "mức giữa" ở màn dưới 375 px (trước đây dưới 360 px). So với bản trước khi sửa: ba nhóm có thước 468 cảnh, 15 cảnh đổi và chỉ đổi trong hàng chữ trên thước; chín nhóm kia và kế hoạch mua 350 cảnh giống hệt.
- **Giới hạn đã biết:**
  - Nguồn không trả số tự doanh của các phiên 18, 20, 25, 26/11, 3/12 và 10/12, và số lệnh đặt của 4/12, ở cả 100 mã. Các phiên đó để trống. Số lệnh đặt của 30/12 tới tối 31/12 vẫn chưa có, trong khi tám phiên trước đó đều có ở lượt chạy đầu tiên của hôm sau.
  - Mua chủ động chỉ có từ 25/12/2026, mỗi phiên dài thêm một số.
  - GVR và HT1 có 25–26 trong 33 phiên mà SSI để trống số mua bán của khối ngoại. Bộ chấm từ trước tới nay coi đó là 0, nên cột của các phiên này cũng là 0.
  - Safari và iPhone thật chưa thử, chỉ thử trên Chromium.
- **Quay lại nếu có sự cố:** revert commit của ADR này. Web thiếu `series` thì vẽ như ADR-077.

## ADR-079 — v5.0: phiên nguồn không đếm lệnh thì bỏ qua, chấm bằng các phiên còn lại (2027-01-01)

- **Trạng thái:** ACCEPTED. Owner chọn "cách tối ưu nhất để dùng lâu dài" ngày 01/01/2027 (E15.24, issue #255). Chỉ v5.0: v4.17–4.19 và Gen 6 không dùng hai chỉ báo này nên điểm, nhãn và mức giá giữ nguyên.
- **Vấn đề:** nhóm Cung cầu đặt lệnh (17% điểm) đọc số lệnh đặt của các phiên trước. Có phiên SSI không bao giờ trả số này, ở cả 100 mã. Luật cũ cần đủ cả ba phiên gần nhất, nên một phiên trống làm "Lượng đặt mua" rời khỏi điểm trong ba phiên liền. Ngày 31/12 gặp đúng chuyện này vì phiên 30/12 trống.
  - **Hay gặp:** 13 trong 613 phiên từ 12/07/2024 tới 31/12/2026, chia 11 đợt, tức 4–5 đợt mỗi năm: mười lần lẻ một phiên, một lần ba phiên liền (12–14/02/2025). Không tính 11/11/2026, ngày cuối của bộ dữ liệu cũ, vì không biết là trống hẳn hay chưa về. Áp vào lịch sử đó, luật cũ thiếu ít nhất một chỉ báo ở 37 trên 608 phiên (6%).
  - **Không có số thật để bù:** nguồn thứ hai đang thu (FHSC) cho cùng con số ở mọi phiên cả hai đều có, và trống đúng hai phiên 04/12 và 30/12. Chỗ trống nằm ở phía trước cả hai nguồn. Tới 11:25 ngày 01/01, phiên 31/12 đã có đủ 100 mã mà phiên 30/12 vẫn chưa có mã nào.
  - **Trống ba phiên liền thì hỏng nặng hơn:** cả hai chỉ báo cùng rơi, cả nhóm 17% biến mất.
- **Quyết định:**
  1. Hai chỉ báo cùng nhìn 10 phiên thị trường ngay trước phiên đang chấm. Phiên không có số thì bỏ qua, không coi là 0 và không đoán số.
  2. Cỡ lệnh: trung bình nhân của các phiên có số.
  3. Lượng đặt mua: các phiên có số trong ba phiên gần nhất, khi có ít nhất hai. Không thì lùi lại cho đủ ba phiên có số, vẫn trong 10 phiên.
  4. Chưa tới ba phiên có số thì cả hai chỉ báo bỏ trống và nhóm rời khỏi điểm. Không để một mình Lượng đặt mua quyết định cả nhóm.
  5. Ngày đủ số thì kết quả giống hệt luật cũ.
  6. Mỗi dòng v5.0 ghi thêm `placed_orders_blank` (các phiên trống trong 10 phiên) và `buy_demand_from` (phiên đầu tiên của khoảng xét Lượng đặt mua). Web ghi "tới phiên 31/12, thiếu phiên 30/12" ngay cạnh con số, chart tô đậm đúng các phiên đã dùng, và bảng giải thích ở tab IC nói rõ phiên trống thì bỏ qua.
  7. Bước tự soát dữ liệu (ADR-068) đếm các phiên không có số lệnh. Một hoặc hai phiên trong 10 phiên gần nhất là ghi chú, từ ba phiên thì thành mục thiếu và báo cho owner. Trước đây nó chỉ thấy phiên có dòng dữ liệu nên vẫn ghi "đủ 10 phiên".
  8. Bản tính 5.0.4 → 5.0.5, định nghĩa `ssi-v5-signal-defs-5` → `-6`, lớp số `ssi-raw-features-3.13.0` → `3.14.0`. v5.0 đếm lại số forward từ phiên 04/01/2027, bỏ hai phiên đã đếm (30 và 31/12). Mốc 30 phiên dời từ khoảng 24/02 sang 26/02/2027.
  9. Phiên 31/12 đã chốt nên không chấm lại (ADR-043). Phiên đầu tiên theo luật mới là 04/01/2027.
- **Đã cân nhắc.** Giả lập phiên trống trên 373 phiên đủ số (28.529 lượt mã–phiên), so với điểm khi đủ số. Mỗi ô ghi số điểm lệch trung bình và tỷ lệ nhãn đổi, tính trên những phiên bị ảnh hưởng. Điểm giả lập không có nhóm Dòng tiền trong phiên vì nhóm này chưa có lịch sử:

  | Phương án | Trống 1 phiên | 2 phiên liền | 3 phiên liền | Nhận xét |
  |---|---:|---:|---:|---|
  | Giữ luật cũ, thiếu thì bỏ chỉ báo | 6,8 · 24% | 7,5 · 27% | 9,6 · 34% | Lệch nhiều nhất ở cả ba trường hợp |
  | **Hai trong ba phiên, thiếu nữa thì lùi** (chọn) | **2,4 · 8%** | 4,2 · 15% | 4,5 · 17% | Chỉ dùng số có thật; ít lệch nhất ở trường hợp hay gặp nhất |
  | Luôn lấy ba phiên gần nhất có số | 2,7 · 9% | 4,2 · 15% | 4,6 · 17% | Kém hơn cách chọn 0,33 điểm khi trống một phiên (t 16; 87% số phiên) |
  | Điền mức thường của mã vào phiên trống | 2,4 · 9% | 4,0 · 15% | 4,5 · 16% | Ngang cách chọn khi trống một phiên, nhỉnh hơn 0,1–0,2 điểm khi trống lâu hơn, nhưng chấm bằng con số không có thật |
  | Hai trong ba phiên, không lùi | 2,4 · 8% | 7,5 · 26% | 8,2 · 28% | Trống từ hai phiên liền thì lại hỏng như cũ |

  Mức tối thiểu ba phiên cũng đo theo cách đó, khi chỉ còn các phiên xa nhất có số: còn ba phiên thì lệch 8,4 điểm, bỏ cả nhóm lệch 9,5; còn hai phiên lệch 9,4, không hơn gì bỏ nhóm; còn một phiên lệch 11,0, tệ hơn bỏ nhóm. Từ 07/2024 tới nay lúc thiếu nhất (tháng 2/2025) vẫn còn sáu phiên có số.
- **Đã kiểm:**
  - Luật cũ và luật mới trên 153 lượt thu đã lưu: không con số nào đổi. Khi có phiên trống, 10.600 chỗ trước đây không có số thì giờ có.
  - Tính lại hai chỉ báo từ số gốc SSI bằng một đoạn code riêng, năm lượt chốt 25–31/12: 3.600 phép so, 0 sai.
  - Chấm lại năm lượt chốt đó bằng code cũ và code mới: 1.500 dòng của v4.17–4.19 và 500 file chart giống hệt, v5.0 của bốn phiên đủ số cũng giống hệt. Riêng 31/12, phiên đang thiếu số: "Lượng đặt mua" có lại ở đủ 100 mã, 91 mã đổi điểm, 16 mã đổi nhãn, tất cả chỉ qua nhóm Cung cầu đặt lệnh. Số mã BUY và STRONG BUY từ 26 lên 33.
  - Bước tự soát chạy trên số thật của 08/12, 31/12 và 01/01: một ghi chú cho phiên trống (04/12 hoặc 30/12), không có mục thiếu.
  - Web, bản cũ và bản mới cạnh nhau trên số đang chạy: v4.17–4.19, Gen 6, Thư viện và trang chi tiết 290/290 cảnh giống hệt; 11 nhóm còn lại và kế hoạch mua của v5.0 624/624. Ở các tab khác của v5.0 chỉ bảng giải thích của tab IC khác, thêm đúng hai câu về phiên trống.
  - Nhóm Cung cầu đặt lệnh trên số theo luật mới: 33 mã ở 390 và 1440 px, 1.124 phép kiểm nhãn và con số, 0 sai; không tràn ngang ở 320 và 360 px.
  - 756 test Python và 155 test web đạt, test web chạy trên cả số đang chạy lẫn số theo luật mới.
- **Giới hạn đã biết:**
  - Phiên 31/12 giữ đúng điểm đã chốt, tức là không có "Lượng đặt mua". Màn hình chỉ đổi từ lượt 09:25 thứ Hai 04/01/2027, và issue #255 mở tới lúc đó.
  - SSI trả bù số của một phiên trống thì các phiên chấm sau đó dùng số ấy; dòng đã chấm không đổi.
  - Safari và iPhone thật chưa thử, chỉ thử trên Chromium.
- **Quay lại nếu có sự cố:** revert commit của ADR này. v5.0 trở về định nghĩa `-5`, nên các dòng chấm theo luật mới rời khỏi số forward.

## ADR-080 — v5.0 được giữ lại, từ nay chỉ cải tiến; mốc 30 phiên để chọn cải tiến, không để dừng (2027-01-01)

- **Trạng thái:** ACCEPTED phần giữ v5.0: owner quyết ngày 01/01/2027 ("v5 sẽ giữ chỉ có cải tiến thêm"). Cách chia loại và gom đợt ở mục 3 và 4 là đề xuất, dùng mặc định tới khi owner chọn khác. Chỉ đổi tài liệu: công thức, điểm, web và lịch chạy giữ nguyên.
- **Vấn đề:** `docs/V5_SCORING.md` và E15.4 còn để ngỏ việc dừng v5.0 ở mốc 30 phiên. Ngoài ra, đổi công thức lần nào thì v5.0 đếm lại từ đầu lần đó. Từ 25/12/2026 tới 04/01/2027 công thức đổi năm lần (ADR-059, ADR-060, ADR-064, ADR-073, ADR-079), bản sống lâu nhất chấm được ba phiên (25, 28 và 29/12). Chưa bản nào có phiên nào đủ 5 ngày kết quả, nên chưa có số thật để biết lần đổi nào làm v5.0 tốt lên.
- **Quyết định:**
  1. v5.0 không còn mốc dừng. Công tắc tắt riêng v5.0 (ADR-058) chỉ dùng khi có sự cố.
  2. Mốc 30 phiên có kết quả 5 phiên (khoảng 26/02/2027) là **đợt cải tiến đầu tiên**. Nếu lúc đó IC 5 phiên âm và nhóm 20% điểm cao nhất lỗ sau phí thì sửa công thức là việc làm trước tiên của v5.0.
  3. Thay đổi chia ba loại:

     | Loại | Làm khi nào | v5.0 có đếm lại không |
     |---|---|---|
     | Hiển thị, dữ liệu, báo động | Ngay | Không |
     | Sửa lỗi làm sai điểm, nguồn thiếu số | Ngay, như ADR-073 và ADR-079 | Có |
     | Thêm, bớt chỉ báo, đổi trọng số | Gom lại, đổi một lần ở mỗi đợt | Có, một lần mỗi đợt |

  4. Một thay đổi công thức được vào đợt khi số quá khứ ủng hộ và số thật không phản đối, ở cả mốc 5 và 10 phiên, như điều kiện của ADR-066. Chưa rõ thì đợi tới 60 phiên, khoảng 09/04/2027.
  5. Thêm gì, hạ gì, bỏ gì đều trình owner kèm số, không tự đổi.
  6. Mốc 100 phiên và ba điều kiện lên bản chính giữ nguyên. Đợt nào đổi công thức thì mốc này đếm lại từ đợt đó.
- **Ứng viên của đợt đầu.** Đo được hết từ số đã lưu, không phải chạy thêm bản nào: mỗi dòng sổ giữ 207 số đầu vào và bốn chỉ báo theo dõi, số gốc giữ đủ từ phiên 01/12/2026.

  | Ứng viên | Đã đo trên 501 phiên quá khứ (IC 5 phiên của v5.0 là +0,130) | Việc |
  |---|---|---|
  | Đưa cả bốn chỉ báo đang theo dõi vào điểm | Lên +0,135 (t 2,4), nhưng chọn sau khi đã nhìn hết dữ liệu | E15.18 |
  | Hạ một nửa trọng số Định giá và Tăng trưởng lợi nhuận | Tăng 0,002 (t 0,7); riêng từ 04/2026 tăng 0,008 (t 2,0) | E15.14 |
  | Trừ thỏa thuận khỏi số đặt mua | Giảm 0,001; riêng từ 04/2026 giảm 0,004 (t −2,4) | E15.14 |
  | Các chỉ báo chưa được kỳ kiểm chứng xác nhận | Bỏ nhóm Định giá thì kỳ kiểm chứng tăng từ +0,143 lên +0,150, toàn kỳ giảm còn +0,126 | E15.5 |
  | Ba nhóm Rơi sâu, Chất lượng, Tự doanh | ADR-060, ADR-064 | E15.10 |
  | Nhóm Dòng tiền trong phiên | ADR-059, ADR-064; cần 60 phiên | E15.8 |

  Tính trên cả 501 phiên, thay đổi tốt nhất trong bảng mới thêm 0,005 trên nền 0,130. Vì vậy từ nay tới cuối tháng 2, để công thức chạy yên mà đếm thì có ích hơn là thêm chỉ báo.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Gom theo đợt, đo trước trên sổ** (đề xuất) | Có số thật để biết đổi có tốt hơn không; điểm trên web không nhảy vì đổi công thức giữa chừng | Ý tưởng mới phải đợi, mỗi đợt khoảng hai tháng |
  | B. Có ý tưởng là sửa thẳng vào v5.0 | Nhanh | Đếm lại liên tục như mười ngày qua, không bản nào có kết quả để so |
  | C. Mở v5.1 chạy cạnh v5.0 | Xem được hai bản trên web | Thêm một bản phải tính và phải xem, mà vẫn cần từng ấy phiên mới so được |

- **Quay lại:** owner chọn khác thì ghi ADR mới. Không có code nào phải sửa.

## ADR-081 — v5.0: một thời đoạn cho cả tab Mua, đổi nhóm điểm thì chart giữ nguyên thời đoạn (2027-01-02)

- **Trạng thái:** ACCEPTED. Owner yêu cầu ngày 01/01/2027 (E15.25). Chỉ đổi cách hiện ở tab Mua của v5.0 (ADR-077, ADR-078). Công thức, điểm, nhãn, mức giá, dữ liệu và lịch chạy không đổi. v4.17–4.19 và Gen 6 giữ nguyên.
- **Vấn đề:** mỗi nhóm điểm mở ở thời đoạn riêng của nó. Bấm 60 phiên rồi chọn lần lượt 12 nhóm của TCH thì chart nhảy sang 126, 384, 20, 252, 252, 34, 90, 80, 120, 34, 252 và 126 phiên. Muốn so hai nhóm trên cùng một quãng giá thì phải bấm lại sau mỗi lần chọn. Chart nhỏ trong phần giải thích của từng nhóm còn không có nút để bấm.
- **Quyết định:**
  1. Cả tab dùng chung một thời đoạn: kế hoạch mua và 12 nhóm, chart lớn và chart nhỏ (`web/components/desk/chart-view.tsx`). Mở ở 252 phiên, như chart kế hoạch mua trước nay. Chỉ người dùng đổi được nó, bằng nút chọn, phóng to, thu nhỏ hay kéo. Đang kéo về hồi nào thì đổi nhóm vẫn ở hồi đó.
  2. Sang mã khác thì giữ số phiên và về lại phiên mới nhất.
  3. Chart nhỏ có đủ hàng nút như chart lớn.
  4. Mỗi nhóm vẫn vẽ đúng thứ nó đo, cạnh mức giữa, kèm chú giải và câu giải thích như cũ. Vì không còn thời đoạn riêng, thứ đem ra so phải đọc được ở mọi thời đoạn:

     | Nhóm | Khi thời đoạn đang xem không tới thứ được so |
     |---|---|
     | Rơi sâu, chờ bật lại | Tên và giá của mốc đứng ở mép: "← Đỉnh 60 phiên 13,90" |
     | Giao dịch nội bộ và mọi khoảng được đo | Ngoặc để hở phía bị cắt, tên có mũi tên: "← 90 ngày được đếm" |
     | Tăng trưởng lợi nhuận | Mức quý này và mức cùng kỳ kéo tới phiên hiện tại, vì điểm còn dùng quý đó tới khi có báo cáo mới; chú giải ghi cả hai con số |
     | Vị trí giá 52 tuần | Trục nới ra cho thấy đỉnh và đáy 52 tuần, nến vẫn giữ ít nhất nửa chiều cao; đường nào còn nằm ngoài thì tên đứng ở mép phía đó |
     | Cung cầu đặt lệnh, Dòng tiền trong phiên, Tự doanh | Câu giải thích ghi ngày đầu tiên nguồn có số từng phiên |

  5. Số trên trục của các khung dưới giá cách nhau ít nhất 13 px. Trước đây chỉ khung chia theo tỷ lệ có luật này; ở 20 phiên và "Tất cả", khung ADX của chart nhỏ có số cách nhau khoảng 10 px.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Một thời đoạn cho cả tab** (chọn) | Đúng điều owner yêu cầu; so các nhóm trên cùng một quãng giá | Lúc mới mở (252 phiên), cột của ba nhóm đặt lệnh, trong phiên, tự doanh dồn về cuối chart vì mới có số từ 16/11/2026 |
  | B. Nhóm tự chọn thời đoạn cho tới khi người dùng bấm lần đầu | Lần mở đầu nhóm nào cũng vừa khung | Chưa bấm thì vẫn nhảy: cùng một thao tác mà hai kiểu kết quả |
  | C. Như A, thêm nút "Vừa nhóm" | Một lần bấm là về khung vừa nhất | Thêm một nút trên hàng đã chật ở điện thoại, trong khi sáu nút sẵn có làm được việc đó |

- **Đã kiểm** trên số của phiên 31/12/2026:
  - Bấm 60 phiên rồi chọn lần lượt 12 nhóm: bản cũ đổi thời đoạn ở cả 12, bản mới giữ 60 ở cả 12.
  - Bấm ở sáu cỡ màn hình từ 320 tới 1440 px, sáng và tối: 12 nhóm ở từng thời đoạn, sau khi kéo, sau khi phóng, qua chart nhỏ và khi sang mã khác; 1.507 phép kiểm, 0 sai, không trang nào tràn ngang.
  - Test: 159 bài đạt, trong đó 4 bài mới. Trên file chart thật, mọi thời đoạn (kể cả khi kéo về trước) đều phải có tên của khoảng được đo, tên hai đường 52 tuần và mức để so của lợi nhuận, và không hình nào ra ngoài khung.
  - So từng điểm ảnh bản cũ và bản mới ở cùng một thời đoạn, 273 cảnh của bốn mã ở 390 và 1440 px: kế hoạch mua và năm nhóm (xu hướng, định giá, chất lượng, rủi ro, thanh khoản) y hệt; ba nhóm đặt lệnh, trong phiên, tự doanh chỉ khác câu giải thích; bốn nhóm còn lại chỉ khác ở chỗ nêu trong bảng trên.
  - Chỗ không được đổi: v4.17–4.19, Gen 6, Thư viện và các tab khác của v5.0, 325 cảnh giống hệt (một cảnh của Gen 6 chụp lúc máy quá tải nên khác, chụp lại ba lần đều giống).
- **Giới hạn đã biết:**
  - Số từng phiên của đặt lệnh, khối ngoại và tự doanh có từ 16/11/2026, mua chủ động từ 25/12/2026. Xem các nhóm này ở 20 hoặc 40 phiên là rõ nhất; mỗi phiên lại dài thêm một cột.
  - Rời tab Mua rồi quay lại thì chart mở lại ở 252 phiên.
  - Safari và iPhone thật chưa thử, chỉ thử trên Chromium.
- **Quay lại nếu có sự cố:** revert commit của ADR này.

## ADR-082 — Mỗi mã một file SSI nhỏ cho trợ lý AI, kèm một file mục lục có sẵn link (2027-01-02)

- **Trạng thái:** ACCEPTED. Owner duyệt ngày 01/01/2027: "cách nào tối ưu nhất và dùng lâu dài ổn định không phải sửa thì làm" (E9.44). Chỉ thêm file để đọc. Công thức, điểm, nhãn, mức giá, sổ điểm, dashboard, Gen 6, lịch n8n và hai luồng Zalo giữ nguyên.
- **Vấn đề:** ADR-075 cho trợ lý AI đọc số SSI, nhưng SSI chỉ có file cắt theo **bản chấm**: mỗi file 100 mã, 1,6 MB. Người hỏi thì hỏi theo **mã**. Ba hệ quả:
  - Công cụ đọc web của trợ lý trả về khoảng 40.000 ký tự mỗi lần, nên ngày 30/12 phải đọc 8 lần, 89 giây, mới đủ ba mã.
  - GitHub contents API trả nội dung rỗng cho file trên 1.048.576 byte, nên trợ lý chỉ có đường đó thì không đọc được gì.
  - Đoạn hướng dẫn ngày 30/12 bắt trợ lý tự ghép link `today/<bản>.json`. [Tài liệu của Anthropic](https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-fetch-tool) nói công cụ đọc web của Claude không mở link chỉ do Claude viết ra hay chỉ nằm trong phần hướng dẫn hệ thống.
- **Quyết định:**
  1. Mỗi lượt SSI có chấm điểm ghi thêm thư mục `output/serving/ssi/current/tickers/`: một file cho mỗi mã và `index.json` xếp hạng mọi mã. Thư mục lên nhánh `serving-ssi` trong cùng lần đẩy với các màn hình khác. Code: `scripts/ssi_ticker_files.py`.
  2. File chép nguyên dòng của sổ điểm, không tính lại gì. Mỗi lượt thay cả thư mục, nên mọi file luôn cùng một lượt. Không lưu bản cũ: sổ điểm trên `main` vẫn là nơi giữ lịch sử.
  3. **Cách đọc số nằm trong chính file** (`notes`, `status_text`). Đoạn chữ owner dán cho trợ lý chỉ có một địa chỉ và sáu tên mục. Thêm chỉ báo, thêm bản chấm hay đổi bản chính thì file tự đổi theo, owner không phải dán lại. Có bài kiểm giữ địa chỉ và sáu tên đó.
  4. Chỉ có một địa chỉ phải nhớ là `index.json`; link của từng mã ghi sẵn đầy đủ trong đó.
  5. Giá mua, cắt lỗ, chốt lời chỉ có ở bản chấm đang BUY hoặc STRONG BUY. Sổ điểm ghi mức giá cho cả dòng SELL, chép nguyên sang thì trợ lý dễ hiểu thành lời khuyên mua.
  6. Mã chưa khớp lệnh trong phiên vẫn có file, ghi rõ số là của phiên trước, xếp cuối mục lục và không được đếm vào số khuyến nghị của phiên.
  7. Ghi file hỏng thì lượt chạy chỉ cảnh báo và đi tiếp, không để lại file nào của lượt cũ. Số file ghi vào `ticker_files` của `metadata.json`; bằng 0 thì bước tự soát (ADR-068) mở issue.
- **Đã cân nhắc:**

  | Phương án | Được | Mất |
  |---|---|---|
  | **A. Một file mỗi mã và một mục lục** (chọn) | Hai lần đọc là đủ cho một mã; không thêm máy chủ, tài khoản hay khóa | Thêm 101 file, 1,8 MB mỗi lượt |
  | B. Một file gọn cho cả 100 mã | Một lần đọc | 40.000 ký tự chia cho 100 mã là 400 ký tự mỗi mã, không đủ chỗ cho số đo và lý do. Đây chính là phần mục lục của A |
  | C. API trên dashboard, kiểu `/api/ticker/VCB` | Link ngắn | Dashboard đang bắt đăng nhập; phải mở cửa công khai, và Vercel hỏng là trợ lý mất số |
  | D. Cổng kết nối riêng (MCP) cho trợ lý | Trợ lý hỏi thẳng từng mã | Thêm một máy chủ phải trông và cập nhật; chỉ dùng được ở trợ lý có hỗ trợ |
  | E. Giữ file lớn, chỉ sửa lời hướng dẫn | Không đổi code | Vẫn 8 lần đọc cho ba mã, vẫn phải tự ghép link |

- **Đã kiểm trên bản sao của hai lượt thật,** lượt chốt 31/12 và lượt 09:25 ngày 30/12, chạy cả bước chỉ báo và bước chấm bằng code cũ rồi code mới:
  - Sổ điểm giống nhau từng byte (48 và 46 file). Trong các file màn hình, 256 và 253 file giống từng byte, 7 file chỉ khác giờ ghi, `metadata.json` chỉ thêm khóa `ticker_files`.
  - 147.767 con số trong file từng mã bằng sổ điểm, lệch 0. SJS chưa khớp lệnh lúc 09:35 ngày 30/12 có file với số của 29/12 và nói rõ như vậy.
  - Lấy lần lượt từng bản trong bốn bản làm bản chính: 100 file mỗi lần, vai trò các bản đúng, không sửa code.
  - File một mã dài nhất 16.926 ký tự, mục lục 32.176. Nhánh `serving-ssi` từ 131 lên 232 file, từ 5,3 lên 5,6 MB khi nén. Ghi file mất 0,2 giây trong khoảng 80 giây của bước chấm.
  - Ba lần giao đoạn hướng dẫn mới cho một trợ lý AI chỉ có công cụ đọc web, trên file mẫu của lượt 09:25 ngày 30/12. Hỏi HPG (STRONG BUY), VCB (NEUTRAL), DIG (SELL), SJS (chưa khớp lệnh), AAA (ngoài danh sách) và cả nhóm ngân hàng. Số trích ra đều đúng, mỗi file đọc một lần là đủ, mỗi câu hỏi mất khoảng 30 giây. Những chỗ trợ lý nói là khó hiểu đã sửa trong `notes` trước khi gộp.
- **Giới hạn đã biết:**
  - Chưa thử trong app Claude và ChatGPT thật. Hướng dẫn riêng có thể bị coi là phần hướng dẫn hệ thống, khi đó trợ lý không mở được link và phải nhắc owner dán link vào khung chat. Đoạn hướng dẫn đã dặn việc này.
  - Link tải thẳng chậm tới 5 phút, và công cụ đọc web có thể trả bản lưu cũ hơn. Vì vậy file nào cũng ghi ngày giờ của số và dặn nêu ra.
  - Chuyển repo sang riêng tư (một khả năng của E9.41) thì link này ngừng chạy với mọi trợ lý.
  - Mục lục đủ chỗ cho khoảng 125 mã trong một lần đọc, hiện có 100. Vượt 40.000 ký tự thì job CI `ssi_without_gen6` báo `SSI_TICKER_FILE_TOO_LONG`.
- **Quay lại:** revert commit của ADR này. Không có file, màn hình hay bước nào khác đọc thư mục `tickers/`.
