# V0.1 offline prototype — 0.1.0.dev0
Scope: development sandbox or explicitly approved local workstation only. Do not run on existing production hosts or start a network listener. Use synthetic fixture; no private inventory in Git.
 
Python >=3.11. In an isolated environment with dependencies available:
 
    python -m pip install -e ".[test]"
    python -m pytest -q
    python -m app.registry --db ./demo.sqlite import fixtures/resources.json
    python -m app.registry --db ./demo.sqlite import fixtures/resources.json
    python -m app.registry --db ./demo.sqlite health
    python -m app.registry --db ./demo.sqlite list
    python -m app.registry --db ./demo.sqlite get demo-host
    python -m app.registry --db ./demo.sqlite report
 
Import writes only to the explicitly chosen local DB. Do not use an existing application database. Read operations never initialize a DB; HTTP factory is tested using HTTPX ASGITransport in process, not exposed. First import inserts 2, second unchanged 2. Fixture is deliberately historical; status becomes stale/unknown at current time. Billing null, execution false. Exit codes: 0 success, 1 not found, 2 invalid snapshot/database.
 
Use the platform locks below for verified versions. Real sanitized import requires owner-reviewed export; the schema is not a redaction tool. Remaining contract and security work in BACKLOG.

## Additional queries (slice 2)
    python -m app.registry --db ./demo.sqlite capabilities
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json costs
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json policies
    python -m app.registry --db ./demo.sqlite --context fixtures/context.json report

Context is optional; without it observations are empty, not zero. Synthetic context is historical. Financial figures are integer microunits of their declared currency (1,000,000 = 1 currency unit). Quota units are separate. The policy output is an offline guard, not live permission or billing evidence. No automatic aggregate or credit computation.
API factory now requires explicit read_token argument; test-only example uses secrets.token_urlsafe(32), not a committed token. All seven GET routes require Authorization: Bearer with that token. Do not start a listener; production authentication is not implemented. CLI access is trusted local operator only. The context is loaded at API creation and on CLI invocation, not automatically refreshed. Existing SQLite v1 requires no migration.

## Hardening (slice 3)
Total registry is capped at 1000 resources across imports; exceeding cap rolls back the entire batch. Read payload limit is 4096 bytes per row; ID mismatch or legacy over-limit DB causes an error, not silent truncation. These are logical limits, not an on-disk byte quota or untrusted SQLite safety guarantee.
All context-facing CLI/API queries validate references against the current registry: permission resource IDs must exist and financial provider IDs must identify provider resources. Invalid references result in CLI exit 2 or HTTP 503; report validates against its own resource snapshot. Project slug is descriptive. Period status uses [start,end), credit expiry at equality. Historical observations remain visible; not_expired is only a timestamp comparison, never spendability.
constraints-py313.txt tracks the Linux CPython 3.13 runtime and test pins plus a build-only setuptools pin; it is not a portable hash lock. When dependencies are already available offline, use it as constraints (e.g. pip install --no-index --no-build-isolation -c constraints-py313.txt -e '.[test]'). See the macOS lock below for separate targets. See evaluations/2026-12-18-v01-hardening.md for acceptance matrix and limits.

## Recovery and malformed input (slice 4)
UTF-8 JSON only; nesting depth at most 16, integer tokens at most 20 digits, no duplicate keys, invalid Unicode or nonfinite numbers. Stored resource payload must be text within 4096 bytes and match ID on read/update. CLI returns exit 2 and API returns 503 on invalid stored data. Malformed context at app creation is rejected before serving.
Run `python -m pytest -q tests/test_recovery.py` for the synthetic backup/restore drill: SQLite backup API to a separate DB, copy the matching context sidecar, restore to a separate new DB, verify integrity/schema and exact fixed-time report. Do not overwrite production data; no production backup tool or live backup approval implied. See evaluations/2026-12-18-v01-recovery.md.

## Chọn máy bằng CLI tiếng Việt

Từ thư mục gốc, dùng môi trường Python đã cài phụ thuộc và fixture tổng hợp. Cố định đồng hồ để tái hiện kết quả ngày 19/12/2026.

    python -m app.advisor --machines fixtures/machines.json --ram-decimal-gb 4 --minutes 30 --now 2026-12-19T06:00:00Z

