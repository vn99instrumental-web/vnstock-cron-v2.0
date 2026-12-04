# Gen 6 / SSI: việc còn pending

Cập nhật: 2026-12-05. Repo: `vn99instrumental-web/vnstock-cron-v2.0`, `main` đã merge PR #101 (`825f65f8`), #102 (`1a79746b`) và #103 (`c434e457`). Quy tắc đích: [GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md](GEN6_BENCHMARK_SSI_STANDALONE_RULES_20261204.md).

## Ranh giới bắt buộc

- Gen 6 tự collect dữ liệu đầu vào qua thư viện `vnstock` Gen 6 và tính chỉ báo qua đường `vnstock`/`vnstock_quant`; giữ cache, lịch sử và serving riêng.
- SSI tự collect dữ liệu hiện tại từ SSI và Finhay (FHSC). SSI tham chiếu định nghĩa chỉ báo, cách chuẩn hóa và nội suy (khi cần) của Gen 6 như đặc tả, rồi tự triển khai phép tính. Không import module runtime hoặc đọc feature, signal, factor, score, decision, ledger hay current serving của Gen 6.
- Ngoại lệ duy nhất cho dữ liệu có gốc Gen 6 là bootstrap **quá khứ trước cutoff**, copy thủ công một lần vào namespace SSI bất biến. Bootstrap không được refresh và không dùng score/signal/decision Gen 6 để tính SSI hiện tại.
- Tắt hoặc lỗi Gen 6 không được ngăn SSI collect, calculate, publish, revalidate hoặc render. Parity/drift chỉ báo cáo sau khi hai đầu ra độc lập có cùng observation; không khóa đường SSI.

## Trạng thái đã xác minh

- PR #99 tách runtime SSI khỏi calculated namespace Gen 6; PR #100 đã merge phần BCTC độc lập và bootstrap SSI. Cặp production trên raw `20261204T042630Z-3df5fdba` đã báo parity 100 mã x 3 profile, BUY 40/68/43 và live API PASS theo bằng chứng ghi ở branch PR #101.
- PR #101 đã **merge** tại `825f65f8`. SSI calculation-only run #34 trên raw đang serve `20261204T072640Z-0e6a1790` SUCCESS; không recollect, đã publish commit `82a81e8ad` và Vercel revalidate SUCCESS. Vercel báo deployment của commit dữ liệu hoàn tất. Kiểm tra UI có đăng nhập và parity cùng observation còn pending.
- PR #102 tách nguồn đã merge; source-boundary CI và Web quality gate trên head `02be4388` đều PASS. Local ESLint, TypeScript và Next.js build cũng PASS. Máy local chưa có Python để chạy test Python.
- Vercel deployment production `dpl_3G7PUZoGZqkve2FUZY5sehJJVsVL` ở trạng thái READY cho merge PR #101 (`825f65f8`). Chưa xác minh API/UI live sau deploy.
- API production `/api/dashboard-parity` hiện trả HTTP 409 vì serving ngày 2026-12-04 có Gen 6 snap `13:35` và SSI snap `14:25`; chưa thể kết luận về lệch công thức từ cặp này. SSI serving vẫn dùng raw `20261204T072640Z-0e6a1790`. Raw pointer mới hơn `20261204T080635Z-ff52d870` lại chứa observation 2026-12-03; không được dùng nó ghi đè serving hiện tại.
- Vercel production deployment của PR #102 `dpl_9G1Ks9SCb4QfvtaKwWtVFFGSyt8k` đã READY. API schema 2 báo riêng Gen 6 release `20261204T080733Z` và SSI raw `20261204T072640Z-0e6a1790`, nhưng vẫn HTTP 409 FAIL vì dữ liệu hiện tại chưa parity.
- PR #103 đã merge; CI Python và Web quality gate trên PR/main đều PASS, Vercel báo deployment hoàn tất. Guard SSI so ngày **và giờ** thị trường; run #34 xác minh retry cùng phiên. API parity v3 live báo `INPUT_DRIFT` cho cả 3 profile, `compared_symbols=0` và không đếm sai signal mismatch khi hai observation khác nhau.
- Chẩn đoán 2026-12-05: raw SSI `index_ohlcv` của release `20261204T072640Z-0e6a1790` có VNINDEX close `1649.74` cho 2026-12-03, nhưng `load_ssi_market_history_through` đang chia cả raw VNINDEX cho `1000` như giá cổ phiếu. SSI serving ghi prior VNINDEX close `1.65`, EMA20 `4.35`, EMA50 `133.91`, market regime `DOWNTREND`; Gen 6 serving ghi close `1649.74` và regime `UPTREND`. Đây là lỗi chuẩn hóa đầu vào SSI đã xác định, ngoài lệch observation 13:35/14:25. Chưa thể quy toàn bộ chênh BUY cho riêng lỗi này khi chưa tính lại và so cùng observation.
- n8n workflow `RPjyobbCgj9dcOLM` active, 3 triggers, `availableInMCP=false`; chưa đọc được graph live. Không tạo scheduler thứ hai.

