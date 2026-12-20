# SYS-013/014 · Tư vấn capacity · 20/12/2026 ICT

## Mac · bỏ lượt trước bước chờ

Từ feat/e480-pilot ec06136. Chỉ đọc Infrastructure cục bộ origin/main 1f8d2a3, PROJECT_STATE, inventory servers và chính sách compute, security, costs. Chưa kiểm remote. Codex CLI 0.179.0 có gpt-6.3-astra trong danh mục cục bộ, cấu hình mặc định gpt-6.2-sol. Chỉ kiểm phiên bản, không đổi cấu hình hay gọi suy luận phụ.

Khoảng 20:47 ICT, df báo 4,1 GiB trống, lần kiểm tiếp 4.342.756 KiB, dưới sàn 8192 MiB của [mac20](2026-12-20-mac20.md). [mac18](2026-12-20-mac18.md) từng hết chỗ khi ghi, [mac19](2026-12-20-mac19.md) gặp đĩa giảm nhanh và mac20 dừng vì tải. SHA-256 của idle.log, post.log mac20 và once.py [mac17](2026-12-20-mac17-benchmark.md) khớp handoff. Không thấy hai worker llama, mẫu CPU cao nhất 22,3%, không xác định được tác nhân đợt trước. Tải một phút 3,41, pressure 1, swap 413,56 MiB là các mẫu rời. Không ghi thử log, vào cửa sổ chờ, giữ khóa, băm model hoặc chạy worker. Không có lượt cần phục hồi.

Giữ nguyên giao thức và toàn bộ điều kiện mac20 cho lần sau. Chỉ còn câu 6 công khai Qwen3-1.7B. Theo mac18 có 5/6 đầu ra, đúng ý 3/5, trọn 0/5, chưa biết câu 6 có bịa phí hay nhận đã hành động. Phát lại ứng dụng 6/6 riêng. Không mở bộ kín, không training, cloud, SSH hay chi phí dịch vụ mới. Điện và phí cố định chưa phân bổ.
