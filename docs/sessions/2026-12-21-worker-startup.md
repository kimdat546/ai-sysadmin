# SYS-017/019/020 · Khởi động worker và đối chiếu bản phục hồi

21/12/2026 ICT · feat/e480-pilot từ 3e614fe. Mã, test và hướng dẫn tại `95f2010`. Nối tiếp [mất cha](2026-12-20-parent-loss.md) và [bốn sổ](2026-12-20-four-db-restore.md). Chỉ commit local. Cây ban đầu sạch, hai PR mở #1 và #2 thuộc nhánh khác. CLI ứng dụng không liệt kê terminal dự án.

**Chỉ kiểm tra tĩnh. Chưa tái hiện động, chưa chạy pytest, chưa có kết quả SIGKILL hoặc phục hồi trên mã mới.** Các số đo tại 6fc495d thuộc bản trước. SYS-017/019/020 còn mở, chưa nghiệm thu V1.0.

## Worker và khóa

Ở 6fc495d, khóa truyền qua lần exec đầu trong khi alarm chỉ đặt tại `_respond`. Nếu Python treo trước hàm này và cha bị SIGKILL, không còn hạn thực thi cho tiến trình giữ khóa.

[Thay đổi](../../app/_gateway_worker.py) giữ một hạn monotonic một giây của cha xuyên suốt khởi động, trao khóa, chờ và kiểm phản hồi. Trình khởi động cố định dùng Python cô lập với `-S` để chưa nạp site. Sau khi đặt lại, bỏ chặn SIGALRM và đặt alarm sáu giây, nó mới báo sẵn sàng. Cha gửi cùng lần mở tệp khóa chỉ đọc bằng SCM_RIGHTS qua socketpair Unix riêng. Không bind, không cổng, không truyền DB. Trình nhận kiểm thông điệp, đóng socket, khôi phục stdin rồi exec Python worker với site như trước. Hạn sáu giây tiếp tục qua exec. Không đổi schema, giá, quota, callback hay điều kiện phục hồi.