## Task pending theo thứ tự ưu tiên

| Ưu tiên | Task | Trạng thái / tiêu chí hoàn tất |
|---|---|---|
| P0 | Sửa thang giá VNINDEX trong SSI raw features | **PENDING CODE/RECALC/PROD**. Raw SSI VNINDEX đã ở đơn vị điểm; bỏ phép chia `1000` chỉ cho `index_ohlcv`, giữ chuẩn hóa giá cổ phiếu; thêm regression test dùng đơn vị raw thực, tính lại SSI từ SSI-owned raw release và kiểm chứng prior index/EMA/regime. Sau đó cần cặp observation đồng thời để kiểm tra parity đầy đủ. |
| P0 | Tách nguồn Gen 6 khỏi raw SSI/Finhay trong luồng production | **MERGED/VERCEL READY, PENDING LIVE PROOF**. PR #102 cho dispatcher gọi Gen 6 native `vnstock` và SSI trực tiếp thành hai job không có `needs`; CI đã PASS. Cần xác minh graph n8n và provenance của một cadence live. |
| P0 | Bỏ parity gate khỏi đường publish SSI | **MERGED, PENDING LIVE PROOF**. PR #102 bỏ `enforce_parity`; drift vẫn non-blocking. Cần live Gen 6-off run. |
| P0 | Kiểm thử tắt/lỗi Gen 6 trên toàn luồng | **PENDING TEST/PROD**. Một cadence vẫn phải collect SSI/Finhay, tính, publish, revalidate và mở dashboard SSI; có log/metadata chứng minh không đọc Gen 6. |
| P0 | Kiểm chứng provenance và công thức SSI độc lập | **PENDING GATE**. Validator/test phải chứng minh dữ liệu hiện tại chỉ từ SSI/Finhay hoặc SSI-owned last-known-good; interpolation/normalization/17 signals tự tính, chỉ dùng Gen 6 làm expected output trong test; bootstrap chỉ past-only. |
| P0 | Xác minh production sau merge PR #101 về parity hiển thị chi tiết | **CALCULATION-ONLY/PUBLISH/REVALIDATE DONE; PARITY/UI PENDING**. Run #34 trên release đang serve SUCCESS và raw persistence bị skip. Cần cặp Gen 6/SSI cùng observation để xác minh display parity và kiểm tra UI có đăng nhập. |
| P0 | Xác minh parity API và UI sau các thay đổi | **PENDING PROD**. Live `/api/dashboard-parity` phải PASS cho cùng observation, gồm chỉ báo, BCTC, insider, Bid/Ask, liquidity wall, score và decision; kiểm tra trực quan có phiên đăng nhập cho `/today`, `/ssi`, `/ssi/today`. Không dùng parity làm điều kiện SSI chạy. |
| P1 | Sửa workflow n8n đang active **tại chỗ** | **BLOCKED LIVE ACCESS**. Khi đọc được graph, thay luồng shared-raw bằng hai đường nguồn độc lập dưới một schedule owner, giữ credential, không tạo workflow active trùng. |
| P1 | Quan sát một cadence live sau sửa n8n | **PENDING N8N**. Xác nhận Gen 6 dùng vnstock, SSI dùng SSI/Finhay, đầu ra tách riêng và SSI vẫn hoàn tất khi Gen 6 bị tắt/lỗi. |
| P1 | Thiết kế replay native Gen 6 từ input riêng | **PENDING CODE**. Native Gen 6 rerun hiện có thể collect lại; nếu cần retry chỉ phần tính toán, phải lưu/verify input Gen 6 và không dùng raw SSI. |
| P2 | Theo dõi coverage, provenance và drift | **PARTIAL PROD**. Duy trì cảnh báo thiếu dữ liệu SSI theo `null`/vàng; không hạ coverage Gen 6 để ép parity. |

## Quy tắc triển khai

Mỗi lần sửa code hoặc workflow phải chạy validator boundary, test tính toán và kiểm tra provenance; sau merge mới xác minh GitHub publication, Vercel và live API/UI. Retry calculator dùng input/release hợp lệ của chính engine đó, không gọi lại collector cho cùng dữ liệu. Tài liệu và bằng chứng của kiến trúc shared-raw cũ chỉ là trạng thái lịch sử, không phải chứng nhận cho ranh giới nguồn mới.
