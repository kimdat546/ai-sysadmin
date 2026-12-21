# SYS-017/019 · Chẩn đoán ngoại tuyến sau nhóm startup

21/12/2026 ICT, `feat/e480-pilot` từ `9f880aa`. [Biên nhận lượt 08:57](2026-12-21-linux-startup.md). **Chưa xác định nguyên nhân pytest trả mã 1.** Không truy cập VM, chạy test, ứng dụng hay model. Không gọi thêm Codex CLI vì cấu hình mặc định cục bộ khác Astra và phiên này cấm chạy model. Chỉ đọc tệp cục bộ, đối chiếu Git, phân tích mã và biên dịch cú pháp trong bộ nhớ. Không dùng lại quyền chi phí. Thêm 0 giây VM, 0 USD. Mốc gần nhất vẫn là 2.526 giây, ước 0,3929 USD. Trạng thái dừng và TTL thuộc biên nhận cũ.

## Chứng cứ còn lại

- Trong `.local/retry-0857/`, run.log có báo cáo đã lọc, watch.log rỗng, cli.log và review.txt thuộc lượt rà trước khi chạy. Không tìm thấy bản stdout hay stderr thô của nhóm. Con số 1.116 byte là stdout của phiên exec sau khi guest đã lọc. Bộ điều phối dùng hai bytearray trong bộ nhớ, chỉ ghi các trường chọn lọc sau dọn. Không thể khôi phục traceback từ kích thước.
- Guest báo CPython 3.14.11 aarch64, nhóm qua điều kiện cách ly và khớp bốn hash. Từ dấu bắt đầu 08:59:56 tới exec thoát 09:00:35 khoảng 39 giây, gồm cả khởi tạo và dọn. Dòng 139 của guest chỉ tới nhánh kiểm kết quả sau khi tiến trình nhóm đã trả về và kiểm con không phát lỗi. Không phải đường hết 55 giây của nhóm. Chưa loại trừ hết 20 giây trong driver hoặc hạn ngắn hơn.
- Pytest mã 1, 5 lần call đạt, timings trống. Chỉ ghi thời gian mất cha sau khi driver thành công và chuyển được stdout sang số. Không có số đo từng ca, danh sách lỗi, số bỏ qua hoặc số thu thập độc lập. Không gán kết quả cho từng tham số. 308 ca ở bốn nhóm sau chưa chạy, gồm kiểm mốc phục hồi SYS-020.
- Trong wheel pytest 9.0.2, _pytest/runner.py chuyển báo cáo qua makereport rồi logreport. _pytest/terminal.py ghi ký tự tiến độ bằng write khi chạy -q. Guest cũ in lỗi trong logreport và chỉ lấy dòng bắt đầu bằng dấu mở JSON. Tiền tố tiến độ có thể làm mất lỗi. Ngay cả dòng được nhận cũng mất tham số do tách tại dấu ngoặc và chỉ có dòng khai báo test. Bản nháp sau lượt đó vẫn đợi JSON cuối nhóm. Đây là thiếu sót của bộ thu, chưa giải thích lỗi kiểm thử.

## Khoanh vùng theo mã, chưa phải kết luận thực nghiệm

