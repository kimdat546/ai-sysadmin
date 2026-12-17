# Changelog
## 2026-12-18 — Sprint 0 / bootstrap
- Owner tạo repo và yêu cầu INIT, lưu long context suốt vòng đời.
- Commit README đầu tiên; chuẩn bị bộ tài liệu memory, state, roadmap, backlog, product/architecture, ADR, training/evaluation, operations và session handoff.
- Chưa chạy ứng dụng, CI, model training, workload hoặc deployment. Không thay đổi infrastructure. Xác minh tài liệu trên main và thử INIT mới là bước nghiệm thu bootstrap.

## 2026-12-18 — INIT recovery checkpoint
- Đọc 17/17 tài liệu từ main tại b1095dda; xác minh lịch sử 3 commit và 0 PR mở lúc bắt đầu.
- SYS-000: phục hồi chức năng thành công từ GitHub; chưa kiểm thử môi trường cách ly tuyệt đối hoặc cross-provider.
- Đối chiếu infrastructure và MCP read-only; execution disabled, credit unknown. Không thay đổi hạ tầng, không chạy ứng dụng/CI/model hay phát sinh workload.
- Bước tiếp: review/merge checkpoint, SYS-001/002 owner review phạm vi và kiến trúc V0.1 offline.
