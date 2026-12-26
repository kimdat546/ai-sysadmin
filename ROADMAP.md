# Roadmap V0.1–V1.0
Lịch 12 tuần tham khảo, không phải cam kết; hoàn thành theo gate, không theo thời gian. Các gate infrastructure có ưu tiên khi tác động live.
| Version | Deliverable | Acceptance |
|---|---|---|
| Sprint 0 | Bộ nhớ, handoff, spec nháp | Đọc lại main và thử INIT độc lập; spec review |
| V0.1 | Registry/API/CLI và mô phỏng chọn máy | Import fixture/inventory sanitized; validate schema, idempotence, unknown/null; pytest, báo cáo, giải thích chọn/loại và lịch sử SQLite tùy chọn, không tác động máy |
| V0.2 | Observability + costs | Một máy thật được duyệt; heartbeat/stale/offline; tách chi phí; retention và giới hạn tài nguyên |
| V0.3 MVP | Advisor CPU local tiếng Việt | So sánh model; tool allowlist/schema; trả lời nguồn/thời điểm; abstain khi thiếu; không API trả phí |
| V0.4 | Incident intelligence | Rules baseline; phát hiện/phân loại lỗi, runbook và bằng chứng; kiểm thử lịch sử/fixture |
| V0.5 | Resource scheduler | Dry-run với quyền/privacy/freshness/capacity/budget; unknown deny, queue nếu không có node |
| V0.6 | AI gateway | Registry model/API/subscription riêng; metering, routing/fallback policy; budget enforcement |
| V0.7 | Homegrown ML | Dataset được duyệt; train/dev/test độc lập; version, so baseline, rollback |
| V1.0 | Controlled SysAdmin | Công việc cho phép có audit, approval, quota, timeout, healthcheck và rollback; end-to-end, backup/restore |
## Sprint tham khảo
Tuần 1 registry/schema; 2 collector; 3 monitoring/cost; 4 advisor và benchmark model local (V0.3); 5–6 incidents; 6–7 scheduler; 8 gateway; 9–10 training; 11 controlled execution; 12 nghiệm thu. Điều chỉnh theo kết quả thực tế.
## Definition of done
Mỗi ticket có acceptance criteria, tests thực sự chạy, evidence, review, tài liệu/handoff cập nhật. Không đánh dấu complete khi chỉ có plan. MVP là V0.3; V1.0 không yêu cầu AI tự do thao tác production.
