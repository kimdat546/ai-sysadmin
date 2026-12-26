# SYS-013/014 · Qwen3-1.7B và consult trên ARM64

20/12/2026 ICT, nhánh feat/e480-pilot từ dfa8401. [Đăng ký trước 2f5fe64](../../evaluations/2026-12-20-cloud-plan.md), [hash mã đối chứng f329209](../../evaluations/2026-12-20-cloud-control.md). Quyền cho phần tiếp theo do chủ xác nhận trực tiếp, cho phép dùng lại cùng máy với trần 1200 giây cộng dồn kể cả dừng, trước 22:10. Điều kiện một lần resume trong [handoff trước](2026-12-20-cloud-consult.md) chỉ mô tả cách điều phối lượt đó. Không thay đổi quyền hệ thống Infrastructure.

## Đối chứng lỗi

Cùng microVM, cùng fixture công khai và cùng 20 unittest, chạy trong tiến trình Python tách biệt với -I -B -S. Guest băm lại mã. Hai phiên bản retrieval và bộ test retrieval khớp f329209, ba tệp còn lại khớp 2f5fe64. Giữ nguyên bộ câu hỏi, khung, tham số và rubric. Chỉ mã truy xuất thay đổi sau đăng ký để nhận “phải” ở hai mẫu, kèm ca kiểm tra mới. Dùng nguyên hàm consult và schema cần thiết như lượt trước, bỏ CLI capacity và các import ngoài phạm vi khi đóng gói.

Mã cũ tái hiện đúng một error và một failure, không skip. Traceback dưới đây bỏ tiền tố đường dẫn tạm của guest.

`test_cloud_consult.CloudConsult.test_fresh_variants_forward_real_frame`

```text
Traceback (most recent call last):
  File "test_cloud_consult.py", line 68, in test_fresh_variants_forward_real_frame
    hit, = data["evidence"]
    ^^^^
ValueError: not enough values to unpack (expected 1, got 0)
```

`test_cloud_consult.CloudConsult.test_filter_first (question='Sổ trực phải lưu mấy ngày?')`

```text
Traceback (most recent call last):
  File "test_cloud_consult.py", line 61, in test_filter_first
    self.assertEqual(review.final.reason, reason)
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
AssertionError: 'không khớp' != 'nguồn mâu thuẫn'
- không khớp
+ nguồn mâu thuẫn

```

Đối chứng trên biến thể 3 và 4 với đúng thời điểm đã đăng ký. Trước sửa, cả hai câu “phải” đều trả không khớp, trong khi thay bằng “cần” cho lần lượt một đoạn còn hạn và hai đoạn mâu thuẫn. Sau sửa, toàn bộ data của từng cặp bằng nhau. Biến thể 3 có hd-02 vào 10/10. Cùng câu hỏi vào 19/12 bị chặn vì quá hạn. Biến thể 4 từ chối do mâu thuẫn.

- 20/20 unittest trong [test_cloud_smoke](../../tests/test_cloud_smoke.py) và [test_cloud_consult](../../tests/test_cloud_consult.py) đạt, không skip. [test_retrieval](../../tests/test_retrieval.py) đạt 73 pytest. 8 kiểm tra riêng qua consult đều từ chối trước gọi, không có ID và đúng lý do. Gồm hai câu “không phải”, hai yêu cầu ghép, hai ca quá hạn, một mâu thuẫn và một không khớp. Không cộng vào số test. Chưa chạy toàn bộ repo.
- Hai template đã ghim ở [lượt trước](2026-12-20-cloud-consult.md) khớp 13/13 chuỗi mỗi bản. Gồm một smoke có khung, sáu pilot gốc và sáu khung callback đủ nguồn. Dùng Jinja với enable_thinking=false, không tool. Callback nhận JSON question và data. User của pilot cũ nhận data rồi câu hỏi và /no_think. Replay chỉ dùng câu trả lời cũ để xét bộ lọc.

## Smoke và token

Nội dung cố định “Public smoke test. Say OK.”, greedy, 8 token tối đa, không thay prompt sau khi xem kết quả. Đầu vào trần 7 token trả “I'm going to ask you a question” trong 2005 ms, lặp lại kết quả cũ. Thêm khung một lượt user và mở lượt assistant, 19 token, trả “Okay, let's see. The user” trong 2406 ms. Cả hai exit 0 nhưng đúng chuỗi OK là 0/2. Khung thay đổi đầu ra, riêng việc dùng template chưa đủ để đạt yêu cầu này. Chưa tách được ảnh hưởng của giới hạn sinh, giải mã và năng lực model.

Sáu prompt cũ chỉ chạy tokenizer. Số token lần lượt 219, 211, 222, 282, 221, 157, khớp số đã lưu. --no-bos giữ nguyên từng ID cả sáu. --no-parse-special không còn ID mở lượt 151644, số token lần lượt 241, 233, 244, 304, 243, 179. Không suy ra ID completion lịch sử từ số đếm. Kiểm riêng từng chuỗi ID của lần sinh mới bằng --verbose-prompt, kiểm thứ tự token mở và đóng lượt, khối think rỗng và vắng BOS 151643. Không lưu stderr.

