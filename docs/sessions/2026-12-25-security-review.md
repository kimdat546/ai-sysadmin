# SYS-020 · Rà bảo mật offline · 25/12/2026 ICT

- **Gốc:** `feat/e480-pilot` tại 361e406, nhánh `fix/v1-security-review`, worktree riêng.
- **Cách làm:** đọc mã trong `app/` và các runner chính trong `evaluations/`, dựng tái hiện cục bộ, viết test thất bại trên mã cũ rồi mới sửa. Đây là một lượt tự rà, **chưa phải đánh giá độc lập**.
- **Ranh giới:** không gọi MCP thật, Keychain, `sbx`, Docker, cloud, model hay máy khác. Không mở đề kín. Không phát sinh chi phí. Infrastructure không được đọc lại trong phiên. CLI chạy thật vẫn khóa.
- **Kết luận:** bảy lỗi mức thấp đã xác nhận và vá. Không thấy lỗi mức cao hoặc nghiêm trọng trong phạm vi đã đọc. **V1.0 chưa đạt.**

## Đã xác nhận và vá

| # | Mức | Vị trí | Tình huống | Cách sửa |
|---|---|---|---|---|
| 1 | Thấp | `app/capacity_mcp.py`, `_post` | Hạn 5 giây chỉ tính lại theo từng lần nhận khi đọc header, dòng `100 Continue` và cỡ chunk. Máy chủ trả nhỏ giọt có thể giữ tiến trình và khóa cache lâu hơn nhiều | Một hạn chung cho mọi lần nhận sau khi gửi yêu cầu |
| 2 | Thấp | `app/machine_capacity.py`, `main` | Gõ sai cờ thì argparse in lại tham số, có thể gồm URL MCP, ra stderr | Dùng bộ đọc tham số không lặp lại đầu vào, như các CLI khác |
| 3 | Thấp | `app/api.py`, `create_app` | Đường dẫn thừa dấu `/` trả 307 trước khi xác thực, `Location` lấy từ header Host | Tắt tự chuyển hướng, trả 404 |
| 4 | Thấp | `app/registry.py`, `import_snapshot` | Tệp registry mới theo umask, thường là 0644 nên tài khoản khác trên máy đọc được | Tạo tệp mới với 0600, giữ nguyên quyền của tệp đã có |
| 5 | Thấp | `app/advisor.py`, `record_decision` | Như trên với tệp lịch sử quyết định | Như trên |
| 6 | Thấp | `app/sandbox_sbx.py`, `_kill` | Trên macOS, nhóm chỉ còn tiến trình cha đã thoát trả EPERM. Lỗi này che lỗi gốc và bỏ qua bước thu hồi | Thu hồi rồi kiểm lại nhóm. Vẫn báo lỗi nếu không gửi được tín hiệu vì lý do khác |
| 7 | Thấp | `app/sandbox_sbx.py`, `SbxDriver` | Nhận cả tệp `sbx` mà nhóm hoặc người khác ghi được, trong khi tệp này chạy với HOME của chủ. Driver chưa nối vào CLI | Từ chối nếu chủ tệp không phải root hoặc người dùng hiện tại, hoặc người khác ghi được |

[Test hồi quy](../../tests/test_security_review.py) có 13 ca. Trên mã cũ 10 ca thất bại, 3 ca đối chứng cách đóng gói phản hồi HTTP bình thường đạt. Sau khi sửa cả 13 đạt.

## Đã kiểm từng mục

