# Operations and release policy — proposed
Autonomy: L0 read/report; L1 advise; L2 plan/dry-run; L3 execute after approval; L4 pre-authorized bounded routine. MVP L0/L1. V1 aims L3 and selected L4, never general shell.
For each live connector: verified identity, least privilege, read allowed/other actions denied, no secrets in logs; owner approves install/network changes. For executor: allowlisted typed task, immutable approval scope/hash, budget reservation and cap, deadline/TTL, idempotency, isolation, concurrency limit, healthcheck, audit, cleanup and rollback. Fail closed on missing/expired/unknown. No production DNS/deletion/firewall/restart or paid action without explicit approval.
Cost: USD 0 incremental cash goal, not guarantee; track subscriptions, existing VPS, energy, usage, actual/accrued/estimated and credits by currency and period; quota units separate. Unknown billing blocks potentially billable work; no account rotation/quota evasion. Subscription UI access distinct from API. Check provider-side caps, terms and reset dates.
Reliability: backup SQLite/config securely outside public Git; test restore; redact logs, restrict retention, record timestamps; stop inference on RAM pressure; no competition with existing production services.
Release checklist: scope and acceptance; tests recorded; privacy/security review; resource/cost verification; backup/rollback; owner approval for live deployment; post-deploy health/evidence; docs update. Offline development can proceed with fixtures even when live gates unmet.

## Diễn tập phục hồi ứng dụng offline

Chỉ chạy trong Docker Sandbox được duyệt, từ gốc bộ mã công khai đã rà, với Python có đủ phụ thuộc kiểm thử và mạng đã cách ly. [Bài diễn tập](../tests/test_offline_restore.py) tạo bốn DB tạm dưới `.local/`. Không truyền DB vận hành hoặc đưa dữ liệu riêng vào VM.

    mkdir -p .local/tmp
    TMPDIR="$PWD/.local/tmp" python -B -m pytest -q -p no:cacheprovider tests/test_offline_restore.py

1. **Chốt mốc sao lưu.** Dừng điều phối, chờ mọi worker kết thúc và đóng writer trên cả bốn sổ. Giữ nguyên nguồn và khóa. Sao lưu registry, lịch sử quyết định, drill và gateway bằng SQLite backup vào thư mục mới, cùng mã và fixture đã rà. Việc sao lưu tuần tự không tạo giao dịch chung giữa các DB.
2. **Kiểm bộ tệp.** Giữ danh sách tệp và SHA-256 của từng bản sao ngoài bộ cần phục hồi. Dùng cùng một mốc để so trước khi tạo đích mới và sau khi chép nguyên byte. Từ chối thiếu DB, lệch hash, liên kết tượng trưng hoặc tệp ngoài danh sách, kể cả WAL. Không xóa WAL để ép khớp. Kiểm `PRAGMA integrity_check` trên cả bốn DB.
3. **Đọc lại trong không gian riêng.** Đổi tên thư mục nguồn tạm, chạy CLI từ cây đã phục hồi. Tiến trình Python mới kiểm nơi nạp mã, API ASGI, audit drill và gateway qua `open_restore`. So báo cáo, lịch sử, từng giao dịch, khoản giữ, phí và lượt với mốc tham chiếu. Kiểm lại hash sau cùng. Thử ghi lại drill chỉ trên bản nhân trong RAM.
4. **Khi lỗi hoặc thiếu chứng cứ**, giữ nguyên nguồn, cô lập bản lỗi, dừng gửi việc và tìm bộ sao lưu khác có căn cứ. Không ghép tệp lẻ giữa các mốc, tự tạo DB trống, tự hoàn tiền hay cắt lịch sử theo giờ phát lại.

**Kiểm toàn vẹn không xác nhận nguồn gốc hay độ mới.** Bài thử giữ hash trong bộ nhớ tiến trình cha. Nếu cả bộ cũ khớp hash cũ, CLI và API vẫn có thể trả đúng báo cáo trong khi gateway thiếu giao dịch. Chỉ đọc số liệu như quan sát tại mốc đó. Trước khi cân nhắc cho ghi lại cần xác thực nguồn, đối chiếu với bằng chứng độc lập về giao dịch cuối của từng sổ và xác nhận không còn nguồn ghi khác. Bài thử không cấp quyền này và không khôi phục runtime từ đầu.

