# SYS-017/020 · Đối soát sau khi tiến trình mô phỏng bị ngắt

20/12/2026 ICT, feat/e480-pilot từ 27c0dfe. Mã và kiểm thử tại a78b8d4. Tiếp nối [gateway ngoại tuyến](2026-12-20-gateway.md). Chỉ dùng dữ liệu tổng hợp và adapter giả. Biên bản không cấp quyền vận hành.

## Phạm vi sửa

[Gateway](../../app/gateway.py) đã commit khoản giữ trước khi gọi adapter. Nếu tiến trình chết sau bước đó thì không có kết quả cuối. `_previous` đã chặn phát lại theo khóa trên mọi kỳ. `statement` tính tiền và lượt đang giữ theo kỳ được hỏi. Kỳ mới không cho biết kỳ cũ còn gì chưa rõ. Trước đây `reconcile` chỉ chuyển tiếp từ `unknown`, còn `reserved` có thể là một lần gọi đang chạy. Giữ nguyên schema, cách giữ chỗ, xét duyệt, chọn tuyến và tính số dư.

## Quy trình ngoại tuyến

1. Mở DB SQLite tin cậy bằng URI `mode=ro`. Gọi `pending(db)` để lấy các cặp trạng thái và Attempt trong mọi kỳ. Truy vấn không cần đồng hồ, không đổi dữ liệu và không tạo tệp khóa. Dùng `statement(db, now)` để kiểm số dư từng kỳ. Danh sách giữ chỗ không chứng minh đã dùng hoặc chưa dùng.
2. Chỉ xem xét kết quả cuối có bằng chứng mô phỏng riêng. Thiếu bằng chứng, sai phạm vi, chưa biết số lượt hoặc phí thì giữ nguyên. Không suy diễn từ tuổi khoản giữ, tiến trình đã thoát, hết hạn, số dư kỳ khác hoặc không tìm thấy hóa đơn.
3. Với `unknown` do adapter đã trả về nhưng kết quả chưa rõ, dùng `reconcile` như trước. Với `reserved` sau gián đoạn, mở kết nối ghi đến cùng DB trên đĩa, dùng `recover(db, receipt)`. FixtureReceipt phải có source fixture, khóa yêu cầu, hash phạm vi, kỳ, kênh, model, giá dự kiến, số lượt và phí cuối tính bằng micro-USD. Không suy ra các trường sử dụng từ Attempt. Chỉ nhận 0 lượt với phí 0 hoặc 1 lượt đúng giá đã giữ. Tuyến giá 0 vẫn có thể đã dùng 1 lượt.
4. Mọi worker của bản mới giữ khóa chia sẻ trên tệp phụ có hậu tố `.workers` trong suốt execute. Recover yêu cầu khóa độc quyền không chờ. Gặp BlockingIOError thì dừng đối soát và kiểm tra lại sau khi các worker kết thúc. Khóa bao trùm cả DB, kể cả khi một worker khác đang xử lý yêu cầu không liên quan.
5. Bên trong giao dịch ghi, kiểm kỳ gốc, sổ sử dụng và các trường định danh trước khi chuyển trạng thái. Biên nhận trùng kết quả là thao tác không ghi. Kết quả mâu thuẫn bị từ chối. Đọc lại pending và statement của kỳ gốc. Không gọi adapter, không chuyển tuyến hoặc chạy lại yêu cầu trong lúc đối soát.

Chỉ áp dụng trên một DB cục bộ, thư mục riêng tin cậy, mọi worker cùng tuân thủ flock. Trước khi nâng cấp phải dừng worker phiên bản cũ. Không di chuyển, thay thế hoặc xóa DB hay tệp khóa trong khi dùng. Không đối soát trên bản sao khi nguồn còn chạy. Không hỗ trợ phục hồi reserved trên DB trong bộ nhớ. Không xác thực nhà cung cấp, chữ ký hay tính duy nhất của chứng từ bên ngoài. Sổ lưu trạng thái cuối, chưa có nhật ký chứng từ chống sửa. Chưa kiểm hệ thống phân tán, mất điện, phục hồi toàn hệ thống hay nghiệm thu V1.0.

## Kiểm chứng

- [Test gateway](../../tests/test_gateway.py) có 41 ca đạt, gồm 6 ca mới. [Test drill](../../tests/test_drill.py) có 24 ca đạt. Pytest 9.0.2 trên CPython 3.14.11 trong microVM Linux ARM64 trả mã 0, 65 passed in 2.55s. Chỉ chạy hai module này. Không chạy lại toàn repo hoặc benchmark.
- Hai tiến trình con dùng DB tạm riêng và thoát bằng os._exit(73) ngay trong adapter, bỏ qua dọn dẹp Python. Mở lại chỉ đọc thấy reserved. Đổi kỳ vẫn không phát lại. Kiểm riêng 0 lượt và 1 lượt, sai định danh, sai phí, biên nhận lặp và xung đột. Kiểm cạnh tranh bằng hai kết nối tranh kết quả đối nghịch và một lần thử giải phóng khi adapter còn hoạt động. Kiểm thêm giá 0, tách unknown khỏi reserved, từ chối DB trong bộ nhớ và sổ hỏng.
- Mac chỉ biên tập và điều phối. Chuyển 16 module app cần để import, hai fixture placement và runbook công khai, hai module test và guard ARM64. Không đưa repo, thông tin xác thực, log hay đề kín vào VM. Chuẩn bị 10 wheel công khai ghim kích thước và SHA-256. SHA-256 gateway trong VM khớp `e63252375d5b0430a16c448e086eb48b16bfabf85919f9d5bea465e3d1419bd2`. Kiểm mountinfo, cgroup, CPU và RAM trước khi chạy. Giữ namespace mạng riêng chỉ lo, chặn kết nối và lệnh ngoài Python, NoNewPrivs, affinity hai CPU, giới hạn 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình, 55 giây thực cho nhóm.

## Lượt cloud cuối và chi phí

Chỉ dẫn trực tiếp của chủ cho phép một lượt duy nhất trong hạn gốc từ 20:16:49 ICT ngày 20/12. Kiểm giờ 22:03:38 trước khi chạy. 22:03:41 đối chiếu ID với biên nhận gốc, đúng shell stopped, 8 vCPU, 16384 MiB, on_timeout stop. 22:03:43 xác minh TTL tạm ngừng, bật watchdog độc lập ngoài guest trước resume. Watchdog giới hạn làm việc 210 giây và dừng nếu mất pipe. Trần bổ sung 480 giây gồm dừng, gửi stop trước 22:09 và xác nhận trước 22:14. 22:03:53 TTL active hiện hạn 00:03:47 ICT hôm sau, không dùng mốc đó để gia hạn. 22:03:55 kiểm lại ID và cấu hình running.

22:04:07 exec mã 0 và gửi stop ngay. 22:05:49 inspect xác nhận stopped đúng ID, watchdog thoát. 22:05:52 TTL xác nhận stopped, ttl_paused, expires_at trống. Tính từ trước resume đến xác nhận dừng, làm tròn lên 127 giây, ước 0,0198 USD theo [giá Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 1090 giây trước thành 1217 giây, ước **0,1893 USD** trong trần 1,12 USD. Chưa đối soát hóa đơn, credit, điện hoặc chi phí cố định. Không bật lại, tạo máy, gia hạn, dùng model, mua thêm, thay quyền, push hay deploy.

SYS-017/020 còn mở. Cần kiểm nguồn bằng chứng, quyền và tính toàn vẹn độc lập trước mọi tích hợp thực. Chỉ commit local.
