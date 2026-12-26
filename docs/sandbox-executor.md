# SYS-019 · Chạy pytest có phê duyệt trên Docker Sandbox

Mặc định fixture: không mạng, không tốn credit, không có nghĩa đã chạy pytest thật.
Chỉ lệnh real có đủ cờ bên dưới mới được gọi driver. PR chỉ test bằng executable giả.
Không đọc MCP, không mount thư mục host, không nhận lệnh shell tùy ý.

## Lượt thật trên Mac (chỉ chủ chạy sau merge)

Trong checkout tin cậy đã cập nhật, chọn Python của project. Lấy SHA từ nhánh
đã review; không thử SHA của một PR chưa nằm trên nhánh cho phép. Các biến shell
dưới đây chỉ để trích dẫn đường dẫn; chúng không tự mở khóa CLI.

```sh
real() { python -m app.sandbox_executor --mode real "$@"; }
SBX=$(python -c 'import shutil,pathlib; print(pathlib.Path(shutil.which("sbx")).resolve())')
OWNER_HOME=$(python -c 'import pwd,os,pathlib; print(pathlib.Path(pwd.getpwuid(os.getuid()).pw_dir).resolve())')
SHA=$(git rev-parse --verify 'refs/remotes/origin/feat/e480-pilot^{commit}')
real init --total-cap-microusd 870000
real plan --job repo-pytest --branch feat/e480-pilot --commit "$SHA" --ram-mb 4000 --minutes 30 --cap-microusd 150000 --expires-in 600
# Đọc commit, nhánh, chi phí và hạn trên plan rồi mới nhập digest:
read -r DIGEST
real approve --digest "$DIGEST"
real run --digest "$DIGEST" --sbx "$SBX" --owner-home "$OWNER_HOME" --confirm-real
real evidence --digest "$DIGEST"
```

Xem `outcome`, `recorded_work_outcome`, `stop_confirmed`, `held_microusd`, `actual_estimate_microusd`,
`exit_code`; 1 USD = 1.000.000 micro-USD. Nếu chưa xác minh dừng (7), không
phê duyệt/chạy lại. Dùng các lệnh sau, giữ nguyên khoản giữ khi chưa chắc chắn:

```sh
real pending
real reconcile --digest "$DIGEST" --sbx "$SBX" --owner-home "$OWNER_HOME" --confirm-real
```

Reconcile chỉ tra/stop/inspect, không tạo sandbox hay chạy pytest. Khi có ID
đúng, xem `manual_stop`; không dừng theo tên suy đoán. Bằng chứng kết quả
pytest nằm trong SQLite riêng của chủ; không đưa lên Slack hay repo. Nếu
inspect/ttl khác dự kiến, xem `response_schema` (tên và kiểu trường, không
có giá trị); thiếu bằng chứng sở hữu thì giữ hold, không tác động sandbox khác.
Sai nhánh/không chứng minh được ancestry: mã 9. Lỗi lưu bằng chứng sau khi đã
chạy thành công: mã 10. Đĩa hỏng hoặc tiến trình chết trước khi lưu có thể mất
output. Xóa/sao chép sổ sẽ phá giả định một chủ/một sổ; đây không phải hard
cap từ Docker.

Bộ tư vấn cũ không tạo kế hoạch, không duyệt, vẫn trả `execution_authorized: false`.

## Kế hoạch và duyệt

Chỉ việc `repo-pytest`: repo công khai cố định `kimdat546/ai-sysadmin`, commit
đúng 40 ký tự hex thường, argv cố định `python -m pytest -W error`, env trống.
Chỉ chấp nhận nhánh main hoặc feat/e480-pilot. Không cho nhập URL, tệp riêng, biến môi trường hoặc mã lệnh.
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
| stopping | Dù test đậu, rớt, hết giờ, Ctrl-C hay vượt 64 KiB stdout+stderr, luôn thử dừng. Chỉ lưu stdout/stderr hữu hạn của bước pytest. | Stop được nhận chưa phải đã dừng. Kiểm inspect khớp nonce **và ID**; đợi hữu hạn nếu đang stopping. Stop lỗi vẫn đọc lại. |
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

Đối chiếu **24/12/2026** và kết quả --help phiên bản **v0.57.0** do chủ cung cấp. Bảng này nêu các giới hạn khi chạy thật, **không phải yêu cầu
tạo tài nguyên/chi credit bây giờ**. Với bản đang cài chỉ kiểm phiên bản/`--help`;
chỉ làm thử vòng đời khi chủ duyệt riêng. `<ID>` phải lấy từ biên nhận của chính
lượt tạo, không dùng tên tương tự.