## Gateway khi bản sao có thể thiếu giao dịch

**Nếu chưa xác định được bản sao chứa đủ các lần gọi, giữ bản phục hồi ở chế độ chỉ đọc và dừng gửi việc từ quỹ bị ảnh hưởng.** Không dùng số dư trên đó để duyệt yêu cầu khác. Hướng dẫn này dựa trên mã mô phỏng tại `fc2a1f6`. Chưa có cơ chế tự phát hiện một bản sao nhất quán nhưng cũ, chưa có adapter thật. Xem [chính sách chi phí đề xuất, dòng 3–6 và 36](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/policies/costs.json#L3-L36) về chi phí và mức sử dụng chưa biết.

Trong mô phỏng, dùng `with gateway.open_restore(path) as db:` với `path` là `Path` đến bản sao fixture đã tách riêng. Chỉ dùng `pending`, `statement` và truy vấn đọc để đối chiếu. Kết nối này chặn cả `estimate`, `execute`, `recover` và `reconcile`. Mở trực tiếp bằng `sqlite3.connect` nằm ngoài cơ chế này. Chưa có cách tự động cho phép ghi trở lại hoặc dừng worker trên nguồn. [Các ca đối chứng và phục hồi](../tests/test_gateway.py#L481) đã chạy trên [VM ARM64](sessions/2026-12-20-gateway-restore.md).

### Xác định bằng chứng còn lại

1. Giữ nguyên nguồn, bản sao và tệp khóa. Không cho hai bản nhận việc. Ngừng điều phối và xác định worker còn hoạt động trước khi đối soát. [gateway.py:284–302](../app/gateway.py#L284-L302) khóa theo đường dẫn DB. Khóa độc quyền lấy được trên bản sao không chứng minh worker ở nguồn đã dừng. Không thay hoặc xóa tệp đang dùng.
2. Phân biệt mở lại **đúng sổ gốc** với quay về ảnh chụp cũ. Đối chiếu mốc sao lưu với lần ghi cuối có căn cứ. Digest khớp bản đã lưu và SQLite toàn vẹn chỉ chứng minh tình trạng bản đó. [Schema:126–138](../app/gateway.py#L126-L138) không lưu thời điểm từng lần gọi hay mốc giao dịch cuối độc lập. Giờ quan sát của kỳ và `rowid` trong bản sao không chứng minh độ mới.
3. Trên DB tin cậy mở chỉ đọc, xem [pending:274–280](../app/gateway.py#L274-L280) trên mọi kỳ và [statement:185–213](../app/gateway.py#L185-L213) tại thời điểm thuộc từng kỳ liên quan. Đối chiếu cả dòng đã kết thúc trong `attempts` với sổ nguồn còn nguyên nếu có. So khóa, scope, kỳ, kênh, model, giá, trạng thái và số lượt. `pending` bỏ qua `used` và `unused`. `statement` cộng các dòng đang có của kỳ được chọn, không dựng lại lịch sử tại giờ truyền vào.
4. Nếu còn dòng giữ trên sổ có căn cứ, theo [quy trình xử lý reserved và unknown](sessions/2026-12-20-gateway-recovery.md#L9-L17) với bằng chứng cuối khớp lần gọi. Nếu thiếu dòng, [`_settle`:334–351](../app/gateway.py#L334-L351) và [`_transition`:265–271](../app/gateway.py#L265-L271) chỉ kiểm hoặc cập nhật dòng đã có. Không chèn bù, tự tạo biên nhận, đổi khóa hay dùng `execute` để dò. Tìm bản đầy đủ hơn. Nếu không phân định được, giữ trạng thái chưa biết và dừng ở bước đối chiếu. Chưa có đường tự khôi phục giao dịch mất từ chứng từ ngoài.

### Những gì đã kiểm trước đây

- [Bài thử bốn DB](../tests/test_offline_restore.py#L215-L331) mở rộng [bài thử ba DB](sessions/2026-12-20-telemetry.md) với hai mốc sao lưu và kiểm tra bản cũ khi nguồn đã tách riêng.
- [test_gateway.py:148–172](../tests/test_gateway.py#L148-L172) sao lưu sang RAM **sau** khi đã có `unknown`. [Dòng 291–302](../tests/test_gateway.py#L291-L302) kiểm lỗi cập nhật cuối. [Dòng 338–411](../tests/test_gateway.py#L338-L411) mở lại cùng tệp sau khi worker thoát và kiểm khóa khi còn worker. Các ca này đều còn dòng giữ. [Bằng chứng chạy chọn lọc](sessions/2026-12-20-gateway-recovery.md#L19-L23) không xác nhận phục hồi từ bản cũ.

Không dùng ba DB còn lại để bù giao dịch gateway. [Lịch sử quyết định](../app/advisor.py#L249-L272) lưu [tóm tắt capacity](../app/capacity.py#L197-L207) với lý do và giờ xét. [Audit và biên nhận drill](../app/drill.py#L58-L67) dù có khóa và scope cũng chỉ phản ánh [lần trích dẫn mô phỏng riêng](../app/drill.py#L142-L170). Cả hai không xác nhận adapter gateway đã tiêu lượt nào.

### Năm tình huống đã kiểm trên fixture

[gateway.py:379–409](../app/gateway.py#L379-L409) và [giao dịch:110–123](../app/gateway.py#L110-L123) ghi bền `reserved` trước khi gọi adapter rồi mới ghi kết quả. [`_previous`:249–256](../app/gateway.py#L249-L256) tìm theo khóa xuyên kỳ trong DB đang mở. [`_usage`:162–183](../app/gateway.py#L162-L183) chỉ cộng lượt và phí còn thấy. Chỉ mục `one_charge` có hiệu lực trong một DB.

Các ca thiếu giao dịch dùng hai tệp SQLite tạm A và B với [tham số test:16–48](../tests/test_gateway.py#L16-L48), adapter giả đếm số lần gọi chung ngoài hai DB. Khởi tạo A, đăng ký kỳ `one` rồi sao lưu sang B **trước** yêu cầu K (`req`). Giữ giờ giả `NOW`, tuyến API công khai giá 3 micro-USD, trần kỳ 3, approval và placement hợp lệ. Cho A ghi K là `used`, đóng A. Kiểm hash B với mốc sao lưu và `integrity_check`. So [estimate](../app/gateway.py#L365-L370) trên kết nối SQLite thông thường của từng bản trong nhóm đối chứng. Mỗi biến thể dùng lại trạng thái đầu riêng.

| Biến thể | Kết quả trên hai tệp SQLite tạm |
|---|---|
| Gửi lại K trên B | A trả trạng thái cũ. Dự toán trực tiếp trên B trả `eligible`. Qua `open_restore`, gửi lại bị chặn. Adapter chung nhận đúng một lần gọi trên A, A ghi 3 micro-USD và một lượt, B không ghi thêm gì. |
| Khóa khác cùng kỳ | A từ chối vì đã dùng hoặc đang giữ cả 3 micro-USD. B mở trực tiếp vẫn dự toán được. Với `local-quote` giá 0, A đã dùng hoặc giữ lượt duy nhất. Cả bốn biến thể đều bị chặn qua `open_restore`. |
| Đổi kỳ | Đăng ký cả hai kỳ trước khi sao lưu. Tại `NOW + 2 phút`, A vẫn trả K kỳ cũ. B mở trực tiếp dự toán K ở kỳ mới. Qua `open_restore`, cả hai kỳ trên B không phát sinh lượt hay phí. |
| B thiếu kết quả cuối | Sao lưu sau khi ghi `reserved` hoặc `unknown`, rồi quyết toán một lượt trên A. B vẫn giữ một lượt và 3 micro-USD. Luồng phục hồi chặn cả biên nhận giả báo không dùng và yêu cầu mới. |
| Worker trên A còn chạy | Khóa độc quyền bị chặn trên A nhưng lấy được trên B. B mở trực tiếp có thể bắt đầu giao dịch ghi, test rollback ngay và không gửi việc. Khi thử gửi qua `open_restore`, chỉ có lần gọi gốc trên A. |

Đối chứng trên bản sao sau quyết toán cho thấy trạng thái K, số dư và hạn mức khớp nguồn. Bản này vẫn chỉ đọc qua `open_restore`. Trên kết nối thường, approval hết hạn trả `denied`, thiếu quyền hoặc tuyến quá hạn trả `no_route`. Các kết quả đó khác với `PermissionError` của luồng phục hồi. Không dùng một lần từ chối thông thường để kết luận đã phát hiện bản cũ.
