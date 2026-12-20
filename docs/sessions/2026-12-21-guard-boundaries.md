# SYS-017/019 · EOF trước khi gửi khóa và execv lỗi sau khi nhận khóa

21/12/2026 ICT, feat/e480-pilot từ 86ae901, test tại `6b5e414`. Tiếp nối [rà tĩnh Linux](2026-12-21-linux-preflight.md). Cây ban đầu sạch, không có terminal dự án được liệt kê. Hai PR mở thuộc nhánh khác. Chỉ commit local. Codex CLI 0.179.0 chọn rõ GPT-6.3 Astra vì mặc định máy khác yêu cầu, không đổi cấu hình.

**Chỉ kiểm tĩnh và kiểm gói. Chưa chạy pytest hoặc tiến trình fixture trên bất kỳ máy nào.** Mã ứng dụng, giá, quota, quyền và Infrastructure giữ nguyên.

## Hai kiểm thử, mỗi kiểm thử có giá 3 và 0 micro-USD

Trong [test gateway](../../tests/test_gateway.py#L1295), driver Linux chạy trong tiến trình riêng, hạn ngoài 20 giây mỗi ca. Chỉ chèn mã quan sát vào chuỗi bootstrap trong tiến trình fixture. Tệp đánh dấu tạm gắn PID để phân biệt lỗi đúng vị trí với lỗi bất kỳ trả cùng mã thoát.

- `test_startup_watchdog_guard_eof` chặn ngay khi cha gọi send_fds sau khi đọc R, trước khi gửi G hay descriptor. Driver làm subreaper, kiểm PID cha con, pidfd, ba descriptor chuẩn của con, khoản reserved và khóa chặn recover. Chỉ SIGKILL cha. Đòi hỏi recv_fds thật trả EOF không kèm descriptor, không đi đến exec, con tự thoát mã 1 và được waitpid thu hồi trước ba giây. Chấp nhận con thoát trước khi parent.wait trả về. Đường dọn khi lỗi không được tính là thành công.
- `test_startup_watchdog_exec_failure` truyền khóa thật. Tại execv, kiểm descriptor trỏ đúng tệp .workers, mở chỉ đọc và được kế thừa. Gọi đúng trình thông dịch Python với một đối số dài 32 trang, thêm byte kết thúc vượt [giới hạn từng chuỗi của Linux](https://man7.org/linux/man-pages/man2/execve.2.html). Đòi hỏi dấu exec và E2BIG từ syscall, con tự thoát mã 1, pipe đóng, không còn con, adapter trả UNKNOWN và sổ giữ unknown. Nếu gateway chỉ bắt một ngoại lệ khác rồi trả unknown thì thiếu bằng chứng và test phải thất bại.
- Sau thu hồi, cả hai kiểm lấy lại khóa độc quyền, từ chối đường đối soát sai, phát lại cùng khóa không gọi adapter, từ chối khóa khác khi hết tiền hoặc hết lượt. Kiểm riêng số tiền và số lượt ở cả giá 0. Chỉ biên nhận giả khớp mới chuyển sang used, lặp không ghi thêm và bằng chứng mâu thuẫn không giải phóng lượt. Không suy ra phí thật từ lỗi khởi động.

Kiểm tĩnh với CPython 3.12.13, phân tích cú pháp 3.11 và biên dịch trong bộ nhớ cả chuỗi sau khi chèn mã quan sát. Đối chiếu AST giữ nguyên thân 44 hàm test cũ theo tên, thêm hai hàm, mỗi hàm hai tham số. Rà diff và git diff --check. Chưa chứng minh hành vi kernel, thời gian, dọn con khi timeout ngoài hoặc tính duy nhất của nguồn ghi.

## Điều kiện dùng máy

Infrastructure main vẫn tại [5f7cb3a](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/runbooks/COSTS.md#L11). Trong khoảng 02:17–02:20 ICT, mở Chrome đã cài qua quyền GUI, xác minh tên sandbox trên console Docker chính thức, xem Usage & billing của cùng phiên và trả lại trang danh sách. Không có cua-driver, dùng khả năng đọc giao diện macOS đã cấp, không đăng nhập mới, không đọc hồ sơ, cookie hay token. Không lưu ảnh hoặc số dư.

- Quan sát thấy dòng credit compute còn lại lớn hơn trần 0,14 USD của một lượt. Không thấy hạn của khoản compute sau khi cuộn hết trang. Ngày hết hạn ở mục thanh toán thuộc thẻ. Không dùng ngày gia hạn gói làm hạn credit. Giao diện cho biết chưa đặt giới hạn chi tiêu.
- Chưa xác nhận credit còn hiệu lực cho toàn lượt, số dư ròng sau chi phí chờ ghi nhận hoặc đồng thời, mức trừ tối đa gồm làm tròn và chờ dừng, và không có phần phát sinh tiền mặt. Không áp quyền chi tiền ngày 20/12. Không resume, tạo hay gia hạn.
- 02:21:16 ICT inspect khớp hash ID biên nhận, 8 CPU, 16384 MiB, on_timeout stop, stopped. 02:21:19 TTL đúng ID, stopped, ttl_paused và expires_at trống. Mười bản ghi 1.865 giây cộng 123 giây đầu thành **1.988 giây**. Còn **84.412 giây** trong trần 24 giờ. Thêm 0 giây, 0 USD compute, ước tổng 0,3092 USD theo giá cũ. Chưa đối soát hóa đơn, credit, điện hoặc phí cố định.

## Gói Linux sẵn để kiểm khi đủ điều kiện

Thư mục gitignored `.local/linux-6b5e414/` giữ riêng với gói trước. Đọc lại ZIP, kiểm đúng 38 blob Git tại 6b5e414 theo danh sách cũ, chỉ tests/test_gateway.py khác gói 95f2010. Cùng 20 wheel, đối chiếu từng SHA-256, không có thành viên thừa. Không tải lại phụ thuộc. Kiểm SHA256SUMS. Trình chạy chỉ thay hash và số ca nhóm khởi động.

- `linux-arm64.zip` 5.368.064 byte, SHA-256 `938c3d575f6aa631703ea0495cfd365288552611575d1821f9282cb30e4f28b5`.
- `payload.json` SHA-256 `17503af06d7839ff156645ef63595e6558563f1314915fc4a6f01e2a78ac3df0`.
- `guest.py` SHA-256 `eafb7745f62fb243da2854925a133a4d4c6aa1f61440ba7324e70231b61030c9`.

Dự kiến **318 ca** gồm startup 10, gateway còn lại 82, drill 24, offline_restore 21 và hồi quy liên quan 181. Khi đủ bằng chứng, đối chiếu lại hash, credit, ID và thời gian. Theo [quy trình trước](2026-12-21-linux-preflight.md), watchdog ngoài VM trước resume, giới hạn làm việc 420 giây, trần 900 giây gồm chờ dừng và 0,14 USD credit. Từng nhóm tối đa 55 giây, chỉ lo, không root, NoNewPrivs, hai CPU, 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình. Dừng ngay khi xong hay lỗi, kiểm stopped và ttl_paused, cộng thời gian tới lúc xác minh. SYS-017/019 và V1.0 còn mở.
