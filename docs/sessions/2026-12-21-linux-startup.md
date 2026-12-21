# SYS-017/019/020 · Nhóm startup trên Linux ARM64 chưa đạt

21/12/2026 ICT, `feat/e480-pilot` từ [lượt trước](2026-12-21-linux-run.md) tại `96dddd5`. Gói công khai `6b5e414`. **Đã xác nhận truyền gói. Pytest báo 5 ca đạt trong nhóm 10 ca, mã 1. Dừng ngay, chưa chạy 308 ca còn lại. VM đã dừng và quyền một lượt đã dùng hết.**

## Kết quả và giới hạn

- Guest báo aarch64, Python 3.14.11, 38 tệp và 20 wheel. Nhóm startup qua kiểm tra namespace mạng riêng chỉ có lo, không root, NoNewPrivs, hai CPU, giới hạn 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình. Hạn ngoài 55 giây cho nhóm, 20 giây cho mỗi driver. Không chạy test trên Mac, không đưa repo, dữ liệu kín hay bí mật lên VM. Không dùng provider hoặc model thật trong fixture.
- 08:59:56 bắt đầu `tests/test_gateway.py -k startup_watchdog`. Pytest 9.0.2 trả `pytest=1`, `passed={"tests/test_gateway.py": 5}`, `timings={}`. Guest báo `RuntimeError: incomplete group startup` ở dòng 139 và exec thoát mã 1. Đây là nhánh sau khi đợi tiến trình nhóm và kiểm tra con bằng subreaper. Không có xác nhận hoàn tất nhóm. Chưa chứng minh thu hồi đúng theo từng kịch bản hoặc khi hết hạn ngoài.
- Theo [danh sách tham số](../../tests/test_gateway.py#L1280), nhóm có 6 + 2 + 2 ca. Năm ca không được ghi đạt. Không nhận bản ghi lỗi từng ca, bộ đếm bỏ qua hay số thu thập độc lập. Không gán năm lỗi cụ thể từ số dư. Không có số đo cho startup-legacy, startup-paid và startup-free. Chưa thể xác nhận EOF trước chuyển khóa, E2BIG sau khi nhận khóa, chặn phục hồi sớm, chống gọi trùng hay giữ tiền và quota ở cả hai mức giá.
- Guest dừng ở nhóm đầu. Gateway còn lại 82, drill 24, restore 21 và hồi quy liên quan 181 đều chưa chạy. Chưa có bằng chứng mới cho tám ca mốc phục hồi chỉ đọc, kể cả bản cũ hợp lệ hash, mốc thiếu hay mốc sai. Không chứng minh nguồn ghi duy nhất. Không cộng kết quả bản cũ vào lượt này. V1.0 còn mở.

## Phê duyệt và chi phí

Chủ duyệt mới lúc 08:57 ICT cho đúng một lần bật máy cũ, tối đa 900 giây gồm dừng và 0,14 USD kể cả tiền thật. Không giả định credit khả dụng. Đối chiếu [Infrastructure main 783368d](https://github.com/kimdat546/infrastructure/tree/783368de613941709161cddb2d23ae322f0dc996), giữ nguyên việc tạm dừng executor Docker/MCP. Chỉ dùng sbx thủ công trên đúng ID đã duyệt. Không tạo, gia hạn, đổi gói, hạ tầng, chính sách hoặc thanh toán. Cây ban đầu sạch, hai PR mở thuộc nhánh khác. Codex CLI 0.179.0 chọn GPT-6.3 Astra cho rà tĩnh vì mặc định máy khác yêu cầu, không sửa cấu hình.

- 08:59:30–33 đối chiếu hash ID với biên nhận, Large 8 CPU, 16.384 MiB, on_timeout stop, stopped và ttl_paused, expires_at trống. Watchdog ngoài VM trong session riêng báo sẵn sàng trước exec duy nhất lúc 08:59:33. Dự phòng stop khi đứt kênh điều phối hoặc sau 375 giây, chừa 525 giây. 08:59:50 running, 08:59:52 TTL hoạt động còn khoảng 7.194 giây.
- 09:00:35 exec kết thúc và gửi stop trong cùng giây. 09:02:20 inspect đúng ID stopped, 09:02:22 TTL đúng ID stopped và ttl_paused, expires_at trống. Đã thu hồi tiến trình exec, watchdog thoát mã 0. Kiểm lại chỉ đọc 09:04:06–09 vẫn cùng trạng thái. Không bật lần hai.
- Tính tròn lên 168 giây đến xác nhận dừng và **170 giây** đến xác nhận TTL. [Đơn giá Large](https://www.docker.com/pricing/) 0,56 USD/giờ [tính theo giây](https://www.docker.com/blog/introducing-cloud-sandboxes-start-on-your-laptop-finish-in-the-cloud/). Ước lượt này **0,0264 USD**. Trước lượt có 123 giây đầu cộng 11 bản ghi 2.233 giây. Cộng dồn **2.526 giây** (42 phút 06 giây), ước **0,3929 USD**. Còn **83.874 giây** (23 giờ 17 phút 54 giây) trong 24 giờ. Chưa đối soát credit, tiền mặt, thuế hay hóa đơn. Chưa gồm điện, phí cố định. Thời gian còn lại không cấp quyền bật tiếp.

## Kiểm đường truyền và SHA-256

Lưu riêng bộ điều phối và biên nhận trong `.local/retry-0857/` bị gitignore. Nạp trực tiếp preflight và transport theo đường dẫn tuyệt đối bằng runpy dưới Python -I -B -S. Có khóa, dấu bắt đầu độc quyền và cửa sổ mới theo giờ ICT. Đọc đồng thời stdout và stderr, ghi không chặn theo số byte thực, giới hạn không tiến triển 15 giây trước xác nhận, tối đa 45 giây để xác nhận, 70 giây im lặng sau đó. Giữ nhánh stop trong finally kể cả lỗi.

Kiểm trước resume theo [danh sách và hash gốc](2026-12-21-guard-boundaries.md), kiểm lại SHA256SUMS sau dừng. Lúc 08:59:52 bắt đầu truyền, 08:59:55 đóng stdin sau đúng 5.368.064 byte và nhận JSON đầu tiên khớp chính xác cả hai hash ZIP và payload.

| Thành phần | SHA-256 | Nơi đối chiếu |
|---|---|---|
| linux-arm64.zip | `938c3d575f6aa631703ea0495cfd365288552611575d1821f9282cb30e4f28b5` | Mac và guest |
| payload.json | `17503af06d7839ff156645ef63595e6558563f1314915fc4a6f01e2a78ac3df0` | Mac và guest |
| guest.py | `eafb7745f62fb243da2854925a133a4d4c6aa1f61440ba7324e70231b61030c9` | Mac trước khi truyền mã |
| app/gateway.py | `d4ddc5b6c7ee495cde771a1806747ff428b36e25cd73384fd2a3e5ee53239802` | Git và nhóm startup |
| app/_gateway_worker.py | `57cd4c411679623e9cc17231ad60a4796e64d4e3cc386db03196916af905140a` | Git và nhóm startup |
| tests/test_gateway.py | `36fa9b3b93c788879b427320308c838582b11d01dc8c77d889a45413b9a41707` | Git và nhóm startup |
| tests/test_offline_restore.py | `dda1996c95e3a834d60e5e3cf4dca193d3409290b2e871f1f697dd22489487ec` | Git và nhóm startup, chưa chạy |

## Chẩn đoán tiếp

Guest chỉ chuyển dòng bắt đầu bằng dấu mở JSON. Hook in lỗi ngay khi pytest đang ghi tiến độ, có thể khiến dòng không qua bộ lọc. Hook còn bỏ phần tham số và không gửi traceback của driver. Đây là giới hạn quan sát, chưa xác định nguyên nhân test hỏng. Ba ca có đo thời gian dùng chung `_adopt_fixture` với hai ca EOF. Kiểm nhánh này trước, gồm pidfd, nhận con sau SIGKILL và đọc danh sách con trong procfs. Chưa có bằng chứng quy lỗi cho kernel, khóa hoặc alarm.

Đã chuẩn bị riêng `guest-diagnostic.py` trong thư mục cục bộ trên, SHA-256 `45867c317f31c1604d6792f3f2f829414d0ec7c3c50313b10835b04fc0b755df`. Bản nháp gom số chọn, bỏ qua, lỗi, từng pha theo tham số startup và số dòng cùng loại ngoại lệ đã lọc vào JSON cuối nhóm. Bản nháp `session-diagnostic.py` đọc trường diagnostic trên Mac và chặn lệnh bật. Chỉ biên dịch tĩnh cả mã nhúng, chưa chạy. Gói và mã ứng dụng giữ nguyên. Trước một lượt mới cần quyền riêng, rà hash mới, rà cặp guest và bộ ghi trên Mac, giữ dừng khi lỗi và kiểm lại toàn bộ điều kiện. Không tái dùng phê duyệt 08:57.
