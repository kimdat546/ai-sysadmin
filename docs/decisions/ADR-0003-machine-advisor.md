# ADR-0003 — Chọn máy trong mô phỏng
Ngày 2026-12-19. Chủ sở hữu duyệt hướng thiết kế khi tiếp tục V0.1.

- Infrastructure quản lý inventory, quyền và chi phí. MCP của Infrastructure là kênh tích hợp tương lai. Trước khi kết nối phải xác minh hợp đồng, quyền đọc và gate tương ứng. V0.1 chỉ dùng fixture sạch.
- SQLite là kho nội bộ. Registry giữ schema v1. Decision History ghi thêm từng kết quả vào DB riêng khi người dùng yêu cầu, kể cả khi không chọn được máy. Lịch sử không cấp quyền và không thay thế dữ liệu mới.
- Resource Matching dùng quy tắc xác định để kiểm tra độ mới, trạng thái, quyền, RAM, thời lượng và ngân sách. Thiếu bằng chứng bắt buộc thì loại máy. Simulation Mode không đặt chỗ, không chạy job, không gọi provider.
- Benchmark model local thuộc V0.3. Đầu ra model phải được đối chiếu với bằng chứng và quy tắc.

Các ngưỡng mặc định và thứ tự xếp hạng trong [hướng dẫn](../V01_OFFLINE.md) đạt [review kỹ thuật ngày 19/12](../../evaluations/2026-12-19-v01-review.md) trong phạm vi fixture. Quyết định này cập nhật phạm vi tương ứng của ADR-0002. Chưa duyệt release hay vận hành live.
