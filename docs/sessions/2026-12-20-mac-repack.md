# SYS-013/014 · Mac CPU · Rà nạp trọng số offline ngày 20/12/2026 ICT

Từ feat/e480-pilot 56783c8. Đọc Infrastructure cục bộ 9c1f762. Codex CLI 0.178.0 ghi mặc định gpt-6.2-sol, chưa xác nhận Astra. Không dùng mạng, mở GGUF, chạy model hay benchmark. Không đụng đề kín, SSH, E480 hay GPU. Phát sinh 0 USD, điện và phí cố định chưa phân bổ.

## Quan sát

Khớp SHA-256 wrapper và ba log [split](2026-12-20-mac512-floor.md), ba log [task](2026-12-20-mac-task.md), hai executable trong [runner](../../evaluations/pilot.py). Hash GGUF theo lần chạy cũ. Tính lại tổng byte chia 2²⁰ từ split/raw.log, khớp peak cả hai pha. Tokenizer 35 mẫu trong 4028,448 ms từ mẫu đầu tới cuối, Python 35,828125 MiB cố định, con từ 0,671875 tới đỉnh 90,34375 MiB. Hai worker nối tiếp.

Completion 47 mẫu. Thời gian monotonic từ mẫu RSS đầu completion. Mốc stderr là lúc wrapper đọc xong từng khối trước phép đo, có thể trễ so với sự kiện.

| Mẫu | ms | Python MiB | Worker MiB | Tổng MiB | stderr đã đọc |
|---|---:|---:|---:|---:|---|
| 1 | 0 | 35,828125 | 0,65625 | 36,484375 | |
| 42 | 4492,887 | 35,84375 | 71,484375 | 107,328125 | |
| 43 | 4593,427 | 35,84375 | 85,59375 | 121,4375 | init và thông báo nạp ở 4593,404 ms |
| 44 | 4700,483 | 35,84375 | 112,125 | 147,96875 | cảnh báo loại token ở 4700,455 ms |
| 45 | 4805,897 | 35,84375 | 1601,40625 | 1637,25 | |
| 46 | 4915,578 | 35,84375 | 1954,640625 | 1990,484375 | |
| 47 | 5015,823 | 35,84375 | 2277,515625 | 2313,359375 | dừng RSS trước stdout |

Bước lớn nhất ở 44→45 tăng 1489,28125 MiB trong 105,414 ms, toàn bộ ở worker. Từ 46→47 tăng 322,875 MiB trong 100,245 ms. Mẫu dừng vượt 313,359375 MiB. Không nội suy thời điểm vượt hay đỉnh thật. Đọc cha rồi con, có thể trùng trang chung, bỏ sót đỉnh giữa mẫu và trong thu hồi. Khoảng RSS tối đa completion 140,051 ms và tokenizer 177,225 ms. Guard trễ 200 ms không đảm bảo trần cứng, kể cả khi đúng nhịp 100 ms. Nếu cần bảo đảm tuyệt đối thì chưa đủ điều kiện chạy. Giữ nguyên cách cộng và mọi guard.

## Bằng chứng build và giới hạn

[Runbook](../../evaluations/2026-12-19-pilot.md) ghi build 12359, receipt khớp b1b770d90d94cad9e9ea5b993bdbc383a522fb28. Help completion lưu tại .local/pilot/completion (SHA-256 76dc39652c754730e4f050211d9c85f6e62d549d5b556cf1d69796b8911a1c70) ghi repack mặc định bật, có --no-repack, load-mode auto ưu tiên mmap nếu thiết bị hỗ trợ. Kiểm tĩnh tại máy ngày rà soát.

- /opt/homebrew/opt/llama.cpp/lib/libllama-common.dylib chứa cả hai cờ repack. /opt/homebrew/opt/llama.cpp/include/llama.h mô tả use_extra_bufts dùng cho repack. /opt/homebrew/opt/llama.cpp/lib/libllama.dylib có thông báo mmap, nạp toàn tensor vào RAM và kích thước buffer.
- Homebrew dùng ggml hệ thống. /opt/homebrew/opt/ggml/libexec/libggml-cpu-apple_m4.so (SHA-256 eb91d25c50fbee95570dfb9990fa61e7012bb7b934f241b5ec82ee2e17858d27) có CPU_REPACK, tensor_traits cho block_q4_K và block_q6_K. Hash executable không ghim thư viện động. Chưa biết backend thực được chọn và tensor nào đủ điều kiện trong lượt cũ.

Giả thuyết với Q4_K_M 1.282.439.584 byte là trang nguồn mmap sau khi chạm cùng resident với vùng đích đổi bố trí hoặc bản sao tạm. Tắt repack có thể tránh vùng đích nếu đường đó được dùng, cũng có thể không giảm RSS và làm chậm CPU. Ánh xạ không đồng nghĩa toàn tệp resident. Chưa có bản đồ vùng nhớ, kích thước hoặc vòng đời buffer. Không xác định được mốc kết thúc nạp, KV đã cấp hay chưa, compute hay lượng tiết kiệm từ stderr. Không quy chênh lệch với [lượt 2048](2026-12-20-mac-rss.md) cho context, không trừ KV hay đổi mmap.

## Quyết định

Thêm --diagnostic-no-repack mặc định tắt, chỉ hợp lệ cùng --diagnostic-512 cho 1.7B câu 1. Chỉ completion nhận --no-repack. Ghi ý định ở header và dòng câu, loại 512 khỏi chấm. Wrapper cũ không tự bật. Nếu sau này được phép kiểm giả thuyết, giữ wrapper với phục hồi, khóa, hai nền, băm và guard như split. Cần đối chiếu buffer thực dùng và RSS từng mẫu cùng pha, dừng khi lỗi, không tự thử lại. Chưa chứng minh giảm RAM hoặc an toàn dưới ngưỡng.

Ưu tiên [0.6B Q8_0](../../evaluations/2026-12-20-local.md) cho các câu còn thiếu khi đủ điều kiện ở phiên khác. Đã có đầu ra Mac câu 1 với đỉnh mẫu 1597,19 MiB nhưng sai định dạng nguồn, từng dừng vì tải. 1.7B chuẩn 2048 vẫn 0/6. SYS-013/014 còn mở.

170/170 test mỗi Python 3.11.15, 3.12.13, 3.13.14 với -B -W error -m pytest -q -p no:cacheprovider cho pilot, mac_guard, cpu và retrieval. Fixture kiểm argv qua Popen giả, mặc định, từ chối sai phạm vi, lỗi cờ không fallback, RSS 36 + 1964 MiB dừng, kill/wait và đóng pipe.
