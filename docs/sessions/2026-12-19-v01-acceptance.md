# Handoff nghiệm thu kỹ thuật V0.1 · 19/12/2026

feat/v01-machine-advisor-cli từ bc580c0, sửa và test tại 91a5c18, checkpoint tài liệu kế tiếp cùng nhánh. [Ma trận](../../evaluations/2026-12-19-v01-review.md) ghi baseline, lỗi, cách kiểm tra gói và giới hạn. 148 test đạt với -W error từ source và wheel trên mỗi runtime macOS arm64 3.11–3.13. Linux 3.13 và macOS 3.14/3.15 chưa chạy.

Chủ giao nghiệm thu kỹ thuật tới V1.0, chủ nghiệm thu cuối. SYS-001/002/003/009/021/022 đạt offline. ADR-0003 duyệt hướng, ngưỡng chỉ áp dụng fixture. ADR-0002 vẫn đề xuất. Đọc state, chính sách và inventory Infrastructure cục bộ tại HEAD 9c1f762, origin/main cục bộ e1efda0. Chưa xác minh remote. Không dùng dữ liệu thật để chạy, không phát sinh phí dịch vụ. Không kiểm tra PR qua mạng, push hoặc merge.

Tiếp theo review SYS-004–008 và SYS-010, kiểm tra privacy, phụ thuộc và target còn thiếu trước tuyên bố hỗ trợ đã kiểm chứng. Trước V0.2 live phải xác minh lại Infrastructure, máy và quyền đọc được duyệt, schema, độ mới từng nguồn, heartbeat/stale/offline, chi phí, retention, giới hạn và kế hoạch đo overhead. SYS-023 vẫn bị chặn. Không cài collector hay gọi MCP live.
