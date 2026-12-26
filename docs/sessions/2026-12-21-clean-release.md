# SYS-017/019/020 · Cài sạch bốn DB, E2E và rollback

21/12/2026 ICT, nhánh `feat/e480-pilot`. Tiếp [319 ca](2026-12-21-linux-319.md) ở cd7eb4f theo yêu cầu lúc 11:54. Mã kiểm thử `35513662506ec1ca2302f6d5f9bb6d2b9aec391f`. Không thay mã ứng dụng. Mốc tốt là `b457092d5779cc9dfd908f38d549cb1bf8955a06`, đã đạt 319 ca trong phạm vi cũ. So từng byte app và fixture trong gói tốt với Git tại mốc đó.

## Bằng chứng theo tiêu chí

[14 ca mới](../../tests/test_clean_release.py) gồm một chuỗi tích hợp, hai lần cài sạch, tám ca từ chối, một ca rollback và hai gói hỏng. Đối chiếu riêng 14 tên ca cùng tham số với SHA-256 nodeid rút gọn trong biên nhận. Kết quả các bước con dưới đây nằm trong các ca pytest, không tăng số ca.

| Tiêu chí | Kiểm tra và kết quả |
|---|---|
| Khôi phục không cần nguồn | [Bộ cài](../../evaluations/release_kit.py) tách app và fixture khỏi trình kiểm tra. Cài vào site-packages trống, tạo pyvenv.cfg mới và bung lại 20 wheel từ byte kiểm hash. Cắt ngắn ZIP tốt hoặc một wheel đều bị từ chối. Không cài qua mạng. |
| Cô lập và nguồn ghi | Chỉ có một bộ điều phối giữ flock xuyên suốt khi tạo nguồn và chốt mốc, hoặc khi chạy nhánh rollback. Lần mở khóa thứ hai bằng descriptor độc lập bị chặn cả trong tiến trình con. Khi đang giữ khóa gateway workers, thử lấy khóa để sao lưu bị chặn. Chỉ sao lưu sau khi các tiến trình tạo dữ liệu thoát. Thư mục nguồn tạm gồm DB và runtime được dọn trước khi dựng đích. Tiến trình đích thử đọc từng DB tại đường dẫn cũ đều nhận FileNotFoundError. Đọc mã, cấu hình runtime và context của cây kiểm thử đều nhận PermissionError. Kiểm nơi import app, httpx và fixture, HOME và TMPDIR riêng, Python -I -B. |
| Mốc và toàn vẹn | Bốn DB gồm registry, decisions, drill và gateway. Điều phối viên giữ riêng nội dung hàng theo rowid, sqlite_sequence, schema, index, user_version từ nguồn. SQLite backup từng sổ, kiểm integrity_check và so trước, sau sao lưu. Bản mới khớp, bản cũ khớp hash riêng nhưng chỉ có một quyết định queue, chưa có khoản giữ. Cả hai chỉ đọc, không thay hash, thử tạo bảng bị từ chối. |
| Từ chối phục hồi | Thiếu lần lượt từng DB, cắt ngắn registry, trộn gateway cũ đều bị chặn ở hash hoặc danh sách. Trộn rồi tính lại hash vẫn bị chặn bởi mốc hàng. Thiếu mốc mới không cấp quyền ghi. Thử mở ghi từng tệp của bộ thiếu mốc và bộ trộn đã tính lại hash đều thất bại. |
| [Yêu cầu qua CLI và API](../../tests/release_probe.py) | Import hai tài nguyên fixture. ASGI trong tiến trình trả 401 khi thiếu quyền đọc, 405 khi POST vào tài nguyên chỉ đọc. Health trả 200 và tắt execution. Report API khớp CLI sau khi bỏ ba trường thời gian tạo báo cáo. Câu hỏi tiếng Việt 4 GB trong 30 phút và CLI capacity cùng chọn lab, cần 4578 MiB gồm dự phòng, quota còn 30 phút. Không gọi model. |
| Quyết định, lịch sử, từ chối | Thiếu billing và quota dẫn tới queue, yêu cầu 0 phút trả mã 2 và không ghi thêm. Đủ bằng chứng dẫn tới recommend, từ giây 900 chuyển queue. CLI đọc lại lịch sử theo thứ tự queue, recommend, queue sau phục hồi. Từ bằng chứng của cùng fixture, dựng lại yêu cầu placement, kiểm target, tài nguyên và quyền trước khi qua gateway. Approval hết hạn hoặc sai scope, dữ liệu riêng qua tuyến API giả và quyền máy bị từ chối đều không gọi adapter. |
| Tác vụ, audit và quota | Gateway giữ chỗ cho quote-handover, callback đồng bộ trên fixture gọi drill với cùng khóa và scope. Có trích dẫn hd-01 và audit khớp receipt cùng lần gọi. Phát lại không gọi lần hai. Lỗi TimeoutError để lại unknown giữ 3 micro-USD. SystemExit để lại reserved giữ một lượt giá 0. Tổng dùng 3, giữ 3, còn 0 micro-USD giả lập. Bản đọc chặn khóa cũ, khóa mới và cả hai đường đối soát, không tự nhả tiền hay lượt. |
| [Rollback](../../tests/test_clean_release.py#L224) | Trên bản sao mới đã đối chiếu, chạy bản tốt trả health 200. Đổi sang gói chèn lỗi duy nhất ở health, ghi thêm yêu cầu during qua gateway và drill, rồi quan sát 503 đúng lỗi chủ động. Kiểm ba bảng attempts, audit và receipts mỗi bảng thêm đúng một hàng khớp khóa và scope. Mọi hàng cũ còn nguyên. Cài lại gói tốt vào runtime thứ ba, giữ nguyên DB sau lỗi. Health trở lại 200, báo cáo CLI và API khớp. |
| Chống replay sau rollback | Hai khóa đã dùng vẫn used, hai khoản chưa rõ vẫn unknown và reserved, đổi scope bị conflict, hai yêu cầu mới hết hạn mức bị no_route. Adapter nhận 0 lần gọi. Cả hai tuyến đều còn 0 lượt khả dụng, mỗi tuyến đã dùng 1 và giữ 1. Đọc lại toàn bộ hàng, schema và chỉ mục sau phát lại khớp mốc sau lỗi. |

### Phạm vi chứng minh

Cùng một VM ARM64, cùng kernel, UID, filesystem và Python nền 3.14.11. Có môi trường gói mới và chặn truy cập thực tế với tiến trình fixture. Chủ tệp vẫn có thể đổi lại quyền. Mốc nằm ngoài bộ tệp, do cùng bộ điều phối đọc từ nguồn, chưa có chứng thực độc lập bên ngoài. Khóa cục bộ yêu cầu mọi writer tuân thủ. Không chứng minh được writer khác máy, cắt nguyên tử liên DB, ngăn ghi trực tiếp bằng SQLite hay khôi phục sau mất điện. Không có máy vật lý hoặc VM thứ hai.

Đây là kiểm thử tích hợp có [trình nối fixture](../../tests/release_probe.py), API chỉ đọc. Ứng dụng chưa có tuyến thực thi nối sẵn từ consult đến gateway. Không xác thực người ký, biên nhận provider, chi phí hay quyền thật. Lỗi 503 do thay mã trong ZIP tạm. Rollback đã thay gói thực sự trên cùng dữ liệu tương thích. Chưa thử hạ schema không tương thích, hoàn tác tác động bên ngoài hay quay lui model. Không dùng dữ liệu riêng, bộ 12 câu kín, model, executor live hoặc dịch vụ thật trong test. Các ca mang tên live dùng mock.

## Hồi quy và kiểm biên nhận

**442/442 đạt, 0 lỗi, 0 bỏ qua, 0 chưa chạy trong gói chọn lọc tại 3551366.** Toàn bộ kết quả lấy riêng lượt 3. Không cộng hai lượt cũ. Không tuyên bố phủ hết pytest toàn repo. Không chạy benchmark, huấn luyện, bộ kín, môi trường thứ hai hoặc kiểm thử live. Chưa có số ca cho các phạm vi này.

| Nhóm | Ca đạt | Giây tới finish |
|---|---:|---:|
| Cài sạch, E2E, rollback | 14 | 24,536 |
| Hardening 13 và sự cố 3 | 16 | 1,780 |
| Capacity | 93 | 44,225 |
| Khởi động watchdog | 10 | 38,620 |
| PID hỏng | 1 | 3,483 |
| Gateway còn lại | 82 | 37,338 |
| Drill | 24 | 1,300 |
| Phục hồi cũ | 21 | 23,744 |
| Registry 24, recovery 19, advisor 64, contracts 47, placement 27 | 181 | 2,198 |

Từng nhóm có mã pytest 0, reaped và group_complete. Rà lại thứ tự sự kiện, danh sách chọn và mã ca duy nhất, đủ 1.326 pha setup, call, teardown đạt. Đối chiếu SHA-256 của 46 tệp Git với payload, mã guest và sáu hash trong mỗi nhóm. Nhóm phục hồi trước vẫn kiểm tám tổ hợp mốc và các tệp ngoài manifest. Hồi quy gateway kiểm cạnh tranh, hạn mức, mất cha và timeout trên worker giả. Ca rollback mất 8,622 giây trong pha call. Không cần sửa ứng dụng hoặc chạy lại sau lượt này.

Mac chỉ rà tĩnh, biên tập, đóng gói và điều phối. Codex CLI 0.179.0 được chỉ định gpt-6.3-astra khi rà tĩnh do cấu hình sẵn chọn model khác. Sau rà đã đồng bộ privacy public giữa hai CLI và thêm schema, index, user_version vào phép so sánh. Giữ nguyên cấu hình máy. Hai PR đang mở thuộc nhánh khác. Không push.

### Dấu kiểm SHA-256

| Thành phần | SHA-256 |
|---|---|
| Gói tốt | `5aa3ca026772fc929f666831bbe5ed362680078451a22cb9797d4de4be3b718e` |
| Gói lỗi 503 | `76aec39ba4f3def5d6995ed6ab0b5b18eb0d2a52d0492c4be34316efe2526490` |
| Probe cùng hook | `4346c4788cf7e5d56f1ee5b74d7b862dd6f81665b31b747d96fec45509e459da` |
| ZIP truyền | `df169b120e75b70363047f6a70d8081c4737f85d3534dad7f4c888cbab902290` |
| Payload | `cab6cd272361a778ad0e21ab7c0a8014115df4135aec2f789700bdf4881de9a4` |
| Guest | `08d35c86a2cb4a1ea2187c4383307a1068cde7a6772f3ee7d4ae1643ffc26b98` |
| Biên nhận JSONL | `e0267c18bcff9c97829ea75f8fa1b5902ef41c8b1bcbad58875e0123eb80f727` |

## Kiểm soát vận hành

Đối chiếu chỉ đọc [Infrastructure main b5a9ba4](https://github.com/kimdat546/infrastructure/tree/b5a9ba45ed7533e68d358778b83533db58b8315a). Giữ nguyên trạng thái tạm dừng executor Docker và MCP. Quyền chủ cấp riêng cho sandbox cũ, dùng chung trần 1 USD từ 11:35 gồm cả credit và tiền thật. Không tạo, gia hạn, đổi máy, sửa chính sách, tài khoản hoặc Infrastructure. Không SSH, deploy hay mở dịch vụ.

Giữ khóa điều phối trên Mac. Kiểm ID đã ghim, shell, 8 CPU, 16.384 MiB, on_timeout stop, trạng thái dừng và TTL tạm dừng, [giá Docker Large](https://www.docker.com/pricing/) 0,56 USD/giờ, hash, lịch sử và dự phòng 900 giây tương ứng 0,14 USD trước khi bật. Watchdog ngoài VM sẵn sàng trước exec, ngưỡng điều phối 290 giây, watchdog 310 giây hoặc khi mất ống điều khiển, chừa 590 giây chờ dừng. TTL sau resume còn 7.192 giây trước truyền gói. Linux aarch64, mỗi nhóm không root, NoNewPrivs, namespace mạng riêng chỉ lo, hook chặn kết nối, hai CPU, 4 GiB không gian địa chỉ và 120 giây CPU mỗi tiến trình, 55 giây mỗi nhóm, dừng ở lỗi đầu. Không thử ngắt điều phối cưỡng bức.

### Sổ đã chốt

Giờ ICT ngày 21/12. Mỗi lượt tính từ trước exec đến sau kiểm TTL, làm tròn lên giây rồi làm tròn chi phí lên cent riêng. Đối chiếu ba bản giữ chỗ, log điều phối, hash guest và biên nhận, bản chốt, sổ used và 13 bản ghi trước đợt cộng 123 giây ban đầu. Các tệp làm việc trong `.local/series-1135/` bị loại khỏi Git.

| Lượt | Resume | Gửi stop | Đúng ID stopped | TTL tạm dừng | Giây | Ước USD | Ghi USD |
|---|---|---|---|---|---:|---:|---:|
| 1 · 309dea3 | 11:39:10 | 11:40:59 | 11:42:36 | 11:42:38 | 209 | 0,0325 | 0,04 |
| 2 · b457092 | 11:43:19 | 11:45:33 | 11:47:15 | 11:47:18 | 239 | 0,0372 | 0,04 |
| 3 · 3551366 | 12:02:53 | 12:06:12 | 12:07:49 | 12:07:52 | 299 | 0,0465 | 0,05 |

Lượt 3 gửi stop cùng giây exec trả 0. Xác minh đúng ID stopped, ttl_paused=true, expires_at trống. Watchdog thoát 0 ở cả ba lượt. Đọc lại inspect và TTL lúc 12:07:58–12:08:01 vẫn dừng. Không bật lại.

Từ 11:35 dùng 747 giây, ước 0,1162 USD, ghi 0,13 USD. **Còn tối đa 0,87 USD** trên trần chung. Tổng lịch sử 3.400 giây, ước 0,5289 USD, còn 83.000 giây (23 giờ 03 phút 20 giây) trong 24 giờ. Không trừ lại chi phí trước 11:35 vào đợt này. Chưa đối soát credit, tiền mặt, thuế hay hóa đơn. Điện và phí cố định chưa đo riêng, không gộp vào compute.

## Điều kiện còn mở

[V1.0 chưa nghiệm thu](../../evaluations/README.md). Cần bằng chứng vận hành ngoài fixture, kiểm soát và xác thực quyền ghi khi chuyển máy, đối soát giao dịch độc lập, xác thực người duyệt và chứng từ, hạn mức, cleanup và hoàn tác tác động thật trên tác vụ được cấp quyền. Còn các gate về nguồn telemetry, quota, quyền dữ liệu, hiệu quả model, review an toàn và riêng tư, xác minh chi phí và nghiệm thu cuối của chủ. Không suy ra quyền chạy mới từ số dư.
