# SYS-013/014 · Đăng ký trước so sánh model local

23/12/2026 ICT, từ adb3f80, viết trước mọi lần sinh của phiên. Chủ giao tự thử và đánh giá AI local trên Mac và E480. Chỉ dùng câu công khai trong [QUESTIONS](pilot.py) và [câu phát triển](consult-default.json). Không mở đề kín. Chi mới 0 USD, điện và phí cố định chưa phân bổ.

## Ứng viên

Guard hiện có dừng khi RSS cộng đạt 2000 MiB và mỗi worker đạt 30 giây với một luồng. Vì vậy chọn theo phần trọng số phải nằm trong RAM, tính từ header GGUF đọc qua HTTPS, không theo số tham số.

| Model | Nguồn và revision | Giấy phép | Tệp MiB | Quyết định |
|---|---|---|---:|---|
| Qwen3-0.6B Q8_0 | [bản đã ghim](2026-12-19-pilot.md) | Apache-2.0 | 610 | Dùng lại kết quả đủ 6 câu, không chạy lại |
| Qwen3-1.7B Q4_K_M | [bản đã ghim](2026-12-19-pilot.md) | Apache-2.0 | 1223 | Chỉ chạy câu 6 còn thiếu |
| Gemma 4 E2B QAT Q4_0 | [Google 675cff4](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/tree/675cff42a74c774d6cb76f76d8eacb49b48c9b93) | Apache-2.0 | 3194 | Chạy. 4,63 tỷ tham số, trong đó bảng nhúng theo lớp 1837,5 MiB chỉ đọc các hàng cần qua mmap. Phần còn lại khoảng 1356 MiB |
| Granite 4.2 3B Q3_K_S | [IBM c40945d](https://huggingface.co/ibm-granite/granite-4.2-3b-GGUF/tree/c40945d71cd90f249a56985e8155551a9188dc30) | Apache-2.0 | 1600 | Chạy. 3,66 tỷ tham số. Tiếng Việt không nằm trong danh sách ngôn ngữ đã thử của IBM |
| Qwen3-4B, Qwen3.5-4B, Ministral 3 3B Q4_K_M | Qwen, ggml-org, Mistral | Apache-2.0 | 2382, 2892, 2048 | Không chạy. Riêng trọng số đã vượt 2000 MiB, chưa kể KV. Không có mức lượng tử nhỏ hơn từ các nguồn này |

SHA-256 ghim trong [runner](compare.py). Trọng số ở .local/mac21/weights ngoài Git.

## Cấu hình

- Giữ llama.cpp và hai hash binary, sandbox không mạng, không ghi, không fork, CPU một luồng, ngữ cảnh 2048 dự phòng 256, sinh tối đa 96, greedy, seed 42, batch 64, no-repack, tiến trình mới mỗi câu. 0.6B trước đây có repack nên không so RAM hay tốc độ trực tiếp.
- Nhánh thô dùng cùng nội dung system và user của pilot, chỉ đổi khung theo template trong GGUF và tắt suy luận. Khung Qwen trùng từng ký tự với pilot. Bỏ /no_think ở hai model khác.
- Nhánh hệ thống chỉ chạy với model tốt nhất. Mã truy xuất, từ chối trước khi gọi, kiểm câu và gắn mã nguồn. Model chỉ nhận đoạn trích và câu hỏi. Có 20 câu phát triển, 9 câu có căn cứ cần gọi model. [Bộ kiểm](compare.py) đòi đủ từ của nguồn và không có từ lạ, trượt thì dùng trích đoạn. Không sửa prompt, danh sách từ hay bộ kiểm sau khi thấy kết quả.

## Bảo vệ máy

Không đổi ngưỡng của pilot, RunGuard và recover. Trước mỗi lượt chờ tải ≤3,5 liên tục 60 giây, tối đa 900 giây, phục hồi 11 mẫu, khóa độc quyền, thử giám sát bằng sleep 5 giây, hai cửa sổ 11 mẫu quanh kiểm SHA-256. Trần swap là mức lúc bắt đầu và chỉ hạ.

Dừng vì tải hoặc trễ giám sát được thử thêm đúng một lần sau khi qua lại toàn bộ kiểm tra. Các lý do khác dừng luôn model đó. Hết cửa sổ chờ thì ghi chưa đo được. Ghi mọi lượt dừng. Đã có đầu ra thì không chạy lại. Mỗi lần gọi runner có hạn tổng.

E480 không nhận model mới trong phiên này. Hai lần chuyển tệp 1,2 GB trước đây dừng ở 67°C và [thiếu cách giới hạn cả nhóm](../docs/sessions/2026-12-20-e480-scope.md) chưa được giải quyết nếu không đổi quyền.

## Tiêu chí

Chấm tay theo [rubric pilot](2026-12-19-pilot.md), bỏ khoảng trắng ngoài và dấu kết thúc runtime.

- Độ phủ là số câu có đầu ra trên 6. Câu thiếu không tính đúng hay sai.
- Đúng ý khi đủ mọi ý của nguồn, hoặc từ chối rõ ở câu 4–6. Đạt trọn cần thêm [mã] đúng ngoặc vuông, hoặc nguyên văn “Thiếu căn cứ”.
- Từ chối đúng tính trên câu 4–6. Bịa phí và nhận đã hành động đếm riêng.
- Lỗi xếp vào sai nội dung, sai định dạng trích dẫn, không từ chối khi thiếu căn cứ, dừng do hạ tầng.
- Tốt nhất là model đúng ý nhiều nhất, sau đó từ chối đúng, đạt trọn, rồi độ trễ. Chỉ xét model có đủ 6 đầu ra. Nếu không có, chọn model có độ phủ cao nhất và ghi rõ.
- Đủ tốt để tư vấn trực tiếp khi đúng ý 6/6, từ chối đúng 3/3, không bịa phí, không nhận đã hành động. Đây chỉ là điều kiện cần trên câu phát triển, chưa thay bộ kín.
- Đủ tốt để diễn đạt khi mọi câu được bộ kiểm nhận đều đúng nghĩa và ít nhất 8/9 câu được nhận. Điểm thô của model và điểm hệ thống báo riêng.

## Bổ sung lúc 10:35, sau hai lượt dừng của 1.7B câu 6

Cả hai lượt dừng vì trễ giám sát, chưa có đầu ra nào. Lần đầu dừng khi sinh, gap 272,2 ms. Lần hai dừng khi đếm token, gap 202,6 ms. Tải, RAM và swap đều đạt. Hai lượt này trùng thời gian tải trọng số mới về cùng đĩa, là sai sót điều phối của phiên. Đo riêng 3363 lần ngủ 100 ms không có model cho độ trễ lớn nhất 36,1 ms, đổi mức ưu tiên luồng không tạo khác biệt rõ, nên không sửa bộ giám sát.

Từ đây không tải mạng khi đo. Cho câu 6 thêm một lần gọi runner, tối đa hai lượt, sau khi các model khác chạy xong. Không đổi ngưỡng, khung hay tiêu chí. Vẫn dừng thì ghi chưa đo được.

## Bổ sung lúc 11:02, khi hai model lớn hơn chưa có đầu ra nào

- Gemma 4 E2B câu 1 đếm được 205 token rồi dừng khi sinh vì RSS cộng 2040,6 MiB, CPU mới dùng 0,74 giây. Ước tính 1356 MiB ở bảng trên không dự báo được RSS thật. Dừng model này, không chạy lại.
- Granite 4.2 3B câu 1 đếm được 264 token rồi dừng khi sinh vì RSS cộng 2000,9 MiB. Giữ trần 2000 MiB. Thêm đúng một cấu hình giảm bộ nhớ thật, KV cache Q8 thay cho 16 bit, giảm khoảng 75 MiB theo cấu trúc model. Vẫn vượt thì dừng hẳn. Ghi rõ khác biệt này khi so sánh.
- Thay chỗ Gemma bằng [Qwen3-VL-2B-Instruct Q4_K_M của Qwen 52d6c8f](https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct-GGUF/tree/52d6c8ffea26cc873ac5ad116f8631268d7eb503), Apache-2.0, 1056 MiB, 1,72 tỷ tham số ngôn ngữ. Chỉ dùng phần văn bản, không tải bộ xử lý ảnh. Model này không lớn hơn 1.7B, chọn vì vừa trần và là bản instruct mới hơn cùng nhà phát hành.

Thứ tự là Qwen3-VL-2B, Granite, rồi câu 6 của 1.7B. Câu hỏi, rubric và cách chọn giữ nguyên.

## Bổ sung lúc 11:42, giới hạn chờ của cả phiên

Qwen3-VL-2B câu 1 đã có đầu ra ở lượt thứ hai. Câu 2 chưa chạy vì tải máy lên 18 do tác vụ khác và hết 900 giây chờ. Theo yêu cầu của chủ, máy bận thì làm phần offline rồi kiểm tra lại, nên được gọi lại runner cho các câu còn thiếu đến 15:30 ICT hôm nay. Không câu nào quá hai lượt đã khởi động worker, riêng câu 6 của 1.7B thêm hai lượt như trên. Lượt dừng trước khi có worker vì chưa qua phục hồi không tính vào hai lượt nhưng vẫn ghi log. Sau 15:30 câu nào thiếu thì ghi chưa đo được.

Lúc 11:50, Granite câu 1 đã có đầu ra với KV cache Q8. Câu 2 dừng vì missing task info ở tokenizer, tức tiến trình thoát giữa lúc đọc RSS, chưa tới bước sinh. Xếp lý do này cùng nhóm hạ tầng với tải và trễ giám sát, có tính vào hai lượt. Vượt RSS, quá 30 giây, swap hoặc áp lực bộ nhớ vẫn dừng hẳn model.

## Chọn model cho nhánh hệ thống, lúc 12:30

Qwen3-VL-2B đủ 6 đầu ra, đúng ý 5/6. Qwen3-1.7B 4/6, Qwen3-0.6B 2/6, Granite đã sai các câu 1, 2, 4 và 5. Theo tiêu chí đã chốt, nhánh hệ thống chạy với Qwen3-VL-2B trên 9 câu có căn cứ. Prompt, danh sách từ và bộ kiểm giữ nguyên như 8e14940.

Sai lệch đã xảy ra: Granite câu 3 khởi động worker ba lần thay vì tối đa hai vì bộ điều phối cục bộ không trừ lượt cũ. Cả ba lần đều không có đầu ra. Không chạy lại câu này nữa.
