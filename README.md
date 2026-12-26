# AI SysAdmin — AI nhà trồng 001

Trợ lý quản trị hạ tầng và điều phối tài nguyên cá nhân, CPU-first, ưu tiên tận dụng tài nguyên hiện có và kiểm soát chi phí.

## Bắt đầu phiên làm việc
Đọc [AGENTS.md](AGENTS.md), [PROJECT_STATE.md](PROJECT_STATE.md), [MEMORY.md](MEMORY.md), [ROADMAP.md](ROADMAP.md), [BACKLOG.md](BACKLOG.md), sau đó đọc ADR và handoff được chỉ định trong PROJECT_STATE.md. Đối chiếu chính sách và inventory mới nhất tại [infrastructure](https://github.com/kimdat546/infrastructure).

## Tài liệu
- [Product specification](docs/PRODUCT.md) và [Architecture](docs/ARCHITECTURE.md)
- [Quy trình lưu context](docs/CONTEXT.md)
- [Quy trình đào tạo AI](docs/TRAINING.md) và [Evaluation](evaluations/README.md)
- [Quy trình vận hành và nghiệm thu](docs/OPERATIONS.md)
- [Changelog](CHANGELOG.md)

Nguồn sự thật về thiết kế, mã nguồn, quyết định, tiến độ và đánh giá SysAdmin là repo này; nguồn sự thật về tài nguyên, quyền và chi phí là infrastructure. AI Academy là ý tưởng tương lai, chưa cần repository riêng.

Khởi tạo 2026-12-18. Prototype V0.1 offline [đạt nghiệm thu kỹ thuật](evaluations/2026-12-19-v01-review.md); chưa có deployment hoặc model đã huấn luyện. Không lưu bí mật hoặc dữ liệu vận hành nhạy cảm ở đây.

## Chạy prototype offline (không triển khai)

Từ clone trống trên Linux x86_64, xem [cách cài hai venv với lock CPython 3.13 và diễn tập phục hồi bốn DB fixture](docs/sessions/2026-12-26-recovery-other-machine.md). Không dùng lock macOS hoặc DB thật.
Xem [V0.1 offline guide](docs/V01_OFFLINE.md) và [test evidence (slice 1)](evaluations/2026-12-18-v01-offline.md), [test evidence (contracts)](evaluations/2026-12-18-v01-contracts.md).

Lịch sử hardening: [63-test evidence and acceptance matrix](evaluations/2026-12-18-v01-hardening.md), [handoff](docs/sessions/2026-12-18-v01-hardening.md).

### Mô phỏng chọn máy cho 4 GB RAM trong 30 phút

    python -m app.advisor --machines fixtures/machines.json --ram-decimal-gb 4 --minutes 30 --now 2026-12-19T06:00:00Z

Kỳ vọng chọn demo-xeon. 4 GB = 4.000.000.000 byte, làm tròn lên 3815 MiB, cộng 763 MiB dự phòng thành 4578 MiB.

[Chuyển đổi GB và GiB, cách tính chi phí và lịch sử SQLite](docs/V01_OFFLINE.md#chọn-máy-bằng-cli-tiếng-việt). Chỉ dùng fixture, không thực thi.

### V0.2 · SYS-011/012 offline

    python -m app.monitor fixtures/monitor.json --now 2026-12-19T06:00:00Z

CLI chỉ đọc một lô tổng hợp trong bộ nhớ. Tối đa 1 MB và 1.000 phần tử mỗi danh sách. Chỉ dùng slug công khai đã rà soát. Giờ UTC bắt buộc, độ chính xác tối đa microgiây. Ở chế độ mặc định, thiếu trường bắt buộc, nguồn khác fixture, tham chiếu sai, thời điểm quan sát tương lai hoặc mẫu xung đột làm cả lô bị từ chối (mã 2).

- Có thể thêm memory như [lô mẫu](fixtures/monitor.json). Mỗi mục mang meta và chuỗi meminfo ASCII tối đa 65536 byte. Chỉ dùng bản đã làm sạch. Theo từng máy, giữ tối đa 96 mẫu dưới 24 giờ trong RAM, không ghi DB. Mẫu RAM quá hạn không cung cấp dung lượng hiện tại. RAM không chứng minh kết nối.
- Dùng --snapshot để đọc cùng dạng lô với mọi source là sanitized-export. Dùng --manual-finance nếu tệp chỉ có providers, costs và quotas với nguồn đó. Đây là dữ liệu tự khai, chưa xác minh. Cả hai chế độ cần --now UTC.
- Mỗi máy lấy sự kiện mới nhất theo thời điểm quan sát. Trước giây 900, heartbeat còn mới, disconnected là bằng chứng mô phỏng mất kết nối. Từ đúng giây 900 cả hai quá hạn, kết nối chưa biết. Monitor, placement và capacity theo cùng [quy tắc Machines](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte). Thiếu mẫu là chưa biết.
- Trong từng danh sách, cùng ID và thời điểm phải giống hệt sau chuẩn hóa. Mẫu cũ đến muộn không ghi đè. ID tài chính đại diện một dòng ổn định trong một kỳ. Đổi kỳ hoặc phạm vi phải đổi ID và tham chiếu khoản hay quỹ. Trong một lô, nếu used đã biết giảm trong cùng chuỗi quota, từ chối lô vì chưa phân biệt được reset với đính chính.
- Mỗi máy giữ một source_ref trong lô. Dùng giờ lấy mẫu, không dùng giờ nhận. Không suy ra mất kết nối từ mẫu cũ.
- Fixture monitor mới bắt buộc kind=detail, charge_ref và credit_scope (có thể null) cho phí, pool_ref cho quota. Mỗi charge_ref hoặc pool_ref định danh duy nhất một khoản hoặc quỹ trong kỳ trên toàn lô, gắn với một ID. Mỗi credit_scope khác null chỉ thuộc một dòng phí. Thiếu phạm vi thì số credit chưa biết. Fixture monitor cũ cần bổ sung trường. Hợp đồng context V0.1 giữ nguyên.
- Chỉ cộng chi tiết độc lập cùng nguồn, nhà cung cấp, dự án, kỳ, giờ lấy mẫu, loại phí và tiền tệ. Dự án hoặc loại phí chưa rõ thì hiển thị riêng. Mỗi quỹ quota báo riêng. Quá hạn hoặc hết kỳ thì hạn mức còn lại chưa biết.
- Một micro bằng một phần triệu đơn vị tiền. Từng cột cộng riêng, bất kỳ null nào khiến tổng cột chưa biết. Credit theo từng dòng, không trừ vào hóa đơn. Hạn mức còn lại âm biểu thị vượt mức tại thời điểm chụp. Kỳ kết thúc và credit hết hạn ngay tại mốc cuối. Dữ liệu tài chính quá 24 giờ được gắn nhãn quá hạn theo V0.1. Báo cáo không xác nhận số dư khả dụng hoặc quyền chi tiêu.

[Bằng chứng ban đầu](evaluations/2026-12-19-v02-offline.md) và [thay đổi TTL, phép đo local](docs/sessions/2026-12-20-telemetry.md)

[Đề xuất MCP offline và điều kiện tích hợp](docs/SYS-023.md)

### SYS-014 · Tra cứu hướng dẫn giả lập từ gốc repo

    python -m app.retrieval "Bàn giao ca cần ghi gì?" --now 2026-12-19T06:00:00Z

Xem status trước khi dùng dẫn chứng. Khi thiếu căn cứ, các đoạn còn hiển thị chỉ để đối chiếu. [Nguồn giả lập, giới hạn và cách kiểm thử](evaluations/2026-12-19-retrieval.md).

### Tư vấn chỉ đọc trên fixture công khai

    python -m app.consult "Bàn giao ca cần ghi gì?" --now 2026-12-19T12:00:00Z
    python -m evaluations.replay

CLI chỉ in kết quả cuối, không gọi model. `quote` là nguyên văn từ fixture kèm [id] trong text, id, tài liệu, giờ quan sát và giờ xét. `abstain` là từ chối. Khi truyền hàm phản hồi offline vào `consult`, chỉ câu khớp nguyên đoạn và đúng mã trong ngoặc vuông mới nhận nhãn `model`. Chỉ hiển thị `Review.final`. [Handoff và số liệu phát lại](docs/sessions/2026-12-20-consult.md).

Khi tra hướng dẫn, `reason=no_responder` cho biết ứng dụng trích trực tiếp vì không có hàm phản hồi. `reason=unverified` cho biết câu sinh không đạt kiểm tra và ứng dụng đã trích dự phòng. [Đối chứng 20 ca công khai và kiểm tra CLI](docs/sessions/2026-12-20-consult-default.md).

### V0.4 và V0.5 · Kiểm tra sự cố trước khi chọn máy

    .venv/bin/python -B -m app.consult "Máy nào đang có sự cố?" \
      --fixture fixtures/dashboard.json --evidence fixtures/capacity-limits.json \
      --now 2026-12-20T06:00:00Z --text
    .venv/bin/python -B -m app.placement fixtures/placement.json --at 2026-12-20T05:15:00Z
    .venv/bin/python -B -m evaluations.incidents

- Với câu “Máy nào đang có sự cố?” hoặc “Kiểm tra sự cố”, consult chỉ đọc mẫu và bằng chứng bổ sung nếu có. Không cần job, không đọc hóa đơn hay xét quyền chạy. Bỏ `--text` để xem `machines[].incidents`, gồm mức độ, nguồn, giờ quan sát, trường đo, điều kiện, giả thuyết nếu có và bước kiểm tra chỉ đọc.
- Lệnh đầu chưa thấy cảnh báo trên các chỉ số đã cung cấp. Bỏ `--evidence` sẽ thấy thiếu trạng thái, CPU cấp được và bộ đếm OOM. Với Dashboard, `pressure_sensors` liệt kê cảm biến có số đo, mảng trống dẫn đến `incomplete`, null khi mẫu hết hạn. Không suy diễn tín hiệu bị thiếu. Lệnh placement dùng dạng tệp riêng, ví dụ trên chạm đúng giây 900 nên trả `queue`.
- Khi hỏi chọn máy với cùng mẫu, mọi sự cố đều loại máy đó, gồm cả `conflict` và `incomplete`. Các máy còn lại phải qua kiểm tra quyền, privacy, tài nguyên, thời hạn và ngân sách. Capacity còn kiểm hóa đơn và quota. Ưu tiên phí phát sinh thấp, rồi RAM dư nhiều, rồi mã máy tăng dần. Không có máy phù hợp thì `queue` chỉ là đề xuất chờ.
- [Nguồn ngưỡng, quy tắc mô phỏng và kết quả 31 ca giả lập](docs/sessions/2026-12-20-incidents.md). Số đo tức thời không cho biết xu hướng dài hạn. Chỉ dùng tệp công khai hoặc đã làm sạch, không trộn fixture với dữ liệu xuất thủ công.

### Hỏi bằng tiếng Việt về máy, quyền và chi phí

    .venv/bin/python -m app.consult "Tôi cần 4 GB RAM trong 30 phút, nên chọn máy nào?" \
      --fixture fixtures/dashboard.json --evidence fixtures/capacity-limits.json \
      --finance fixtures/capacity-finance.json --now 2026-12-20T06:00:00Z --text

Với bộ mẫu này, CLI đề xuất **lab**. Máy có 4578 MiB khả dụng, vừa bằng 3815 MiB yêu cầu cộng 763 MiB dự phòng. Quyền ghi nhận cho phép dùng máy trong 60 phút. Quota còn 30 phút. Ước tính phát sinh 0 USD theo giả định phí cố định của fixture. Điện và phí cố định tính riêng. Bỏ `--finance` để xem quyết định chờ vì thiếu hóa đơn và quota. Đổi giờ xét sang `2026-12-20T06:15:00Z` để xem mẫu máy quá hạn.

- Dùng một lượng RAM nguyên theo GB hoặc GiB và thời lượng nguyên theo phút hoặc “nửa giờ”. Ví dụ “Máy nào chạy được job 4GB trong nửa giờ?” hoặc “30 phút với 4 GiB RAM, máy nào phù hợp?”. Có thể gõ không dấu. Cú pháp giới hạn, cần khớp cả câu. Dùng `--cpu`, `--disk-mib`, `--privacy` cho các yêu cầu khác.
- Dùng cùng định dạng tệp và mặc định tài nguyên như `app.capacity` bên dưới. Có thể thay `--fixture` bằng `--snapshot` cho dữ liệu đã làm sạch. Cần giờ UTC để phát lại. CLI này chỉ đọc tệp, không truy cập live hay ghi lịch sử.
- Bỏ `--text` để lấy JSON. `kind=rules` đi kèm quyết định `recommend` hoặc `queue`, mã lý do và `citations` theo từng máy. Cả hai trả mã 0, không giao việc. Với nguồn capacity, câu ngoài cú pháp hoặc lô không hợp lệ trả `abstain` và mã 2. Không dùng trích đoạn thay bằng chứng thiếu.
- Tư vấn capacity không gọi model. Tra hướng dẫn giữ chế độ `quote` hoặc `abstain` ở trên. [Bằng chứng và giới hạn](docs/sessions/2026-12-20-consult-capacity.md).

### Kiểm tra 4 GB trong 30 phút và xem lịch sử

Chạy tại gốc dự án với Python trong virtualenv. Tạo thư mục .local nếu cần.

    mkdir -p .local
    python -m app.capacity --fixture fixtures/dashboard.json \
      --evidence fixtures/capacity-limits.json --finance fixtures/capacity-finance.json \
      --ram-decimal-gb 4 --minutes 30 --now 2026-12-20T06:00:00Z \
      --history .local/decisions.sqlite
    python -m app.advisor --show-history --history .local/decisions.sqlite --json

Fixture chọn lab, vừa đủ 4578 MiB sau dự phòng và 30 phút quota. Bỏ --finance để thấy queue. CLI yêu cầu chọn --ram-decimal-gb hoặc --ram-gib. Mặc định 1 CPU, 512 MiB đĩa cộng 1024 MiB dự phòng, dữ liệu private và trần phát sinh USD 0. Có thể chỉ định --cpu, --disk-mib, --privacy. Tất cả quyết định đều là dry-run, không đặt chỗ hoặc gửi job.

- Dùng --snapshot thay --fixture để đọc mảng mẫu Dashboard đã làm sạch. Cất tệp riêng trong .local. Chỉ dùng slug công khai. Đặt source của các dòng đi kèm thành sanitized-export. Nhãn nguồn tệp do người nhập khai báo. Có thể bỏ --now để dùng giờ hệ thống. Có --now thì clock=replay.
- Lệnh này chỉ đọc tệp. Để đọc máy qua mạng, dùng [client MCP](#client-mcp-chỉ-đọc-số-liệu-máy-macos) với tool cố định `get_machine_capacity`.
- Mã 0 đi kèm recommend hoặc queue. Lỗi truy cập, dữ liệu xung đột, sai hợp đồng hay lỗi DB trả mã 2. Không dùng lại mẫu cũ. --history tùy chọn lưu yêu cầu, nguồn, thời điểm, kết quả và lý do vào DB cục bộ, không lưu payload Dashboard hoặc chi tiết tài chính. DB tồn tại tới khi chủ quản lý theo chính sách lưu giữ. Chỉ dùng DB riêng tin cậy, chưa chống sửa.

Xem [hợp đồng, giới hạn và bằng chứng](docs/sessions/2026-12-20-capacity.md) và [tình trạng MCP](docs/SYS-023.md).

### V0.6 · Dự toán và quota qua gateway ngoại tuyến

[app.gateway](app/gateway.py) là thư viện mô phỏng riêng. [Ví dụ có kiểm thử](tests/test_gateway.py) dùng SQLite tạm, yêu cầu `drill.Task`, `MockApproval`, đồng hồ UTC và adapter giả chỉ trả trạng thái dùng lượt. Không có thông tin xác thực, kết nối nhà cung cấp hay quyền chạy thật. Tra hướng dẫn qua `app.consult` vẫn đi thẳng đến trích dẫn hoặc từ chối.

1. Tạo DB trống bằng `initialize`, dùng `register` ghi các kỳ fixture theo thứ tự, không chồng lấn. Dùng một DB chung cho các yêu cầu và một kết nối riêng cho mỗi worker. Ngân sách mặc định 0 micro-USD. Mỗi kênh có quỹ lượt, nguồn, hạn và quyền mô phỏng riêng. Thuê bao chỉ để quan sát.
2. Dùng `estimate` để xem tuyến và phí dự kiến. `execute` kiểm lại điều kiện khi giữ chỗ. Adapter mặc định và `FixtureAdapter` chạy trong [tiến trình con có hạn một giây](docs/OPERATIONS.md#watchdog-cho-adapter-mô-phỏng) mỗi lần gọi. Callback Python tự truyền chỉ dùng cho test đồng bộ và có thể chặn tiến trình cha. `statement` tách số lượt, phí đã dùng và đang giữ. Mỗi lượt có giá cố định theo fixture. Thiếu giá hoặc quota thì loại tuyến.
3. Dùng `pending` trên kết nối chỉ đọc để xem các khoản giữ ở mọi kỳ. Hết giờ hoặc ngắt tiến trình vẫn giữ cả tiền và lượt. Khi có bằng chứng giả lập khớp lần gọi, dùng `reconcile` cho `unknown`. Với `reserved` sau gián đoạn, dùng `recover` trên DB tệp khi tất cả worker đã dừng. Giữ nguyên tệp khóa phụ của gateway. [Khi cha mất](docs/OPERATIONS.md#khi-cha-mất-trong-lúc-gọi-adapter), worker fixture cần giữ khóa chia sẻ đến lúc thoát. [Kiểm thử Linux ARM64](docs/sessions/2026-12-21-linux-319.md) đã xác minh chặn phục hồi sớm và giữ quota cả ở giá 0 trên fixture. Xem [quy trình đối soát và giới hạn](docs/sessions/2026-12-20-gateway-recovery.md).

Nếu đang dùng [bản sao có thể thiếu giao dịch](docs/OPERATIONS.md#gateway-khi-bản-sao-có-thể-thiếu-giao-dịch), chỉ đọc để đối chiếu. Danh sách `pending` trống không đủ căn cứ để gọi lại hay sử dụng số dư.

### Tư vấn từ lịch sử M6 của Infrastructure (chỉ đọc, ngoại tuyến)

Từ gốc repo, với các phụ thuộc Python đã cài, phát lại [mẫu tổng hợp v1](https://github.com/kimdat546/infrastructure/blob/427a2d4be4c89824c56fee50f161d2bb33a93529/fixtures/placement/machine-evidence-v1.example.json):

    python -m app.consult "Tác vụ 4 GB RAM trong 30 phút nên chạy ở đâu, có phát sinh chi phí không?" --machine-evidence fixtures/machine-evidence-v1.example.json --now 2027-01-15T08:00:00Z --text

Đổi `4 GB` thành `4 GiB` để đối chiếu: 4.000.000.000 so với 4.294.967.296 byte. Cả ba máy trong **mẫu giả** có RAM khả dụng thấp nhất trong 24 giờ là 4 GiB; đủ mức yêu cầu gốc nhưng dưới cả hai mức tính cả dự phòng của advisor (4578 / 4916 MiB). CPU 15% là trung bình **đã dùng**, không phải CPU rảnh. Không chọn máy: kể cả lịch sử đẹp hơn cũng không chứng minh RAM có thể cấp phát trong 30 phút hay chi phí bằng 0.

Bỏ `--text` để xem JSON và lý do theo máy. `--now` là giờ đối chiếu độc lập; so mốc xuất, cutoff và mốc cuối từng máy với biên M6 300 giây, không dựa riêng vào nhãn “covered” trong tệp. Cửa sổ provisional, thiếu ô hoặc thiếu CPU/RAM không đủ để so mức RAM; null vẫn là chưa biết. Giờ phát lại trên chỉ để tái lập ví dụ, không làm mới dữ liệu. Chỉ nhận bản xuất CLI `infra.placement.machine_evidence` v1; sai kiểu/đơn vị, nguồn lẫn với hóa đơn/quyền, đầu ra refused hoặc khóa trùng đều bị từ chối. Không truy vấn số đo tức thời, quota, MCP hay dịch vụ. Đây không phải quyền chạy hoặc đặt chỗ.

### Đọc machine_capacity v1: ứng viên tạm thời, không quyết định thay người dùng

Mẫu tổng hợp được sao đúng byte từ [Infrastructure tại cff6428](https://github.com/kimdat546/infrastructure/blob/cff6428/fixtures/placement/machine-capacity-v1.example.json). Chạy ngoại tuyến:

```sh
python -m app.consult 'Tác vụ 4 GB RAM trong 30 phút nên chạy ở đâu, có phát sinh chi phí không?' --machine-capacity fixtures/machine-capacity-v1.example.json --now 2027-01-15T08:00:00Z --text
```

Đổi `GB` thành `GiB` để so sánh. Mẫu có 4 GiB khả dụng nhưng cả ba máy đều thiếu khi cộng dự phòng: 4578 MiB cho 4 GB, 4916 MiB cho 4 GiB. Trong lệnh trên, bỏ `--now` để đánh giá bằng giờ UTC hệ thống; mẫu chỉ mới khi tuổi thực trong [0,420] giây. Mẫu cũ hiển thị số nhưng không xếp hạng. Với việc **≤60 phút**, RAM khả dụng mới phải đủ cả dự phòng và đĩa gốc phải còn **≥20.000.000.000 byte (20 GB)**; thiếu số đo đĩa thì không xếp hạng. Áp lực là mức cảnh báo **xấu nhất từ các chỉ số tổng hợp trong 24 giờ**, không phải áp lực hiện tại: SQL dùng CPU trung bình, PSI/nhiệt cực đại, dung lượng đĩa tối thiểu. Nếu thiếu độ phủ, `pressure_at_reference` chưa rõ nhưng `window_pressure` có thể vẫn ghi nhận cảnh báo. Việc ngắn xếp ứng viên theo mức thận trọng hơn của hai trường: thấp → trung bình → chưa rõ → cao; sau đó ưu tiên lịch sử RAM đủ dự phòng, RAM trống hiện tại cao hơn, rồi ID. Nếu RAM từng xuống dưới mức cần, hãy đọc lại số liệu ngay trước khi chạy.

Với việc **>60 phút** (ví dụ thay `30 phút` bằng `3 giờ`), còn phải có cửa sổ đủ bằng chứng và RAM thấp nhất 24 giờ ≥ mức cần; nếu một trong hai trường áp lực cao/chưa rõ thì không là ứng viên. Không có bảo đảm cho cả thời lượng. Nguồn đối chiếu: [tính các chỉ số trong 24 giờ](https://github.com/kimdat546/infrastructure/blob/f91bab57cbbf82e2cb7e7b4a0a95404f12cfe6b1/crates/infra-finops-json/src/placement_window.sql), [classify và ngưỡng đĩa](https://github.com/kimdat546/infrastructure/blob/f91bab57cbbf82e2cb7e7b4a0a95404f12cfe6b1/crates/infra-finops-json/src/placement.rs#L90-L176), [hai trường áp lực v1](https://github.com/kimdat546/infrastructure/blob/f91bab57cbbf82e2cb7e7b4a0a95404f12cfe6b1/crates/infra-finops-json/src/placement/evidence.rs#L49-L79). Infrastructure v1 gửi cụm từ cố định hoặc mẫu số; client chỉ giữ mã cục bộ tương ứng với danh sách cho phép, hiển thị lời Việt; chuỗi khác thành một mã chung “lý do khác”, không lưu nguyên văn. Bản chữ dùng đơn vị người hỏi: RAM trống làm tròn xuống, RAM cần làm tròn lên tới hai chữ số; các phép so sánh và trường byte trong JSON vẫn chính xác. `app.consult` chỉ đọc tệp, không gọi MCP. Thiếu độ phủ lịch sử không chứng minh RAM đủ cả khoảng; số đo hiện tại cũng không bảo đảm cho cả 30 phút. Không chọn máy, giữ chỗ hay cấp quyền chạy.

**Tiền thuê máy:** Theo xác nhận của chủ dự án ngày 23/12/2026, Mac và ThinkPad là máy có sẵn, còn VPS đã trả tiền thuê theo năm. Khi có ứng viên trong ba máy này, hai CLI báo không phát sinh tiền thuê máy thêm. Tiền điện chưa đo và dịch vụ trả phí do tác vụ tự gọi không nằm trong kết luận này. Khi không có ứng viên, không suy ra chi phí chạy ở nơi khác.

Trong JSON tư vấn, `local_machine_rental` nêu phạm vi máy, kết luận về tiền thuê và nguồn xác nhận cục bộ; trường này là `null` khi không có ứng viên. Đây không phải báo giá từ MCP: dữ liệu đầu vào không đổi, `cost.status` và `quota.status` vẫn là `unknown`, `cost.incremental_usd` vẫn là `null`.

### Tư vấn theo thứ tự Workers Free / Docker Sandbox cloud → GitHub Actions → VPS → ThinkPad/Mac

Mặc định lệnh chỉ tư vấn ngoại tuyến; chỉ đọc MCP nếu cho phép rõ ràng. Không gọi `sbx` hoặc chạy tác vụ. Xem [bảng giới hạn và nguồn](docs/placement-limits.md). Ví dụ job build/test của repo public, 4 GB trong 30 phút:

```sh
python -m app.placement_priority --kind repo-job --repo public --sensitive no --internal-network no --ram-mb 4000 --minutes 30 --file fixtures/machine-capacity-v1.example.json --replay-at 1800000000 --text
```

- Khai báo `--kind http|cron|repo-job|generic`, `--repo public|private|none`, dữ liệu riêng/secret (`--sensitive yes|no`) và cần mạng riêng (`--internal-network yes|no`). `repo-job` là việc thuộc vòng đời của phần mềm trong chính repo, chạy được trên Linux chuẩn, không phải việc chung có lưu script trên GitHub. `http` là lần gọi giữ kết nối, không phải tác vụ nền.
- Với HTTP/cron, thêm `--worker-cpu-ms` (ngân sách CPU cho một lần gọi, làm tròn lên đến ms) và `--requests-per-day` (nhu cầu tối đa/ngày). Ví dụ `--kind http --repo none --ram-mb 64 --minutes 1 --worker-cpu-ms 5 --requests-per-day 100` cùng các cờ dữ liệu/mạng như trên.
- Cùng hạng đầu với Workers là Docker Sandbox **cloud**. Với việc khác hoặc vượt trần Workers, ước tính credit từ cỡ máy nhỏ nhất đủ RAM sau dự phòng và thời lượng. Ví dụ 4 GB/30 phút cần Medium 8 GiB, khoảng 0,14 USD credit. Nếu biết số credit compute còn dùng được, khai báo `--docker-credit-usd 0.14`; khai báo `0` để bỏ qua. Không khai báo thì chỉ đề xuất có điều kiện, không giả định tiền khuyến mại còn nguyên hay phí chắc chắn bằng không. Không khởi chạy sandbox. Nếu hết credit giữa chừng, sandbox vẫn chạy và có thể bị tính phí; phải dừng khi xong.
- Không đo số dư quota. Nếu đã biết là hết, thêm `--workers-quota-exhausted` hoặc `--private-compute-exhausted`. Nếu chưa rõ, kết quả ghi **có điều kiện** và nêu nơi kế tiếp đủ bằng chứng nếu có. Giới hạn RAM Actions (16 GB public, 8 GB private, hệ thập phân) tính cả phần RAM dự phòng. Repo private không đồng nghĩa với việc được phép gửi dữ liệu riêng tới cloud.
- `--ram-mb` dùng MB thập phân; 4 GB = 4000 MB. Thiếu tệp thì ba máy là chưa rõ, tệp sai bị từ chối. Bỏ `--replay-at` để dùng thời gian hệ thống. Bỏ `--text` để xem JSON. Luôn chỉ là tư vấn; máy có số đo mới không đồng nghĩa với giữ chỗ hoặc bảo đảm dung lượng. Trên 60 phút dùng lệnh tư vấn ba máy cũ.

**Hỏi bằng tiếng Việt hoặc đọc số đo qua MCP.** Câu hỏi chỉ cung cấp RAM và thời lượng; vẫn phải khai báo loại việc, repo, dữ liệu riêng và mạng nội bộ. Không dùng cùng câu hỏi với `--ram-mb` hoặc `--minutes`. 4 GB = 4.000.000.000 byte; 4 GiB = 4.294.967.296 byte, không làm tròn về MB.

```sh
# Mẫu giả ngoại tuyến
python -m app.placement_priority '4 GiB RAM trong 30 phút nên chạy ở đâu?' --kind generic --repo none --sensitive no --internal-network no --file fixtures/machine-capacity-v1.example.json --replay-at 1800000000 --text

# Opt-in trên Mac, với URL chính chủ đã kiểm tra; đã đọc thật thành công ngày 23/12/2026
python -m app.placement_priority '4 GB RAM trong 30 phút nên chạy ở đâu?' --kind repo-job --repo public --sensitive no --internal-network no --mcp-url "$OWNER_VERIFIED_MCP_URL" --allow-network --text
```

`--mcp-url` không đi cùng `--file` hay `--replay-at`. Không khai báo `--allow-network` thì không đọc Keychain, cache hay mạng. Khi thiếu thông tin việc hoặc quá 60 phút, không gọi MCP; việc HTTP/cron gửi lên cloud cần khai báo thêm CPU và số request trước khi đọc MCP. Khi hợp lệ, gọi đúng một lần bộ đọc hiện có, kể cả khi nhận lỗi 429; số đo trong cache được tính lại tuổi theo đồng hồ hiện tại. Không tự gửi lại. Nếu không lấy được số đo, vẫn có tư vấn cloud, còn ba máy là **chưa rõ**. Mã thoát **3** và trường JSON `machine_evidence_error` cho biết đọc không thành công; lỗi tham số hoặc tệp trả **2**. Mã **0** gồm tư vấn hoàn chỉnh hoặc câu hỏi bổ sung/ngoài giới hạn chưa cần đọc. `source` cho biết đường đọc (`offline_file`, `mcp_or_private_cache` hoặc `none` nếu không đọc). `execution_authorized` luôn là `false`.

### Client MCP chỉ đọc số liệu máy (macOS)

Đã gọi thật thành công từ Mac ngày 23/12/2026 bằng service token chỉ đọc. Chỉ dùng URL HTTPS `/mcp` chính xác đã kiểm tra với chủ, không lấy URL từ đầu ra AI. Lệnh sau cần macOS login Keychain đã cấu hình, service `ai-sysadmin.infra-mcp`, hai mục generic password có account `cf-access-client-id` và `cf-access-client-secret`. Không đặt hai giá trị này trong shell, argv, biến môi trường hay tệp.

```sh
python -m app.machine_capacity '4 GB trong 30 phút' --mcp-url "$OWNER_VERIFIED_MCP_URL" --allow-network --text
```

Không cờ thì không truy cập mạng/Keychain. Chỉ POST JSON-RPC `tools/call get_machine_capacity {}` qua TLS tới URL chỉ định, không theo redirect, proxy, cookie hoặc session; chỉ hỗ trợ phản hồi JSON của Worker đã chốt, không phải client MCP đa dụng. Không dùng `--replay-at` khi đọc MCP. Cache riêng từng đích trong `.local/capacity-mcp` (thư mục 700, tệp 600, có khóa liên tiến trình), chỉ chứa phép chiếu đã kiểm và không lưu chuỗi lý do tự do. Mỗi lần đọc lại đều tính tuổi hiện tại. Không poll nền; tối thiểu 300 giây giữa hai lần thử tới một đích. Khi bị 429, ghi thời điểm chờ theo `Retry-After` (ít nhất 300 giây, tối đa 1 giờ cho cả số giây và ngày HTTP), trả “chưa lấy được dữ liệu”, không retry trong cùng lần gọi. Đã đo cục bộ khoảng 7.796 dòng D1 mỗi lần không cache; đây không phải báo giá. Giới hạn phản hồi 96 KiB và một hạn chung 5 giây cho DNS, toàn bộ địa chỉ TCP, bắt tay TLS và đọc phản hồi; không đặt lại timeout cho từng IP. DNS của hệ điều hành không hủy được: nếu hết hạn, CLI ngừng chờ; luồng DNS còn lại không thể kết nối hoặc gửi token, tối đa một luồng tra cứu mỗi tiến trình.

TLS kiểm chứng chỉ và hostname bằng bộ CA Mozilla trong gói `certifi` của lock macOS/Linux, không lấy thêm CA từ môi trường hoặc Keychain. Keychain chỉ cấp thông tin đăng nhập. Không bật ghi khóa phiên qua `SSLKEYLOGFILE`; `SSL_CERT_FILE` và `SSL_CERT_DIR` không thay đổi nguồn CA. Từ chối hostname kết thúc bằng dấu chấm trước khi đọc Keychain hoặc tạo cache.

### SYS-019: diễn tập chạy test repo bằng Docker Sandbox **giả**

Không bật Docker, không gọi `sbx` hay mạng, không tiêu credit. Chỉ một việc là
test repo này tại SHA đầy đủ. Các lệnh sau dùng **một sổ giả** trên Linux/macOS:

```sh
python -m app.sandbox_executor init --total-cap-microusd 300000
python -m app.sandbox_executor plan --job repo-pytest --commit "$(git rev-parse HEAD)" \
  --ram-mb 4000 --minutes 30 --cap-microusd 150000 --expires-in 600
# Đọc plan. Chỉ khi đồng ý, dán SHA-256 đã in vào dòng nhập sau:
read -r DIGEST
python -m app.sandbox_executor approve --digest "$DIGEST"
python -m app.sandbox_executor run --digest "$DIGEST" --fixture success
python -m app.sandbox_executor pending
# Chỉ khi có lượt dở dang: đối chiếu đúng digest; không chạy lại job.
python -m app.sandbox_executor reconcile --digest "$DIGEST" --fixture success
```

Có thể dùng `--dir <THƯ_MỤC_0700>` trước tên lệnh để tách diễn tập. Thử
`--fixture timeout` hoặc `unknown_state` với kế hoạch và lượt duyệt mới.
Không truyền `--fixture` thì bị từ chối; đề xuất từ `placement_priority`
không có quyền chạy. [Thiết kế, mã thoát, giới hạn và checklist Mac](docs/sandbox-executor.md).


**Bước 2: chuẩn bị driver sbx v0.57.0, vẫn khóa chạy thật.**
Lệnh `--mode real init/plan/approve/pending` dùng một sổ riêng; plan ghim
Python 3.13 manifest, platform, version CLI và ba hostname yêu cầu; policy
tài khoản **allow-all**, không phải allowlist đóng. Chỉ test repo công khai. `--mode real
run/reconcile` luôn từ chối, kể cả kèm `--fixture`. Test adapter chỉ dùng
executable giả, có kiểm timeout, giới hạn output, stop theo ID, không truyền
secret/env host (chỉ HOME của chủ được chỉ định tường minh cho login CLI). Khi chủ đã độc lập xác nhận sandbox không còn chạy, lệnh
`--mode real attest-stopped --digest … --seconds … --confirm-owner-stopped`
ghi chi phí ước tính và audit riêng; không coi đó là bằng chứng provider.
Chủ đã đọc schema stopped và version v0.57.0; schema running/expiry, tạo/dừng
và image shell chưa kiểm thật. Xem
[argv đầy đủ và các gate Mac trước khi mở](docs/sandbox-executor.md#bước-2-driver-sbx-chưa-mở-24122026).
