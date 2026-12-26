# SYS-017/020 · Kiểm chứng bản sao gateway chỉ đọc

20/12/2026 ICT, nhánh feat/e480-pilot từ 976b5dd. Mã và test tại `fc2a1f6`. Tiếp nối [rà bằng chứng](2026-12-20-evidence-review.md) và [đối soát sau crash](2026-12-20-gateway-recovery.md). Chỉ commit local.

## Kết quả và giới hạn

Với bản sao fixture đã tách riêng, dùng [open_restore](../../app/gateway.py#L89-L107). SQLite mở tệp hiện hữu bằng `mode=ro`. Đọc `pending`, `statement` và các dòng giao dịch để đối chiếu. Gateway từ chối dự toán, gửi việc, ghi kỳ và đối soát trước khi tạo khóa worker hoặc ghi dữ liệu. Giữ nguyên chính sách chọn tuyến, phí và quota trên sổ thông thường.

- [10 ca đối chứng](../../tests/test_gateway.py#L582) cho thấy mở SQLite trực tiếp vẫn có thể dự toán trên số dư cũ khi gửi lại cùng khóa, đổi khóa hoặc đổi kỳ. Khi A còn worker, B lấy được khóa độc quyền riêng và bắt đầu giao dịch ghi. Test rollback ngay. Approval hết hạn, thiếu quyền và tuyến quá hạn cũng chặn gửi việc trên sổ thường, với lý do riêng.
- [11 ca phục hồi](../../tests/test_gateway.py#L635) kiểm cùng bộ đếm adapter giả trên hai bản. Trong các ca có yêu cầu gốc, chỉ A gọi một lần. Khi B thiếu giao dịch, A dùng hoặc giữ 3 micro-USD và một lượt API, hoặc một lượt giá 0 với quota 1. B không phát sinh lượt hay phí. Khi B còn `reserved` hoặc `unknown` và A đã quyết toán, B từ chối xác nhận sai rằng chưa dùng, vẫn giữ 3 micro-USD và một lượt. Kiểm SHA-256 trước và sau, toàn vẹn SQLite, số thay đổi và tệp khóa. Bản đầy đủ sau quyết toán khớp A nhưng vẫn chỉ đọc. Tệp thiếu không được tạo mới.

Xem [năm tình huống](../OPERATIONS.md#gateway-khi-bản-sao-có-thể-thiếu-giao-dịch). Không cộng hai dòng sao chép thành hai lần gọi. Không gửi trùng để chứng minh giới hạn. Luồng này không tự nhận diện bản cũ khi mở trực tiếp, không dừng worker nguồn và không có bước cấp lại quyền ghi. Trước khi dùng lại quỹ cần xác định sổ có thẩm quyền, bằng chứng đầy đủ độc lập và cách ngăn nguồn khác ghi. SYS-017/020 còn mở. Chưa kiểm phục hồi hệ thống, đối soát nhà cung cấp hay adapter treo.

## Bằng chứng trong Docker Sandbox

CPython 3.14.11, pytest 9.0.2 trên Linux ARM64. Năm nhóm độc lập đều trả mã 0. **419 test đạt trong 9 module**, gồm 21 ca mới. Chưa chạy toàn repo.

| Nhóm | Số đạt theo module | Giây pytest |
|---|---|---:|
| Gateway và drill | gateway 62 (41 cũ, 10 đối chứng, 11 phục hồi), drill 24 | 2,67 |
| Phục hồi ứng dụng | offline_restore 2 | 12,62 |
| Tư vấn mặc định | consult_default 42 | 14,13 |
| Tài nguyên | capacity 93 | 42,99 |
| Hồi quy liên quan | advisor 64, consult 32, placement 27, retrieval 73 | 0,62 |

Mac chỉ đóng gói, biên tập và điều phối. Danh sách 43 tệp công khai của [lượt gateway](2026-12-20-gateway.md) gồm 17 module app, 9 fixture, 7 tệp hỗ trợ và 9 module test cùng conftest. Chỉ gateway và test gateway thay đổi. VM kiểm nguồn, kích thước và SHA-256 của 20 wheel công khai trước khi giải nén. Không chuyển repo, dữ liệu riêng, thông tin xác thực hoặc đề kín. Không chạy model. SHA-256 trong VM khớp các tệp commit.

| Tệp | SHA-256 |
|---|---|
| app/gateway.py | `46be1f82493d94beeef6420b91d2753896ef4922d6f7d6d322dce160d8aa2a27` |
| tests/test_gateway.py | `f6485bde90953c9981584416600d644b14f06e39b8b5a934338dc0983aca805e` |
| tests/test_drill.py | `f897e78aa14bc3f6c5ed65c65807112728528bff5921c50161f62446afb6c806` |

Kiểm mountinfo, cgroup v2, CPU, RAM và quyền trước khi chạy. Không suy ra giới hạn từ tệp cgroup vắng mặt. Mỗi nhóm dùng namespace mạng riêng chỉ có lo, NoNewPrivs, audit hook chặn kết nối và lệnh ngoài Python, affinity 2 CPU, giới hạn không gian địa chỉ 4 GiB và 120 giây CPU mỗi tiến trình, 55 giây thực mỗi nhóm. DB tạm và adapter giả. Pytest dùng `-p no:cacheprovider -q --tb=short --maxfail=6` với từng nhóm trên.

## Thời gian và chi phí

Chủ thay hạn cũ lúc 22:41 ICT, tối đa một ngày cho một sandbox. Riêng lượt này tối đa 900 giây gồm dừng và 0,14 USD. Đối chiếu chính sách đề xuất và trạng thái Infrastructure tại origin/main cục bộ 1f8d2a3. Giá [Docker Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Chưa đối soát hóa đơn, credit, điện hay chi phí cố định.

- 22:44:12, sbx v0.57.0 --cloud đối chiếu ID với biên nhận gốc, xác nhận shell stopped, 8 CPU, 16384 MiB và on_timeout stop. 22:44:14 TTL tạm ngừng. 22:44:15 watchdog độc lập sẵn sàng trước resume, dừng nếu mất pipe hoặc sau 420 giây, dự phòng đến 22:51:15. Không gia hạn TTL.
- 22:44:27 TTL active, 22:44:30 đúng ID running, 22:44:36 kiểm ARM64. 22:45:58 exec mã 0 và gửi stop ngay. 22:47:33 inspect xác nhận đúng ID stopped. 22:47:36 TTL xác nhận stopped, ttl_paused, expires_at trống. Watchdog thoát. Không tạo hoặc đổi máy.
- Theo cách tính lượt trước, làm tròn lên đến khi xác nhận stopped là 199 giây, ước 0,0310 USD. Cộng 1.217 giây trước là 1.416 giây, ước 0,2203 USD. **Để dự phòng, sổ lượt này tính đến hết kiểm TTL** là 202 giây, ước 0,0314 USD, cộng dồn 1.419 giây, ước 0,2207 USD. Hai mốc cùng một lượt, không cộng thêm lần nữa.
