# SYS-020 · Diễn tập phục hồi ứng dụng với bốn sổ SQLite

20/12/2026 ICT, feat/e480-pilot từ 025f4be. Bài thử và hướng dẫn tại `150799e`. Tiếp nối [gateway chỉ đọc](2026-12-20-gateway-restore.md). Chỉ commit local.

## Kết quả

Đã mở rộng [bài thử phục hồi ứng dụng](../../tests/test_offline_restore.py#L215-L331) hiện có. Dự án chưa có lệnh khôi phục hệ thống. Giữ nguyên mã ứng dụng, quy tắc ngân sách và luồng `gateway.open_restore`. Xem [hướng dẫn vận hành](../OPERATIONS.md#diễn-tập-phục-hồi-ứng-dụng-offline).

- Đóng writer trước mỗi mốc, sao lưu registry, lịch sử quyết định, drill và gateway bằng SQLite backup cùng mã và fixture công khai. Tiến trình cha giữ hash của từng bộ riêng. Đổi tên thư mục nguồn tạm trước khi phục hồi. Kiểm danh sách và SHA-256 trước khi tạo đích, sau khi chép và sau khi đọc lại. Kiểm toàn vẹn cả bốn DB.
- CLI chạy từ thư mục phục hồi. Tiến trình Python mới dùng `-I -B`, nạp trình kiểm tra tin cậy theo đường dẫn và kiểm nơi nạp các module app cùng thư mục fixture. API chạy qua ASGI trong tiến trình, không mở cổng. Báo cáo khớp CLI sau khi bỏ giờ tạo báo cáo, truy cập thiếu token bị từ chối, health báo tắt thực thi. Lịch sử có hai đề xuất và một lần chờ. Drill giữ bản ghi thành công và lần timeout, chỉ thử gửi lại trên bản nhân trong RAM.
- Adapter giả trên nguồn nhận ba lần gọi. Sau phục hồi, các dòng giao dịch, `pending` và `statement` khớp nguồn. API giả có một lượt `used` giá 3 micro-USD và một lượt `unknown` giữ 3 micro-USD. Tuyến giá 0 có một lượt `reserved` sau gián đoạn mô phỏng. Hai khoản giữ đều bị chặn khi thử xác nhận không dùng. Không gọi adapter qua kết nối phục hồi, không đổi hash hay thêm tệp khóa.
- Mười biến thể bị từ chối trước khi tạo đích, gồm thiếu từng DB, thay context, sửa dòng đã dùng dù SQLite vẫn toàn vẹn, trộn gateway hoặc drill từ mốc cũ, thêm WAL ngoài danh sách và thay tệp bằng symlink.
- Bộ cũ bị từ chối khi so với hash mới. Khi so với hash cũ, bộ này qua kiểm tra, CLI và báo cáo API vẫn khớp nhưng thiếu cả ba lần gọi gateway và một dòng audit drill. Sổ cũ trống vẫn chỉ đọc, chặn cả khóa cũ và khóa mới.

## Phạm vi hồi quy

Linux ARM64, CPython 3.14.11, pytest 9.0.2. Sáu nhóm trả mã 0. **871 test đạt trong 27 module**, không cộng riêng 10 subtest lồng. 13 ca trong module offline_restore gồm phục hồi bốn sổ, 10 ca từ chối, một bộ cũ và một ca retention có từ trước.

| Nhóm | Test đạt | Giây pytest |
|---|---:|---:|
| offline_restore | 13 | 21,09 |
| gateway, drill, recovery, registry, contracts, hardening | 189 | 3,54 |
| capacity | 93 | 42,31 |
| consult_default | 42 | 14,03 |
| advisor, consult, dashboard, incidents, mcp_proposal, monitor, placement, pulse, retrieval | 336 | 0,89 |
| cloud_consult, cloud_smoke, cpu, docker_smoke, e480, e480_envelope, locks, mac_guard, pilot | 198 | 0,67 |

Giữ phạm vi công khai [đã rà](2026-12-20-consult-default.md#L26-L27), thêm gateway và test gateway. Loại tám tham số `test_repack_completion` liên quan đường chấm kín. Chưa chạy toàn repo. Không chạy model, gọi provider thật hay SSH. Mac chỉ biên tập và điều phối. VM nhận 77 tệp theo danh sách, không có repo, thông tin xác thực, dữ liệu riêng hay đề kín. Kiểm nguồn, kích thước và SHA-256 của 20 wheel công khai trước khi giải nén.

SHA-256 gói đầu vào khớp ở hai đầu `f3d60cefe244ab878ee30275d54495e3b5c9c3e76bbe7e6450a8acdd9383ff04`. SHA-256 của test_offline_restore.py trong VM khớp commit `65eace6c9ea3bd0ea90402d968778701ca1ae21ae88ba7e5f7bffb1a0b585664`. Gateway và test gateway khớp lượt trước. Kiểm mountinfo, cgroup, CPU và bộ nhớ trước khi chạy. Mỗi nhóm chạy không đặc quyền, namespace mạng riêng chỉ có lo, NoNewPrivs, audit hook chặn kết nối và tiến trình ngoài Python, affinity hai CPU, trần không gian địa chỉ 4 GiB và 120 giây CPU mỗi tiến trình, tối đa 55 giây thực mỗi nhóm.

## Sandbox và chi phí

Chủ cho phân bổ từng lượt trong giới hạn một ngày cho cùng sandbox. Lượt này giới hạn 900 giây gồm chờ dừng, tối đa 0,14 USD. Đối chiếu chính sách và trạng thái Infrastructure tại origin/main cục bộ 1f8d2a3. Dùng sbx v0.57.0 --cloud, khớp ID với biên nhận gốc. Không tạo máy, đổi cấu hình, gia hạn TTL hoặc dùng dịch vụ khác.

- 22:54:23 ICT, đúng shell stopped, 8 CPU, 16384 MiB, on_timeout stop. 22:54:25 TTL tạm ngừng, watchdog độc lập sẵn sàng trước resume. Dừng nếu mất pipe hoặc sau 420 giây, hạn dự phòng 23:01:25. 22:54:38 TTL active, 22:54:40 xác minh lại ID running, 22:54:47 kiểm guest ARM64.
- 22:56:19 exec mã 0, gửi stop ngay. 22:58:02 inspect xác nhận đúng ID stopped. 22:58:04 TTL xác nhận stopped, ttl_paused và expires_at trống. Watchdog thoát.
- Đến lúc xác nhận dừng là 217 giây. Tính đến hết kiểm TTL như [lượt trước](2026-12-20-gateway-restore.md) là **219 giây**, ước **0,0341 USD** theo [giá Docker Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 1.419 giây trước thành **1.638 giây**, ước **0,2548 USD**. Chưa đối soát hóa đơn, credit, điện hoặc chi phí cố định.

## Giới hạn còn lại

Hash trong bộ nhớ chỉ giúp phát hiện sai khác với mốc được chọn. Chưa xác thực nguồn hoặc chứng minh tính mới, tính nguyên tử giữa các DB, khả năng phục hồi khi vẫn còn writer, hay khả năng ngăn kết nối SQLite trực tiếp. Bài diễn tập dùng chung runtime và máy với tiến trình tạo nguồn, không kiểm phục hồi runtime, cấu hình và quyền trên máy mới. Không suy ra số dư khả dụng. Trước khi xét cấp lại quyền cần chứng cứ độc lập về giao dịch cuối, nguồn ghi duy nhất và quy trình đối soát được duyệt. SYS-020 còn mở, chưa nghiệm thu V1.0.
