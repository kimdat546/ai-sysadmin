# SYS-017/019 · Thu hồi worker adapter mô phỏng

20/12/2026 ICT, feat/e480-pilot từ a8c771f. Mã và test tại `5850bb2`. Tiếp nối [diễn tập bốn DB](2026-12-20-four-db-restore.md). Chỉ commit local.

## Phạm vi đã kiểm

[Gateway](../../app/gateway.py#L374-L430) giữ API, schema và các bước xét duyệt. Cha giữ khóa worker, ghi bền khoản giữ rồi nhả khóa ghi SQLite trước khi tạo [tiến trình con](../../app/_gateway_worker.py). Mỗi lần gọi mặc định hoặc qua `FixtureAdapter` có một worker riêng, kể cả fallback. Chạy Python cố định, không shell, môi trường truyền vào trống, không kế thừa descriptor DB, không nhận đường dẫn DB, task, approval hoặc lệnh từ người gọi. Kịch bản do mã fixture chọn từ enum.

Chọn hạn một giây thực mỗi lần gọi, tính bằng monotonic từ trước khi tạo tiến trình. Đòi hỏi worker thoát mã 0, kết quả đúng định dạng và còn hạn khi đọc xong. Khi hết hạn hoặc cha bị ngắt trong lúc chờ, cha hủy worker còn sống và chờ thu hồi. Mốc năm giây theo đồng hồ phát lại chỉ xét fallback sau `UNUSED`. Drill giữ nguyên cơ chế kiểm tra sau khi xử lý. Xem [hướng dẫn](../OPERATIONS.md#watchdog-cho-adapter-mô-phỏng).

## Bằng chứng ARM64

CPython 3.14.11, pytest 9.0.2. Hai nhóm cùng mã 0, **113 test đạt**. Nhóm gateway 76 và drill 24 đạt trong 8,80 giây. [Phục hồi bốn DB](../../tests/test_offline_restore.py#L244-L265) 13 ca đạt trong 22,20 giây, tạo `unknown` bằng worker treo. Chưa chạy lại toàn repo hoặc bộ rộng 27 module.

- [14 test mới](../../tests/test_gateway.py#L744) kiểm treo thật sau khi ghi `unused`, ngủ trễ, thoát 73 dù đã ghi `unused`, trả dư dữ liệu, kết quả chưa rõ, lỗi khởi chạy và biên monotonic giả lập. Test treo và trễ kiểm SIGKILL và thời gian thực từ 0,9 đến dưới 2,8 giây khi giờ fixture đứng yên. Kiểm pipe đã đóng và `waitpid` báo không còn tiến trình con để thu hồi.
- Kiểm không tạo worker khi approval hết hạn, đường mặc định thành công, chuyển tuyến khi xác nhận chưa dùng còn hạn, từ chối tại giây thứ năm và thu hồi khi chính tuyến dự phòng treo. Không phát lại hoặc tự chuyển tuyến từ kết quả chưa rõ. Giữ 3 micro-USD và một lượt API hoặc giữ lượt duy nhất của kênh giá 0. Mở lại, kiểm `pending`, chặn ghi qua `open_restore`, đối soát lặp không ghi thêm và chặn kết quả mâu thuẫn.
- Trong ca ngắt cha bằng KeyboardInterrupt mô phỏng, worker thật còn sống chỉ có descriptor chuẩn. Kết nối khác thấy `reserved`, không lấy được khóa độc quyền. Sau ngắt, worker đã bị thu hồi, khóa được nhả và `recover` với biên nhận fixture lặp lại không tính thêm.

Mac chỉ biên tập và điều phối. 31 tệp công khai gồm 18 module app, 9 fixture, guard ARM64 và 3 module test. Đối chiếu SHA-256 gói ở hai đầu và bốn tệp thay đổi trong VM với bản commit. SHA-256 gói `8719657793396be0d4a203984140835e7fe4271f690c377595ae000adf1524cf`. Kiểm nguồn, kích thước và SHA-256 của 20 wheel công khai. Kiểm mountinfo, cgroup, CPU, bộ nhớ và quyền. Mỗi nhóm có namespace mạng riêng chỉ lo, NoNewPrivs, audit hook chặn kết nối và tiến trình ngoài Python, affinity hai CPU, trần không gian địa chỉ 4 GiB và 120 giây CPU mỗi tiến trình, 55 giây thực mỗi nhóm. Không chuyển repo, thông tin riêng, đề kín hoặc chạy model.

## Sandbox và chi phí

Chủ cho phân bổ trong một ngày trên cùng sandbox, lượt này tối đa 900 giây gồm dừng và 0,14 USD. Đối chiếu Infrastructure tại origin/main cục bộ 1f8d2a3. Dùng sbx v0.57.0 --cloud, kiểm ID theo biên nhận gốc. Không tạo máy, đổi quyền, gia hạn TTL, SSH, push hoặc deploy.

- 23:04:08 ICT shell stopped, 8 CPU, 16384 MiB, on_timeout stop. 23:04:10 xác nhận TTL tạm ngừng và bật watchdog độc lập ngoài guest trước resume. Dừng nếu mất pipe hoặc sau 420 giây. 23:04:23 TTL active, 23:04:25 đúng ID running, 23:04:31 kiểm guest ARM64.
- 23:05:06 exec mã 0 và gửi stop ngay. 23:06:48 inspect xác nhận đúng ID stopped. 23:06:50 TTL xác nhận stopped, ttl_paused và expires_at trống. Watchdog thoát.
- Đến khi xác nhận dừng là 158 giây. Tính cả xác minh TTL là **160 giây**, ước **0,0249 USD** theo [giá Docker Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 1.638 giây trước thành **1.798 giây**, ước **0,2797 USD**. Chưa đối soát hóa đơn, credit, điện hoặc chi phí cố định.

## Giới hạn

Callback Python cũ truyền trực tiếp vẫn chạy đồng bộ trong cha để tương thích các test dùng chung trạng thái. Không dùng callback đó cho công việc có thể treo. Hạn một giây không bảo đảm thời gian trả về của cả `execute`, nhất là khi hệ điều hành chậm tạo hoặc thu hồi tiến trình. Chưa kiểm cha bị SIGKILL khi worker đang chạy, tiến trình cháu, mã không tin cậy hay cách ly quyền filesystem giữa hai tiến trình cùng UID. Không coi biên nhận giả là xác thực sử dụng thật. Chưa có executor live, giới hạn đồng thời hay đối soát nhà cung cấp. SYS-017/019 vẫn mở.