1. Ưu tiên [khối dọn của `_adopt_fixture`](../../tests/test_gateway.py#L1056). So với 6fc495d, sau khi đợi cha và xử lý pidfd, finally luôn đọc `/proc/<me>/task/<me>/children`, kể cả sau waitpid đã hết con. Nếu tệp thiếu hoặc không đọc được, ngoại lệ ở cuối có thể che lỗi trước hoặc làm driver thoát lỗi sau khi đã in thời gian. Guest dùng `/proc/thread-self/children` chỉ khi waitpid thấy con còn sống. Việc guest qua bước dọn không xác minh sự tồn tại của hai tệp. [Lượt cũ](2026-12-20-parent-loss.md) có số đo pidfd trên cùng phiên bản Python, chưa kiểm phép đọc mới. Không bỏ kiểm hết con.
2. Kiểm lần lượt subreaper, tín hiệu PID từ đúng cha, pidfd_open, PPid qua status, SIGKILL cha, nhận con, pidfd sẵn sàng và waitpid. EOF của ống cũng có thể làm select báo đọc được rồi nhận chuỗi rỗng. Đừng gộp lỗi parse PID với lỗi mở pidfd. Các cửa sổ 5 giây chờ PID, 3 hoặc 4 giây chờ ở cha, 2 giây chờ thoát và 3–8 giây đo sau mất cha có điểm bắt đầu khác nhau. Alarm sáu giây bắt đầu trước khi cha chết. Chưa có chứng cứ lịch chạy hay tín hiệu cụ thể.
3. [Bootstrap](../../app/_gateway_worker.py#L57) dùng stdin là socket riêng, reset và bỏ chặn SIGALRM trước R. Chỉ sau R mới gửi G cùng descriptor qua SCM_RIGHTS. Cần kiểm EOF khi chưa gửi, số descriptor, cờ kế thừa, đóng socket, mở lại fd 0, execv cùng PID và marker E2BIG. Không suy từ mã thoát 1 của nhóm sang mã thoát của worker. Không coi khóa SQLite là bằng chứng hết worker.
4. [Driver](../../tests/test_gateway.py#L984) dùng Python -B -c, đường dẫn test tuyệt đối trong argv[1], đường dẫn sổ và scenario trong argv[2:4]. runpy trả hàm theo tên, đường dẫn fixture tương đối cần cwd của cây giải nén. Worker đổi cwd sang thư mục gốc, dùng đường dẫn tuyệt đối hoặc -c, bootstrap ghép lại argv sau khi bỏ phần -c ban đầu. Không thấy chỗ chắc chắn đảo tham số. Phân biệt -I của pytest có thêm cwd tường minh, driver không có -I, bootstrap -I -S không nạp sitecustomize, lần exec sau dùng -I không có -S. Không giả định -S làm mất prefix venv trên 3.14 hay hook của cha tự truyền qua exec. Hook so realpath với sys.executable cho Popen, exec và posix_spawn. Chưa có bằng chứng PermissionError hoặc sai kiểu đường dẫn. Không có mã stdlib 3.14.11 của guest để đối chiếu trực tiếp ngoại tuyến.

## Gói cục bộ chỉ để chẩn đoán

Thư mục gitignored `.local/diag-9f880aa/` không chứa lệnh quản lý VM. Guest chỉ chạy trong Linux đủ điều kiện. Receiver chỉ nhận các pipe đã mở, không tạo tiến trình. Không đóng gói controller, ID máy, quyền cũ hay thông tin tài khoản. Đã đối chiếu 38 blob ở 6b5e414, 20 wheel theo danh sách cũ, 10 tên tham số từ AST, bốn hash mã, chữ ký hook từ wheel, mã kiểm cách ly và audit hook không đổi. Đã kiểm SHA256SUMS và cú pháp gồm cả chuỗi lồng. **Chưa chạy thử bộ thu.**

| Thành phần | SHA-256 |
|---|---|
| linux-arm64.zip giữ nguyên | `938c3d575f6aa631703ea0495cfd365288552611575d1821f9282cb30e4f28b5` |
| payload.json trong ZIP | `17503af06d7839ff156645ef63595e6558563f1314915fc4a6f01e2a78ac3df0` |
| guest.py mới | `42ef36895460a26c91cf642235445bcb87862886ac5ce0e37dd6e92037f20675` |
| protocol.py | `f6c8c95a954ed6d02f63f3e2ec2f6f1d224c8130fe329ddc3ca62897bb0b0375` |
| receiver.py | `9b43e2c8abce0b9eb10b3f57c93b9982a38cde0e72ea81db09f86620cd64cb8f` |

- Tách descriptor báo cáo trước pytest, không cho kế thừa khi exec. Chuyển stdout thường sang fd 2 đã nối devnull. Mỗi bản ghi có số thứ tự và thời gian monotonic theo mili giây. precheck ghi kết quả đọc hai đường procfs và mở pidfd của chính tiến trình pytest (0 thành công, errno nếu lỗi), cùng cờ có hàm gửi tín hiệu. Chưa đại diện cho quyền của driver. Không gửi tín hiệu trong phép dò.
- selection ghi bộ tham số. begin và phase ghi tên, pha, kết quả, thời lượng, số đo mất cha nếu có. Trường lỗi chứa chuỗi ngoại lệ pytest từ gốc, loại, errno, frame đã lọc, mã thoát driver nếu có và các traceback lồng lấy từ stderr của driver. Chỉ cho phép tên tệp cố định và số dòng, không gửi nội dung thông báo, biến, đường dẫn, PID hay lệnh. Có giới hạn độ dài, không luôn lấy được nguyên nhân nếu bị kill, không có traceback hoặc stderr của worker đã chuyển vào devnull.
- Receiver ghi và flush từng dòng hợp lệ vào JSONL cục bộ trước khi xét kết quả cuối. Dòng finish gồm mã pytest, số đạt, lỗi, bỏ qua, thiếu pha và chưa bắt đầu. Chỉ tính đạt khi đủ ba pha đúng thứ tự. Khi lỗi hoặc timeout, giữ phần đã nhận, không coi thiếu dòng là đạt. Chưa bảo đảm nhận dòng đang truyền nếu mất kết nối.

## Kiểm chứng tối thiểu sau này

Chỉ khi có quyền mới và đủ điều kiện an toàn, dùng bộ điều phối riêng đã rà, thay đường nhận cũ bằng `receiver.receive(proc, archive, live)` với pipe không đệm và kiểm lại từng hash. Giữ watchdog ngoài VM trước khi bật, giới hạn truyền và nhánh stop vô điều kiện, kiểm đúng ID, stopped, TTL và watchdog. Chỉ nhóm startup 10 ca, dừng ở lỗi đầu sau teardown, không chuyển sang nhóm khác kể cả khi đạt. Giữ namespace chỉ lo, không root, NoNewPrivs, hai CPU, 4 GiB không gian địa chỉ, 120 giây CPU mỗi tiến trình, hạn ngoài 55 giây. Đối chiếu precheck với frame đầu tiên và chuỗi lỗi khi dọn. Nếu không có finish hoặc xác nhận hết con thì chưa đạt. Không sửa ứng dụng, test hoặc nới tiêu chí dựa trên giả thuyết.
