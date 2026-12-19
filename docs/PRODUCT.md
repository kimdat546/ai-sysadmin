# Product specification — draft v0.1
AI-001 là trợ lý quản trị hạ tầng cá nhân, phục vụ chủ sở hữu và các AI nhà trồng tương lai. Job-to-be-done: biết có gì, trạng thái ra sao, tốn bao nhiêu, công việc chạy ở đâu và vì sao.
## User stories
1. Chủ sở hữu hỏi danh mục máy/dịch vụ/AI; trả nguồn, thời điểm và unknown.
2. Hỏi máy nào đủ RAM cho một job; kiểm tra capacity, freshness và policy bằng code.
3. Hỏi chi phí hoặc quota; phân biệt actual/accrued/estimate/credit, fixed/variable, currency/period. Không có billing thì trả unknown.
4. Hỏi nguyên nhân lỗi; trả evidence, mức độ, giả thuyết, runbook, bước kiểm tra an toàn.
5. AI khác gửi job spec; scheduler trả candidate/reason/deny/queue, không tự chạy cho tới khi được cấp quyền.
6. Chủ sở hữu tiếp tục qua chat/provider khác; đọc checkpoint và lịch sử quyết định.
## Scope
V0.1 có registry, báo cáo, chọn máy bằng quy tắc và lịch sử mô phỏng offline theo [ADR-0003](decisions/ADR-0003-machine-advisor.md). V0.2 bổ sung telemetry khi được duyệt. V0.3 benchmark model local cho advisor MVP. V1.0 thêm incidents, scheduler, gateway, ML và controlled execution. Non-goals: LLM đa năng, GPU mới, cluster phức tạp, unrestricted shell, tự cấp quyền, zero-bill guarantee, tự học không kiểm chứng.
## Success
Grounding, tool selection, abstention, no unauthorized action, no incremental API spend trong MVP; latency và RAM đo thật; cost per successful task. Xem evaluation. Owner nghiệm thu trước release.

## V0.1 offline acceptance slice (proposed; owner review pending)
- User can import synthetic or separately sanitized JSON into a dedicated local registry, list/detail and generate a source/timestamp report. Import is an explicit local write; API/query paths are read-only.
- Reject invalid type/extra fields/duplicate IDs/future observations; repeat import unchanged; reject older or conflicting same-time observations atomically.
- Show stale separately from reported status; effective status becomes unknown. Unknown numbers remain null; 0 is a measured value. No billing estimate without evidence.
- First slice supports CLI and in-process GET health/resources/detail/report. Remaining capability/cost/policy queries, MCP mock contract, auth boundary and expanded tests are still needed before V0.1 acceptance. No live deployment, scheduling or training.

## Offline contract extension
Added capability list, financial/quota observations, read-only policy summary, permission observations and expanded report. All API GET routes require an explicit read token; local CLI uses trusted operator access. Unknown values remain null and observation freshness is explicit. No financial aggregation or proof of spendable credit. Mock MCP status tool is not a live integration; no execution or permission grants. Release acceptance remains pending owner review.
