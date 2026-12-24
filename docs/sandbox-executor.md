# SYS-019 · Chạy test trong sandbox giả

**Không mở dịch vụ.** CLI vẫn không có đường chạy Docker thật. Không gọi MCP,
không truyền token, mount hay lệnh shell của người dùng. Driver fixture trả
kết quả mô phỏng; “success” không có nghĩa là đã chạy pytest trong Docker.
`LockedSbx` vẫn từ chối cả năm phương thức. Bước 2 thêm adapter subprocess
`SbxDriver` chưa nối vào CLI: mọi test của adapter gọi **executable giả**, không
gọi binary sbx thật. Không chọn fixture, hoặc chọn chế độ real với run/reconcile,
đều bị từ chối.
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

## CLI Docker: đọc tài liệu và --help do chủ cung cấp, chưa chạy

Đối chiếu **24/12/2026** và kết quả --help phiên bản **v0.57.0** do chủ cung cấp. Bảng này dành cho PR live sau, **không phải yêu cầu
tạo tài nguyên/chi credit bây giờ**. Với bản đang cài chỉ kiểm phiên bản/`--help`;
chỉ làm thử vòng đời khi chủ duyệt riêng. `<ID>` phải lấy từ biên nhận của chính
lượt tạo, không dùng tên tương tự.

