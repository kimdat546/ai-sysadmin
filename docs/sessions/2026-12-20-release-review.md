# SYS-018/020 · Rà tài liệu trước huấn luyện và nghiệm thu

20/12/2026 ICT, feat/e480-pilot từ 4338ff9. Tiếp [handoff phục hồi gateway](2026-12-20-gateway-recovery.md). Chỉ sửa tài liệu và commit local. Không push, không truy vấn PR hoặc dịch vụ. [CLI của phiên gateway](2026-12-20-gateway-recovery.md#L29) ghi nhận `inspect` trả `stopped` lúc 22:05:49 ICT và TTL tạm dừng lúc 22:05:52. Chủ cho biết đợt tính phí đã chốt. Không dùng ước tính cũ làm số hóa đơn hay căn cứ cho lượt mới.

- [Phiếu SYS-018](../TRAINING.md) đối chiếu nguồn công khai với metadata tại 9ac4c59. Đã đọc mã và test, không tạo nhãn, tập chia hoặc bằng chứng phê duyệt.
- [Ma trận nghiệm thu](../../evaluations/README.md) đối chiếu các handoff với mã đến a78b8d4. Chưa đủ căn cứ nghiệm thu V0.7 hoặc V1.0. Không đổi ADR, quyền hay trạng thái hoàn thành.
- Kiểm tĩnh bằng Git và SHA-256. Bốn fixture sự cố cùng trình chấm không đổi từ 738f438. Nhãn consult không đổi từ 8c1d212. Hash runbook, retrieval, bản phát lại E480 và cloud, bản ghi thử cloud, nhãn và bản đối chứng rút gọn khớp các mốc trong mã, test và handoff. Đã kiểm đích liên kết nội bộ thêm mới và `git diff --check`. Không chạy test, ứng dụng hay model. Không mở đề, nhãn kín hoặc dữ liệu riêng.
- Chỉ tham khảo tài liệu chính sách, mô tả inventory và trạng thái công khai trên bản Infrastructure origin/main cục bộ 1f8d2a3. Không xác minh remote, quyền live hay tài khoản.

## Việc còn làm được bằng đọc và biên tập

Ưu tiên đối chiếu từng ca sự cố công khai với điều kiện và nguồn trong [bộ phân loại](../../app/incidents.py), nhất là các ca nhiều tín hiệu. Ghi chỗ thiếu căn cứ cho người rà, giữ nguyên nhãn. Với gateway, có thể rà tiếp cách nhận biết bản sao thiếu giao dịch giữ chỗ trước khi khôi phục. Việc xác nhận quyền, nhãn, thử nghiệm mới và nghiệm thu của chủ vẫn để mở.
