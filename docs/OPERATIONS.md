# Operations and release policy — proposed
Autonomy: L0 read/report; L1 advise; L2 plan/dry-run; L3 execute after approval; L4 pre-authorized bounded routine. MVP L0/L1. V1 aims L3 and selected L4, never general shell.
For each live connector: verified identity, least privilege, read allowed/other actions denied, no secrets in logs; owner approves install/network changes. For executor: allowlisted typed task, immutable approval scope/hash, budget reservation and cap, deadline/TTL, idempotency, isolation, concurrency limit, healthcheck, audit, cleanup and rollback. Fail closed on missing/expired/unknown. No production DNS/deletion/firewall/restart or paid action without explicit approval.
Cost: USD 0 incremental cash goal, not guarantee; track subscriptions, existing VPS, energy, usage, actual/accrued/estimated and credits by currency and period; quota units separate. Unknown billing blocks potentially billable work; no account rotation/quota evasion. Subscription UI access distinct from API. Check provider-side caps, terms and reset dates.
Reliability: backup SQLite/config securely outside public Git; test restore; redact logs, restrict retention, record timestamps; stop inference on RAM pressure; no competition with existing production services.
Release checklist: scope and acceptance; tests recorded; privacy/security review; resource/cost verification; backup/rollback; owner approval for live deployment; post-deploy health/evidence; docs update. Offline development can proceed with fixtures even when live gates unmet.

## Diễn tập phục hồi ứng dụng offline

Phạm vi dưới đây gồm registry, lịch sử quyết định và drill. Gateway có sổ riêng. Nếu worker bị ngắt, xem [đối soát khoản giữ theo kỳ](sessions/2026-12-20-gateway-recovery.md) trước khi kết luận về số dư. [Ma trận nghiệm thu](../evaluations/README.md) phân biệt các lần diễn tập với phục hồi hệ thống.

Từ gốc repo, dùng môi trường test hiện có. Lệnh dưới chỉ dùng dữ liệu công khai và DB tạm tự tạo. Không đưa đường dẫn DB thật vào diễn tập.

    mkdir -p .local/tmp
    TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -W error -m pytest -q -p no:cacheprovider tests/test_offline_restore.py tests/test_drill.py

[Quy trình và phạm vi kiểm chứng](sessions/2026-12-20-telemetry.md). Chỉ sao lưu khi các writer đã đóng. Phục hồi vào nơi trống, kiểm digest, toàn vẹn SQLite và đối chiếu chức năng trước khi dùng. Nếu lỗi, giữ nguyên nguồn và không chuyển sang bản khôi phục. Không tự động cắt lịch sử theo giờ phát lại.

## Gateway khi bản sao có thể thiếu giao dịch

