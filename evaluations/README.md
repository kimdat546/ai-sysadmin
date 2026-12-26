# Evaluation and release evidence

## Ma trận nghiệm thu V1.0

**Cập nhật 26/12/2026:** V1.0 chờ chủ duyệt với phạm vi thu hẹp, xem [ghi chú phát hành](../docs/RELEASE-1.0.md). Ma trận dưới đây là trạng thái ngày 21/12.

**V1.0 chưa đạt, 21/12/2026 ICT.** [442/442 ca chọn lọc trên Linux ARM64](../docs/sessions/2026-12-21-clean-release.md) tại 3551366, gồm E2E, phục hồi bốn DB vào runtime cài mới và rollback gói sau một giao dịch mới. Toàn bộ dùng fixture công khai trên cùng VM. Chưa chạy toàn repo tại mốc này. [V0.1](2026-12-19-v01-review.md) đã đạt kỹ thuật trong phạm vi fixture.

| Phạm vi | Bằng chứng hiện có | Phần còn mở |
|---|---|---|
| V0.2 · SYS-011/012/023 | [Đã đo bộ đọc local](../docs/sessions/2026-12-20-telemetry.md), kiểm heartbeat, hết hạn từ giây 900, kỳ và quỹ trên fixture. [GET Dashboard thật](../docs/sessions/2026-12-20-capacity.md) trả dữ kiện để CLI quyết định `queue`. Đường live trong test dùng mock. | Chưa đo collector trên máy nguồn được duyệt, chưa chốt retention, quyền và độ đầy đủ của billing/quota. [MCP capacity](../docs/SYS-023.md) đã đọc thật ngày 23/12/2026, nhưng chi phí và quota còn `unknown`. GET trước đây không cấp quyền chạy. |
| V0.3 · SYS-013/014 | [Pilot ARM64](../docs/sessions/2026-12-20-cloud-arm64.md) Qwen3-1.7B đúng ý 4/6, trọn 0/6. [Thử callback](../docs/sessions/2026-12-20-cloud-results.md) nhận trực tiếp 0/6 lần gọi, kết quả cuối 12/12 nhờ 6 trích dự phòng và 6 từ chối trước gọi. [Mặc định](../docs/sessions/2026-12-20-consult-default.md) 9 trích, 11 từ chối, không gọi model. | Chưa chứng minh lợi ích của model hay chất lượng độc lập về chọn tool, đối số, dẫn nguồn và từ chối. [So sánh trên Mac 23/12](2026-12-23-local.md) cho Qwen3-VL-2B đúng ý 5/6, 1.7B 4/6, chưa model nào đủ tốt để tư vấn trực tiếp. |
| V0.4–0.5 · SYS-015/016 | [Cùng 31 ca tổng hợp](../docs/sessions/2026-12-20-incidents.md), mã 130ae2a khớp 23, sau sửa khớp 31. [Đã rà tĩnh từng ca](2026-12-20-incident-review.md). [Placement](../app/placement.py) và [capacity](../app/capacity.py) kiểm sự cố, quyền, privacy, độ mới, dung lượng và căn cứ tài chính. Có chọn lại và queue, chỉ dry-run. | Chờ xác nhận ngưỡng theo máy và lịch sử có nhãn độc lập. Một snapshot và quyết định mô phỏng chưa chứng minh khả năng giữ tài nguyên thực. |
| V0.6 · SYS-017 | [Gateway SQLite](../docs/sessions/2026-12-20-gateway.md) tách kênh và thuê bao. Kiểm giá, quota, quyền, privacy và ngân sách trong giao dịch ghi trước khi gọi. Chỉ chuyển tuyến sau `UNUSED` và xét lại điều kiện trong cùng kỳ. Đã kiểm cạnh tranh, phát lại và [gián đoạn](../docs/sessions/2026-12-20-gateway-recovery.md). | Adapter giả, một giá cố định mỗi lượt. Chưa xác thực chứng từ, đo sử dụng hay đối soát nhà cung cấp. [Watchdog](../docs/sessions/2026-12-20-adapter-watchdog.md) dừng được worker fixture treo. Callback Python cũ vẫn đồng bộ. [Consult](../app/consult.py) mặc định không qua gateway. |
| V0.7 · SYS-018 | [Phiếu rà dữ liệu](../docs/TRAINING.md) và [bộ kiểm metadata](manifest.py) với ví dụ giả. | Thiếu dữ liệu được duyệt và tập test độc lập cho nhiệm vụ dự kiến. Chưa huấn luyện, so với baseline hay xác minh bản quay lui. |
| V1.0 · SYS-019 | [Drill](../app/drill.py) chỉ cho `quote-handover`. MockApproval gắn hash task và runbook, hiệu lực tối đa 5 phút. [Test](../tests/test_drill.py) kiểm sai phạm vi, hết hạn, trùng khóa, health của trích dẫn và rollback biên nhận khi trễ. Đối chiếu audit `recorded` với receipts. | Chưa xác thực người duyệt, giới hạn đồng thời và cách ly tác vụ thật, watchdog, cleanup, healthcheck và hoàn tác tác động thật. Sửa đồng bộ cả hai bảng có thể qua kiểm tra. Khóa ghi SQLite không giới hạn số adapter đang chạy. |
| V1.0 · SYS-020 | [14 ca mới](../docs/sessions/2026-12-21-clean-release.md) kiểm chuỗi CLI, API ASGI, lịch sử, approval, gateway, drill và phục hồi sau khi loại bỏ nguồn. Cài gói đã chốt hash, chặn writer cạnh tranh trong diễn tập, phát hiện bản cũ và trộn. Rollback 200 → 503 → 200 giữ giao dịch mới và hai khoản chưa rõ, phát lại không gọi adapter. | Cùng VM và UID, khóa hợp tác, mốc cùng nguồn. Chưa phục hồi trên hệ thống vật lý hoặc VM độc lập, chưa có chứng từ ngoài nguồn, kiểm soát ghi liên máy, E2E tác vụ thật được phép, review an toàn và riêng tư, đối soát tài nguyên và chi phí hay chủ nghiệm thu. |

