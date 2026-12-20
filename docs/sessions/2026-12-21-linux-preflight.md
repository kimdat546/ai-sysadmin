# SYS-017/019/020 · Điều kiện kiểm chứng Linux và gói offline

21/12/2026 ICT, feat/e480-pilot từ c1ff127, [mã cần kiểm chứng](2026-12-21-worker-startup.md) tại 95f2010. Cây ban đầu sạch. PR #1 và #2 thuộc nhánh khác. Không có terminal dự án được liệt kê. Chỉ commit tài liệu local. Không đổi Infrastructure hay mã ứng dụng.

**Chưa đủ bằng chứng để resume. Không chạy pytest, ứng dụng hay worker ở bất kỳ máy nào.** Không dùng bộ kín, model thử nghiệm, SSH, deploy, CI hay thay đổi tài khoản. Rà độc lập bằng Codex CLI 0.179.0 chỉ đọc, chọn rõ GPT-6.3 Astra cho lượt này do mặc định cục bộ khác yêu cầu. Không đổi cấu hình.

## Phạm vi tạm dừng

Đối chiếu main Infrastructure trên GitHub tại [5f7cb3a](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/PROJECT_STATE.md#chưa-làm). Đã đọc bản mới của state, handoff và hợp đồng nền tảng. So với d7c30af, hai commit mới không đổi AGENTS, MEMORY, policies, inventory hay runbook chi phí.

- [MEMORY](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/MEMORY.md#L9), [AGENTS](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/AGENTS.md#L27-L30) và [Docker Compute Bridge](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/packages/compute/docker/README.md#L21) mô tả tạm dừng bộ điều phối và runtime Docker/MCP của Infrastructure. Bridge hiện chỉ đọc metadata, không có executor để bật. Không dùng ngoại lệ của development_builder để suy ra quyền chi tiền.
- [Quy trình Docker](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/runbooks/COSTS.md#L26) có điều kiện riêng về quyết định của chủ, cỡ máy, thời gian, chi phí và kiểm dừng. Không tìm thấy lệnh cấm tuyệt đối dùng thủ công máy đã được chủ duyệt riêng. Không suy ra quyền vô điều kiện từ việc này. [Quy tắc chi phí](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/AGENTS.md#L15) và [yêu cầu credit](https://github.com/kimdat546/infrastructure/blob/5f7cb3ac3eca72d11633674e8d227b5c1023de78/runbooks/COSTS.md#L11) vẫn chặn khi chưa rõ khả năng phát sinh phí.

## Bằng chứng tài khoản và thời gian

- [Ngày 20/12](2026-12-20-cloud-preflight.md) đã đối chiếu danh sách máy trong Chrome với CLI. Billing khi đó hiển thị số dư compute trên gói cũ, thiếu hạn từng khoản. Ngày hóa đơn hay gia hạn gói không xác nhận hạn credit. Lần tạo có quyết định cho phép tiền thật, không áp dụng quyền đó cho phiên này.
- Khoảng 02:09 ICT, Chrome không chạy. Ardia mở chỉ đọc [console](https://sandboxes.docker.com/), địa chỉ cũ và [Docker Home](https://app.docker.com/), đều gặp yêu cầu đăng nhập. Đã đóng tab tạo để kiểm tra. Không đọc cookie, lấy token, đăng nhập, yêu cầu quyền hay đổi thiết lập. sbx 0.57.0 không có lệnh số dư, các phản hồi list/inspect/ttl không cung cấp bằng chứng billing.
- [Docker hướng dẫn](https://docs.docker.com/subscription-billing/plans/docker-sandboxes/#billing-cycle) kiểm cột Expires của từng khoản compute tại Usage & billing. [Tài liệu về hai gói hiện hành](https://docs.docker.com/subscription-billing/plans/docker-sandboxes/#usage) cảnh báo vẫn có thể bị tính tiền sau khi hết credit. Không áp hạn khuyến mại chung cho tài khoản cũ. Còn thiếu đối chiếu đúng tài khoản billing, số dư đủ điều kiện áp cho máy này, hạn còn hiệu lực suốt lượt, chi tiêu đang chờ và đồng thời, mức trừ tối đa kể cả làm tròn và thời gian chờ dừng, bằng chứng không có phần phải trả tiền mặt. Danh sách hiện dừng không loại trừ phí chưa ghi nhận.
- 02:09:39 inspect khớp hash ID biên nhận, shell 8 CPU 16384 MiB, on_timeout stop, stopped. 02:09:41 TTL khớp ID, stopped và ttl_paused, expires_at trống. Kiểm lại danh sách bằng trường status, tất cả mục trả về đều stopped. Không dùng exec để kiểm, không gia hạn hay tạo máy.
- Cộng lại mười biên nhận thời gian điều phối 1.865 giây và 123 giây đầu, tổng **1.988 giây**, còn **84.412 giây** trên trần 24 giờ. Lượt này thêm 0 giây, 0 USD compute. Ước tổng theo giá lịch sử 0,56 USD/giờ là **0,3092 USD**. Chưa đối soát hóa đơn hoặc credit thực trừ. Điện và phí cố định chưa phân bổ.

## Rà tĩnh độc lập

- [Bootstrap](../../app/_gateway_worker.py) chưa giữ khóa trước khi đặt lại và bỏ chặn SIGALRM. Sau tín hiệu sẵn sàng mới chuyển cùng lần mở tệp khóa qua SCM_RIGHTS. EOF, cắt dữ liệu điều khiển hoặc tín hiệu không hợp lệ dẫn tới thoát. Lỗi gửi phía cha đi qua kill và wait. Trước alarm nếu cha mất vẫn có thể còn trình khởi động kẹt, chưa có khóa hay lệnh tiếp tục. Hạn một giây không giới hạn chắc chắn chính Popen hoặc chờ kernel. Bước Python tối thiểu dùng -S nên chưa có audit hook, cần giữ cách ly mạng và hạn tài nguyên từ bên ngoài.
- [Sổ gateway](../../app/gateway.py) vẫn phân biệt lượt và tiền khi giá 0. Không thấy nhánh tự giải phóng chỉ vì EOF hay worker chết. [Ca lỗi gửi](../../tests/test_gateway.py) giết con từ cha, chưa trực tiếp chứng minh con tự thoát nếu cha mất giữa tín hiệu sẵn sàng và gửi khóa. Cần thêm đối chứng tại điểm này và lỗi exec sau nhận khóa.
- [Bộ so mốc](../../tests/test_offline_restore.py) mở bốn DB chỉ đọc và so bảy bảng với đúng hai lần quan sát. Không xác thực từng trường của mốc bên ngoài, không nhận biết hai mốc bị thay đồng bộ. Chỉ dùng tuple nội bộ đã biết, không suy ra độ mới tuyệt đối, tính nguyên tử xuyên DB hay nguồn ghi duy nhất.
- Driver Linux tách session. Nếu chỉ killpg nhóm pytest ở hạn ngoài thì driver và cháu có thể thoát khỏi phạm vi dọn. Gói mới đặt subreaper ở tiến trình guest bao ngoài, kiểm con trực tiếp bằng waitpid và pidfd, thu hồi con được nhận nuôi kể cả khác session và đánh lỗi khi phát hiện con sót. Chưa chạy tình huống này. Watchdog ngoài VM vẫn cần thiết nếu chính guest mất.

## Gói cục bộ đã kiểm

Thư mục gitignored `.local/linux-95f2010/` chứa gói, trình chạy guest và SHA256SUMS. Không chuyển lên VM. Đã tái tạo đúng hash payload cũ từ Git 3e614fe sau khi khôi phục thứ tự tệp của trình đóng gói trước. Đối chiếu độc lập 38 blob của 95f2010 và từng wheel với 20 SHA-256 đã ghim, kiểm cấu trúc ZIP, không có thành viên ngoài danh sách. Chỉ kiểm cú pháp trong bộ nhớ, không import mã dự án hay cài phụ thuộc.

- `linux-arm64.zip` gồm payload và 20 wheel, 5.361.751 byte, SHA-256 `049572081bd18eb33b3e11c1e43ce5a0f302971157c355c569286a69fd53a4a2`.
- `payload.json` SHA-256 `e6e33a439c4d54656ef314995784d86355a3a8b2f0c4856b439a485aae8d1910`.
- `guest.py` SHA-256 `0ce0e7b781059d59df597f40dac0b4371eee63a6d8b7788a95f68e11a0f53cd4`. Nhận ZIP từ stdin và hash ZIP làm đối số đầu, kiểm trước giải nén. Không tải phụ thuộc từ VM. Không có lệnh điều khiển vòng đời máy trong gói.

Chỉ sau khi đủ điều kiện, kiểm lại hash với biên bản, ID, thời gian, credit và quyền. Dùng watchdog độc lập trước resume, giới hạn mỗi lượt 900 giây gồm dừng, không tái dùng cửa sổ thời gian cũ. Hạn làm việc ngoài VM tối đa 420 giây như [lượt trước](2026-12-20-parent-loss.md). Trong guest tách startup, gateway còn lại, drill, offline_restore và hồi quy liên quan, dự kiến lần lượt 6, 82, 24, 21 và 181 ca. Đây là số kỳ vọng, chưa có kết quả. Hạn 55 giây từng nhóm, namespace mạng chỉ lo, không root, NoNewPrivs, hai CPU, 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình. Dừng ngay sau khi xong hoặc lỗi, xác nhận stopped và ttl_paused, cộng thời gian đến khi xác minh. Chưa nghiệm thu V1.0.
