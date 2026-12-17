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
V0.1 offline registry/report; V0.2 telemetry; V0.3 local advisor MVP. V1.0 thêm incidents, scheduler, gateway, ML và controlled execution. Non-goals: LLM đa năng, GPU mới, cluster phức tạp, unrestricted shell, tự cấp quyền, zero-bill guarantee, tự học không kiểm chứng.
## Success
Grounding, tool selection, abstention, no unauthorized action, no incremental API spend trong MVP; latency và RAM đo thật; cost per successful task. Xem evaluation. Owner nghiệm thu trước release.
