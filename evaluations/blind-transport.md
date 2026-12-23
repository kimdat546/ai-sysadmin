# Runner kín: vận chuyển và ranh giới chấm

**Chưa mở bộ kín.** PR này không chạy benchmark, không đánh giá chất lượng model và không thay thế rà ngữ nghĩa độc lập gắn với SHA-256 của lock. Chỉ dùng dữ liệu giả/công khai. Giữ [giao thức 12 câu](2026-12-20-blind.md), các bước chờ và phục hồi độc lập của [mac16](../docs/sessions/2026-12-20-mac16.md) và mọi gate của chủ.

### Một lệnh kiểm trên Mac, chỉ chuỗi công khai

Từ gốc checkout với Python 3.12.13, hai binary đã ghim, weights tương ứng và `pilot.lock` có sẵn. Chỉ chạy khi chủ đã thực hiện gate trước probe. Đặt `RECOVERED_SWAP_MIB` thành trần swap **vừa được xác nhận bằng hậu kiểm độc lập**, không lấy giá trị tùy ý. Lệnh không nhận đường dẫn đề, không mở lock/nhãn của bộ kín:

```sh
python -B -W error -m evaluations.transport_tokens --model 0.6B --model-sha256 9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031 --recovered-swap-mib "${RECOVERED_SWAP_MIB:?cần trần swap đã xác minh}"
```

Probe giữ khóa pilot, dùng hai nền quanh bước băm binary và GGUF, và monitor Mac cũ. Mỗi binary nhận một pipe mới đã ghi đủ UTF-8 và đóng đầu ghi. Tokenizer dùng `--stdin --ids`; completion dùng `--binary-file /dev/fd/0`, chỉ được thêm quyền đọc literal descriptor đó trong Seatbelt. Riêng completion có thêm quyền đọc dữ liệu trên đúng thư mục `ggml/libexec` đã resolve để liệt kê tên backend; không dùng `subpath`, không thêm tệp .so nào. Tokenizer không có quyền liệt kê đó. Không đưa frame vào argv, env, tệp hay log. Kiểm biên nhận số byte của parser completion. **Chỉ với frame công khai cố định**, bắt trace `--verbose-prompt` trong RAM, đọc chính danh sách token đầu vào của completion (`-n 0`, chưa sinh token) và so với tokenizer **theo thứ tự**. Thiếu/dở trace, khác số lượng hay một ID cũng dừng; không ghi stderr, token hay prompt. Thành công in `public_probe=matched`, số token và `generated=0`. Không coi exit 0 hoặc đếm bằng nhau là đủ. Chạy bước hậu kiểm độc lập sau probe.

### Điều phối đã duyệt, không phải lệnh khởi chạy đề thật

Wrapper nội bộ có thể gọi `locked_run(recovered_swap, reviewed_lock_digest, model=..., model_sha256=...)`. Digest lock là **32 byte tin cậy do bên gọi truyền**, digest model là chuỗi hex khớp pin trong `pilot.MODELS`; không tự tính digest từ bộ đề rồi tự tin nó. Có thể chọn 0.6B hoặc 1.7B đã ghim, không thay đổi phê duyệt độc lập cho từng model. Không có CLI chạy/chấm đề kín hoặc lệnh chạy tiếp thư mục dở.

1. Trong khóa pilot độc quyền: từ chối ngay nếu đã có `attempt-v1`, kể cả thư mục rỗng hoặc dở. Chưa tạo thư mục mới trong khi kiểm các điều kiện. Preflight trong interpreter riêng đọc lock, câu hỏi và *mã họ*, không đọc nhãn; giữ kiểm schema, số lượng, chống trùng và quét mã họ. Tiến trình sinh xác minh lại cùng digest lock, chỉ nạp thành viên questions đã khớp hash. Hai nền và băm model/binary giữ nguyên. Probe công khai phải đạt với chính các pin trước khi cấp lượt. Lỗi preflight, nền/guard, digest hoặc đối chiếu token (kể cả trace cụt) dừng mà chưa dùng lượt kín.
2. Ngay trước khi có thể đưa **frame kín đầu tiên cho tokenizer**, tạo độc quyền `attempt-v1` (mkdir, mode 0700) và fsync thư mục cha, vẫn dưới cùng khóa. Từ đây lượt đã dùng, dù tokenizer đầu tiên lỗi, chưa gọi completion hay chưa ghi đầu ra. Với đề kín, **không** bật verbose. Đếm từng frame thật, giữ giới hạn 2048 − 256, dùng chính chuỗi đã đếm cho completion qua pipe mới. Probe chứng minh trên chuỗi kiểm, không tuyên bố đã quan sát vector ID của từng mẫu kín trên Mac. Không nhận text, cờ bổ sung hoặc đường dẫn model từ đề.
3. Kết quả riêng (không ghi frame) dùng tệp tạo độc quyền; ghi batch rồi SHA-256 seal, fsync. Scorer là tiến trình **spawn** mới, nhận digest lock và digest batch trong bộ nhớ từ lượt sinh. Trước khi mở nhãn: kiểm lại lock, seal và batch, đủ đúng 12 ID, ghi dấu chấm độc quyền. Score theo hàm cũ; JSON hỏng vẫn nằm trong mẫu số 12, không có dự đoán thì không chấm. Chỉ kết quả tổng hợp trở về tiến trình chính; giữ đúng chính sách đọc/sao lưu thư mục riêng hiện có.
4. Mọi lỗi đều chặn lần gọi hiện tại; trước khi tạo thư mục, không tự thử lại, chỉ xét lượt được chủ duyệt sau này. Sau khi tạo thư mục thì không chạy lại/xóa/thay nó, kể cả seal đã ghi nhưng scorer chưa xong. Digest và tiến trình riêng chống đọc nhầm, không phải chữ ký hoặc biên bảo vệ trước chủ tài khoản sửa cả mã/ảnh đĩa. Mã Python điều phối là TCB, không nạp plugin không tin cậy.