| Việc | Tài liệu nói gì | Còn phải kiểm trên Mac rồi mới mở driver |
|---|---|---|
| Tạo | [Cloud usage](https://docs.docker.com/sandboxes-cli/cloud/usage/), [lifetimes](https://docs.docker.com/sandboxes-cli/cloud/lifetimes/): `sbx --cloud create` hỗ trợ `--type`, `--ttl`, `--on-timeout stop` cho sandbox có thể resume. | `sbx --cloud create --help`; kiểm template shell tối thiểu không tự mount thư mục, không mang secret/credential/policy của host; xác minh ID máy đọc được, cỡ máy, TTL thực và xử lý khi tạo xong nhưng mất phản hồi. Chưa thấy hợp đồng idempotency/biên nhận tra theo nonce. Riêng bước 2 dùng tên chính xác `sys019-<nonce 128 bit>` do sổ sinh trước create; đọc lại đúng tên và ID. Không dò danh sách, so tên một phần, hay gọi create lại. |
| Xem | [Inspect / list](https://docs.docker.com/sandboxes-cli/cloud/usage/#list-and-inspect-sandboxes): `sbx --cloud inspect <ID> --format json`; [TTL](https://docs.docker.com/reference/cli/sbx/ttl/): `sbx --cloud ttl <ID>`. | `inspect --help`, `ttl --help`; kiểm trường ID, trạng thái, TTL/on-timeout, quyền tài khoản; không suy stopped từ việc ID biến mất. |
| Chạy | [Exec](https://docs.docker.com/reference/cli/sbx/exec/): `sbx --cloud exec <ID> COMMAND [ARG...]`; chạy exec có thể khởi động lại sandbox đã dừng. | `sbx --cloud exec --help`; đảm bảo đúng checkout của repo và SHA, dependencies khóa, không shell, không host env, giới hạn hai luồng output; thử mã thoát, timeout, Ctrl-C. **Phục hồi không bao giờ exec.** |
| Dừng | [Stop](https://docs.docker.com/reference/cli/sbx/stop/): `sbx --cloud stop <ID>` trả khi yêu cầu được nhận, không nhất thiết khi đã stopped. | `sbx --cloud stop --help`; sau này xác minh trạng thái stopped trên **đúng** ID, độ trễ, lỗi quyền và hoạt động TTL ngay cả khi client chết. Không resume, xóa, gia hạn TTL hay tự chạy lại. |

Tái dùng bài học từ [drill](../app/drill.py),
[gateway/watchdog](sessions/2026-12-20-adapter-watchdog.md): ghi khoản giữ trước
tác dụng phụ, dùng khóa sống theo tiến trình và sổ giao dịch, giữ chỗ khi chưa
rõ. Không dùng chung phê duyệt, budget/receipt hay adapter với gateway hoặc
đọc số liệu MCP mẫu. Xem thêm [nguồn giá](placement-limits.md).


## Bước 2: driver sbx chưa mở (24/12/2026)

### Image, mạng, lệnh cố định

Đề xuất Docker Official Image Python 3.13 full Debian Bookworm (không phải slim,
vì cần git), Linux amd64 tương thích lock CPython 3.13 x86_64/glibc. Đã đọc
[Docker Hub metadata công khai](https://hub.docker.com/v2/repositories/library/python/tags/3.13-bookworm)
và [Docker Official Images repo-info](https://raw.githubusercontent.com/docker-library/repo-info/master/repos/python/remote/3.13-bookworm.md):
manifest amd64 `sha256:639364d4a5f8ea3f1385367ce81264561e3c007813f5a4f637a5ff6387341571`,
index đa kiến trúc `sha256:13fd93ea124518ab0c504b2eabd13e11d22706a958c82c0091b0399f22c2f82f`.
Chọn manifest amd64; không pull image, không chạy container để xác nhận. Cần
chủ kiểm sandbox shell có thực sự dùng được image này, workdir, python, git,
CA, wheel tương ứng và không tiêm secret.

Bộ lệnh dưới đây mô tả argv của adapter, **không chạy các lệnh này trong PR
bước 2**. Đường dẫn binary đã resolve tuyệt đối, pin version chính xác.
Tất cả lần gọi dùng subprocess không shell, stdin DEVNULL, `--no-input`,
`cwd` và HOME riêng 0700, chỉ thêm PATH cố định, LANG/LC_ALL=C; không sao chép
env của host, không truyền `-e`, `--env-file`, mount, token, proxy hoặc thư mục
làm việc host vào guest. Nếu CLI cần thông tin xác thực ở môi trường khác thì
chưa hỗ trợ; không tự tìm token.

```text
<SBX_ABS> --no-input version
<SBX_ABS> --no-input --cloud create --name sys019-<INTENT> --type <SIZE> --ttl <MINUTES>m --on-timeout stop --platform linux/amd64 --image-ref docker.io/library/python@sha256:639364d4a5f8ea3f1385367ce81264561e3c007813f5a4f637a5ff6387341571 --no-progress --allow-network github.com:443 --allow-network pypi.org:443 --allow-network files.pythonhosted.org:443 shell
<SBX_ABS> --no-input --cloud inspect sys019-<INTENT> --format json
<SBX_ABS> --no-input --cloud ttl <ID> --format json
<SBX_ABS> --no-input --cloud exec --workdir /tmp <ID> git init /tmp/sys019-repo
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git -c credential.helper= fetch --depth=1 --no-tags https://github.com/kimdat546/ai-sysadmin.git <SHA40>
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git checkout --detach FETCH_HEAD
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git rev-parse HEAD
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> python -m pip --isolated install --disable-pip-version-check --require-hashes --only-binary=:all: --no-deps --index-url https://pypi.org/simple -r requirements-linux-py313.lock
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> python -m pytest -W error
<SBX_ABS> --no-input --cloud stop <ID> --format json
<SBX_ABS> --no-input --cloud inspect <ID> --format json
```

Mỗi exec còn có kiểm inspect và TTL bằng ID ngay trước, vì exec có thể bật lại
sandbox đã stopped. Không dùng exec trong recovery, không gia hạn TTL, không
restart. Sau khi xác định ID thì dùng ID; chỉ tra đúng **tên sinh ngẫu nhiên từ
intent bền** để tìm biên nhận khi chưa có ID. Nếu create trả lỗi/mất reply thì
chỉ tìm biên nhận và dừng, **không chạy việc**; tên sai, ID mâu thuẫn, không có
biên nhận thì giữ chỗ. Không coi lỗi not found là đã stopped. Mỗi exec phải
thấy running và TTL cấu hình đúng, còn hơn 15 giây. Hạn subprocess exec
không vượt TTL còn lại trừ 15 giây an toàn; readback size, image, platform,
chính sách mạng đúng. Việc run thành công chỉ khi SHA đã fetch khớp đủ 40 ký tự,
cài dependencies hash-locked thành công và pytest trả 0. Mã 125/127 là lỗi
driver/thiếu lệnh, không phải kết quả test.

**Mạng là gate chưa kiểm:** chỉ xin ba hostname HTTPS trên. Tài liệu
[Cloud network policy](https://docs.docker.com/sandboxes-cli/cloud/network-policy/)
nêu deny ưu tiên hơn allow và còn có luật account/kit. Các flag allow không
tự chứng minh default deny, nên không tự thêm wildcard deny hay đổi policy tài
khoản. Fixture inspect bắt buộc có bằng chứng giả default deny và allowlist
khớp chính xác. Trước PR mở chạy thật, chủ phải kiểm policy hiệu lực (cả
kết nối cho phép và kết nối ngoài danh sách bị chặn), chứng minh không tự
chuyển tiếp thông tin host, không auto-resume trong khoảng race giữa inspect
và exec, và TTL stop vẫn hoạt động. Chưa có lệnh xem credit còn lại trong bản
--help chủ đã xem; giữ ngân sách do chủ khai báo, không giả định credit.

### Biên phiên bản/JSON và timeout

Không suy trường từ JSON thật: hiện chỉ có các schema giả tập trung trong
`sandbox_sbx_json.py`, tất cả là **giả định phải đối chiếu với mẫu thật đã
làm sạch** trước khi mở. Từ chối thiếu/thừa trường, trùng khóa, sai kiểu,
state ngoài tập cho phép, id hoặc tên không khớp, số không hữu hạn, quá 64 KiB.

| Lệnh | Giả định đang kiểm bằng fixture |
|---|---|
| version | stdout đúng `v0.57.0` hoặc `sbx v0.57.0` |
| create | stdout chỉ một ID `sbx_…`, không JSON |
| inspect | `id,name,state,type,platform,image_ref,network_default,allowed_network`; state starting/running/stopping/stopped; policy default deny + allowlist chính xác |
| ttl | `id,ttl_seconds,remaining_seconds,on_timeout`; nguyên 0–3600, remaining ≤ configured; đúng duration và stop để chạy |
| stop | `id,accepted`; accepted boolean true chỉ là đã nhận yêu cầu; vẫn phải inspect đúng ID, name và stopped |

Lỗi stop/readback không tự nhả tiền. Timeout cho mỗi control call ≤5 giây,
create/exec ≤120 giây; watchdog cũ giới hạn tổng lượt theo plan, dành 16 giây
cho dừng. Đọc đồng thời stdout và stderr, **cộng chung** tối đa 64 KiB cho
mỗi subprocess và toàn bộ chuỗi workload exec. Không giữ raw output trong sổ
hay trả ra lỗi/log. Tạo process group mới, kill cả group và chờ thu hồi khi
timeout, Ctrl-C, quá output hoặc thoát. Test bằng fake executable treo và tạo
tiến trình con; hoãn xử lý SIGINT/SIGALRM tới khi có handle tiến trình để thu hồi; syscall
tạo process không có bảo đảm đáp ứng tức thời, và
driver CLI chết khi yêu cầu đã tới provider vẫn cần lớp TTL/đối chiếu. Không
bao giờ lấy kill CLI làm bằng chứng sandbox cloud đã dừng.

### Chế độ real vẫn khóa, đối chiếu thủ công

`--mode fixture` mặc định giữ nguyên API và file ledger v1. `--mode real`
có plan version 2, driver `sbx-real-locked`, pin sbx version, platform,
image digest, network allowlist, on_timeout và các trường cũ trong hash.
Tách DB `sandbox-real-v2.sqlite` và khóa `real-workers.lock` riêng; không dùng
plan/approval/budget fixture cho real. Có thể lập plan và duyệt trên sổ real,
nhưng chưa có lệnh nào gọi sbx thật: real run và reconcile đều từ chối trước
khi mở sổ, cả khi cố thêm --fixture. Không có cờ enable-live.

Khi **chủ đã kiểm độc lập chắc chắn sandbox của đúng lượt không còn chạy**,
và biết số giây tính cả bật/dừng, có thể đối chiếu bản ghi unknown/clock_unknown
trong sổ real, kể cả nếu chưa có ID, bằng đúng digest. Lệnh không đọc provider,
không tự gửi stop, không gọi driver:

```text
python -m app.sandbox_executor --mode real pending
python -m app.sandbox_executor --mode real attest-stopped --digest <DIGEST> --seconds <SECONDS> --confirm-owner-stopped
```

Số giây phải là số nguyên dương (tối đa một năm), chủ chịu trách nhiệm không
khai thấp. Tiêu trọn khoản ước theo số giây đó (kể cả vượt cap), nhả hold và
ghi bảng audit `owner_attestations`: digest, intent, ID nếu có, trạng thái cũ,
giờ xác nhận, số giây, số tiền, nguồn `owner-manual`. Một giao dịch SQLite,
khóa độc quyền chống race với lượt đang chạy, không xác nhận hai lần, không
cho dùng fixture để nhả real. Trạng thái `owner_settled`, kết quả luôn ghi
`owner_attested_stopped: true` và **`stop_confirmed: false`** vì không có
biên nhận provider. Nếu vượt cap thì lỗi 8, vẫn ghi đủ chi phí; không cấp thêm
ngân sách. Một người có quyền sửa sổ cục bộ vẫn là chủ đáng tin của hệ thống,
không phải cơ chế xác thực độc lập.

Kiểm chứng trên Mac trước PR tiếp theo: confirm version display, ID text của
create, đầy đủ JSON inspect/ttl/stop và tài nguyên/timeout thực tế, cả việc
tra chính xác tên sau mất reply; các đặc tính account/template/network/secret
và mức trần thời gian/chi phí khi stop chậm. Chưa tạo sandbox, chưa gọi Docker
CLI thật, chưa chạy Linux image, chưa xác minh trạng thái từ Docker.
