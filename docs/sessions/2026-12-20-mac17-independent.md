# SYS-013/014 · Mac Qwen3-1.7B · 20/12/2026 ICT

Từ feat/e480-pilot 851fd2b, [quyền 00:26](../../MEMORY.md), [runbook](../../evaluations/2026-12-19-pilot.md) và [runner](../../evaluations/pilot.py). Infrastructure cục bộ 9c1f762 chỉ đọc, gồm PROJECT_STATE, inventory servers, compute, costs và security. Chỉ tài liệu thay đổi từ 5b9924e nên dùng lại [139/139 test](2026-12-20-mac-wait.md) và [xác nhận 3.13.14](2026-12-20-mac17-preflight.md). Chạy Python trực tiếp, không gọi Codex qua mạng. Cấu hình CLI ghi gpt-6.2-sol, chưa xác nhận GPT-6.3 Astra.

## Đính chính và phục hồi

Đính chính 20/12 theo [rà offline](2026-12-20-mac-load.md). Việc giới hạn mốc cũ trong lượt chờ là quyết định kỹ thuật dựa trên cách runner lấy nền mới. Bản trước đã gán nhầm quyết định này cho chủ. Yêu cầu về dưới 2,86865234375 chỉ áp dụng cho [lượt chờ 900 s](2026-12-20-mac17-passive.md) đã hết hạn. Bỏ chỉ dẫn mang mốc đó sang lượt sau. Dùng ngưỡng dừng cũ 4,86865234375 để xác minh phục hồi độc lập. Mỗi mẫu kiểm tra lấy được khóa độc quyền không chờ, không thấy worker rồi nhả khóa. 03:48:21–03:48:31 đủ ngay 11 mẫu trong 10,261 s, tải 3,525–3,621, RAM khả dụng ≥10139 MiB. Pressure 1 và swap 2648,9375 MiB suốt các mẫu ghi nhận.

## Một lượt cho sáu câu công khai

Khóa độc quyền xuyên hai cửa sổ và lượt chạy. Mỗi cửa sổ dùng mẫu đầu thực, không chọn lại. Wrapper giữ thêm giới hạn tăng dưới 2 từ mốc đầu 3,52490234375 xuyên lượt, chỉ cho hạ mốc. Tải dưới 6, RAM ≥4096 MiB, pressure 1, swap không tăng. Sandbox offline, CPU một luồng, RSS cộng dưới 2000 MiB, mỗi worker dưới 30 s, chu kỳ 100 ms, dừng nếu vượt 200 ms.

- Trước băm, 11 mẫu trong 10,050 s, đầu 3,52490234375, cuối 3,5908203125, cao nhất 3,643, RAM ≥10097 MiB.
- SHA-256 của llama-tokenize, llama-completion và GGUF Q4_K_M khớp cả ba giá trị ghim.
- Sau băm, 11 mẫu trong 10,076 s, đầu 3,5908203125, cuối 3,72705078125, RAM ≥9311 MiB. Runner dùng mẫu cuối làm nền worker.

Câu 1 dựng khung 1430 µs. Tokenizer dừng vì tải 6,15087890625, tăng 2,423828125 từ nền worker. Chưa xác định nguyên nhân. RAM còn 8867 MiB, RSS cộng đỉnh lấy mẫu 101,375 MiB. Runner kill và wait, exit -9 sau 2740 ms kể cả thu hồi. Sau 2 s tải vẫn 6,151, RAM 8877 MiB. Tổng CPU con 0,133 s gồm cả kiểm tra tiến trình.

Các trường tokenizer lưu cuối, đơn vị ms. startup 6,258625, loop 0,005541, io 0,033250, probe 0,160625, sample 0,199416, before_sleep 0,001792, sleep yêu cầu 99,798792, wait 184,297417, after_wait 0,003041, wake_late 84,501666, gap 184,501666. Đây là khoảng cuối và mẫu hoàn tất trước khi guard báo lỗi, không phải các cực đại. Không có first_ms hay drain_ms.

Bắt đầu 1/6, đếm xong 0/6, sinh 0/6, có đầu ra 0/6. Không có câu chấm được theo tiêu chí đủ ý và đúng id hoặc chỉ “Thiếu căn cứ”. Số đạt chưa xác định. Không thử lại. SYS-013/014 còn mở.

Wrapper có ResourceWarning khi đọc log phục hồi trước main do thiếu đóng tường minh, file đã được giải phóng. Lỗi dừng trong runner là load. Không SSH, E480, mạng, GPU, tải thêm, dịch vụ live hay đề kín. USD 0 phát sinh, điện và phí cố định chưa phân bổ.

## Sau thu hồi

Tiến trình kiểm tra riêng từ 03:49:00, khóa rảnh và không còn worker ở cả 36 mẫu. 03:49:25–03:49:36 đủ 11 mẫu liên tiếp trong 10,393 s dưới 4,86865234375, tải 4,552–4,834, RAM ≥9977 MiB, pressure 1, swap không đổi. Phục hồi đạt theo ngưỡng đã yêu cầu.

SHA-256 log ngoài Git trong `.local/pilot/independent.LJbMOsUh`

- pre.log `79ae5acf967d35a8e8c97150415fed842bd5f39f9cfbf8d7daed2483ea2f8f81`
- raw.log `e4a0a1224debe61602bcf97f3abba8d8f17fef8b73aa90c9535089c9cdbe89a1`
- post.log `fb1a65315cf19831d1cdaca53d048e19f83844e9f47259f3d0992e97f2bd7465`