### Đối chứng Linux công khai (không phải Seatbelt)

Linux x86_64, binary CPU từ [release llama.cpp b13545](https://github.com/ggml-org/llama.cpp/releases/tag/b13545) (`1.2.0-dev / 681ace6c6`); [GGUF stories260K](https://huggingface.co/ggml-org/models/blob/main/tinyllamas/stories260K.gguf), **không phải Qwen**. Đối chiếu SHA-256 của archive với GitHub Release và model với LFS trước khi chạy; không cài hệ thống.

| Nội dung | SHA-256 |
|---|---|
| Archive Ubuntu x64 | `935083c06fa450ea4dde07cc62153e34e41b20610859e56f310135be80f7a9a9` |
| llama-tokenize | `257ddde9b3c34ea32904e1246e5f25f4055fc88cb007c142a8c7ea3cedfc4987` |
| llama-completion | `3b6bb9bc57d086af53a81d1a54bd1c1adc63b72a4cdc70811b2f5cf2c3d88a8a` |
| stories260K.gguf | `270cba1bd5109f42d03350f60406024560464db173c0e387d91f0426d3bd256d` |

Cùng TEXT công khai 634 byte (dấu tổ hợp, emoji, khoảng trắng và hai newline cuối). Tokenizer nhận `--binary-file` cũng báo đủ byte nhưng chỉ trả 1 ID: **không dùng** đường đó cho tokenizer. Qua `--stdin` trả 527 ID, trùng đủ với 527 ID thật của completion qua FD ở cả `-n 0` và đối chứng `-n 1`. SHA-256 mảng ID JSON compact: `19dad8cf45b80b0ad37d5e5cb4dd65e2b2ad3b75c6c549ab737229ce2d080b1d`. Một số lần chạy Linux trả trace cụt; parser chặn thay vì đoán các ID còn thiếu. Các lượt Linux là đối chứng độc lập bằng fixture công khai, **không** cho phép thử lại một lượt kín. QA của chủ trên Mac: ở `0a6b663`, probe của runner bị chặn, chưa tạo lượt kín. Đối chứng ngoài monitor của chủ cho 146/146 ID ở cả hai model khi thêm đúng quyền liệt kê thư mục. Trong bản sửa đã được chủ kiểm lại ở phần dưới, nếu task info của con vừa mất thì đợi xác nhận thoát tối đa 50 ms, vẫn kiểm trễ và mã thoát; không miễn lỗi RSS của cha hoặc ngưỡng tài nguyên.


### QA Mac do chủ repo chạy (probe công khai)

Tại `0c235eb`, toàn bộ test với `-W error`: **1.078 pass, 30 skip, 0 fail**. Probe chính thức 0.6B khớp 146 token; 6 lượt lặp cũng khớp, không thấy lại `missing task info`. Probe chính thức 1.7B bị chặn; cả 6 lượt lặp dừng ở completion vì RSS đỉnh 2.139–2.245 MiB, vượt trần 2.000 MiB.

Chủ thử thêm `--no-repack` vào cờ completion: 0.6B khớp 6/6, 1.7B khớp 6/6. Vì vậy cả probe và lượt sinh kín dùng đúng một `--no-repack` trên completion của **mọi model**; tokenizer không có cờ này. Không đổi giới hạn RSS, tải hay thời gian. Lượt kín 0.6B dùng no-repack nên **không so trực tiếp tốc độ hoặc RAM** với số đo 0.6B ngày 20/12 có repack. Đây là bằng chứng của probe công khai, không phải kết quả chấm đề kín.
