# SYS-013/014 · 20/12/2026 khoảng 19:42 ICT

Trên feat/e480-pilot từ fe6e7b8. Dừng trước create. Chủ dự án duyệt một shell Large TTL 2h stop, chỉ compute credit tối đa 1,12 USD. sbx 0.57.0 help khớp cờ, ls hai lần thấy ba máy cũ stopped. [Giá Docker](https://www.docker.com/pricing/) 0,56 USD/h. Chưa xác minh tài khoản, số dư, hạn dùng, chi tiêu đồng thời toàn tài khoản hay bảo đảm không phát sinh hóa đơn. Không dùng included. CLI thiếu mục số dư, thiếu cua-driver. Cần đối chiếu Usage & credits cùng tài khoản và xác nhận mức trừ cả kỳ kể cả làm tròn trước khi tạo.

[Infrastructure](https://github.com/kimdat546/infrastructure/tree/1f8d2a31c041dda4485206cd114a1bee893ea35c) còn tắt development_builder, profile 3600 s delete khác yêu cầu. Dự toán nội bộ 560016 microUSD/giờ nhân đôi vượt trần 32 microUSD, không phải giá thanh toán đã xác minh. Chưa thay đổi policy.

## Bằng chứng offline

[Qwen chính thức](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/tree/90862c4b9d2787eaed51d12237eafdfe7c5f6077) chỉ có Q8_0. Q4_K_M pilot của bartowski không đạt yêu cầu nguồn lần này. Chờ bản chính thức có digest hoặc phương án lượng tử hóa được duyệt.

[llama.cpp b13545](https://github.com/ggml-org/llama.cpp/releases/tag/b13545) đã đối chiếu SHA-256 archive Ubuntu CPU với GitHub Releases API rồi kiểm ELF và tính SHA-256 llama-completion trong archive. Theo thứ tự archive và executable

    arm64
    1ae88b7b1ef45ac8ef18ace50abafff9e8a297ff39b5b4cc7c805617fa89e415
    aa5666db4c6d913a4394a1451c632aa77cfa19df773189bc6935872fba07d1aa
    x64
    935083c06fa450ea4dde07cc62153e34e41b20610859e56f310135be80f7a9a9
    3b6bb9bc57d086af53a81d1a54bd1c1adc63b72a4cdc70811b2f5cf2c3d88a8a

verify_file đạt với cả hai binary thật. 133 pytest đạt trong test_docker_smoke, test_pilot, test_consult. Chưa chạy binary, kiểm thư viện động, cgroup hay cách ly mạng trên Linux. Không dùng runner mount Mac cho cloud. Chưa có điểm cloud, giữ nguyên Mac.

## Kiểm tra lại lúc 19:49 ICT qua Chrome

Đối chiếu ba tên máy trong giao diện Docker Sandboxes với sbx --cloud ls --json, khớp cả ba, đều stopped theo CLI. CLI không trả định danh tài khoản trong danh sách này. Billing của gói legacy hiển thị số dư compute còn lại cao hơn mức cần dùng tại thời điểm đọc. Không lưu số dư hay thông tin tài khoản vào repo công khai. Không thấy bảng phân bổ và hạn dùng compute kể cả khi cuộn hết trang. Ngày lập hóa đơn và kỳ gia hạn gói không xác nhận hạn của credit. Không áp dụng điều khoản gói mới cho legacy. [Docker](https://docs.docker.com/subscription-billing/plans/docker-sandboxes/) cảnh báo phát sinh hóa đơn khi hết credit.

Dừng trước create vì chưa xác minh hạn và nguy cơ tính tiền. Không chạy exec hay benchmark, chi phí compute mới bằng 0. Đã trả tab Docker về trang gốc và khôi phục tab ban đầu. Nguồn model chỉ là điều kiện cho bước suy luận.

## Phiên được duyệt 20:15 ICT

Chủ đồng ý tối đa 1,12 USD kể cả tiền thật cho đúng một shell. Không dùng development_builder. Tạo một lần 20:16:49 ICT, chạy lúc 20:16:58, hạn 22:16:58 stop. Large 8 vCPU 16384 MiB, Linux aarch64 Debian 13, Python 3.14.11, nproc 8, MemTotal 16407244 KiB, overlay 30G trống, tmpfs 7,9G. Python tính tổng bình phương 0..100 và exec thứ hai đọc đúng 338350. Không port, không gửi workspace.

Metadata LFS từ Hugging Face tại revision pilot khớp SHA-256 và kích thước dự kiến Q4_K_M. Chưa băm dữ liệu model trong máy. unshare -Urn cho socket.if_nameindex chỉ có lo. UID 1000, CapEff 0 nhưng Seccomp và NoNewPrivs đều 0. Cgroup v2 tại / có cpuset 0-7, thiếu cpu.max, memory.max, memory.swap.max, pids.max. Không được đọc nhóm con todd.exec hay ghi nhóm gốc, không có Docker CLI. Không nâng quyền hay bỏ kiểm giới hạn nhóm. Dừng trước suy luận, không có số đo Qwen cloud. Stop được chấp nhận lúc 20:18:05.
Xác nhận cả bốn máy stopped lúc 20:18:52 ICT. Ước tính 123 giây × 0,56 USD/giờ ≈ 0,019 USD, chưa có hóa đơn. Không khởi động lại. 675 pytest đạt với -B -W error -p no:cacheprovider.
