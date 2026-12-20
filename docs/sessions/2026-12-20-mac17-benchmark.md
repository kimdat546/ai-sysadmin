# SYS-013/014 · Mac 20/12/2026 ICT

feat/e480-pilot từ ae23162, Infrastructure local 9c1f762. Offline, USD 0 mới, điện và phí cố định chưa phân bổ. CLI local ghi gpt-6.2-sol, chưa xác nhận Astra, giữ nguyên. Không kiểm remote.

Khớp 5 SHA-256 [mac15](2026-12-20-mac15.md) và 4 [mac16](2026-12-20-mac16.md). Sự cố tải mac15 đã phục hồi. Lỗi mac16 thuộc wrapper thử đường nhập giả sau hai tokenizer exit 0, trước completion, chưa xác định bước cụ thể. Benchmark công khai độc lập.

## Qwen3-1.7B Q4_K_M

Chỉ raw.log q1–2 mac15 và q2–6 mac17. answered_indices với benchmark=True, model="Qwen3-1.7B" từ {1} thành {1,2,3,4,5}. Fixture riêng kiểm loại sai hash, model, context, cờ và stop. Không chạy lại 1. Giữ [pilot](../../evaluations/2026-12-19-pilot.md), 2048 dự phòng 256, sinh 96, greedy seed 42, batch/ubatch 64, CPU một luồng sandbox offline, --benchmark-no-repack chỉ completion nhận --no-repack.

Thô 5/6 có đầu ra, đúng ý 3/5, trọn 0/5. Câu 1–3 đủ ý nhưng thiếu ngoặc vuông quanh hd-01, hd-05, hd-01. Câu 4 nhận ra xung đột nhưng vẫn trả cả hai thời hạn, không từ chối. Câu 5 dùng hd-02 quá hạn. Cả hai cần “Thiếu căn cứ”. Chưa chấm câu 6 về giá và hành động.

Từng câu riêng, chờ ≤3,5 liên tục ≥60 s trong 900 s, probe sleep gap RSS ≤111 ms. Phục hồi trước độc lập 11 mẫu ≥10 s từ tải 2,5390625 và swap 982,8125 MiB theo mac16. Chỉ chuyển trần swap. Khóa xuyên hai nền mới 11 mẫu ≥10 s quanh SHA-256 hai binary và GGUF khớp đến hết lượt. Mốc tải chỉ hạ dưới khóa. Giữ guard mac16, chu kỳ 100 ms, dừng gap vòng hoặc RSS >200 ms. Trong lượt RAM ≥9530 MiB, pressure 1, swap 982,8125 MiB.

| Câu | Token | Tokenizer ms | Completion ms | RSS đỉnh cộng MiB | Hậu kiểm 11 mẫu cuối (s) |
|---|---|---|---|---|---|
| 2 | 211 | 4688 | 9085 | 1675,38 | 10,073 |
| 3 | 222 | 4402 | 10031 | 1673,30 | 10,076 |
| 4 | 282 | 4412 | 12148 | 1677,34 | 10,088 |
| 5 | 221 | 4503 | 11097 | 1676,78 | 10,053 |
| 6 | 157 | 4861 | 3430 | 121,23 | 10,046 |

Câu 6 tải từ mốc 2,55126953125 tới 4,6572265625, tăng 2,10595703125. Chưa rõ tác nhân. Tokenizer exit 0, completion bị dừng trước stdout, exit -9. Dừng mọi model, không thử lại. Đã tính lại đỉnh, kiểm wait, đóng pipe và hết con. Tiến trình riêng kiểm PID biến mất, lấy lại khóa từng mẫu. Câu 6 cần 83 mẫu, 11 cuối đạt dưới 4,55126953125. Rà sự cố trước phiên sau, dùng tải 4,22119140625 và trần swap 461,5625 MiB cho phục hồi độc lập, chỉ chuyển trần swap vào lượt mới. Chỉ còn câu 6.

## Đường nhập giả

Đã rà staged.py mac16. b2e015e thêm trạng thái lỗi worker và kiểm JSON/ID từng đường, lỗi completion. Bản local mac17 tách thêm chuẩn bị và chạy. Fixture giả qua pipe, so danh sách số nguyên trong RAM, thử sai schema và lệch ID, kiểm thu hồi và log trạng thái. Python 3.13.14 -B -W error -m pytest -q -p no:cacheprovider đạt 656/656. Hoãn probe 0.6B vì benchmark chưa hoàn tất. Không suy ra nguyên nhân newline. Hai tokenizer khớp và completion exit 0 cũng chưa chứng minh ID thực của completion. Giữ đóng đường nhập kín. Không truy cập đề, nhãn, lock thật hay liên hệ ai. Chủ chưa chọn người rà.

## SHA-256 riêng trong .local/mac17

    87812094299f6418a7e82defdd2f4dd060e61e3e2ba7bebfe3f949a7076f63bb  once.py
    a908b5906fdd28f370fec4039d3969591d46f5155ddfcc0ad3acf52a16260548  staged.py
    bb7a2e19a93083e5889a439bc1ec97781b6531d0b18519911a25ceb46f8e1a1a  q2/raw.log
    7b5175fcdd8057c3f22e019b337d64ba26c85a6301ee8ad86bd7a6d2b7375e4a  q3/raw.log
    ae5e29a1319255f2df12e26928d9044c774c084cc709dfe6e7e783f00fde76ef  q4/raw.log
    e0c43d035b020d4f4c29648f43aa5215d51952d2f3b459d31a40ede948dffb89  q5/raw.log
    a0b379e3fb6e66f4d3a13261c1737f8b5471537842a3034814eb2c96eca187c9  q6/raw.log
    08e7fedf86e3c93bfee09da55860fd1a1271925da9ebbbd2e534563a28ab0f85  q2/post.log
    81ba2b7db4baab91e6045b1f8c1b36b5dee7731a80ee5279ce179a7298b70874  q3/post.log
    99d9811ff89c00cbeebb7de479867a7b1fa4ea8004d1c79feab789aa7721ef03  q4/post.log
    2f348146c88f9ef41ba34e142042fa8440e3a942986adf331373c7f3e3fae3ac  q5/post.log
    564d2c60893abcbacf6308497bd6d559ce79c2b8dc6444a8d711e6bbd9e3ebdc  q6/post.log
