# SYS-019 · Chạy test trong sandbox giả

**Không mở dịch vụ.** Không có đường chạy Docker thật. Không có subprocess, socket,
MCP, token, mount hay lệnh shell nhận từ người dùng. Driver giả trả kết quả mô
phỏng; “success” không có nghĩa là đã chạy pytest trong Docker. Bản nháp
`LockedSbx` từ chối cả năm phương thức; CLI không chọn fixture cũng từ chối.
Bộ tư vấn cũ không tạo kế hoạch, không duyệt, vẫn trả `execution_authorized: false`.

## Kế hoạch và duyệt

Chỉ việc `repo-pytest`: repo công khai cố định `kimdat546/ai-sysadmin`, commit
đúng 40 ký tự hex thường, argv cố định `python -m pytest -W error`, env trống.
Không cho nhập URL, tên branch, tệp riêng, biến môi trường hoặc mã lệnh.
Driver giả không fetch, nên **không** xác nhận SHA tồn tại trên GitHub.
Kế hoạch niêm phong cả repo, job, commit, RAM, cỡ máy, số vCPU, thời lượng 1–60
phút, dự toán, trần riêng, thời điểm hết hạn UTC (Unix seconds), nguồn fixture,
version và nonce. Dùng chung cách tính RAM dự phòng, cỡ máy và giá compute với
bộ tư vấn; số nguyên micro-USD làm tròn lên. Ví dụ Medium 4 vCPU trong 30 phút
ước 140.000 micro-USD.

Lệnh `approve --digest` riêng biệt là hành động của chủ sau khi đọc bản kế hoạch:
không phải đầu ra của advisor, không phải quyền chạy thật. SHA-256 tính trên
JSON UTF-8 sắp khóa không khoảng trắng. Đổi một trường cần lập kế hoạch và duyệt
lại. Hạn duyệt tối đa một giờ; kiểm ở cả lúc duyệt và ngay khi nhận chạy.
Mỗi digest chỉ được tiêu một lần. Đây là ranh giới của **một chủ cục bộ đáng tin**,
không phải chữ ký/chứng thực giữa nhiều người dùng có quyền sửa cùng thư mục.

## Sổ riêng và cách dừng

Dùng thư mục riêng của chủ (0700) trên đĩa cục bộ POSIX, không chia sẻ hoặc
nhân bản để chạy song song. `init` cố định trần tổng cho đời sổ; gọi lại không
thể tăng trần. SQLite dùng FULL sync. Sổ và bảng biên nhận giả là hai DB khác
nhau. Khóa shared/exclusive như [gateway](../app/gateway.py); khi còn lượt chạy,
`reconcile` từ chối thay vì dừng ngang một tiến trình khỏe.

| Mốc bền | Hành động | Thất bại / chết ngay tại mốc |
|---|---|---|
| proposed → approved | Lập kế hoạch rồi chủ duyệt chính xác digest. | Hết hạn, sai digest, chưa duyệt: từ chối trước khi tạo. |
| intent | Cùng một `BEGIN IMMEDIATE`: kiểm hạn, tiêu duyệt, kiểm tổng tiền đã ghi + đang giữ, giữ **trần** lượt, ghi nonce tạo mới. Commit trước khi gọi driver. | Thiếu tiền thì rollback cả giao dịch. Khi chết, tra biên nhận **đúng nonce**; không chạy lại. |
| created → running | Chỉ ghi ID hợp lệ từ biên nhận có đúng nonce. Yêu cầu TTL phía provider và `on_timeout=stop` khi tạo; đồng hồ monotonic và watchdog SIGALRM cục bộ phủ cả tạo lẫn việc. | Mất phản hồi khi tạo: không gọi create lần hai. Có biên nhận đúng thì chỉ dừng, không chạy việc; chưa chứng minh được ID thì giữ tiền. |
| stopping | Dù test đậu, rớt, hết giờ, Ctrl-C hay vượt 64 KiB stdout+stderr, luôn thử dừng. Không giữ nội dung output. | Stop được nhận chưa phải đã dừng. Kiểm inspect khớp nonce **và ID**; đợi hữu hạn nếu đang stopping. Stop lỗi vẫn đọc lại. |
| settled | Chỉ nhả khoản giữ khi xác nhận đúng ID stopped và ghi được số giây. | Đối chiếu lại idempotent, không chạy lại, không tính thêm. |
| unknown / clock_unknown | Giữ nguyên khoản giữ; in mã lỗi riêng. | Dùng `pending` để tìm digest, `reconcile --digest … --fixture success` sau khi tiến trình khác đã thoát. Không dừng tùy ý theo tên/danh sách; không coi “not found” là đã dừng. |

