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
