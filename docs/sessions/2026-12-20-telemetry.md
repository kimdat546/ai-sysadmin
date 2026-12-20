# 20/12 · Kiểm chứng telemetry và phục hồi offline

Bắt đầu tại af0559f trên feat/e480-pilot, tiếp [capacity](2026-12-20-capacity.md). Đã đọc quy tắc dự án và đối chiếu state, inventory, policies trên bản origin/main Infrastructure cục bộ 1f8d2a3. Không xác minh lại remote, dịch vụ hay quyền. Không mở đề kín, gọi model, SSH hay cloud.

## Hồi quy tuổi mẫu

[Machines.svelte](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte) kiểm now − observed ≥ 900. Trước sửa, monitor, placement và đề xuất MCP còn chấp nhận đúng 900, khác capacity. Dùng cùng TTL cho telemetry từ lúc quan sát. Trạng thái dùng để quyết định khi quá hạn hoặc tương lai là unknown. Placement giữ nguyên trạng thái gốc trong evidence. Thời hạn ngắn hơn do job yêu cầu vẫn có hiệu lực. Hợp đồng V0.1 của advisor độc lập, registry, chi phí và quota giữ mốc quá 24 giờ. TTL là quy tắc đánh giá offline, không phê duyệt chính sách nguồn.

Giữ nguyên fixture monitor để thấy demo-a đúng 900 giây đổi sang quá hạn. Thêm ca trước 1 µs, đúng mốc và sau 1 µs cho cả hai sự kiện. Dời mốc kiểm các nhãn placement cũ sớm 1 µs và mẫu MCP hợp lệ sớm hơn về tuổi 1 giây để các ca dương vẫn thực sự kiểm được. Kiểm riêng từ chối tại 900, kể cả hết hạn giữa hai lần xét trong drill phải rollback. Dashboard kiểm UTC theo giây nguyên, tránh làm tròn mẫu tương lai. 268 kiểm thử monitor, placement, advisor, dashboard, capacity, drill và đề xuất MCP đạt. CLI monitor lúc 06:00 UTC ngày 19 trả demo-a quá hạn, demo-c mất kết nối. CLI placement lúc 05:15 UTC ngày 20 trả queue với stale, status_unknown và incident.

## Sau 67cd6d4 · SYS-011/012

Monitor nhận thêm memory qua pulse và --snapshot cho lô thủ công. Sắp theo giờ quan sát trước khi đưa vào lịch sử RAM giới hạn 96 mẫu dưới 24 giờ mỗi máy. Bản trùng sau chuẩn hóa không tăng số mẫu. Xung đột ngay cả ở mẫu cũ, lệch nguồn, mẫu tương lai hoặc đồng hồ History đi lùi bị từ chối. Trong fixture demo-d có 4096/8192 MiB nhưng không có heartbeat nên kết nối chưa biết. Không lưu meminfo. Mỗi lệnh đọc một lô độc lập.

Monitor và capacity dùng chung cách tính quota còn lại. CLI thực từ chối dùng quỹ vừa hết kỳ, nhận 120 phút từ quỹ mới khi đổi cả tham chiếu khoản và quỹ. Bộ đếm used giảm trong cùng chuỗi lũy kế là dữ liệu mơ hồ, từ chối cả lô kể cả qua null, không ghi quyết định. Đây là kiểm tra offline, không khẳng định cách provider hiệu chỉnh. Không phát hiện reset giữa các tệp độc lập. 114 kiểm thử pulse, monitor và capacity đạt.

### Phép đo local trên macOS, Python 3.12.13

    TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -W error -m evaluations.reader_cost

[Trình đo](../../evaluations/reader_cost.py) chạy tuần tự, giới hạn 10 giây mỗi trường hợp và 5 giây cho CLI con. Cột đầu là một lượt tiến trình mới gồm khởi động Python, import, xử lý và thoát. Tiếp đó gọi main một lần làm nóng và 50 lần trong cùng tiến trình đo, gồm phân tích đối số, đọc lại tệp, kiểm tra, xử lý và xuất vào StringIO. Wall từ perf_counter_ns, CPU user + system từ getrusage cho con duy nhất hoặc process_time_ns trong vòng lặp. Peak RSS từ ru_maxrss cho cả tiến trình, gồm interpreter và thư viện, không phải phần tăng riêng từng lượt.

