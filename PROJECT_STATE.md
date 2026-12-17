# Project state
Ngày 2026-12-18. Giai đoạn Sprint 0 — khởi tạo bộ nhớ; chưa triển khai V0.1 ứng dụng.
## Trạng thái và bằng chứng
- Chủ sở hữu đã tạo kimdat546/ai-sysadmin; connector đọc metadata xác nhận repo trống, có quyền push; commit README đầu tiên f9276a2ac2089e221d0b763a3bbbd8b643251d71. Bộ hồ sơ bootstrap đã được commit vào main tại 24fa73a05628b2cf249e038b5ed58c3fbcdffbfc. Đã đọc lại thành công đủ 17 tài liệu từ main qua GitHub connector (TRAINING.md thành công ở lần đọc lại). Kiểm thử phục hồi context bằng phiên chat mới vẫn chưa thực hiện.
- Quyết định lưu long context bằng GitHub được chấp thuận qua yêu cầu INIT. Các spec/stack/benchmark/timeline trong repo là đề xuất có thể điều chỉnh; không coi mọi chi tiết đã được duyệt.
- Infrastructure MCP lần kiểm tra trước trả read_only, execution_enabled=false, credit balance unknown; phải xác minh lại khi dùng. Không có quyền chạy workload live được xác nhận.
- Không có mã ứng dụng, model đã huấn luyện, dataset kiểm chứng, deployment hay test đã chạy.
## Tiếp theo
1. Kiểm thử INIT độc lập bằng chat mới: đọc AGENTS, MEMORY, state, roadmap, backlog, handoff; báo đúng giai đoạn và việc kế tiếp.
2. SYS-001/002: review product/architecture spec, chốt phạm vi V0.1; không chờ billing để phát triển bằng fixture.
3. SYS-003–010: feature branch, scaffold Python, schema, importer, SQLite, read-only CLI/API, MCP contract adapter, pytest, báo cáo. Không triển khai thật.
## Blocker
Live telemetry, RAM khả dụng, thông tin Xeon, billing/quota, quyền kết nối và thực thi chưa đầy đủ; xem infrastructure mới nhất. Các blocker chỉ ngăn việc live tương ứng, không ngăn thiết kế/fixture offline. Không có số liệu benchmark.
## Handoff
[2026-12-18 INIT](docs/sessions/2026-12-18-init.md); [ADR-0001](docs/decisions/ADR-0001-persistent-context.md); [ADR-0002](docs/decisions/ADR-0002-cpu-first.md). Cập nhật file này theo checkpoint.
