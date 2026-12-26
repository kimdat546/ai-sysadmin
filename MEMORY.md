# Bộ nhớ dài hạn — AI nhà trồng 001
2026-12-18 (Asia/Ho_Chi_Minh).
## Chủ sở hữu đã xác nhận
- AI SysAdmin (AI-001) là AI chuyên biệt đầu tiên, quản lý toàn bộ tài nguyên công nghệ, AI, chi phí và điều phối cho AI sau này.
- Hiện có máy Intel/Xeon cũ, iGPU hoặc CPU-only, VPS CPU; chưa có GPU rời. Tận dụng phần cứng trước, không mua GPU vì giả định.
- Infrastructure là dự án quản lý tài nguyên hiện hữu; chủ sở hữu sẽ bổ sung thông tin/quyền còn thiếu sau. Không cần đợi để viết prototype offline.
- Quyết định visibility thuộc chủ sở hữu. Long context phải độc lập phiên chat; lưu kiến thức, quyết định, tiến độ và bàn giao suốt vòng đời. Chủ sở hữu tạo repo và yêu cầu INIT ngày 18/12.
- Ngày 2026-12-19 duyệt [ADR-0003](docs/decisions/ADR-0003-machine-advisor.md) về MCP của Infrastructure trong tương lai, SQLite nội bộ, Resource Matching, Decision History và Simulation Mode. Benchmark model local ở V0.3.
## Hướng thiết kế đề xuất (chưa benchmark/nghiệm thu)
- CPU-first, local-first, hybrid có kiểm soát; chọn mô hình nhỏ nhất đủ chất lượng. Dùng thuật toán thường, RAG, tools trước fine-tune. Không cố tái tạo ChatGPT.
- MVP read-only: Python/FastAPI/Pydantic/SQLite/pytest, psutil, FTS5, Ollama hoặc llama.cpp; Qwen2.5 0.5B/1.5B/3B là mốc tham chiếu đề xuất trước đây. Qwen3-1.7B GGUF là ứng viên mới cần đo. Chưa chọn model.
- Tách dữ liệu sống khỏi trọng số; phân loại bằng TF-IDF/logistic regression, anomaly detector, incident classifier, resource estimator là hướng ML CPU.
- AI giáo viên (ChatGPT, Claude, Gemini) hỗ trợ giáo trình, bài kiểm tra, code, giải thích và kiểm chứng; không truyền trọng số, không tự học liên tục. Chỉ dùng dữ liệu huấn luyện có quyền sử dụng phù hợp điều khoản; ưu tiên nguồn mở và dữ liệu do chủ sở hữu xác minh.
- AI Academy là module tương lai; chưa cần repo riêng. Chi phí trên mỗi tác vụ thành công quan trọng hơn chỉ giá/token.
## Tham chiếu
- https://github.com/kimdat546/infrastructure : nguồn chuẩn tài nguyên, policies, runbooks, quota và kết nối; không chép snapshot sống vào đây.
- PROJECT_STATE là trạng thái hiện tại; ROADMAP/BACKLOG là kế hoạch; ADR là lịch sử quyết định; docs/sessions là bàn giao. Không thay thế nguồn bằng nội dung chat.
- Ngày 19/12/2026 chủ giao nghiệm thu kỹ thuật tới V1.0, chủ nghiệm thu cuối. Quyền live, chi phí và gate Infrastructure vẫn xét riêng.
- 00:26 ICT 20/12/2026, chủ duyệt tự thử lại Qwen3-0.6B và các lượt benchmark model local tiếp theo trên Mac hiện tại khi đủ điều kiện an toàn. Quyết định này thay yêu cầu hỏi lại từng lượt trong handoff cũ. Giữ nguyên gate kỹ thuật, quyền dữ liệu và chi phí.
- 00:50 ICT 20/12/2026, chủ duyệt bổ sung thử AI local trên ThinkPad E480 Linux qua SSH riêng hiện có, một CPU logic, một luồng suy luận, tối đa 2 GiB cho cả nhóm, không swap hay GPU. Chỉ dữ liệu công khai, không mạng khi suy luận, bảo vệ Dify và AdGuard Home. Không mở quyền quản trị, cài dịch vụ, telemetry execution, trả phí hoặc deploy. Quyền Mac giữ nguyên.
- 13:17 ICT 20/12/2026, chủ duyệt hoàn thiện quy tắc, chẩn đoán Mac no-repack và đánh giá kín offline sau khi khóa cấu hình. Vi phạm guard thì dừng model. Không dùng đề kín để phát triển, huấn luyện hay RAG.
- 23/12/2026, chủ cho phép dùng tài khoản Claude cho phát triển dự án, thay mọi ghi chú trước đó nếu có nội dung ngược lại. Cùng ngày giao tự thử và đánh giá AI local trên Mac và E480, giữ nguyên guard và không phát sinh chi phí mới.
