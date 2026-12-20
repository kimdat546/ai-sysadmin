# SYS-015/016 · Phân loại sự cố và mô phỏng chọn máy

Bắt đầu từ 130ae2a trên feat/e480-pilot. Đọc bản Git cục bộ origin/main 1f8d2a3 của Infrastructure vì checkout main chậm 69 commit. Đã đối chiếu state, inventory máy chủ, [compute](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/policies/compute.json), security, costs và deployment. Không xác minh remote hoặc hệ thống đang vận hành. Quyền đọc mặc định, USD 0 phát sinh, không tự cấp quyền. Các con số dự phòng ThinkPad đang đề xuất. Quy tắc riêng cho build, CI, benchmark Mac hay Docker không cấp quyền cho job chung.

## Nhãn công khai trước sửa

Chưa có lịch sử có nhãn độc lập được phép dùng trong phạm vi này. [31 ca giả lập](../../fixtures/incidents.json) tự soạn từ đặc tả trước khi chạy đối chiếu, có cả ca âm tính. Mỗi ca thay các trường nêu rõ trên dashboard, capacity-limits và capacity-finance công khai, yêu cầu 4 GB trong 30 phút, mặc định xét 06:00 UTC ngày 20/12. Không dùng đầu ra làm nhãn, không dùng đề kín. Đây là kiểm thử phát triển, không đo khả năng khái quát.

- Theo [Machines](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte), từ giây 900 chỉ gắn stale. Theo [runbook](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/runbooks/MACHINE_TELEMETRY.md#local-observation), PSI bộ nhớ some 60 s ≥ 1000 bp hoặc full > 0 ở bất kỳ cửa sổ 10/60/300 s. macOS cảnh báo từ warn, serious hoặc CPU limit < 100%. Thiếu cảm biến riêng lẻ không chứng minh bình thường.
- [M6](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/crates/infra-finops-json/src/placement.rs) xét cực đại nhiệt độ ≥ 90 °C là cao. Giữ cách dùng bảo thủ của capacity với một mẫu ≥ 900 phần mười °C. Không suy xu thế swap, tải kéo dài, CPU cấp được hoặc phân loại cả ngày từ một điểm. M6 còn cần đủ một ngày và ≥ 288 mẫu mỗi máy.
- [Baseline offline](2026-12-20-offline.md) dùng RAM < 512 MiB, đĩa < 1024 MiB, OOM 15 phút > 0 và mất kết nối tường minh. Thiếu số đo bắt buộc là incomplete. Quyền, ngân sách hoặc tài nguyên chưa đủ cho job có thể chặn dù không có sự cố.
- Đề xuất thận trọng riêng cho mô phỏng Dashboard trong phiên này. Thiếu toàn bộ tín hiệu áp lực hỗ trợ thì incomplete. PSI full là tập con của some cùng cửa sổ. Nếu full > some, ghi conflict, bỏ kết luận từ cặp mâu thuẫn và giữ dấu hiệu độc lập. Chưa duyệt làm chính sách vận hành.

Chạy `.venv/bin/python -B -m evaluations.incidents`. [Trình chấm](../../evaluations/incidents.py) so tập nhãn theo ca, tách pressure theo từng tín hiệu, đếm mỗi nhãn một lần mỗi ca. Precision, recall và F1 micro cộng trên các cặp ca và nhãn. Tại 130ae2a khớp trọn 23/31, TP 27, FP 0, FN 8, precision 100%, recall 77,14%, F1 87,10%. Bỏ sót 4 nhãn full, 3 conflict và 1 incomplete.

## SYS-015 sau 738f438

[Phân loại](../../app/incidents.py) dùng chung cho monitor và placement. Monitor chỉ xét trường có trong hợp đồng của từng chuỗi, không ghép giờ hoặc lấy RAM thay heartbeat. Capacity bổ sung tín hiệu Dashboard khi mẫu còn mới. Đối với máy có nền tảng xác định, cảm biến khác nền tảng là conflict, không dùng giá trị đó để kết luận quá tải. lab giả lập không ràng buộc nền tảng. Mỗi sự cố có mức độ, giờ UTC, trường đo, điều kiện, nguồn và hướng dẫn kiểm tra chỉ đọc. Thiếu nguồn bổ sung để null. Consult giữ mã và trích dẫn trong JSON, diễn giải trên --text. Lịch sử capacity-v1 chỉ ghi mã incident chung.

Đo lại cùng fixture và trình chấm 738f438 khớp 31/31 ca, TP 35, FP 0, FN 0, precision/recall/F1 micro đều 100%. 256 test liên quan đạt, có ca độc lập kiểm phép tính điểm khi đoán sai, PSI ba cửa sổ, nguồn, dữ liệu riêng, xung đột, đảo thứ tự ba máy và fallback. CLI monitor lúc 06:00 UTC ngày 19 trả demo-a stale, demo-c offline, demo-d chưa có heartbeat dù có RAM. Chưa kiểm lịch sử thật hoặc duyệt chính sách.