Nếu chính trình khởi động kẹt trước alarm và cha cũng mất, vẫn có thể còn tiến trình chưa nhận khóa. Nó không thể vào worker nếu thiếu thông điệp từ cha. Không tuyên bố dọn được mọi tiến trình dưới mọi lịch chạy. Chưa xét tiến trình cháu, SIGSTOP, I/O không ngắt được hay filesystem từ xa. Không coi cơ chế này là cách ly mã cùng UID. Xem [vận hành](../OPERATIONS.md#khi-cha-mất-trong-lúc-gọi-adapter).

### Tiêu chí cần chạy trên Linux

- [Driver](../../tests/test_gateway.py) tách nhóm tiến trình và có hạn ngoài 20 giây mỗi ca. Bên trong dùng subreaper, pidfd và waitpid cho ca mất cha. Đọc marker trước khi hạ cha. Lệnh thay thế điểm vào sau exec ngủ tối đa 12 giây, trước khi nạp mã phản hồi. Đây là chèn lỗi có kiểm soát.
- Đối chứng `startup-legacy` truyền khóa như trước, yêu cầu worker còn sống sau 6,3 giây và vẫn chặn phục hồi, rồi driver chủ động dừng và thu hồi. Hai ca sửa giá 3 và 0 đòi hỏi worker tự thoát do SIGALRM sau khi cha mất, trong cửa sổ 3 đến dưới 8 giây. Kiểm chặn cả hai biên nhận khi còn worker, không nhả khoản giữ khi worker đã chết, không gọi lại, chỉ quyết toán một lần bằng biên nhận khớp.
- Hai ca cha sống đòi hỏi dừng bằng SIGKILL tại hạn một giây, đóng pipe, hết con để thu hồi, lấy lại được khóa nhưng vẫn giữ `unknown`, gồm lượt giá 0. Kiểm yêu cầu khác, phát lại và chứng từ mâu thuẫn. Thêm ca treo trước tín hiệu sẵn sàng khi cha sống, và lỗi gửi descriptor sau tín hiệu.
- Giữ đối chứng mất khóa và test mất cha sau khi nhận dòng phản hồi ở lượt trước. Các ngưỡng trên là tiêu chí test, chưa phải số đo.

## Hai mốc độc lập với bộ sao

[Diễn tập](../../tests/test_offline_restore.py) lấy các hàng của bảy bảng thuộc bốn DB khi writer đã đóng, trước từng lần sao lưu. Giữ hai tuple ngoài bộ tệp. So mọi trường kể cả audit, biên nhận, trạng thái từng lần gọi và bộ đếm lịch sử. Kiểm hash và toàn vẹn SQLite riêng. Tám ca gồm bộ mới, bộ cũ khớp hash cũ, không có mốc, đảo mốc, thiếu bảng trong mốc, đổi giá trị trong mốc mới nhưng giữ số hàng, trộn sổ và sửa trạng thái trên bản thử được tính lại hash.

Yêu cầu chỉ mở SQLite bằng URI chỉ đọc trong phục hồi và so sánh, không gọi adapter, không đổi hash hay thêm tệp. [Bốn kết quả](../OPERATIONS.md#đối-chiếu-hai-mốc-trên-fixture) không cấp quyền. Mốc do cùng tiến trình đọc nguồn fixture, chưa có chứng thực độc lập bên ngoài. Chỉ nhận ra đúng tiền tố đã quan sát trong kịch bản thêm hàng. Không chứng minh nguồn ghi duy nhất, điểm chụp nguyên tử, tính đầy đủ của nguồn hay khả năng khôi phục trên máy mới.

## Bằng chứng và điều kiện chạy tiếp

- Codex CLI 0.179.0 chọn rõ `gpt-6.3-astra` vì cấu hình mặc định cục bộ khác yêu cầu. Không sửa cấu hình. CPython 3.12.13 chỉ phân tích và biên dịch trong bộ nhớ, không import ứng dụng. Theo danh sách công khai của lượt trước, 29 tệp Python qua cú pháp 3.11 và compile, thêm chuỗi bootstrap và hai lệnh chèn lỗi qua compile, 9 JSON đọc được. Trong 38 tệp, 35 tệp giữ nguyên byte so với 3e614fe. Không mất tên hàm test cũ theo từng module. Kiểm chữ ký gọi spawn, rà diff và `git diff --check`. Không suy ra số ca pytest đạt từ số hàm.
- [Infrastructure d7c30af](https://github.com/kimdat546/infrastructure/blob/d7c30af8ae156576d9abf5244f9b16ad506d5f7b/PROJECT_STATE.md) khớp main từ xa khi kiểm. Docker execution đang tạm dừng. [Chính sách chi phí](https://github.com/kimdat546/infrastructure/blob/d7c30af8ae156576d9abf5244f9b16ad506d5f7b/policies/costs.json) chặn chi phí chưa biết. Không có bằng chứng mới đủ về credit hợp lệ và không phát sinh tiền mặt. Quyền chi tiền cũ không áp dụng.
- 02:00:05 ICT, sbx 0.57.0 inspect chỉ đọc, ID khớp biên nhận, shell 8 CPU 16384 MiB, on_timeout stop, stopped. 02:00:07 TTL đúng ID, stopped, ttl_paused, expires_at trống. Không resume, không tạo hay gia hạn. Cộng 123 giây [lần đầu](2026-12-20-cloud-preflight.md) với 1.865 giây từ mười bản ghi điều phối thành **1.988 giây**. Lượt này thêm 0 giây, 0 USD compute. Còn 84.412 giây trong trần 24 giờ, không phải quyền bật máy. Theo đơn giá lịch sử 0,56 USD/giờ trong handoff, tổng ước 0,3092 USD. Thời gian tính bảo thủ có chờ dừng, chưa có số tính phí thực tế, hóa đơn, credit đã trừ, điện hay phí cố định.
- Chỉ khi đủ điều kiện mới chuẩn bị lại gói và hash công khai, kiểm đúng ID, quyền, credit, thời hạn, ngân sách cộng dồn và watchdog ngoài VM trước resume. Không dùng lại nguyên script có cửa sổ thời gian cũ. Giới hạn 900 giây gồm chờ dừng. Theo [quy trình trước](2026-12-20-parent-loss.md), tách nhóm gateway với `-k startup_watchdog`, gateway còn lại với `-k "not startup_watchdog"`, drill, offline_restore và hồi quy liên quan. Mỗi nhóm tối đa 55 giây, namespace mạng riêng chỉ lo, không đặc quyền, NoNewPrivs, audit hook, hai CPU, 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình. Rà riêng bước Python tối thiểu trước khi nạp site và việc giới hạn nhóm driver. Dừng ngay cả khi lỗi, kiểm stopped và ttl_paused, cộng thời gian tới lúc xác minh. Không dùng bộ kín, provider hoặc model thật.