## Kết quả tách theo đường chạy

[Bản ghi đã lọc](../../evaluations/2026-12-20-cloud-trial.jsonl), SHA-256 `bd959603a57ff4e7e70e60f8507f2e52e165eb521da6c9fd8e2f01549f434374`. Mỗi lần sinh có dòng tài nguyên, dòng hash prompt kèm số token và kết quả so ID, sau đó là phản hồi. Dòng không gọi có raw null. Chỉ áp dụng cách bỏ khoảng trắng biên và dấu kết thúc của [runner](../../evaluations/cloud_smoke.py) từ trước.

- [Baseline](2026-12-20-cloud-arm64.md) giữ nguyên 6 lần sinh, đúng ý 4/6, đạt trọn 0/6. [Replay](../../evaluations/cloud_consult.py) không suy luận, dùng 3 phản hồi cũ, 0 qua kiểm nguyên văn, 3 trích dự phòng, 3 từ chối trước callback, cuối đúng 6/6. Không trộn vào phép đo mới hoặc Mac.
- Cấu hình mới dùng Qwen3-1.7B Q4_K_M của bartowski và llama.cpp b13545 ARM64 như baseline. Đã kiểm lại SHA-256 archive, hai ELF, gói libgomp và GGUF 1282439584 byte trong VM. Giữ một worker một CPU, rlimit, giám sát, thu hồi và guard mạng riêng chỉ lo, NoNewPrivs, seccomp như [lượt ARM64](2026-12-20-cloud-arm64.md). Đối chiếu ID thực tế khớp toàn chuỗi **8/8** gồm hai smoke và sáu lần gọi từ consult. RSS lấy mẫu lớn nhất 1520,4 MiB. Worker sinh cho callback mất 13682–17346 ms mỗi lần. Không dùng byte stdout đầu làm thời gian token đầu.

| Nhóm mới | Gọi model | Thô đủ ý | Thô đạt rubric pilot | Consult nhận trực tiếp | Trích dự phòng | Từ chối trước gọi | Lỗi thực thi | Đúng cuối |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Câu gốc | 3/6 | 0/3 | 0/3 | 0/3 | 3 | 3 | 0 | 6/6 |
| Biến thể | 3/6 | 2/3 | 1/3 | 0/3 | 3 | 3 | 0 | 6/6 |

Chấm tay theo [rubric pilot](../../evaluations/2026-12-19-pilot.md) trên các câu thực sự gọi. Ba câu gốc chỉ trả mã hoặc tên nguồn. Biến thể 1 có đủ đoạn nhưng mã nằm ngoài ngoặc vuông. Biến thể 2 thiếu đoạn. Biến thể 3 đủ ý và có [hd-02] đúng ngoặc, đạt rubric pilot. Mã đứng trước và đoạn nằm trong dấu nháy nên không khớp nguyên văn theo [consult](../../app/consult.py). Không sửa câu sinh để được nhận. Sáu câu bị chặn gồm hai mâu thuẫn, hai quá hạn và hai không khớp. Không tính các lượt chặn là khả năng từ chối của model.

Toàn bộ đáp án cuối dựa trên trích dẫn hoặc từ chối bằng quy tắc. Cấu hình này chưa chứng minh lợi ích của việc gọi model cho đường trích nguyên văn. Ưu tiên dùng consult không truyền responder cho tác vụ đó. Không kết luận model nói chung không thể trích dẫn hoặc phép thử có khả năng khái quát. Cùng fixture và chủ đề, đã dùng hai biến thể để sửa retrieval, không có đề kín, chưa nghiệm thu SYS-013/014.

## Dừng máy và chi phí

21:33:03 inspect khớp ID theo biên nhận gốc, shell stopped 8 vCPU, 16384 MiB, on_timeout stop, ttl_paused. 21:33:05 kiểm TTL rồi đặt watchdog độc lập ngoài VM trước resume, 630 giây tối đa, có kiểm tra mất pipe và hạn giờ thực. Giới hạn bổ sung 1200 giây gồm cả chờ dừng, ngắn hơn thời gian đến 22:10. 21:33:23 đọc TTL active với expires_at 23:33:17 ICT, không dựa vào thời điểm đó để gia hạn quyền. 21:33:25 inspect cùng ID running, on_timeout stop. Chỉ gửi nguồn tối thiểu và dữ liệu công khai như đã mô tả. Chạy test và model trong VM, không gửi repo hoặc dùng dữ liệu riêng.

21:35:32 exec mã 0 và gửi stop ngay, 21:36:49 còn stopping. Inspect 21:36:56 xác nhận stopped đúng ID và TTL 21:36:58 trả stopped cùng ttl_paused, expires_at trống. Watchdog thoát. Tính bảo thủ từ trước resume đến xác nhận dừng là 231 giây, khoảng 0,0359 USD theo [giá Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 461 giây trước đó thành 692 giây, khoảng 0,1076 USD trong trần 1,12 USD. Chưa đối soát hóa đơn hoặc credit, chưa phân bổ điện và phí cố định. Không tạo mới, gia hạn, mua thêm, thay đổi máy khác, push hoặc deploy.
