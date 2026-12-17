# Project state
Ngày 2026-12-18. Giai đoạn Sprint 0 review song song V0.1 offline development; prototype 0.1.0.dev0, chưa release/deploy.
## Trạng thái và bằng chứng
- Chủ sở hữu đã tạo kimdat546/ai-sysadmin; connector đọc metadata xác nhận repo trống, có quyền push; commit README đầu tiên f9276a2ac2089e221d0b763a3bbbd8b643251d71. Bộ hồ sơ bootstrap đã được commit vào main tại 24fa73a05628b2cf249e038b5ed58c3fbcdffbfc. Đã đọc lại thành công đủ 17 tài liệu từ main qua GitHub connector (TRAINING.md thành công ở lần đọc lại). Phiên INIT mới ngày 2026-12-18 đã đọc đủ 17/17 tài liệu tại HEAD b1095dda0c20c265338bed8e278f038c24078e94, xác minh 3 commit và không có PR mở lúc bắt đầu. Khôi phục được mục tiêu, quyết định, giai đoạn, blocker và việc kế tiếp từ GitHub. SYS-000 đạt kiểm thử phục hồi chức năng; chưa kiểm thử trong môi trường cách ly tuyệt đối khỏi context của Project hoặc trên nhà cung cấp AI khác.
- Quyết định lưu long context bằng GitHub được chấp thuận qua yêu cầu INIT. Các spec/stack/benchmark/timeline trong repo là đề xuất có thể điều chỉnh; không coi mọi chi tiết đã được duyệt.
- Infrastructure MCP được kiểm tra lại trong phiên INIT: read_only, execution_enabled=false, credit balance unknown. Đã đọc chính sách, state và inventory liên quan từ infrastructure tại 685c8f9715d423c82f30ed7137fae818d18a5f2c; snapshot không phải live telemetry. Không có quyền chạy workload live được xác nhận.
- V0.1 offline prototype đã viết và kiểm thử trong sandbox: Python/Pydantic/SQLite, CLI, FastAPI in-process, synthetic fixture, 17 pytest PASS, offline package install PASS. 7 blob SHA của code/config/fixture/test khớp với cây Git từ connector. Không có model đã huấn luyện, dataset huấn luyện, deployment hay CI. Xem [evidence](evaluations/2026-12-18-v01-offline.md).
- SYS-001/002 bổ sung acceptance và ranh giới; owner review vẫn pending. SYS-003–007/009/010 có implementation/evidence từng phần, chưa DONE theo gate review. SYS-008 chưa thực hiện.
## Tiếp theo
1. Review PR #1 (INIT checkpoint) trước; nhánh feat/v01-offline-registry kế thừa checkpoint 12a2e023, không tự merge.
2. Review SYS-001/002, prototype và evidence; quyết định owner vẫn cần cho scope/architecture release, không phải để viết fixture offline.
3. Hoàn thiện SYS-004/007 cost/quota/permission schema và /capabilities, /costs, /policies; SYS-008 mock read-only MCP contract, không cấp quyền thực thi; SYS-009 mở rộng tests và auth boundary; SYS-010 hoàn thiện report.
## Blocker
Live telemetry, RAM khả dụng, thông tin Xeon, billing/quota, quyền kết nối và thực thi chưa đầy đủ; xem infrastructure mới nhất. Các blocker chỉ ngăn việc live tương ứng, không ngăn thiết kế/fixture offline. Không có số liệu benchmark.
## Handoff
[2026-12-18 INIT](docs/sessions/2026-12-18-init.md); [ADR-0001](docs/decisions/ADR-0001-persistent-context.md); [ADR-0002](docs/decisions/ADR-0002-cpu-first.md). [INIT recovery test](docs/sessions/2026-12-18-init-recovery.md). [V0.1 offline handoff](docs/sessions/2026-12-18-v01-offline.md). Cập nhật file này theo checkpoint.