**Nếu chưa xác định được bản sao chứa đủ các lần gọi, giữ bản phục hồi ở chế độ chỉ đọc và dừng gửi việc từ quỹ bị ảnh hưởng.** Không dùng số dư trên đó để duyệt yêu cầu khác. Hướng dẫn này dựa trên mã mô phỏng tại `337310c`. Chưa có cơ chế tự phát hiện một bản sao nhất quán nhưng cũ, chưa có adapter thật. Xem [chính sách chi phí đề xuất, dòng 3–6 và 36](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/policies/costs.json#L3-L36) về chi phí và mức sử dụng chưa biết.

### Xác định bằng chứng còn lại

1. Giữ nguyên nguồn, bản sao và tệp khóa. Không cho hai bản nhận việc. Ngừng điều phối và xác định worker còn hoạt động trước khi đối soát. [gateway.py:258–276](../app/gateway.py#L258-L276) khóa theo đường dẫn DB. Khóa độc quyền lấy được trên bản sao không chứng minh worker ở nguồn đã dừng. Không thay hoặc xóa tệp đang dùng.
2. Phân biệt mở lại **đúng sổ gốc** với quay về ảnh chụp cũ. Đối chiếu mốc sao lưu với lần ghi cuối có căn cứ. Digest khớp bản đã lưu và SQLite toàn vẹn chỉ chứng minh tình trạng bản đó. [Schema:101–113](../app/gateway.py#L101-L113) không lưu thời điểm từng lần gọi hay mốc giao dịch cuối độc lập. Giờ quan sát của kỳ và `rowid` trong bản sao không chứng minh độ mới.
3. Trên DB tin cậy mở chỉ đọc, xem [pending:249–255](../app/gateway.py#L249-L255) trên mọi kỳ và [statement:160–188](../app/gateway.py#L160-L188) tại thời điểm thuộc từng kỳ liên quan. Đối chiếu cả dòng đã kết thúc trong `attempts` với sổ nguồn còn nguyên nếu có. So khóa, scope, kỳ, kênh, model, giá, trạng thái và số lượt. `pending` bỏ qua `used` và `unused`. `statement` cộng các dòng đang có của kỳ được chọn, không dựng lại lịch sử tại giờ truyền vào.
4. Nếu còn dòng giữ trên sổ có căn cứ, theo [quy trình xử lý reserved và unknown](sessions/2026-12-20-gateway-recovery.md#L9-L17) với bằng chứng cuối khớp lần gọi. Nếu thiếu dòng, [`_settle`:308–325](../app/gateway.py#L308-L325) và [`_transition`:240–246](../app/gateway.py#L240-L246) chỉ kiểm hoặc cập nhật dòng đã có. Không chèn bù, tự tạo biên nhận, đổi khóa hay dùng `execute` để dò. Tìm bản đầy đủ hơn. Nếu không phân định được, giữ trạng thái chưa biết và dừng ở bước đối chiếu. Chưa có đường tự khôi phục giao dịch mất từ chứng từ ngoài.

### Những gì đã kiểm trước đây

- [test_offline_restore.py:19–22](../tests/test_offline_restore.py#L19-L22), [47–66](../tests/test_offline_restore.py#L47-L66) và [137–155](../tests/test_offline_restore.py#L137-L155) sao lưu ba DB, kiểm toàn vẹn, hash bản sao và đối chiếu chức năng. Danh sách DB không có gateway.
- [test_gateway.py:147–171](../tests/test_gateway.py#L147-L171) sao lưu sang RAM **sau** khi đã có `unknown`. [Dòng 290–301](../tests/test_gateway.py#L290-L301) kiểm lỗi cập nhật cuối. [Dòng 337–410](../tests/test_gateway.py#L337-L410) mở lại cùng tệp sau khi worker thoát và kiểm khóa khi còn worker. Các ca này đều còn dòng giữ. [Bằng chứng chạy chọn lọc](sessions/2026-12-20-gateway-recovery.md#L19-L23) không xác nhận phục hồi từ bản cũ.

Không dùng ba DB đã khôi phục để bù giao dịch gateway. [Lịch sử quyết định](../app/advisor.py#L249-L272) lưu [tóm tắt capacity](../app/capacity.py#L197-L207) với lý do và giờ xét. [Audit và biên nhận drill](../app/drill.py#L58-L67) dù có khóa và scope cũng chỉ phản ánh [lần trích dẫn mô phỏng riêng](../app/drill.py#L142-L170). Cả hai không xác nhận adapter gateway đã tiêu lượt nào.

### Tình huống để kiểm thử trên fixture

**Suy luận tĩnh, chưa chạy các tình huống dưới đây.** [gateway.py:352–382](../app/gateway.py#L352-L382) và [giao dịch:88–98](../app/gateway.py#L88-L98) ghi bền `reserved` trước khi gọi adapter rồi mới ghi kết quả. [`_previous`:224–231](../app/gateway.py#L224-L231) tìm theo khóa xuyên kỳ trong DB đang mở. [`_usage`:137–158](../app/gateway.py#L137-L158) chỉ cộng lượt và phí còn thấy. Chỉ mục `one_charge` có hiệu lực trong một DB.

Khi có môi trường được phép, dùng hai tệp SQLite tạm A và B với [tham số test:15–47](../tests/test_gateway.py#L15-L47), adapter giả đếm số lần gọi chung ngoài hai DB. Khởi tạo A, đăng ký kỳ `one` rồi sao lưu sang B **trước** yêu cầu K (`req`). Giữ giờ giả `NOW`, tuyến API công khai giá 3 micro-USD, trần kỳ 3, approval và placement hợp lệ. Cho A ghi K là `used`, đóng A. Kiểm hash B với mốc sao lưu và `integrity_check`. So [estimate](../app/gateway.py#L339-L343) trên từng bản trước khi thử bất kỳ dispatch giả nào. Mỗi biến thể dùng lại trạng thái đầu riêng.

| Biến thể | Dự đoán từ mã và điều cần kiểm |
|---|---|
| Gửi lại K trên B | A trả trạng thái cũ. B có thể trả `eligible` vì mất dấu K. Nếu cho hai bản lần lượt gọi mock, kiểm tổng số lần gọi và tổng phí mô phỏng có thể là 2 và 6 dù mỗi DB chỉ ghi 3. Không coi đây là khoản chi đã xảy ra. |
| Khóa khác cùng kỳ | So hai trường hợp K đã `used` và mock báo timeout để K thành `unknown` trên A. Cả hai đều chiếm hết trần kỳ. Kiểm A từ chối khóa khác trong khi B có thể cho dùng lại ngân sách đó. Với `local-quote` giá 0, đặt quota 1 như [dòng 174–184](../tests/test_gateway.py#L174-L184) và kiểm số lượt dù tổng phí không đổi. |
| Đổi kỳ | Đăng ký cả hai kỳ trước khi sao lưu như [dòng 128–144](../tests/test_gateway.py#L128-L144). Tại `NOW + 2 phút`, A vẫn thấy K kỳ cũ. B có thể tính K sang kỳ mới nếu các điều kiện còn hợp lệ. Kỳ mới có số dư không giải quyết yêu cầu cũ. |
| B có `reserved` hoặc `unknown` nhưng thiếu kết quả cuối | Đối chứng bằng bản sao sau khi đã ghi khoản giữ. Kiểm không gọi lại và không tự trả chỗ. Bằng chứng `UNUSED` sai có thể giải phóng quỹ cho khóa khác. Đối soát không tự chuyển tuyến. Chỉ đường gọi đang chạy mới xét fallback sau `UNUSED`. |
| Nguồn và bản phục hồi cùng có thể ghi | Dùng hai bản fixture độc lập để kiểm giới hạn khóa. Cả hai có thể tự giữ chỗ cho cùng K. Kiểm số lần mock nhận việc trên cả hai, không chỉ số hàng mỗi bản. Không thực hiện trên sổ vận hành. |

Đối chứng âm với approval hết hạn, thiếu quyền hoặc tuyến quá hạn theo [`_select`:191–221](../app/gateway.py#L191-L221) và [drill.py:100–127](../app/drill.py#L100-L127). Bị chặn vì các điều kiện này không chứng minh đã nhận ra bản cũ. Khi đánh giá biện pháp phục hồi, tiêu chí an toàn là không phát sinh lần gọi mới hoặc trả lại hạn mức khi còn thiếu căn cứ. Mã hiện tại chưa bảo đảm điều đó giữa các bản sao.