- Chọn một cờ RAM với số nguyên dương. Ba cờ loại trừ nhau. Với `--ram-decimal-gb 4`, chia 4.000.000.000 byte cho 1.048.576 và làm tròn lên 3815 MiB bằng số nguyên. Sau đó cộng dự phòng 20% làm tròn lên, tối thiểu 256 MiB. Tổng cần 3815 + 763 = 4578 MiB.
- Để giữ kết quả cũ, thay `--ram-gb 4` bằng `--ram-gib 4`. Cả hai dùng 4.294.967.296 byte, cần 4096 + 820 = 4916 MiB. Cờ cũ và trường hợp bỏ cờ RAM (mặc định 4 GiB) phát cảnh báo qua stderr. Dùng tên cờ đầy đủ.
- JSON, payload SQLite và `--show-history` có cùng `job`. Xem `ram_value`, `ram_flag` (null khi dùng mặc định), `ram_unit`, `ram_bytes`, `ram_mib`, `headroom_mib` và `required_mib_with_headroom`. Bản ghi cũ giữ nguyên. Trường vắng mặt nghĩa là chưa rõ, không cần chuyển đổi DB.
- Chỉ xét máy online có quyền allow trong fixture, đủ 30 phút, quan sát không ở tương lai và không quá 24 giờ. Bỏ `--now` để dùng giờ hiện tại. Fixture có thể hết hạn. Không dùng thời gian mô phỏng để xác nhận quyền thực.
- Ưu tiên phí phát sinh thấp, sau đó RAM dư nhiều, rồi ID tăng dần. Với 4 GB, demo-xeon dư 3614 MiB và demo-mini dư 542 MiB, cùng có mức phát sinh 0 USD theo giả định phí cố định. Điện và phí tháng chưa rõ, không suy ra tổng chi phí bằng 0.
- 1 USD = 1.000.000 đơn vị nhỏ. demo-vps-metered có giá 50.000 đơn vị/giờ × 30/60 = 25.000 đơn vị (0,025 USD), vượt ngân sách mặc định 0 USD. Làm tròn lên đến đơn vị nhỏ nhất. Giá chưa rõ, thiếu tiền tệ kể cả fixed_sunk hoặc khác tiền tệ đều bị loại.
- Thêm `--json` để đọc bằng chương trình. Mã thoát 0 gồm cả `no_candidate`. Mã 2 báo đầu vào hoặc DB lỗi.

Lịch sử là tùy chọn. Chỉ dùng DB riêng trong thư mục cục bộ đã được Git bỏ qua. Hai lệnh sau lần lượt lưu mô phỏng và xem tóm tắt.

    mkdir -p .local
    python -m app.advisor --machines fixtures/machines.json --ram-decimal-gb 4 --minutes 30 --now 2026-12-19T06:00:00Z --history .local/advisor.sqlite
    python -m app.advisor --history .local/advisor.sqlite --show-history

Không có bước thực thi, đặt chỗ hoặc ghi vào Infrastructure.

## Lock offline

Hai lock cho runtime và test từ source. Chọn đúng hệ điều hành và ABI. Linux x86_64 glibc CPython 3.13 dùng requirements-linux-py313.lock cùng -c constraints-py313.txt. Pin setuptools trong constraints chỉ phục vụ build riêng. macOS arm64 CPython chuẩn 3.11–3.15 dùng requirements-macos-arm64.lock độc lập. Đã thử 3.11–3.13 trên macOS arm64. Cần wheel tương ứng đã có trong .local/wheels và thư mục venv mới.

    mkdir -p .local/tmp
    export TMPDIR="$PWD/.local/tmp" UV_CACHE_DIR="$PWD/.local/uv-cache" PYTHONDONTWRITEBYTECODE=1
    uv venv --offline --no-python-downloads -p 3.12 .local/check312
    uv pip install --offline --no-index --find-links .local/wheels --require-hashes --python .local/check312/bin/python -r requirements-macos-arm64.lock
    uv pip check --python .local/check312/bin/python
    .local/check312/bin/python -m pytest -q -W error -p no:cacheprovider

Giữ DB lịch sử riêng theo schema ứng dụng. Lệnh xem từ chối tóm tắt không nhất quán hoặc có trường job lạ. Không nhập DB không tin cậy. Xem [biên bản nghiệm thu](../evaluations/2026-12-19-v01-review.md) về giới hạn và mặc định chỉ dùng mô phỏng.

## Điều kiện nhập registry và xuất báo cáo

- Dùng thời gian UTC dạng `YYYY-MM-DDTHH:MM:SS[.ffffff]Z` hoặc đuôi `+00:00`. Phần lẻ nếu có gồm 1–6 chữ số. Registry và context từ chối epoch dạng chuỗi, `-00:00` và độ chính xác vượt microgiây. Dữ liệu cũ do ứng dụng ghi đã chuẩn hóa UTC.
- Dùng DB riêng. Chỉ import mới tạo bảng trong DB trống v0. Đọc và nhập tiếp yêu cầu đúng câu lệnh tạo bảng v1 của ứng dụng, không thêm view, trigger, index tùy chỉnh hay bảng khác. DB tự dựng có DDL tương đương cũng có thể bị từ chối. Không tự sửa DB khi phục hồi thất bại.
- Dùng bí danh tổng hợp cho ID, project, capability, nguồn và tham chiếu. Người chuẩn bị dữ liệu phải kiểm tra cả slug hợp lệ vì chúng được giữ trong báo cáo. Không ghi log ngoại lệ validation thô từ thư viện. CLI registry và lỗi nạp context khi tạo API trả thông báo chung. Chỉ dùng đầy đủ tên cờ CLI.
