# SYS-015/017/020 · Bàn giao rà bằng chứng

20/12/2026 ICT, feat/e480-pilot từ 337310c. [Từng ca sự cố](../../evaluations/2026-12-20-incident-review.md) và [xử lý bản sao gateway](../OPERATIONS.md#gateway-khi-bản-sao-có-thể-thiếu-giao-dịch) là hai nơi tra cứu. Đã sửa nguồn trạng thái trong [handoff trước](2026-12-20-release-review.md) theo biên bản CLI. Không kiểm lại cloud.

Rà tĩnh với mã và fixture công khai, chính sách, runbook, mô tả inventory và trạng thái Infrastructure trên origin/main cục bộ 1f8d2a3. Không xác minh remote hoặc quyền live. Chỉ commit tài liệu local. Không chạy test, ứng dụng, model hay dịch vụ. Không mở dữ liệu riêng hoặc đề và nhãn kín. Chưa xác nhận phát sinh chi trùng hay đạt V1.0.

## Việc còn lại theo phạm vi

- Có thể tiếp tục chỉ đọc bằng cách rà độ phủ của các test về nguồn, giờ, mức độ và hướng dẫn cho từng nhãn, hoặc đối chiếu cách CLI diễn giải dữ liệu thiếu với JSON. Hai việc này có thể phát hiện chỗ thiếu bằng chứng, không thay được phép đo và kiểm thử.
- Cần môi trường và phạm vi thử được phép để chạy các đối chứng đã ghi, kiểm toàn repo và phục hồi hệ thống. Đọc mã không xác nhận được hành vi khi hai DB cùng nhận việc.
- Chủ quyết định ngưỡng và nguồn quan sát áp dụng cho từng máy, dữ liệu nào được dùng và ai rà nhãn độc lập. Trước tích hợp cần xác định sổ và chứng từ nào có thẩm quyền đối soát, phạm vi tác vụ, môi trường được phép, quyền và trần chi phí. Chưa có quyết định mới cho chạy máy, chi tiền hoặc triển khai. Chủ nghiệm thu cuối sau khi đủ bằng chứng.
