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

**Kiểm toàn vẹn không xác nhận nguồn gốc hay độ mới.** Nếu cả bộ cũ khớp hash cũ, CLI và API vẫn có thể trả đúng báo cáo trong khi gateway thiếu giao dịch. Chỉ đọc số liệu như quan sát tại mốc đó.

### Đối chiếu hai mốc trên fixture

Trong [bài thử](../tests/test_offline_restore.py), sau khi đóng writer và **trước** mỗi lần sao lưu, đọc các hàng của cả bốn sổ từ nguồn và giữ riêng trong bộ nhớ ngoài bộ tệp. Đối chiếu bản đã kiểm hash bằng kết nối chỉ đọc. Cặp mốc này chỉ dùng cho kịch bản đã biết trước, trong đó các thay đổi giữa hai lần chụp đều là thêm hàng. Không dùng thứ tự `rowid` như đồng hồ giao dịch chung.

- `match` cho biết các hàng trùng với lần đọc nguồn thứ hai.
- `known-prefix` cho biết trùng với lần đọc thứ nhất, thiếu phần đã thấy ở lần thứ hai. Kết quả này chỉ áp dụng khi khớp toàn bộ mốc cũ.
- `missing` cho biết không có mốc tham chiếu. Độ mới chưa biết.
- `conflict` báo mâu thuẫn trong cặp mốc hoặc với nội dung bản sao. Giữ nguyên các bản để điều tra, không tự chọn bản có nhiều hàng hơn.

[Tám ca đối chiếu](sessions/2026-12-21-linux-319.md) đã đạt trên bốn DB fixture. Cả bốn kết quả đều **chỉ để kiểm tra**. Mốc tách khỏi manifest nhưng cùng nguồn và cùng tiến trình tạo fixture. Không phát hiện được việc nguồn đã thiếu dữ liệu trước lúc đọc, cả hai mốc cùng bị thay thế hoặc một writer khác tiếp tục ghi. Cần xác thực nguồn, đối soát giao dịch cuối của từng sổ và kiểm soát nguồn ghi duy nhất trước khi cân nhắc cấp lại quyền. Bài thử đó chưa phục hồi runtime từ đầu. Ca cài sạch bên dưới kiểm thêm môi trường gói mới trên cùng VM.

### Phục hồi fixture trên Linux x86_64 không dùng Docker

[Từ clone trống tới hai venv tách biệt](sessions/2026-12-26-recovery-other-machine.md): dùng lock Linux CPython 3.13, so bốn DB và kết quả đọc ở hai checkout, thử ba bản sao lỗi và đích đã tồn tại, rồi quay lui mã ở đích. Đây là đường thử fixture trên máy phát triển được phép, không phải bài release kit ARM64 bên dưới hay thủ tục phục hồi production.

### Cài sạch và quay lui trên bản sao dùng một lần

[Diễn tập Linux](../tests/test_clean_release.py) chỉ nhận bộ gói đã chốt hash từ bộ điều phối. Chạy pytest thông thường sẽ bỏ qua nhóm này. Không truyền đường dẫn DB vận hành. Kết quả và hash của phiên ở [handoff](sessions/2026-12-21-clean-release.md).

