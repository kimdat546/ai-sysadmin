# Bàn giao SYS-013/014 · giám sát offline 20/12/2026 ICT

Từ 8f47911 trên feat/sys-013-014-offline. Chỉ commit local, không push hoặc mở PR. Không chạy binary pilot, đọc trọng số, đề kín hay đo máy. Không đổi Infrastructure, sandbox, phạm vi PID, giới hạn tài nguyên hoặc quyền. Không phát sinh chi trực tiếp, chưa phân bổ điện và phí cố định.

## Bằng chứng

Dùng trực tiếp evaluations.pilot.run với Popen, pipe, RSS, VM và đồng hồ giả trong tests/test_pilot.py. Hai test mới đều dừng ở nhánh interval dòng 145 trên mã gốc và qua sau sửa.

- test_skip_zero_sleep cho vòng xử lý 150 ms, giả lập mỗi lần gọi sleep trả muộn 60 ms kể cả yêu cầu 0. Mã cũ tạo khoảng 210 ms. Bỏ lời gọi hết ngân sách cho khoảng 150 ms.
- test_recompute_budget_after_bookkeeping cho mẫu 40 ms rồi cấy trễ 110 ms lúc cập nhật thống kê. Mã cũ vẫn yêu cầu ngủ 60 ms nên thành 210 ms. Tính lại phần còn lại từ chính đầu vòng cho khoảng 150 ms.
- Giữ mục tiêu 100 ms, so nanosecond nguyên với ngưỡng >200 ms từ trước Popen, giữa hai đầu vòng và trong xử lý. Kiểm tra cả lần đọc cuối sau khi thoát. Đúng 200 ms qua, khoảng 200 ms + 1 ns dừng. Đã thử trễ I/O, lấy mẫu, trước ngủ và khi thức, thoát trong lúc đo RSS, mã thoát lỗi, kill khi còn sống, wait và đóng hai pipe.

CPython 3.12.13, 121/121 đạt với -W error cho tests/test_pilot.py, tests/test_cpu.py và tests/test_retrieval.py. Chỉ dùng fixture công khai. Kiểm tra git diff --check sạch.

## Đọc số đo

startup_ms gồm tạo worker và thiết lập pipe. Mỗi khoảng hoàn tất ghi gap_ms, với sample_ms gồm loop_ms (đầu vòng), io_ms (poll và đọc hai pipe), probe_ms (RSS, VM, guard và ghi nhận). before_sleep_ms đo từ cuối mẫu tới lúc tính phần ngủ còn lại. sleep_ms là thời gian yêu cầu. wake_late_ms là phần vượt yêu cầu tới đầu vòng kế, gồm cả chi phí gọi và quay lại vòng lặp. Khi không ngủ, trường này null. drain_ms đo vòng cuối khi đã thấy worker thoát. ms gồm cả thu hồi.

[Log lịch sử](../../evaluations/2026-12-20-pilot.md) chỉ xác nhận interval vượt ngưỡng. 345 ms là tổng. Hai kịch bản giả không chứng minh lần đó có sleep(0), chậm ghi thống kê hay chậm lập lịch. Chưa đo độ trễ thực tế sau sửa.

## Tiếp theo

SYS-013/014 đang làm. Lượt cũ đã dùng hết. Chỉ thử lại khi được duyệt mới, xác nhận gate tài nguyên, khóa độc quyền, hai cửa sổ baseline đạt trước và sau xác minh SHA-256 của cả hai binary và model. Giữ sandbox, một luồng CPU, fixture công khai và mọi điều kiện dừng. Lưu số đo từng pha, xác minh thu hồi và phục hồi. Chưa có kết quả sinh để chọn model. V0.2 live và SYS-023 vẫn bị chặn.
