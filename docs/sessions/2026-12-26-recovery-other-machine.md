# SYS-020 · phục hồi fixture trên Linux khác máy Mac (26/12/2026)

**Kết quả:** đọc được bốn DB trên checkout và virtualenv mới, rồi quay lui và tiến lại **mã**, không quay lui **dữ liệu**. A và B đều ở **cùng máy Linux x86_64**, Debian 13, glibc 2.41, CPython 3.13.5. Không dùng bản sao từ Mac, nguồn vận hành, dịch vụ mạng của ứng dụng, MCP hay sbx. Đây là diễn tập fixture, **không** cho phép tiếp tục ghi sau một sự cố thật.

## Tái lập từ thư mục trống

Cần git, CPython 3.13 có module venv, một pip hỗ trợ `--python` trên máy Linux x86_64 glibc. Chỉ lấy source từ GitHub và wheel đã ghim từ PyPI. Tách script diễn tập khỏi các checkout để nó còn dùng được khi checkout mã cũ. Script nhập **app và các helper từ checkout đang xét**, không từ thư mục script. Dùng bash, không dùng dữ liệu có sẵn:

```sh
set -eu
umask 077
D=$(mktemp -d)
repo=https://github.com/kimdat546/ai-sysadmin.git
base=902f05c5391a9588d5e82f08b18e8abac1cef216
for side in A B; do
  git clone -b feat/e480-pilot "$repo" "$D/$side/repo"
  git -C "$D/$side/repo" switch --detach "$base"
done
# Lấy driver mới trong PR này (xem diff; có thể dùng SHA của PR thay ref).
git -C "$D/A/repo" fetch origin docs/v1-recovery-other-machine
git -C "$D/A/repo" show FETCH_HEAD:tests/rehearse_other_machine.py > "$D/drill.py"
for side in A B; do
  cd "$D/$side/repo"
  python3.13 -m venv --without-pip .venv
  if [ "$side" = A ]; then
    python3 -m pip --python .venv download --only-binary=:all: --require-hashes \
      -c constraints-py313.txt -r requirements-linux-py313.lock -d "$D/wheels"
  fi
  python3 -m pip --python .venv install --no-index --find-links "$D/wheels" \
    --only-binary=:all: --require-hashes -c constraints-py313.txt -r requirements-linux-py313.lock
  python3 -m pip --python .venv check
  # Cho subprocess python -I của release_probe thấy riêng cây nguồn đúng phiên bản.
  printf '%s\n' "$PWD" > .venv/lib/python3.13/site-packages/fixture-source.pth
done

cd "$D/A/repo"
mkdir -p .local/tmp
TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -m pytest -W error -q -p no:cacheprovider \
  tests/test_offline_restore.py tests/test_recovery.py
.venv/bin/python -IB "$D/drill.py" seed
cd "$D/B/repo"
mkdir -p .local/sys020
cp -R "$D/A/repo/.local/sys020/backup" .local/sys020/
cp "$D/A/repo/.local/sys020/reference.json" .local/sys020/    # mốc riêng
.venv/bin/python -IB "$D/drill.py" restore
.venv/bin/python -IB "$D/drill.py" negative
git switch --detach 361e406ea87f04d445ce88bdaa6beb09ae01a52b
.venv/bin/python -IB "$D/drill.py" read
git switch --detach "$base"
.venv/bin/python -IB "$D/drill.py" read
```

## Bằng chứng đã đo

| Bước | Kết quả quan sát |
|---|---|
| Cài sạch A, B | Hai clone tại đúng `902f05c`, hai venv không kế thừa site-packages. 20 wheel đã ghim, pip check ở cả hai: không lỗi. Sau khi tải wheel lần đầu, cài B không dùng index. |
| CLI fixture từ README | 15/15 lệnh exit 0 trong 3,17 s. Theo số dòng ở **base**: 26, 34, 53, 59–60, 68–72, 81–83, 97–101, 125, 136, 152, 165. Advisor chọn demo-xeon; truy vấn capacity chọn lab; thao tác history đọc lại đúng quyết định; replay có 3 quote, 3 abstain; incidents 31/31. Bỏ qua ví dụ live/MCP và executor; không cấp quyền thực thi. |
| Kiểm phục hồi cũ | 40 passed trong 8,74 s (`test_offline_restore.py` + `test_recovery.py`). Đây không phải số của toàn bộ test repo hay bộ ARM64 cần release kit. |
| A: tạo fixture, chốt và backup | 3,108 s. Không còn writer; checkpoint giữ khóa worker khi dùng SQLite backup. Đối chiếu schema, user_version, hàng trước và sau. Mốc đọc và hash lưu ngoài thư mục bốn DB. |
| B: khôi phục và đọc | 0,961 s. Đích mới, DB chỉ đọc. Bốn `integrity_check=ok`, đúng bảng, hàng, hash và kết quả CLI/API. |
| B: 4 ca từ chối | 3,861 s. Cắt 1 byte; thiếu registry; `user_version=99` nhưng integrity vẫn ok và **chủ động tính lại hash**; thử khôi phục bản tốt vào đích đã tồn tại. Cả bốn bị từ chối, đọc và hash lại **cả bốn DB tốt sau từng ca**, không ghi đè. DB sai phiên bản chỉ được chép vào thư mục cách ly mới, so với schema nguồn thì báo conflict. `python -m app.registry --db .local/sys020/candidate-wrong-version/registry.sqlite health` trả 2, `invalid_snapshot_or_database`. |
| B: quay lui → quay lại | `361e406` (trước thay đổi code registry/advisor ở `c185a3a`): đọc đủ trong 0,966 s; về `902f05c`: 1,032 s. Cùng venv B, nguyên bộ dữ liệu phục hồi; không cài lock cũ, không thử chạy dịch vụ hay quyền ghi ở bản cũ. |