1. Trước khi bật máy, đối chiếu Git cho mã và fixture công khai với mốc tốt. [Đóng gói](../evaluations/release_kit.py) bản tốt, bản có lỗi 503 duy nhất ở health và gói chứa [trình kiểm tra](../tests/release_probe.py) cùng hook chặn mạng. Kiểm SHA-256 từng ZIP và 20 wheel phẳng Linux ARM64. Chỉ dùng các gói đã rà, không chạy trình cài từ mạng.
2. Trong thư mục tạm của guest, bộ chạy đặt cây kiểm thử ở `.local/checkout`, xác minh lại các gói rồi truyền `sys._release_kit = (artifacts, pins)` trong bộ nhớ tiến trình pytest cô lập. Hai dict theo tên tệp lần lượt chứa bytes và SHA-256 hex. Giữ hash bên ngoài gói. Hook phải chốt đường dẫn thực của Python trước khi che cây kiểm thử. Bắt buộc giữ namespace mạng riêng, giới hạn CPU, bộ nhớ, thời gian, thu hồi con và watchdog ngoài VM.
3. Dưới một khóa ghi chung, chạy lần lượt các tiến trình tạo nguồn. Chờ từng tiến trình thoát. Giữ khóa độc quyền cả trên tệp workers của gateway khi sao lưu. Đọc schema, phiên bản, hàng và bộ đếm từ nguồn trước khi sao lưu, kiểm lại sau đó. Giữ mốc trong tiến trình điều phối, tách khỏi byte và hash bản sao.
4. Loại bỏ nguồn tạm trước khi tạo đích. Cài lại môi trường Python từ gói vào thư mục mới, tạo cấu hình mới, chạy Python cách ly với HOME và TMPDIR riêng, đóng descriptor thừa. Cây kiểm thử tạm bị chặn truy cập trong lúc chạy từng tiến trình. Xác nhận lỗi khi đọc trực tiếp cây này và nguồn cũ. Giữ từng bản phục hồi ở quyền chỉ đọc khi kiểm tra. Mốc thiếu, cũ hoặc mâu thuẫn không đủ điều kiện ghi.
5. Chỉ trong ca rollback, tạo nhánh dữ liệu dùng một lần từ mốc mới đã kiểm tra dưới khóa. Đo health ban đầu, đổi sang gói lỗi, ghi giao dịch fixture rồi xác nhận health 503. Chốt lại cả bốn sổ, cài lại bản tốt, mở cùng dữ liệu sau lỗi và kiểm health, lịch sử, khoản giữ, giao dịch phát sinh, phát lại. Không chép ngược DB cũ. Nếu mất khóa, sai schema, mất giao dịch hoặc thiếu chứng từ, dừng gửi việc và giữ khoản chưa rõ để đối soát.

Đây là cách ly trong cùng một guest và cùng UID, dùng chung Python nền, kernel và filesystem. Quyền tệp có thể bị chính chủ tệp thay lại. Khóa chỉ ràng buộc các tiến trình cùng tuân thủ. Chưa có cơ chế chuyển quyền ghi vận hành giữa các máy, mốc bên thứ ba hay giao dịch nguyên tử liên DB.

## Watchdog cho adapter mô phỏng

Trong Docker Sandbox đã duyệt, dùng `gateway.execute` mặc định hoặc truyền `adapter=gateway.FixtureAdapter(api=gateway.FixtureCase.HANG)` để diễn tập treo trên kênh API giả. Chỉ cấu hình từ mã test tin cậy. Task không chọn chương trình hay kịch bản. [Tiến trình con](../app/_gateway_worker.py) chỉ nhận tên ca cố định, không nhận kết nối SQLite, approval hay dữ liệu yêu cầu. Tiến trình cha xét quyền, giữ khóa chia sẻ và ghi bền `reserved` trước khi khởi chạy.

- **Hạn một giây thực cho từng lần gọi**, đo bằng `monotonic` từ trước khi tạo tiến trình. Chỉ nhận kết quả cuối nếu worker thoát mã 0 và trả đúng một phản hồi hợp lệ trước hạn. Khi quá hạn, cha hủy worker còn chạy rồi chờ thu hồi. Thời gian tạo tiến trình, dọn dẹp hoặc chờ SQLite có thể làm tổng thời gian `execute` dài hơn.
- **Mốc năm giây trên đồng hồ mô phỏng** chỉ giới hạn việc xét chuyển tuyến của gateway sau `UNUSED`. Luôn xét lại quyền, placement, kỳ, giá và quota. Nếu được chuyển, lần gọi kế tiếp có watchdog riêng. Mốc năm giây trong `drill.execute` kiểm tra sau khi xử lý và có thể rollback biên nhận drill.
- Khi treo, thoát lỗi, trả lỗi hoặc trễ, đọc `pending` và `statement` của kỳ gốc. Giữ tiền và lượt kể cả khi giá 0. Chỉ đối soát `unknown` bằng `reconcile` với bằng chứng cuối riêng. Nếu cha bị ngắt và còn `reserved`, áp dụng [quy trình sau crash](sessions/2026-12-20-gateway-recovery.md). Không suy ra chưa dùng từ việc worker bị dừng.