1. **Bộ chạy tác vụ và driver `sbx`.** Không dùng shell, argv cố định, SHA và ID được kiểm bằng mẫu khớp trọn. Mã băm được tính lại từ kế hoạch dựng lại. Duyệt, tiêu lượt và giữ chỗ nằm trong một giao dịch ghi. Dừng xong phải đọc lại đúng ID mới nhả tiền. Sổ thật, sổ giả và khóa tách riêng. CLI trả `sbx_driver_locked` trước khi mở sổ, kể cả khi thêm `--fixture`, và `app/` không đọc biến môi trường nào để đổi chế độ. Khóa này nằm ở CLI, không chặn mã Python tin cậy tự tạo driver. Ngoài mục 6 và 7 không thấy lỗi đã xác nhận.
2. **MCP, số liệu máy, chọn nơi chạy.** URL phải là HTTPS `/mcp`, không userinfo, query hay fragment. Có kiểm chứng chỉ mặc định, không theo chuyển hướng, không dùng proxy từ môi trường. Token không vào repr, cache, lỗi hay log. Phản hồi tối đa 96 KiB, schema chặt, văn bản tự do đổi thành mã cố định trước khi in hoặc lưu. Dữ liệu trả về không cấp quyền chạy. Phân giải DNS và kết nối tới từng địa chỉ có hạn riêng, nằm ngoài hạn chung.
3. **REST/ASGI.** Cả bảy route trả 401 khi thiếu token, so sánh bằng `compare_digest`, từ chối header trùng. Tài liệu và OpenAPI tắt. Lỗi trả nội dung cố định. Đường dẫn lạ trả 404 và sai phương thức trả 405 khi chưa xác thực, chấp nhận được vì mã nguồn công khai. Chưa có listener, TLS hay giới hạn tần suất.
4. **SQLite, sao lưu, phục hồi, gateway.** Giá trị đều truyền bằng tham số, SQL ghép chuỗi chỉ dùng hằng trong mã. Kết nối đọc dùng `mode=ro`. Sổ tác vụ và khóa từ chối symlink, hard link và quyền rộng. Phục hồi gateway chỉ đọc. Ngoài mục 4 và 5 không thấy lỗi mới. Các giới hạn về nguồn ghi duy nhất vẫn như [hướng dẫn vận hành](../OPERATIONS.md).
5. **Subprocess, tệp tạm, giải nén, nạp dữ liệu.** Không có `shell=True`, pickle, YAML hay `extractall`. `exec` duy nhất chạy mã runner trong repo. Giải nén chỉ ghi tệp thường tên phẳng, tệp tải về được đối chiếu SHA-256. JSON có giới hạn cỡ, độ sâu và số chữ số. Hai bộ khớp câu hỏi mất tối đa 0,6 ms trên 121 chuỗi lặp dài 256 ký tự.
6. **Secret và lịch sử Git.** Quét 936 blob và 387 commit đọc được từ mọi ref cục bộ. Không thấy khóa riêng, token nhà cung cấp, URL MCP thật hay ID sandbox thật. IP duy nhất là loopback. Chuỗi giống secret đều là dữ liệu giả. Không có tệp DB hay `.env` từng được thêm. Quét theo mẫu nên không chứng minh tuyệt đối.

**Phụ thuộc:** môi trường thử khớp lock macOS, hai lock ghim phiên bản và SHA-256, có test đối chiếu với `pyproject.toml`. **Chưa tra CVE** vì phiên này chỉ làm offline. Lock Linux và macOS lệch phiên bản ở một số gói, gồm FastAPI và Starlette.

## Bằng chứng test

Mac, Python 3.12.13, `-B -W error -m pytest -W error -q -p no:cacheprovider`, chia năm phần song song, mã nạp từ worktree: **1.420 đạt, 30 bỏ qua, 0 lỗi** trên 1.450 ca. Mốc trước là 1.407 đạt, 30 bỏ qua. Chưa chạy lại trên Linux.

## Còn lại

- Tra CVE cho cả hai lock khi được dùng mạng.
- Chạy cả bộ trên Linux.
- Người khác rà độc lập, nhất là trước khi mở chạy thật.
- Trước khi mở chạy thật cần duyệt thêm điều kiện về nguồn gốc commit, vị trí sổ ngân sách và môi trường tiến trình. Chi tiết đã báo riêng cho chủ.
- Các điều kiện V1.0 khác giữ nguyên trong [PROJECT_STATE](../../PROJECT_STATE.md).