| Fixture | Wall mới ms | CPU mới ms | RSS mới MiB | Wall TB ms/lượt | CPU TB ms/lượt | RSS tiến trình lặp MiB |
|---|---:|---:|---:|---:|---:|---:|
| monitor gồm meminfo, heartbeat và Finance | 85,321 | 78,565 | 34,94 | 0,275 | 0,272 | 35,64 |
| capacity gồm Dashboard, bằng chứng và Finance | 86,404 | 83,561 | 36,89 | 0,384 | 0,382 | 37,19 |
| capacity như trên và ghi SQLite | 105,631 | 101,798 | 38,06 | 1,180 | 1,082 | 38,50 |

Hai luồng đầu không tạo DB. Tệp SQLite tạm 12.288 byte sau lần đầu và sau làm nóng, đạt 57.344 byte sau 50 lần nữa, tăng 45.056 byte. Đọc lại đủ 52 quyết định. Kích thước logic khi đóng, không đo journal tạm hoặc số byte ghi thiết bị. Không ngoại suy tuyến tính. Một đợt ngắn, không làm lạnh bộ đệm đĩa, không đo agent, máy nguồn, network, điện hoặc vận hành liên tục.

## Sau bad0b9f · SYS-020 và sổ mô phỏng SYS-017/019

[Diễn tập ứng dụng](../../tests/test_offline_restore.py) trên thư mục tự tạo trong .local. Không nhận đường dẫn DB vận hành. Tạo registry qua CLI, ghi lịch sử cả hai định dạng, mô phỏng một yêu cầu hợp lệ và một lần timeout đã rollback. Đóng hết writer, sao lưu từng DB bằng SQLite backup, kiểm integrity_check và lưu digest bản sao trong bộ nhớ. Kèm mã Python và danh sách tệp fixture công khai, gồm context và runbook. Đổi tên thư mục nguồn tạm trước phục hồi sang thư mục mới. Đối chiếu trước và sau như sau.

- CLI ở tiến trình mới từ thư mục phục hồi kiểm report, nhập lại không đổi, hai quyết định recommend và một queue, chạy lại capacity trước và đúng giây 900, monitor và consult. Bỏ trường giờ tạo báo cáo hệ thống khi so sánh.
- API ASGI trong tiến trình test khởi tạo lại với token tạm mới. Kiểm thiếu token trả 401, cả bảy GET hợp lệ và report khớp CLI. Drill dùng mã đã nạp trong tiến trình test, DB và runbook đã phục hồi. Thử trùng không tính thêm, thử lại sau timeout thành công, đủ hai lượt thì chặn. Không có phí mô phỏng trên tuyến local.
- Bản sao giữ nguyên qua phát lại. Thử sửa context trong bản sao tạm thành JSON khác vẫn hợp lệ khiến kiểm digest thất bại. Đây là kiểm sai khác với mốc tin cậy trong bộ nhớ, chưa có chữ ký, bản sao độc lập ngoài máy, thử cài mới runtime, snapshot nóng đồng bộ nhiều DB hay phục hồi dịch vụ thật.
- Thử riêng một lịch sử tạm với ba quyết định ghi lệch thứ tự. Chọn mốc giả định bao gồm đúng biên, rollback giữ cả ba, commit còn đúng bản mới nhất và đọc lại đạt. Không bật xóa tự động. as_of có thể do replay khai báo nên chưa dùng làm tuổi lưu trữ thật. Chưa có chính sách retention cho DB.

Tái hiện trước sửa việc hạ cost về 0 trong SQLite thử nghiệm vẫn qua integrity_check và được chấp nhận khi chạy tiếp. [Drill](../../app/drill.py) nay đối chiếu lượt thành công với giá, model, quota fixture và đúng một audit recorded theo ID, scope, giờ trước khi dùng ngân sách trong cùng giao dịch. Tám ca sai dữ liệu bị chặn trước ghi, gồm mất biên nhận, sai nguồn và audit thừa hoặc thiếu. Không chứng minh tính xác thực hoặc phát hiện được việc sửa đồng bộ cả hai bảng. [Kiểm thử](../../tests/test_drill.py) và phục hồi đạt 26 ca.

    TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -W error -m pytest -q -p no:cacheprovider tests/test_offline_restore.py tests/test_drill.py
