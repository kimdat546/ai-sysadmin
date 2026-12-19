# SYS-013/014 · Mac Qwen3-1.7B · 20/12/2026 ICT

Từ feat/e480-pilot 5b9924e, [quyền 00:26](../../MEMORY.md), [runbook](../../evaluations/2026-12-19-pilot.md), [lượt trước](2026-12-20-mac17.md) và [rà giám sát](2026-12-20-mac-wait.md). Infrastructure cục bộ 9c1f762 chỉ đọc, PROJECT_STATE, inventory servers, compute, security và costs. Không truy cập remote, SSH, E480, mạng, dịch vụ live, GPU hay đề kín. USD 0 phát sinh, điện và phí cố định chưa phân bổ.

Rà [runner](../../evaluations/pilot.py) nguyên trạng. CPython 3.13.14 với -B -W error -m pytest -q -p no:cacheprovider tests/test_pilot.py tests/test_cpu.py tests/test_retrieval.py đạt 139/139 offline. Trước chờ không còn worker, tải 3,029, RAM khả dụng 10209 MiB, pressure 1, swap 2648,9375 MiB bằng lần trước.

## Dừng trong khi chờ

Wrapper ngoài Git theo ca Mac trước, tối đa 900 s để có 11 mẫu liên tiếp không vượt mốc tải đầu. Bổ sung kiểm tra worker, thời lượng cửa sổ và giữ tải dưới 6, RAM ≥4096 MiB cả khi chạy. Không nới guard gốc.

03:26:25–03:27:30, mẫu 65 sau 64,391 s có tải 5,008789 ≥ 2,868652 + 2. Guard tải dừng dù vẫn dưới 6. RAM thấp nhất 8563 MiB, pressure 1, swap không đổi. Chưa rõ nguyên nhân tăng tải. Log .local/pilot/retry17.bNWz19KT/raw.log có SHA-256 0e6ced6bae47f6466b7a192063ca6e6554a73c694f2ec9e66684c6338651397f.

Chưa vào main, chưa lấy khóa chạy, chưa mở hai cửa sổ bao quanh SHA-256 model và hai binary. Không khởi tạo worker. gap_ms, wait_ms, after_wait_ms, io_ms và probe_ms đều chưa có dữ liệu. Không chạy câu nào, 0/6 có đầu ra, số đạt chưa xác định. Không thử lại trong phiên. SYS-013/014 còn mở. Lần sau phải kiểm tra lại từ đầu với đầy đủ khóa, cửa sổ, băm và guard.

## Phục hồi độc lập

03:27:37 kiểm tra khóa lấy được rồi nhả ngay, không còn worker. Tải còn cao và có lúc trên 6. Đến 03:29:15–03:29:25 đủ 11 mẫu liên tiếp dưới ngưỡng dừng 4,868652, tải 4,610–4,808, RAM ≥9964 MiB, pressure 1, swap giữ nguyên. Kiểm tra tiến trình lần cuối không còn worker. Tải vẫn trên mốc đầu chờ.
