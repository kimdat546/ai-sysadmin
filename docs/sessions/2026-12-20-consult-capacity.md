# SYS-013/014 · Tư vấn capacity · 20/12/2026 ICT

## Mac · bỏ lượt trước bước chờ

Từ feat/e480-pilot ec06136. Chỉ đọc Infrastructure cục bộ origin/main 1f8d2a3, PROJECT_STATE, inventory servers và chính sách compute, security, costs. Chưa kiểm remote. Codex CLI 0.179.0 có gpt-6.3-astra trong danh mục cục bộ, cấu hình mặc định gpt-6.2-sol. Chỉ kiểm phiên bản, không đổi cấu hình hay gọi suy luận phụ.

Khoảng 20:47 ICT, df báo 4,1 GiB trống, lần kiểm tiếp 4.342.756 KiB, dưới sàn 8192 MiB của [mac20](2026-12-20-mac20.md). [mac18](2026-12-20-mac18.md) từng hết chỗ khi ghi, [mac19](2026-12-20-mac19.md) gặp đĩa giảm nhanh và mac20 dừng vì tải. SHA-256 của idle.log, post.log mac20 và once.py [mac17](2026-12-20-mac17-benchmark.md) khớp handoff. Không thấy hai worker llama, mẫu CPU cao nhất 22,3%, không xác định được tác nhân đợt trước. Tải một phút 3,41, pressure 1, swap 413,56 MiB là các mẫu rời. Không ghi thử log, vào cửa sổ chờ, giữ khóa, băm model hoặc chạy worker. Không có lượt cần phục hồi.

Giữ nguyên giao thức và toàn bộ điều kiện mac20 cho lần sau. Chỉ còn câu 6 công khai Qwen3-1.7B. Theo mac18 có 5/6 đầu ra, đúng ý 3/5, trọn 0/5, chưa biết câu 6 có bịa phí hay nhận đã hành động. Phát lại ứng dụng 6/6 riêng. Không mở bộ kín, không training, cloud, SSH hay chi phí dịch vụ mới. Điện và phí cố định chưa phân bổ.

## SYS-014 · CLI offline sau c881541

[Lệnh mẫu](../../README.md#hỏi-bằng-tiếng-việt-về-máy-quyền-và-chi-phí) dùng app.consult với --now, --fixture hoặc --snapshot. [Bộ phân tích](../../app/capacity_advice.py) dùng fold của retrieval và khớp cả câu, giới hạn 256 ký tự in được. Nhận một lượng GB hoặc GiB nguyên và một thời lượng nguyên theo phút hoặc nửa giờ. Không phải trình hiểu tiếng Việt tự do. Từ chối yêu cầu lẫn hành động, điều kiện lạ hoặc nhiều giá trị. Không chọn đường đọc live, ghi lịch sử hay gọi model từ câu hỏi.

- Dùng chung capacity.assess và plan với CLI có cờ định lượng. Giữ nguyên đánh giá, thứ hạng, TTL, trần chi phí và schema lịch sử. Mẫu hợp lệ thiếu chứng cứ bổ sung dẫn đến queue nếu không còn máy đủ điều kiện. Lô trống, xung đột, sai nguồn hoặc sai phạm vi dẫn đến abstain mã 2, không trả lựa chọn hay lộ nội dung lỗi gốc.
- kind=rules có citations theo máy, nguồn và giờ quan sát cho mẫu máy, quyền và giá, hóa đơn và quota có mặt. Chỉ in ước tính khi đủ điều kiện hoặc chỉ vướng ngân sách. Không chuyển ghi chú phí cố định của advisor thành khẳng định đã trả tiền. Mẫu máy hết hạn ẩn số RAM, thời gian và quyền hiện tại. Quota có thời hạn riêng. Đây là đánh giá trên tệp khai báo, không xác nhận billing, quyền thật hoặc việc đã giao.
- API consult cho runbook giữ nguyên. Review.raw tách riêng, final.kind=model chỉ khi phản hồi khớp nguyên văn kèm mã. quote ghi reason để phân biệt không có responder với dự phòng sau lỗi hoặc sai đáp án. Phát lại E480 bằng python -m evaluations.replay vẫn kiểm băm đầu vào, 3 quote dự phòng, 3 bỏ qua và từ chối, 0 nhận trực tiếp. Không đổi pilot, rubric hay điểm model.

## Xác minh

    TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -W error -m pytest -q -p no:cacheprovider --tb=short

Python 3.12.13 đạt 864 kiểm thử trong 12,39 giây. [39 ca mới](../../tests/test_capacity.py) chạy tiến trình CLI thật với câu công khai ngoài pilot, gồm đảo thứ tự, không dấu, chi phí, quota, tệp thiếu hoặc mâu thuẫn, từ chối câu lẫn lệnh, thời hạn, thay đơn vị và nhiều máy. [Diễn tập phục hồi](../../tests/test_offline_restore.py) so thêm câu trả lời sau khôi phục. Kiểm trực tiếp --text với giờ xét 06:00 UTC 20/12, mẫu máy và demo-rules lúc 06:00, demo-ledger lúc 05:50.

- 4 GB trong 30 phút chọn lab, vừa đủ 4578 MiB và quota 30 phút, ước tính phát sinh 0 USD theo fixture phí cố định. Điện và phí cố định tính riêng.
- Bỏ --finance trả queue, giá và quota chưa rõ. Đổi sang 4 GiB cần 4916 MiB nên queue. Xét lúc 06:15 UTC trả queue vì hết hạn mẫu máy, trạng thái chưa rõ.
- Chưa đánh giá độ bao phủ ngôn ngữ trên tập độc lập, chưa chọn model, chưa có quyền hay chứng cứ nhà cung cấp cho quyết định thật. SYS-013/014 vẫn mở. Chỉ commit cục bộ.