Giữ tương thích với callback Python cũ cho test tin cậy cần thao tác trong tiến trình cha. Watchdog không giới hạn callback này. Không dùng callback đó để tích hợp nguồn thật. [Test watchdog](../tests/test_gateway.py#L744) chỉ kiểm worker fixture cố định, không xác thực nhà cung cấp.

### Khi cha mất trong lúc gọi adapter

Trên sổ tệp, cha đã nhả khóa ghi SQLite trước khi gọi. `BEGIN IMMEDIATE` thành công không chứng minh worker đã dừng. Nếu cha mất vì SIGKILL, watchdog một giây cũng mất.

[Mười ca khởi động và ca PID hỏng](sessions/2026-12-21-linux-319.md) đã đạt trên Linux ARM64. Tiến trình khởi động Python đặt lại và bỏ chặn SIGALRM, đặt alarm sáu giây rồi báo sẵn sàng. Cha chỉ gửi descriptor chỉ đọc của `.workers` qua cặp socket Unix cục bộ sau tín hiệu này. Descriptor trong lúc chuyển và sau khi nhận cùng tham chiếu lần mở tệp đang giữ khóa `flock`. Tiến trình nhận đóng kênh, phục hồi stdin và dùng `execv` nạp worker với cùng PID và alarm còn lại. Không đặt lại hạn khi vào hàm trả lời. Sổ trong RAM dùng tín hiệu tiếp tục riêng, không có khóa tệp hay phục hồi sau crash.

Alarm bao phủ lúc nạp Python **của worker**. Nếu chính trình khởi động tối thiểu treo trước alarm và cha cũng mất, nó có thể còn sống nhưng chưa nhận khóa và chưa được phép chạy worker. Khi kênh đóng trước khi có tín hiệu hợp lệ, trình khởi động phải thoát. Không có bảo đảm về lịch chạy, tiến trình bị dừng bằng SIGSTOP hay chờ I/O không ngắt được.

1. Ngừng gửi việc, giữ nguyên DB gốc và tệp khóa. Kiểm tra `pending` và tiền, lượt đang giữ. Dù pipe đã có dòng `unused`, chưa có kết quả cuối nếu cha chưa xác nhận worker thoát hợp lệ và ghi trạng thái.
2. Nếu `recover` báo `BlockingIOError`, có tiến trình còn giữ khóa. Không ép mở, thay tệp khóa hay chuyển sang bản sao để quyết toán. Chờ xác minh worker kết thúc. Không dùng số giây đã trôi qua làm bằng chứng.
3. Khi lấy lại được khóa độc quyền, `reserved` vẫn giữ tiền và lượt cho đến khi có biên nhận fixture cuối khớp lần gọi. Chỉ dùng `recover` trên sổ gốc đã xác định. `reconcile` không chuyển được `reserved`. Không có chứng cứ thì tiếp tục giữ, kể cả lượt giá 0.

Phạm vi là worker cố định, cùng luồng gọi đồng bộ và cùng tệp khóa trên filesystem cục bộ hỗ trợ `flock`. Khóa áp dụng cho cả sổ. Không bảo vệ trước mã tùy ý cùng UID, đường dẫn thay thế, bản sao riêng hoặc callback tự chuyển việc sang luồng khác. Thu hồi tiến trình mồ côi cần tiến trình giám sát thích hợp. Subreaper Linux trong test chỉ phục vụ diễn tập.

## Gateway khi bản sao có thể thiếu giao dịch

**Nếu chưa xác định được bản sao chứa đủ các lần gọi, giữ bản phục hồi ở chế độ chỉ đọc và dừng gửi việc từ quỹ bị ảnh hưởng.** Không dùng số dư trên đó để duyệt yêu cầu khác. Hướng dẫn này dựa trên mã mô phỏng tại `fc2a1f6`. Chưa có cơ chế tự phát hiện một bản sao nhất quán nhưng cũ, chưa có adapter thật. Xem [chính sách chi phí đề xuất, dòng 3–6 và 36](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/policies/costs.json#L3-L36) về chi phí và mức sử dụng chưa biết.

Trong mô phỏng, dùng `with gateway.open_restore(path) as db:` với `path` là `Path` đến bản sao fixture đã tách riêng. Chỉ dùng `pending`, `statement` và truy vấn đọc để đối chiếu. Kết nối này chặn cả `estimate`, `execute`, `recover` và `reconcile`. Mở trực tiếp bằng `sqlite3.connect` nằm ngoài cơ chế này. Chưa có cách tự động cho phép ghi trở lại hoặc dừng worker trên nguồn. [Các ca đối chứng và phục hồi](../tests/test_gateway.py#L486) đã chạy trên [VM ARM64](sessions/2026-12-20-gateway-restore.md).

### Xác định bằng chứng còn lại

1. Giữ nguyên nguồn, bản sao và tệp khóa. Không cho hai bản nhận việc. Ngừng điều phối và xác định worker còn hoạt động trước khi đối soát. [gateway.py:285–303](../app/gateway.py#L285-L303) khóa theo đường dẫn DB. Khóa độc quyền lấy được trên bản sao không chứng minh worker ở nguồn đã dừng. Không thay hoặc xóa tệp đang dùng.
2. Phân biệt mở lại **đúng sổ gốc** với quay về ảnh chụp cũ. Đối chiếu mốc sao lưu với lần ghi cuối có căn cứ. Digest khớp bản đã lưu và SQLite toàn vẹn chỉ chứng minh tình trạng bản đó. [Schema:127–139](../app/gateway.py#L127-L139) không lưu thời điểm từng lần gọi hay mốc giao dịch cuối độc lập. Giờ quan sát của kỳ và `rowid` trong bản sao không chứng minh độ mới.
3. Trên DB tin cậy mở chỉ đọc, xem [pending:275–281](../app/gateway.py#L275-L281) trên mọi kỳ và [statement:186–214](../app/gateway.py#L186-L214) tại thời điểm thuộc từng kỳ liên quan. Đối chiếu cả dòng đã kết thúc trong `attempts` với sổ nguồn còn nguyên nếu có. So khóa, scope, kỳ, kênh, model, giá, trạng thái và số lượt. `pending` bỏ qua `used` và `unused`. `statement` cộng các dòng đang có của kỳ được chọn, không dựng lại lịch sử tại giờ truyền vào.
4. Nếu còn dòng giữ trên sổ có căn cứ, theo [quy trình xử lý reserved và unknown](sessions/2026-12-20-gateway-recovery.md#L9-L17) với bằng chứng cuối khớp lần gọi. Nếu thiếu dòng, [`_settle`:335–352](../app/gateway.py#L335-L352) và [`_transition`:266–272](../app/gateway.py#L266-L272) chỉ kiểm hoặc cập nhật dòng đã có. Không chèn bù, tự tạo biên nhận, đổi khóa hay dùng `execute` để dò. Tìm bản đầy đủ hơn. Nếu không phân định được, giữ trạng thái chưa biết và dừng ở bước đối chiếu. Chưa có đường tự khôi phục giao dịch mất từ chứng từ ngoài.

### Những gì đã kiểm trước đây

- [Bài thử bốn DB](../tests/test_offline_restore.py#L215-L338) mở rộng [bài thử ba DB](sessions/2026-12-20-telemetry.md) với hai mốc sao lưu và kiểm tra bản cũ khi nguồn đã tách riêng.
- [test_gateway.py:153–177](../tests/test_gateway.py#L153-L177) sao lưu sang RAM **sau** khi đã có `unknown`. [Dòng 296–307](../tests/test_gateway.py#L296-L307) kiểm lỗi cập nhật cuối. [Dòng 343–416](../tests/test_gateway.py#L343-L416) mở lại cùng tệp sau khi worker thoát và kiểm khóa khi còn worker. Các ca này đều còn dòng giữ. [Bằng chứng chạy chọn lọc](sessions/2026-12-20-gateway-recovery.md#L19-L23) không xác nhận phục hồi từ bản cũ.

Không dùng ba DB còn lại để bù giao dịch gateway. [Lịch sử quyết định](../app/advisor.py#L249-L272) lưu [tóm tắt capacity](../app/capacity.py#L197-L207) với lý do và giờ xét. [Audit và biên nhận drill](../app/drill.py#L58-L67) dù có khóa và scope cũng chỉ phản ánh [lần trích dẫn mô phỏng riêng](../app/drill.py#L142-L170). Cả hai không xác nhận adapter gateway đã tiêu lượt nào.

### Năm tình huống đã kiểm trên fixture

[gateway.py:384–414](../app/gateway.py#L384-L414) và [giao dịch:111–124](../app/gateway.py#L111-L124) ghi bền `reserved` trước khi gọi adapter rồi mới ghi kết quả. [`_previous`:250–257](../app/gateway.py#L250-L257) tìm theo khóa xuyên kỳ trong DB đang mở. [`_usage`:163–184](../app/gateway.py#L163-L184) chỉ cộng lượt và phí còn thấy. Chỉ mục `one_charge` có hiệu lực trong một DB.

Các ca thiếu giao dịch dùng hai tệp SQLite tạm A và B với [tham số test:21–53](../tests/test_gateway.py#L21-L53), adapter giả đếm số lần gọi chung ngoài hai DB. Khởi tạo A, đăng ký kỳ `one` rồi sao lưu sang B **trước** yêu cầu K (`req`). Giữ giờ giả `NOW`, tuyến API công khai giá 3 micro-USD, trần kỳ 3, approval và placement hợp lệ. Cho A ghi K là `used`, đóng A. Kiểm hash B với mốc sao lưu và `integrity_check`. So [estimate](../app/gateway.py#L366-L371) trên kết nối SQLite thông thường của từng bản trong nhóm đối chứng. Mỗi biến thể dùng lại trạng thái đầu riêng.

| Biến thể | Kết quả trên hai tệp SQLite tạm |
|---|---|
| Gửi lại K trên B | A trả trạng thái cũ. Dự toán trực tiếp trên B trả `eligible`. Qua `open_restore`, gửi lại bị chặn. Adapter chung nhận đúng một lần gọi trên A, A ghi 3 micro-USD và một lượt, B không ghi thêm gì. |
| Khóa khác cùng kỳ | A từ chối vì đã dùng hoặc đang giữ cả 3 micro-USD. B mở trực tiếp vẫn dự toán được. Với `local-quote` giá 0, A đã dùng hoặc giữ lượt duy nhất. Cả bốn biến thể đều bị chặn qua `open_restore`. |
| Đổi kỳ | Đăng ký cả hai kỳ trước khi sao lưu. Tại `NOW + 2 phút`, A vẫn trả K kỳ cũ. B mở trực tiếp dự toán K ở kỳ mới. Qua `open_restore`, cả hai kỳ trên B không phát sinh lượt hay phí. |
| B thiếu kết quả cuối | Sao lưu sau khi ghi `reserved` hoặc `unknown`, rồi quyết toán một lượt trên A. B vẫn giữ một lượt và 3 micro-USD. Luồng phục hồi chặn cả biên nhận giả báo không dùng và yêu cầu mới. |
| Worker trên A còn chạy | Khóa độc quyền bị chặn trên A nhưng lấy được trên B. B mở trực tiếp có thể bắt đầu giao dịch ghi, test rollback ngay và không gửi việc. Khi thử gửi qua `open_restore`, chỉ có lần gọi gốc trên A. |

Đối chứng trên bản sao sau quyết toán cho thấy trạng thái K, số dư và hạn mức khớp nguồn. Bản này vẫn chỉ đọc qua `open_restore`. Trên kết nối thường, approval hết hạn trả `denied`, thiếu quyền hoặc tuyến quá hạn trả `no_route`. Các kết quả đó khác với `PermissionError` của luồng phục hồi. Không dùng một lần từ chối thông thường để kết luận đã phát hiện bản cũ.
