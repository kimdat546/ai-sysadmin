# Backlog — cập nhật theo checkpoint
Trạng thái: TODO / IN_PROGRESS / BLOCKED / DONE (phải có evidence). SYS-000 đã đạt kiểm thử phục hồi chức năng; checkpoint chờ review/merge. Các ticket còn lại TODO.
| ID | Việc | Acceptance | State |
|---|---|---|---|
| SYS-000 | Bootstrap context + INIT test | Tài liệu tồn tại trên main; chat mới phục hồi trạng thái; [evidence](docs/sessions/2026-12-18-init-recovery.md) | DONE (functional test; checkpoint pending review/merge) |
| SYS-001 | Product spec | Owner review scope, MVP, non-goals | TODO |
| SYS-002 | Architecture spec | ADR/contract, threat model, ownership | TODO |
| SYS-003 | Python scaffold | local install, CLI health, pytest | TODO |
| SYS-004 | Resource schema | strict validation, source/time, null unknown | TODO |
| SYS-005 | Inventory importer | fixtures, idempotent upsert, reject invalid | TODO |
| SYS-006 | SQLite registry | migrations, persistence, read query | TODO |
| SYS-007 | REST/CLI read-only | list/detail/capability/cost/health; errors, auth boundary | TODO |
| SYS-008 | Existing MCP adapter | mock + read-only contract, no new transport unless justified | TODO |
| SYS-009 | Tests | schema, stale, permission, unknown, regression; recorded result | TODO |
| SYS-010 | Status report | sanitized report with source and timestamp | TODO |
| SYS-011 | Local collector & heartbeat | measured overhead; approved host; stale/offline | TODO |
| SYS-012 | Cost tracker & dashboard | manual snapshots + authorized providers; quota units | TODO |
| SYS-013 | CPU model benchmark | peak RSS, latency, quality; no disruption | TODO |
| SYS-014 | Advisor & RAG | grounded Vietnamese, constrained tools, abstain | TODO |
| SYS-015 | Incident engine | rule baseline and labeled fixture metrics | TODO |
| SYS-016 | Scheduler | dry-run placement and deny tests | TODO |
| SYS-017 | Gateway | provider adapter and budget tests | TODO |
| SYS-018 | Dataset & training | rights, splits, verified labels, registry | TODO |
| SYS-019 | Controlled executor | approval, allowlist, TTL, idempotence, audit | TODO |
| SYS-020 | V1.0 release | E2E, restore/rollback, docs and owner signoff | TODO |
Mỗi ticket triển khai live phải ghi rõ prerequisite từ infrastructure; có thể làm offline trước. Khi thêm scope tạo ID mới, không tái sử dụng ID.
