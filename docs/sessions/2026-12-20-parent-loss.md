# SYS-017/019/020 · Cha mất sau khi gateway giữ chỗ

20/12/2026 ICT · feat/e480-pilot từ d49f2f9 · mã và test tại `6fc495d`. Tiếp nối [watchdog adapter](2026-12-20-adapter-watchdog.md). Commit cục bộ.

## Khoảng hở và thay đổi

Cha ghi bền `reserved`, nhả khóa ghi SQLite rồi mới khởi chạy worker. SIGKILL bỏ qua cleanup trong Python và làm mất watchdog một giây. Nếu chỉ cha giữ khóa chia sẻ trên `.workers`, ngay khi cha mất, một kết nối khác có thể lấy khóa độc quyền để phục hồi trong lúc worker treo vẫn sống.

[Gateway](../../app/gateway.py#L285-L306) mở tệp khóa chia sẻ chỉ đọc. [Worker](../../app/_gateway_worker.py#L28-L72) kế thừa đúng descriptor đó qua `pass_fds`. Cha và con cùng tham chiếu đến một lần mở tệp. Cha đóng descriptor của mình khi xong, không gọi `LOCK_UN`. Chặn tạo worker nếu chuyển hướng stdio có thể ghi đè descriptor. Phạm vi kế thừa theo luồng gọi đồng bộ, khôi phục giá trị trước đó khi ra khỏi ngữ cảnh. Worker đặt lại và bỏ chặn SIGALRM trước khi đặt alarm sáu giây. Chỉ cha có kết nối DB, xét quyền, chọn tuyến và ghi kết quả. Không đổi schema, chính sách giá hay quota.

## Diễn tập Linux

[Driver riêng](../../tests/test_gateway.py#L993-L1117) làm subreaper để nhận nuôi worker. Test chặn cha fixture tại lần chờ đầu, sau khi đọc đủ dòng `unused` từ worker treo. Driver kiểm quan hệ cha con và mở pidfd, kiểm `reserved` cùng khóa, chỉ sau đó mới SIGKILL cha qua Popen. Đo bằng monotonic từ khi xác nhận cha đã chết tới khi pidfd báo worker thoát. Kết quả từng lần đo trên VM như sau.

| Kịch bản | Thời gian quan sát | Trong lúc worker còn sống |
|---|---:|---|
| Đối chứng bỏ kế thừa khóa trong test | 5,993 giây | Lấy được khóa độc quyền. Chỉ thăm dò khóa, không quyết toán sớm |
| API fixture, 3 micro-USD | 5,997 giây | Chặn cả hai biên nhận 0 và 1 lượt, giữ 3 micro-USD và 1 lượt |
| Local giá 0, cha bỏ qua và chặn SIGALRM | 5,997 giây | Chặn cả hai biên nhận, giữ lượt duy nhất |

- Kết nối thứ hai mở được `BEGIN IMMEDIATE` cả trước và sau khi cha mất. `reconcile` từ chối `reserved`. Phát lại cùng khóa trả trạng thái cũ, yêu cầu khác hết ngân sách hoặc lượt. Adapter phát lại có số lần gọi bằng 0. Bản sao SQLite vẫn thấy khoản giữ và `open_restore` chặn ghi.
- Ba worker kết thúc do SIGALRM. Driver thu hồi bằng `waitpid` và kiểm không còn con. Sổ gốc vẫn giữ nguyên khoản sau khi con thoát. Biên nhận fixture khớp 1 lượt chuyển sang `used` một lần, lặp không ghi thêm, biên nhận mâu thuẫn bị từ chối.
- Ca thứ tư cố ý gây lỗi ở driver khi con vừa mồ côi. Cleanup kiểm con đã được nhận nuôi, gửi tín hiệu qua pidfd, thu hồi và kiểm lại khóa cùng khoản giữ. Ca thứ năm kiểm từ chối descriptor trùng stdio. Ca ngắt cha bằng KeyboardInterrupt còn kiểm descriptor ngoài stdio duy nhất trỏ đúng tệp khóa và chỉ đọc.

## Phạm vi và giới hạn

[Quy trình khi cha mất](../OPERATIONS.md#khi-cha-mất-trong-lúc-gọi-adapter). Diễn tập chèn điểm đồng bộ vào chỗ cha chờ để chủ động tạo tình huống mất cha. Các thời gian trên là số đo riêng lẻ, không phải cam kết cho mọi lịch chạy. Alarm bắt đầu trong hàm phản hồi, không bao phủ khởi động Python. Chưa kiểm treo trước alarm, tiến trình cháu của worker, mất điện hoặc filesystem từ xa. Hệ thống ngoài test cần cơ chế thu hồi con mồ côi thích hợp.

Khóa hợp tác theo cùng tệp cục bộ và chặn phục hồi trên toàn sổ. Worker cố định cùng UID không có cách ly filesystem trước mã độc. Callback tự tạo luồng khác nằm ngoài phạm vi kế thừa. Khóa không chứng minh bản sao đầy đủ, còn mới hoặc là nguồn ghi duy nhất. Biên nhận mô phỏng không xác thực nhà cung cấp. Không cấp quyền chạy thật, không có executor live, chưa nghiệm thu V1.0.

## Bằng chứng chạy

CPython 3.14.11 trên ARM64. Ba nhóm pytest trả mã 0, **299 test đạt** trong 8 module. Gateway 81 và drill 24 đạt trong 35,11 giây. Phục hồi bốn DB 13 ca đạt trong 21,96 giây. Registry 24, recovery 19, advisor 64, contracts 47 và placement 27 đạt trong 1,15 giây. Chưa chạy toàn repo.

Mac chỉ biên tập và điều phối. 38 tệp công khai theo danh sách cho phép, không chuyển repo hay dữ liệu riêng. SHA-256 gói `1eb9c351c74341ab1e81bd2073a56424ad3e662fbe59b222267de1aecde116a4` khớp hai đầu. Đối chiếu 38 tệp với Git và hash ba tệp thay đổi cùng test phục hồi trong cả ba nhóm. Kiểm nguồn, cỡ và hash 20 wheel trước khi cách ly mạng. Mỗi nhóm chỉ có lo trong namespace mạng riêng, chạy không phải root, NoNewPrivs, audit hook chặn kết nối và chương trình ngoài Python, hai CPU, 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình, 55 giây thực mỗi nhóm. DB và adapter tổng hợp. Không gọi provider hoặc model.

## Sandbox và chi phí

Đối chiếu chính sách và inventory Infrastructure tại origin/main cục bộ 1f8d2a3. Theo quyền chủ cấp trên cùng máy tối đa một ngày tổng, lượt này có trần 900 giây gồm chờ dừng và 0,14 USD. Dùng sbx v0.57.0 --cloud, đối chiếu ID theo biên nhận gốc. Không tạo máy, đổi gói, gia hạn TTL, SSH, push hay deploy.

- 23:14:56 ICT đúng ID, stopped, 8 CPU, 16384 MiB, on_timeout stop. 23:14:58 TTL tạm ngừng. Đặt watchdog ngoài guest trước resume, dừng nếu mất pipe hoặc sau 420 giây.
- 23:15:11 TTL active, 23:15:14 đúng ID running, 23:15:20 kiểm guest ARM64. 23:16:24 exec mã 0, gửi stop ngay.
- 23:18:05 inspect xác nhận đúng ID stopped. 23:18:07 TTL xác nhận stopped, ttl_paused và expires_at trống. Watchdog thoát, bộ điều phối trả mã 0.
- Đến khi xác nhận dừng là 187 giây. Tính cả kiểm TTL và làm tròn lên là **190 giây**, ước **0,0296 USD** theo [giá Docker Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 1.798 giây trước thành **1.988 giây**, ước **0,3092 USD** từ tổng giây. Chưa đối soát hóa đơn, credit, điện hoặc chi phí cố định.