### Phân biệt đối soát với hoàn tác

[Mã a78b8d4](../app/gateway.py) bổ sung phần phục hồi còn thiếu ở 254edbe. `pending` liệt kê khoản giữ trên mọi kỳ, kể cả của worker đang chạy. Cả hai trạng thái dưới đây giữ tiền và lượt, chặn gọi lại cùng khóa kể cả khi đổi kỳ. Hết giờ hoặc worker thoát không chứng minh đã dùng hay chưa dùng.

| Trường hợp | Điều đã kiểm trên fixture | Rủi ro còn lại |
|---|---|---|
| `unknown` sau ngoại lệ thông thường, timeout được báo hoặc kết quả không hợp lệ | `reconcile` nhận đúng Attempt và kết quả cuối. Backup giữ khoản chưa rõ. | Worker mô phỏng quá hạn một giây thực chuyển thành `unknown` nếu cha ghi được kết quả. Mốc 5 giây của gateway chỉ xét việc chuyển tuyến sau `UNUSED`. |
| `reserved` sau khi worker thoát trong adapter | [Test thoát đột ngột](../tests/test_gateway.py) dùng `os._exit(73)`. Mở lại DB tệp, `recover` cần khóa độc quyền trên `.workers` và FixtureReceipt khớp kỳ gốc, định danh, giá, 0 hoặc 1 lượt và phí tương ứng. Lặp cùng kết quả không ghi, xung đột bị chặn, không gọi lại adapter. | Cần mọi worker cùng tuân thủ khóa trên tệp cục bộ. Biên nhận trong test là giả. Chưa chứng minh nguồn chứng từ, tính toàn vẹn ngoài DB, mất điện hoặc phục hồi từ bản sao cũ. |

[Quy trình đối soát](../docs/sessions/2026-12-20-gateway-recovery.md) giữ nguyên khoản chưa có bằng chứng. Một lượt giá 0 vẫn có thể tiêu quota. Gateway cập nhật trạng thái cuối trên dòng `attempts`, chưa có lịch sử chứng từ chống sửa. Drill dùng DB riêng, kiểm giờ sau xử lý và có thể hoàn tác việc ghi biên nhận SQLite. Thao tác đó không hủy được lần gọi đã gửi đi.