SHA-256 dưới đây là **byte của bản backup**; SQLite backup có thể đổi header so với DB nguồn. So nguồn với snapshot bằng schema và toàn bộ hàng theo rowid; so byte backup với bản chép và đích. Các số đếm bao gồm cả hàng giữ tiền, không chỉ hàng đã quyết toán.

| DB | SHA-256 (khớp B) | Bảng: số hàng |
|---|---|---|
| registry.sqlite | `18b63c834912cc6ef5857654f5218c2064c1297502870174e1a89062ea7bc30c` | resources: 2 |
| decisions.sqlite | `8e30120db6a16dfc4fa73a07ee035b443c0a034a0bc0bbf649eb588d6bb16b77` | decisions: 3; sqlite_sequence: 1 |
| drill.sqlite | `e3815ca8108f07c06cb827c91d8a19c9c7e0b4bd33d0d7dc454200a0d515932e` | receipts: 1; audit: 1 |
| gateway.sqlite | `148371cddfdffafe4a9e0045e066e2f0ff9f3404cf57520a65e10dc56a9e7fa1` | periods: 1; attempts: 3 |

Kết quả đọc chuẩn hóa trước/sau và qua hai lần đổi mã: `b46667465fdfee7ebc472d3ecd795d75ff48573740b4bdc06d83b73b728ba511` (SHA-256 của report, history, drill usage và gateway statement; bỏ ba trường giờ tạo báo cáo). Lịch sử: queue → recommend lab → queue. Gateway giữ đúng used=3, held=3, remaining=0 micro-USD **giả** và hai lượt pending (unknown, reserved). API ASGI nội bộ có 401 khi thiếu chứng từ fixture, health 200 khi đủ; không mở cổng.

**Thiếu trong hướng dẫn cũ:** có lock cho x86_64 nhưng ví dụ cài sạch minh họa lock macOS; release kit trong OPERATIONS là riêng cho ARM64. Đã thêm đường đi Linux dùng pip/venv cho người bắt đầu từ clone trống. Không phát hiện lỗi mã ứng dụng qua các bước đã chạy.

**Giới hạn của lượt Linux→Linux:** chưa chứng minh hai máy vật lý độc lập, chuyển từ macOS/ARM, filesystem khác, bản backup thật, quyền tiếp quản writer, nguồn gốc hay độ mới độc lập của mốc. Xem lượt bổ sung từ Mac của chủ ở phần dưới. Hai venv dùng chung kernel, Python nền và wheelhouse; mốc và backup do cùng người dùng fixture tạo. Không thử mất máy đột ngột hoặc khôi phục dịch vụ live.

## Bổ sung: fixture từ Mac thật sang Linux, cùng ngày 26/12/2026

Sau khi PR #15 đã merge (`e38f58d30b65fc5f39aef1291288489e0b385524`), chủ dự án chạy `tests/rehearse_other_machine.py seed` trên **macOS ARM64, Python 3.12.13, lock macOS** và cung cấp bộ backup cùng mốc đọc từ máy đó. Thông tin môi trường nguồn do chủ báo; phía nhận kiểm trực tiếp trên một máy Linux khác. Lượt này không chạy lại seed để thay mốc nguồn.

**Chuỗi lệnh ở đích:** clone mới từ GitHub, checkout chính xác `e38f58d`. Tải tệp từ nhánh tạm do chủ chỉ định, **không merge hoặc checkout nhánh fixture**. Ví dụ lệnh lấy tệp:

```sh
git fetch --no-tags origin fixture/mac-backup-20261226
git show FETCH_HEAD:mac-backup.tar.xz > "$D/mac-backup.tar.xz"
sha256sum "$D/mac-backup.tar.xz"
```

