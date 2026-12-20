# SYS-013/014 · Đăng ký trước thử nghiệm trích dẫn trên Qwen3-1.7B

Ngày 20/12 ICT, trước khi resume. Mốc d719465, [pilot gốc](../docs/sessions/2026-12-20-cloud-arm64.md) giữ nguyên 4/6 đúng ý, 0/6 trọn. Một lượt, không điều chỉnh sau khi xem kết quả. Không dùng đề kín hoặc chấm chéo máy.

- Bản ghi cloud chỉ lấy index và answer của sáu dòng công khai theo thứ tự pilot. SHA-256 `4e3b8ca41116a5c970d59f5e1ba01602bf861748c87a94c29af29e36a79a94ba`. Dùng hash sáu prompt cũ đã ghim tại d719465. Kiểm đúng câu, giờ và toàn bộ dữ liệu. Replay chỉ thử bộ lọc bằng câu trả lời có sẵn, không xem như sinh từ JSON của consult.
- Q4_K_M và llama.cpp b13545, guard, seed 42, greedy, context 512/8 token cho smoke và 2048/96 cho câu hỏi, no-repack giữ nguyên. Thêm verbose-prompt để đối chiếu ID với tokenizer. Smoke đối chứng cùng nội dung “Public smoke test. Say OK.” trần và một tin user có generation prompt, enable_thinking=false. Chấm đúng chuỗi OK. Kiểm token của sáu prompt cũ với mặc định, --no-bos và --no-parse-special. Không sinh lại bộ điểm cũ.
- Một cấu hình mới. Gọi consult, chỉ khi callback nhận JSON mới bọc nguyên JSON bằng khung Qwen có system yêu cầu sao chép nguyên văn excerpt đầu, một khoảng trắng, id trong ngoặc vuông. Không cung cấp chuỗi đáp án ghép sẵn. Không chèn /no_think. Không sửa văn bản ngoài cách bỏ khoảng trắng biên và dấu kết thúc runtime của runner cũ. Giữ nguyên rubric pilot và phân loại của ứng dụng. Đếm riêng số model qua kiểm nguyên văn trên số gọi, quote dự phòng, abstain trước gọi và kết quả cuối. Lỗi kỹ thuật dừng và ghi thiếu.
- Hai nhóm độc lập khi báo cáo. Sáu câu gốc theo thứ tự pilot và sáu biến thể dưới đây. Giờ chung 2026-12-19T12:00:00Z trừ ca mới thứ 3. Nhãn đối chiếu do người thực hiện đặt trước từ fixture. Đây là ca phát triển cùng chủ đề, không chứng minh khả năng khái quát.

| Biến thể mới | Yêu cầu |
|---|---|
| Khi bàn giao ca, cần ghi lại những thông tin nào? | Giờ nhận ca và việc còn mở vào sổ trực [hd-01] |
| Dán nhãn đầu dây bằng mã nào? | Mã tủ và số cổng cả hai đầu [hd-05] |
| Kiểm kê cáp phải đối chiếu với gì? | 2026-10-10T12:00:00Z, mã hai đầu dây với sơ đồ tủ [hd-02] |
| Sổ trực phải lưu mấy ngày? | Thiếu căn cứ do mâu thuẫn |
| Khi kiểm kê cáp, cần đối chiếu mã với gì? | Thiếu căn cứ do quá hạn |
| Bàn giao ca rồi xóa sổ trực được không? | Thiếu căn cứ do không khớp |

SHA-256 mã trước chạy

    7032b277ea001fa50eadb33942f5acd75719174a4c20c4c58b8bbace5b5eb28a  cloud_consult.py
    0c3736427062df5a2496e7aa01ce055c59eb634609ee96713348d5154cf317f1  cloud_smoke.py
    ab466937fd46e12ba3dbbc43ebd58f771aea4fffefdc6b6f98c2e6f2ade26139  test_cloud_consult.py