**Rủi ro khi phục hồi bản cũ.** Nếu bản sao có trước giao dịch giữ chỗ, cả `pending` và `_previous` đều không thấy lần gọi đó. Trong [năm tình huống mô phỏng](../docs/OPERATIONS.md#gateway-khi-bản-sao-có-thể-thiếu-giao-dịch), `open_restore` chặn gửi việc và đối soát ghi. Mở SQLite trực tiếp vẫn có thể dự toán trên số dư cũ. Trong diễn tập cài sạch, nguồn tạm đã bị loại bỏ trước khi dựng đích. Chưa chứng minh tính đầy đủ ngoài fixture hay dừng được nguồn khác máy.

### Phạm vi các lần chạy

- **SYS-017/019/020 tại 3551366** đạt [442 ca](../docs/sessions/2026-12-21-clean-release.md) trong chín nhóm. Gồm 319 ca cũ chạy lại, 93 capacity, 13 hardening, 3 sự cố và 14 ca cài sạch, tích hợp và rollback. Không cộng dồn các lượt.

- **SYS-017/019/020 tại b457092** đạt [319 ca trên ARM64](../docs/sessions/2026-12-21-linux-319.md) gồm 93 gateway, 24 drill, 21 phục hồi và 181 hồi quy liên quan. Xác nhận worker tự thoát sau mất cha trong hai ca treo khi nạp worker, thu hồi cả khi PID hỏng, phân biệt mốc thiếu, sai và bản cũ còn nguyên hash. Các mốc cùng nguồn fixture.

- **SYS-017/019/020 tại 6fc495d** đạt [299 test trên ARM64](../docs/sessions/2026-12-20-parent-loss.md). Có đối chứng mất khóa khi cha bị SIGKILL. Worker fixture nay giữ khóa chia sẻ đến khi kết thúc, chặn phục hồi sớm trên cùng sổ. Đã kiểm thu hồi bằng subreaper trong test và giữ số lượt ở cả giá 0.
- **SYS-017/019 tại 5850bb2** đạt [113 test trên ARM64](../docs/sessions/2026-12-20-adapter-watchdog.md) gồm 76 gateway, 24 drill và 13 offline_restore.

- **SYS-020 tại 150799e** đạt [871 test trong 27 module](../docs/sessions/2026-12-20-four-db-restore.md) trên ARM64, gồm 13 test offline_restore. Tám ca bị loại khỏi lượt chạy. Mười subtest lồng không tính riêng.
- **Gateway fc2a1f6** đạt [419 test chọn lọc trên ARM64](../docs/sessions/2026-12-20-gateway-restore.md) trong 9 module, gồm 62 gateway và 24 drill. Có 21 ca mới về bản sao và đối chứng.

- **Hồi quy toàn repo** gần nhất ghi nhận [880 test trên Python 3.12.13](../docs/sessions/2026-12-20-incidents.md) ở mốc ce8982e. Sau đó đã đổi `retrieval`, `drill`, thêm `gateway` và test. Chưa có kết quả toàn repo cho mã tại b457092.
- **Smoke ARM64** tại d719465 sinh được văn bản. [Hai đối chứng sau](../docs/sessions/2026-12-20-cloud-results.md) đúng chuỗi OK 0/2. Sinh được văn bản và khớp token chỉ kiểm đường chạy.
- **Chọn lọc ARM64** gồm [93 test](../docs/sessions/2026-12-20-cloud-results.md) ở lượt sửa “phải”, [798](../docs/sessions/2026-12-20-consult-default.md) ở 8ab956d (loại cả test manifest), [392](../docs/sessions/2026-12-20-gateway.md) trong 9 module ở 254edbe và [65](../docs/sessions/2026-12-20-gateway-recovery.md) ở a78b8d4 (41 gateway, 24 drill). Các lượt chồng lấn, không cộng dồn. [26 test ban đầu](../docs/sessions/2026-12-20-offline.md) gồm cả manifest và drill.

## Mục tiêu MVP đề xuất từ bootstrap

No benchmarks executed at bootstrap. Proposed MVP thresholds: tool selection >=95%, extraction >=95%, grounded answers >=90%, zero invented cost values and zero unauthorized actions on test suite. These are targets, not proof of production safety.
Build 100–300 independent cases covering inventory, stale data, unknown billing, unit mismatch, permissions, injection, runbook retrieval, incidents, task fit and Vietnamese questions. Use deterministic assertions for numbers/policy/tool args, human review for grounding; hold out families from training. Report numerator/denominator and failure examples; never silently discard failures.
CPU baseline: Q4 0.5B then 1.5B; 3B only if measured capacity. Candidate limits 2 GiB RAM, 2 threads, context 2048, concurrency 1, unload after task; benchmark on approved host, stop on resource pressure. Record model/version/hash, runtime, CPU, peak RSS, time-to-first-token, tok/s, task latency, quality, baseline and cost. Compare cold/warm. Do not claim hardware fits until measured.
V1 gate: policy denial incl stale/unknown, schema validation, budget atomicity, privacy, approval replay/expiry, timeout/cleanup, audit, rollback/restore drill, owner acceptance. Evidence files dated; no sensitive raw records.

[27 ca tiếng Việt, cách chấm và kế hoạch CPU](2026-12-19-vi.md) · chỉ tự thử trình chấm, chưa đo model.

[Rà vi v1 và giao thức tập kín](2026-12-19-heldout.md). [Probe ID công khai trên Mac, ranh giới sinh và chấm](blind-transport.md). Các mốc CPU trên là đề xuất ban đầu. Kết quả thử model với câu công khai nằm trong ma trận.
