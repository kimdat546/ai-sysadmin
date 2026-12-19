# Backlog — cập nhật theo checkpoint
Trạng thái: TODO / IN_PROGRESS / BLOCKED / DONE (phải có evidence). SYS-000 đã đạt kiểm thử phục hồi chức năng; checkpoint chờ review/merge. Các ticket V0.1 đang thực hiện, chờ review/hoàn thiện; chưa đánh dấu DONE khi chưa đạt đủ gate.
| ID | Việc | Acceptance | State |
|---|---|---|---|
| SYS-000 | Bootstrap context + INIT test | Tài liệu tồn tại trên main; chat mới phục hồi trạng thái; [evidence](docs/sessions/2026-12-18-init-recovery.md) | DONE (functional test; checkpoint pending review/merge) |
| SYS-001 | Product spec | Owner review scope, MVP, non-goals | IN_PROGRESS — Chờ chủ duyệt scope, MVP và non-goals ([bằng chứng](evaluations/2026-12-19-v01-review.md)) |
| SYS-002 | Architecture spec | ADR/contract, threat model, ownership | IN_PROGRESS — Đã rà soát hợp đồng và rủi ro offline, chờ duyệt tổng thể ([bằng chứng](evaluations/2026-12-19-v01-review.md)) |
| SYS-003 | Python scaffold | local install, CLI health, pytest | IN_PROGRESS — installed + CLI health + pytest PASS, review pending |
| SYS-004 | Resource schema | strict validation, source/time, null unknown | IN_PROGRESS — typed resource/cost/quota/permission observations PASS; reference/expiry and malformed JSON hardening PASS; review pending |
| SYS-005 | Inventory importer | fixtures, idempotent upsert, reject invalid | IN_PROGRESS — fixture import/idempotence/rejection and cumulative cap rollback PASS; review pending |
| SYS-006 | SQLite registry | migrations, persistence, read query | IN_PROGRESS — schema v1, persistence and bounded reads PASS; synthetic backup/restore drill PASS; review pending |
| SYS-007 | REST/CLI read-only | list/detail/capability/cost/health; errors, auth boundary | IN_PROGRESS — seven GET routes + CLI + read-token and fail-closed reference tests PASS; production auth out of scope |
| SYS-008 | Existing MCP adapter | mock + read-only contract, no new transport unless justified | IN_PROGRESS — strict mock status adapter allowlist PASS; live transport not authorized |
| SYS-009 | Tests | schema, stale, permission, unknown, regression; recorded result | IN_PROGRESS — 143 đạt trên 3.12 sạch, còn thiếu runtime và wheel khác ([bằng chứng](evaluations/2026-12-19-v01-review.md)) |
| SYS-010 | Status report | sanitized report with source and timestamp | IN_PROGRESS — resource/financial/policy report + reference/expiry PASS; owner review pending |
| SYS-011 | Local collector & heartbeat | measured overhead; approved host; stale/offline | TODO |
| SYS-012 | Cost tracker & dashboard | manual snapshots + authorized providers; quota units | TODO |
| SYS-013 | V0.3 CPU model benchmark | peak RSS, latency, quality; no disruption | TODO |
| SYS-014 | Advisor & RAG | grounded Vietnamese, constrained tools, abstain | TODO |
| SYS-015 | Incident engine | rule baseline and labeled fixture metrics | TODO |
| SYS-016 | Scheduler | dry-run placement and deny tests | TODO |
| SYS-017 | Gateway | provider adapter and budget tests | TODO |
| SYS-018 | Dataset & training | rights, splits, verified labels, registry | TODO |
| SYS-019 | Controlled executor | approval, allowlist, TTL, idempotence, audit | TODO |
| SYS-020 | V1.0 release | E2E, restore/rollback, docs and owner signoff | TODO |
| SYS-021 | Resource Matching và Simulation Mode | CLI tiếng Việt giải thích RAM, thời lượng, quyền, nguồn, độ mới và phí phát sinh, từ chối khi thiếu bằng chứng | IN_PROGRESS — Đã kiểm tra CLI, chờ review mặc định mô phỏng ([bằng chứng](evaluations/2026-12-19-v01-review.md)) |
| SYS-022 | Decision History | SQLite riêng, ghi tùy chọn cả khi không chọn được máy, xem chỉ đọc | IN_PROGRESS — Đã kiểm tra DB riêng, lịch sử cũ và dữ liệu hỏng, chờ review ([bằng chứng](evaluations/2026-12-19-v01-review.md)) |
| SYS-023 | Tích hợp MCP của Infrastructure | Xác minh schema, nguồn, freshness và quyền đọc trước tích hợp | BLOCKED — chờ gate live |
Mỗi ticket triển khai live phải ghi rõ prerequisite từ infrastructure; có thể làm offline trước. Khi thêm scope tạo ID mới, không tái sử dụng ID.