Thời hạn ghi trong plan gồm cả bật/dừng. Phần công việc chủ động nhường 16
giây trong thời hạn đó cho tra biên nhận, dừng, đọc lại (mỗi thao tác tối đa
5 giây) và làm tròn. Chỉ chạy watchdog trong tiến trình chính Unix, không dùng
callback tự nguyện để quyết định đã hết giờ. Nếu kill -9 thì OS nhả khóa, còn ý
định và tiền giữ trong DB. Nếu đĩa hỏng ngay lúc ghi kết quả, thử dừng theo
biên nhận đã biết; không tuyên bố đã quyết toán. **TTL là lớp dự phòng, không
phải bằng chứng dừng hay trần phí do Docker bảo đảm.**

Ước tính sau dừng tính từ trước tạo đến sau xác minh, bao gồm thời gian bật/dừng;
làm tròn lên giây rồi lên micro-USD. Sau crash dùng thời gian thực đã ghi tới lúc
xác minh (có thể cao hơn thời gian thực sự chạy); thời gian đi lùi không được
tính là zero. Nếu vượt trần thì vẫn ghi toàn bộ số ước, trả lỗi 8 thay vì giấu
phần vượt. Đây không phải đối soát hóa đơn. PR này không phát sinh tiền thật.

Mã thoát: 0 thành công; 1 job thất bại; 2 tham số/quyền/ngân sách/sổ; 5 quá mức
output; 6 lỗi tạo/driver nhưng đã dừng; **7 chưa thể quyết toán** (không xác
nhận dừng, lỗi ghi hoặc đồng hồ không đáng tin); 8 đã dừng nhưng vượt trần;
124 hết giờ; 130 bị ngắt. Nếu đã xác minh ID thì báo cú pháp dừng thủ công,
nhưng **ID mô phỏng không bao giờ được dùng trên Mac thật**. Nếu không có ID
đã xác minh thì không in lệnh dừng đích cụ thể.

## CLI Docker: đọc tài liệu, chưa chạy

Đối chiếu **24/12/2026**. Bảng này dành cho PR live sau, **không phải yêu cầu
tạo tài nguyên/chi credit bây giờ**. Với bản đang cài chỉ kiểm phiên bản/`--help`;
chỉ làm thử vòng đời khi chủ duyệt riêng. `<ID>` phải lấy từ biên nhận của chính
lượt tạo, không dùng tên tương tự.

| Việc | Tài liệu nói gì | Còn phải kiểm trên Mac rồi mới mở driver |
|---|---|---|
| Tạo | [Cloud usage](https://docs.docker.com/sandboxes-cli/cloud/usage/), [lifetimes](https://docs.docker.com/sandboxes-cli/cloud/lifetimes/): `sbx --cloud create` hỗ trợ `--type`, `--ttl`, `--on-timeout stop` cho sandbox có thể resume. | `sbx --cloud create --help`; kiểm template shell tối thiểu không tự mount thư mục, không mang secret/credential/policy của host; xác minh ID máy đọc được, cỡ máy, TTL thực và xử lý khi tạo xong nhưng mất phản hồi. Chưa thấy hợp đồng idempotency/biên nhận tra theo nonce; **không coi tên hoặc danh sách là bằng chứng sở hữu**. |
| Xem | [Inspect / list](https://docs.docker.com/sandboxes-cli/cloud/usage/#list-and-inspect-sandboxes): `sbx --cloud inspect <ID> --format json`; [TTL](https://docs.docker.com/reference/cli/sbx/ttl/): `sbx --cloud ttl <ID>`. | `inspect --help`, `ttl --help`; kiểm trường ID, trạng thái, TTL/on-timeout, quyền tài khoản; không suy stopped từ việc ID biến mất. |
| Chạy | [Exec](https://docs.docker.com/reference/cli/sbx/exec/): `sbx --cloud exec <ID> COMMAND [ARG...]`; chạy exec có thể khởi động lại sandbox đã dừng. | `sbx --cloud exec --help`; đảm bảo đúng checkout của repo và SHA, dependencies khóa, không shell, không host env, giới hạn hai luồng output; thử mã thoát, timeout, Ctrl-C. **Phục hồi không bao giờ exec.** |
| Dừng | [Stop](https://docs.docker.com/reference/cli/sbx/stop/): `sbx --cloud stop <ID>` trả khi yêu cầu được nhận, không nhất thiết khi đã stopped. | `sbx --cloud stop --help`; sau này xác minh trạng thái stopped trên **đúng** ID, độ trễ, lỗi quyền và hoạt động TTL ngay cả khi client chết. Không resume, xóa, gia hạn TTL hay tự chạy lại. |

Tái dùng bài học từ [drill](../app/drill.py),
[gateway/watchdog](sessions/2026-12-20-adapter-watchdog.md): ghi khoản giữ trước
tác dụng phụ, dùng khóa sống theo tiến trình và sổ giao dịch, giữ chỗ khi chưa
rõ. Không dùng chung phê duyệt, budget/receipt hay adapter với gateway hoặc
đọc số liệu MCP mẫu. Xem thêm [nguồn giá](placement-limits.md).