| Việc | Tài liệu nói gì | Còn phải kiểm trên Mac |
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


## Driver sbx v0.57.0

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
bước 2**. Đường dẫn binary đã resolve tuyệt đối, thuộc root hoặc chủ hiện tại,
group/other không được ghi, pin version chính xác.
Tất cả lần gọi dùng subprocess không shell, stdin DEVNULL, `--no-input`,
HOME của chủ truyền **tường minh**, đường dẫn tuyệt đối đã resolve, chủ hiện tại
sở hữu, group/other không được ghi (ví dụ 0755 hoặc 0700). HOME dùng làm cwd
cục bộ của CLI, không mount vào guest. Chủ đã thử đọc sandbox stopped: HOME
trống báo chưa login, HOME thực cùng env tối thiểu đọc được. Không tự lấy HOME
từ env. Chỉ đặt HOME, PATH cố định, LANG/LC_ALL=C; macOS có thể tự thêm
`__CF_USER_TEXT_ENCODING`. Không sao chép env host, không truyền `-e`,
`--env-file`, mount, token, proxy hay thư mục host vào guest. Chưa kiểm chứng
việc không tiêm credential vào sandbox tạo mới.

```text
<SBX_ABS> --no-input version
<SBX_ABS> --no-input --cloud create --name sys019-<INTENT> --type <SIZE> --ttl <MINUTES>m --on-timeout stop --platform linux/amd64 --image-ref docker.io/library/python@sha256:639364d4a5f8ea3f1385367ce81264561e3c007813f5a4f637a5ff6387341571 --no-progress --allow-network github.com:443 --allow-network pypi.org:443 --allow-network files.pythonhosted.org:443 shell
<SBX_ABS> --no-input --cloud inspect sys019-<INTENT> --format json
<SBX_ABS> --no-input --cloud ttl <ID> --format json
<SBX_ABS> --no-input --cloud exec --workdir /tmp <ID> python -c "import platform,sys; print(f'{sys.version_info.major}.{sys.version_info.minor}/{platform.machine()}')"
<SBX_ABS> --no-input --cloud exec --workdir /tmp <ID> git init /tmp/sys019-repo
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git -c credential.helper= fetch --no-tags https://github.com/kimdat546/ai-sysadmin.git refs/heads/<BRANCH>
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git merge-base --is-ancestor <SHA40> FETCH_HEAD
<SBX_ABS> --no-input --cloud exec --workdir /tmp/sys019-repo <ID> git checkout --detach <SHA40>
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
thấy running, agent shell, cpus/memory_mib khớp cỡ máy, on_timeout stop,
TTL không pause và expires_at còn hơn 15 giây. Thời gian còn lại tính bằng
expires_at trừ giờ UTC, không dùng max_remaining_seconds (trần gia hạn).
Expiry rỗng, sai dạng, đã qua hoặc xa hơn thời lượng plan + 60 giây đều không
chạy việc; chuyển dừng và xác minh. Hạn subprocess exec không vượt TTL còn
lại trừ 15 giây và phần thời gian plan còn lại trừ 16 giây dành cleanup.
Kiểm bằng lệnh cố định guest trả đúng `3.13/x86_64` trước khi tải repo; không
đòi trường digest/platform không có trong inspect. Pin image nằm trong
argv create; kiểm Python/kiến trúc không phải bằng chứng image digest thực tế.
Việc run thành công chỉ khi SHA đã fetch khớp đủ 40 ký tự, cài dependencies
hash-locked thành công và pytest trả 0. Mã 125/127 là lỗi driver/thiếu lệnh,
không phải kết quả test.

**Mạng: tài khoản của chủ đang allow-all (đọc trên Mac, không đổi policy).**
Giữ nguyên ba cờ allow hostname HTTPS phục vụ repo công khai và PyPI.
Tài liệu [Cloud network policy](https://docs.docker.com/sandboxes-cli/cloud/network-policy/)
nêu các luật account/kit và thứ tự ưu tiên deny; flag allow **không phải**
allowlist đóng khi account allow-all. Bên điều phối dự án chấp nhận phạm vi này chỉ cho job
test repo công khai, không đưa secret/dữ liệu riêng. Plan ghi rõ
`network_policy: "account-allow-all"`; không giả định hay kiểm một trường
default-deny trong inspect. Chủ thấy policy của sandbox chỉ đọc khi running;
chưa kiểm policy tạo mới hoặc credential tự tiêm. Không đổi account,
không thêm wildcard deny. Chủ cần kiểm ở lượt thử thật việc không tự chuyển tiếp
credential host, không auto-resume trong khoảng race giữa inspect và exec,
và TTL stop vẫn hoạt động. Chưa có lệnh xem credit còn lại trong bản --help
chủ đã xem; giữ ngân sách do chủ khai báo, không giả định credit.

### Biên phiên bản/JSON và timeout

Chủ đã đọc trên Mac với v0.57.0 một sandbox **đang stopped**, không tạo,
khởi động hay tiêu credit. Các trường parser cần lấy từ mẫu đó; thông tin
tài khoản/tên/ID thật không lưu. Mẫu running, expires_at khác rỗng, create
output và stop JSON **chưa quan sát**, fixture phần này vẫn là giả định.
Tập trung một parser trong `sandbox_sbx_json.py`: từ chối thiếu trường cần
thiết, trùng khóa, sai kiểu, state ngoài tập cho phép, ID hoặc tên không
khớp, số không hữu hạn, quá 64 KiB; bỏ qua trường thêm chưa dùng.

| Lệnh | Dữ liệu đã quan sát / cách xử lý |
|---|---|
| version | Chủ đọc dạng đầy đủ `sbx version v0.57.0 <40 hex> (build <số>.<số>)`; regex khớp trọn dòng, từ chối bản khác. |
| create | Chưa biết stdout. Bỏ nội dung; chỉ dựa mã thoát rồi inspect đúng tên từ intent để lấy ID. Lỗi tạo chỉ tìm biên nhận để dừng, không run. |
| inspect | Stopped có `id,name,agent,state,image,cpus,memory_mib,on_timeout,auto_resume,age,created_at,ttl_paused`. Chỉ dùng identity, state/agent, cpus,memory_mib,on_timeout,ttl_paused; không suy digest/platform/mạng từ trường không có. Tên vắng exit 1; không coi vắng là đã dừng. |
| ttl | Stopped: `id,stopped=true,ttl_paused=true,expires_at="",max_remaining_seconds=0`. Giả định running có expires_at RFC3339 UTC, stopped/paused false; tính chênh lệch UTC và kiểm theo plan. |
| stop | Chưa biết JSON. Mã thoát 0 chỉ báo lệnh thành công; không parse stdout. Chỉ inspect đúng ID, name và stopped mới là bằng chứng. |

Lỗi stop/readback không tự nhả tiền. Timeout cho mỗi control call ≤5 giây,
create và exec chuẩn bị ≤120 giây; riêng pytest có thể sử dụng phần thời
gian đã duyệt còn lại trừ cleanup 16 giây (và không vượt TTL − 15 giây).
Watchdog cũ vẫn giới hạn tổng lượt theo plan. Đọc đồng thời stdout và stderr, **cộng chung** tối đa 64 KiB cho
mỗi subprocess và toàn bộ chuỗi workload exec. Chỉ giữ tối đa 64 KiB pytest, không giữ đầu ra thô của provider, Git hoặc pip. Tạo process group mới, kill cả group và chờ thu hồi khi
timeout, Ctrl-C, quá output hoặc thoát. Test bằng fake executable treo và tạo
tiến trình con; hoãn xử lý SIGINT/SIGALRM tới khi có handle tiến trình để thu hồi; syscall
tạo process không có bảo đảm đáp ứng tức thời, và
driver CLI chết khi yêu cầu đã tới provider vẫn cần lớp TTL/đối chiếu. Không
bao giờ lấy kill CLI làm bằng chứng sandbox cloud đã dừng.

### Sổ real và xác nhận thủ công

CLI dùng home theo UID, không dùng HOME/XDG để chọn sổ. Trên macOS dùng
`~/Library/Application Support/ai-sysadmin/`, trên Linux
`~/.local/state/ai-sysadmin/`; thư mục 0700, sổ 0600. Mọi lệnh real từ chối
`--dir`. Sổ/khóa riêng; init lần nữa chỉ nhận cùng cap. Trần thử tối đa
870.000 micro-USD. Kế hoạch real v3 (`sbx-real`) băm cả nhánh, không tiêu
duyệt cho plan cũ. Fetch lịch sử của đúng branch đã niêm phong, không shallow,
không fetch object bằng SHA; chỉ checkout SHA sau khi xác minh nó là tổ tiên
(hoặc chính tip) của FETCH_HEAD. Không có công tắc môi trường.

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

Cần kiểm trên Mac sau này với quyền riêng: running inspect/TTL, expires_at,
tài nguyên/timeout thực tế, tra tên sau mất reply, guest Python/kiến trúc,
template/Image/credential, stop chậm và trần thời gian/chi phí. Trong PR này
chỉ chủ đã đọc sandbox stopped; người làm PR không gọi sbx thật, không tạo
sandbox, không chạy Linux image và không phát sinh chi phí. Chưa xác minh lần chạy thật.