Tệp nhận (4.660 byte) có SHA-256 `a810cf6c0f8b8549f02a23a273bcbd7bddb27afcdbaaa5e91edb25b6b0e8760d`, khớp giá trị chủ cung cấp **trước khi giải nén**. Nhánh tạm sẽ do chủ xóa khi xong. Không lưu tar hay DB vào Git của PR này.

Tar tạo trên Mac có thêm sáu tệp AppleDouble `._*` (metadata của thư mục, bốn DB và reference; header magic AppleDouble, mỗi tệp 163 byte). Không giải nén cả tar vào đích: kiểm tên không trùng, đúng danh sách đã biết, chỉ nhận directory `backup` và regular file không sparse, không symlink/hardlink. Chép nguyên byte từng payload theo allowlist `backup/{registry,decisions,drill,gateway}.sqlite` và `reference.json` vào `.local/sys020/` mới (quyền cục bộ riêng); bỏ sáu metadata, không áp UID/GID, mode hay xattr của bên tạo. Không loại bất kỳ tệp SQLite hoặc dữ liệu ứng dụng nào. SHA-256 của `reference.json`: `159b2b40083111bf770bd764680b1e61837135994ee1ad9cb437ed4649e3155f`, giữ nguyên đến cuối. So cả bốn file với `reference.json` ngay sau chép.

Cài đích trên Debian 13 x86_64, glibc 2.41, CPython 3.13.5, SQLite 3.46.1: lặp bước tạo venv, cài lock Linux bằng pip `--require-hashes --only-binary=:all: --no-index` và đăng ký checkout riêng như ở trên (wheelhouse 20 wheel ghim hash đã tải ở lượt trước). Cài sạch mất 3,378 s, `pip check` trả “No broken requirements found”. Không dùng module từ venv A/B cũ. Chạy driver đã có trong commit gốc:

```sh
.venv/bin/python -IB tests/rehearse_other_machine.py restore
.venv/bin/python -IB tests/rehearse_other_machine.py negative
.venv/bin/python -IB tests/rehearse_other_machine.py read
sha256sum .local/sys020/reference.json
sha256sum .local/sys020/backup/*.sqlite .local/sys020/state/*.sqlite
```

| Bước | Kết quả thực tế |
|---|---|
| SHA của tar, reference, backup | PASS — khớp SHA chủ đưa và cả bốn hash trong mốc đọc từ Mac |
| restore | PASS, 1,027 s — cùng schema, user_version, integrity, từng hàng, SHA của bốn bản đích và dữ liệu đọc so mốc Mac |
| negative | PASS, 4,176 s — hỏng, thiếu tệp, sai version 99 (có tính lại hash), đích tồn tại đều từ chối; kiểm lại toàn bộ state tốt sau từng ca |
| read | PASS, 1,091 s — đọc lại cùng mốc nguồn, DB và reference không đổi đến cuối |

| DB | SHA-256 Mac backup = Linux backup = Linux restored | Bảng: số hàng |
|---|---|---|
| registry.sqlite | `eba34e92e8953f72538b618e3b5ca27184a7eb06d24d7ab88358fc5bd4a78191` | resources: 2 |
| decisions.sqlite | `0a9a2664e20ebf7068280d4c27460e030f7136383d57461247c45530e90cf0f6` | decisions: 3; sqlite_sequence: 1 |
| drill.sqlite | `511697555cc163d6b8af3928391f83ff5ad79f9802592308732b05393953af0e` | receipts: 1; audit: 1 |
| gateway.sqlite | `81020013d780a9a5bb7717c723a21907b2796dbd9993de29b25c3de8c1ada9b4` | periods: 1; attempts: 3 |

SHA đọc chuẩn hóa giống mốc Mac ở cả restore, từng ca từ chối và read: `b46667465fdfee7ebc472d3ecd795d75ff48573740b4bdc06d83b73b728ba511`. Bốn SHA DB khác lượt Linux→Linux ở trên, không cần so hai lượt với nhau; điều kiện là từng bản sao giữ đúng byte backup của **chính mốc** và toàn bộ hàng/kết quả đọc đúng mốc đó. Không sửa mốc tham chiếu để khớp.

**Kết luận cập nhật:** đã chứng minh phục hồi fixture từ môi trường Mac ARM64/Python 3.12 của chủ sang Linux x86_64/Python 3.13, bổ sung bằng chứng khác máy so với thử hai venv trên cùng Linux. Chưa kiểm chuyển DB vận hành, đồng bộ nguồn ghi, tiếp quản writer thật, một snapshot đang ghi đồng thời, xác thực nguồn/độ mới độc lập hay khôi phục dịch vụ. Tất cả là fixture và chế độ đọc/diễn tập; không sử dụng dữ liệu, dịch vụ hoặc quyền thật, không MCP, sbx hay chi phí. Rollback mã đã kiểm ở lượt Linux→Linux phía trên; lượt Mac→Linux này không lặp rollback.
