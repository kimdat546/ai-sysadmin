# Đối chứng tư vấn không truyền responder · trước đo

Từ 15c0e59, ngày 20/12 ICT. [Nhãn đóng băng](consult-default.json) ghi câu, lý do từ chối hoặc mã nguồn, đoạn nguyên văn, tài liệu, thời điểm quan sát và giờ xét. Giờ dùng chung chỉ áp dụng khi hàng không có giờ riêng. Mục tiêu là so sánh hành vi ứng dụng, không thêm điểm model hoặc đổi rubric.

- Nhóm original và variants giữ nguyên thứ tự, câu hỏi và thời điểm trong [lượt trước](2026-12-20-cloud-plan.md). Đối chiếu hash bản ghi công khai và khung thực sự gọi. So sánh consult không truyền responder với kết quả đã lưu và replay bằng raw cũ. Không gọi model.
- Nhóm additional gồm 8 ca phát triển mới, 3 trích nguyên văn và 5 từ chối. Kiểm tra hai phía biên TTL 30 ngày, nguồn tương lai, mâu thuẫn, phủ định, câu ghép. Chỉ dùng phản hồi giả lập không hợp lệ làm đối chứng dự phòng, không gán cho Qwen.
- Kỳ vọng cùng text, kind, id, source_ref, observed_at và as_of. Khi từ chối, chỉ trả “Thiếu căn cứ”, cùng lý do và không có nguồn. Khi có trích đoạn, mặc định có reason no_responder, đối chứng bị loại có unverified. Không gộp hai lý do. Mặc định không có raw, không gọi responder hoặc dùng quota.
- CLI thật phải khớp hàm trên toàn bộ nhãn. Thêm kiểm tra giờ sai, thiếu tham số, máy lab đủ cho 4 GB trong 30 phút với fixture tài chính, thiếu tài chính phải chờ, sự cố OOM giả lập từ demo-rules và từ chối lệnh ghép. Không thực thi hay xác minh billing live.
