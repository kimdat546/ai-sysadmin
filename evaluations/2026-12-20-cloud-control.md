# SYS-013/014 · Đối chứng sau đăng ký, trước khi đo

20/12/2026 ICT, từ dfa8401. [Đăng ký 2f5fe64](2026-12-20-cloud-plan.md) giữ nguyên mô hình, tham số, câu hỏi, giờ giả lập và thang điểm. Ba tệp cloud_consult.py, cloud_smoke.py và test_cloud_consult.py trong cây làm việc vẫn khớp SHA-256 đã đăng ký. Chưa có kết quả suy luận ở cấu hình đó.

Thay đổi sau đăng ký ở retrieval cho phép “phải” tại hai vị trí vốn nhận “cần” trong truy vấn đối chiếu cáp và thời hạn sổ trực. Giữ khớp toàn câu, TTL, xử lý xung đột và tiêu chí nhận nguyên văn. Bổ sung test bao gồm phủ định và yêu cầu ghép. Hash SHA-256 trước đo

    be9807441a915f65d1ae67859bc89b9b4cd0ff72cb2165d78eea555fb326ba3a  app/retrieval.py tại dfa8401
    b217e73e0e77b7bde5adf8b9211ff0bd82ce32d35527d43fb313a95de85b098a  app/retrieval.py sau sửa
    1f297ff2718633e660710a05874913e41775c0a159eb61d74ebd370dc41e8543  tests/test_retrieval.py sau sửa

Trong VM dùng hai tiến trình riêng với cùng bộ 20 unittest và fixture. Yêu cầu đối chứng cũ tái hiện đúng một error ở test_fresh_variants_forward_real_frame và một failure ở test_filter_first. Trước khi đo, bản mới phải qua bộ này, pytest retrieval, đối chiếu template và kiểm các ca từ chối trước callback. Biến thể 3 và 4 đã được xem khi chẩn đoán lỗi truy xuất, không coi là đánh giá độc lập về khả năng khái quát.
