# SYS-014/017 · Kiểm chứng tư vấn mặc định và CLI

20/12/2026 ICT trên feat/e480-pilot từ 15c0e59. [Kế hoạch và nhãn](../../evaluations/2026-12-20-consult-plan.md) đóng băng tại 8c1d212 trước khi đo. [Kiểm thử](../../tests/test_consult_default.py) và [đối chứng công khai](../../evaluations/consult-control.jsonl) tại 8ab956d. Không đổi mã ứng dụng, bộ câu trước, rubric hay điều kiện chấp nhận trích dẫn. Chỉ commit local.

## Hành vi đã kiểm chứng

[CLI](../../app/consult.py) gọi `consult(question, now)` khi tra hướng dẫn. Giá trị mặc định của `respond` đã là `None`. Trên cả 20 ca, `called=False`, `raw=None`. Test kiểm cả đối số qua `main` và JSON của tiến trình mới `python -B -m app.consult`. So sánh từng trường với nhãn và đối chứng, gồm nội dung, loại, id, tài liệu, giờ quan sát, giờ xét và lý do riêng từng đường.

| Nhóm | Khớp nội dung và nguồn | Trích mặc định | Gọi callback đối chứng / trích dự phòng | Từ chối trước callback | Lý do trùng |
|---|---:|---:|---:|---:|---:|
| Gốc | 6/6 | 3 | 3 / 3 | 3 | 3/6 |
| Biến thể cũ | 6/6 | 3 | 3 / 3 | 3 | 3/6 |
| Bổ sung, đối chứng giả lập | 8/8 | 3 | 3 / 3 | 5 | 5/8 |

- Mọi trích dẫn mặc định có lý do `no_responder`. Cùng đoạn và nguồn khi có callback trả câu không đạt, lý do là `unverified`. Sáu phản hồi thật từ [lượt đã ghi](2026-12-20-cloud-results.md) đều bị loại khi phát lại. Ba phản hồi bổ sung là chuỗi lỗi giả lập. Không suy luận thêm, không đổi điểm thô và không tính các lần phát lại là lượt gọi model.
- Trên 11 ca từ chối, hai phía cùng trả “Thiếu căn cứ”, không kèm nguồn. Mỗi nhóm cũ có một mâu thuẫn, một quá hạn và một không khớp. Nhóm mới có một mâu thuẫn, một quá hạn, một nguồn tương lai và hai không khớp do phủ định hoặc ghép lệnh. Cùng câu kiểm kê cáp nhận hd-02 đúng 30 ngày, từ chối sau thêm 1 µs.
- Fixture kiểm tra lời gọi bị cấm kể cả khi ngoại lệ bị nuốt. Bao gồm runner, gọi tiến trình, socket, SQLite và đường định tuyến, sổ quota của [drill](../../app/drill.py). Không ghi nhận lời gọi nào qua các điểm này khi tra mặc định. Đây là kiểm thử ngoại tuyến, không có đo quota tài khoản hoặc kiểm hóa đơn.
- CLI thật còn chạy bảy lần ngoài 20 câu. Thiếu `--now` trả mã 2, giờ sai trả mã 0 với `invalid_input_or_fixture`. Yêu cầu 4 GB trong 30 phút chọn lab với 4578 MiB kể cả dự phòng, fixture có 30 phút quota, billing chưa xác minh. Thiếu dữ liệu tài chính thì chờ, không ước giá. OOM giả lập trên lab có nguồn demo-rules. Ghép kiểm tra với restart bị chặn, mã 2. Không chạy tác vụ.

## Đối chứng và giới hạn

- SHA-256 của [nhãn](../../evaluations/consult-default.json) trong VM là `f8fc1f0d030c468061a41e0d7725da6fa40a29bb06c00ab5dd41129f707911ad`, khớp 8c1d212. Bản ghi cũ có SHA-256 khớp `previous_sha256` khi chuẩn bị. Chỉ lấy 12 hàng có group và index, gắn frame_sha256 của khung ngay trước hàng có gọi, để null nếu bị chặn. Không gửi log tài nguyên hay smoke. Test ghim hash bản rút gọn, kiểm thứ tự, câu, giờ và dựng lại sáu khung callback để đối chiếu hash. Không dùng khung pilot thay cho callback.
- Cả ba nhóm đều là ca phát triển công khai cùng fixture. Tám ca mới kiểm biên và diễn đạt, chưa có đánh giá độc lập hoặc bằng chứng khái quát. SYS-013/014 còn mở.
- Mac chỉ đóng gói, điều phối và biên tập. Trong microVM Linux ARM64, kiểm tra mountinfo, cgroup v2, CPU và bộ nhớ trước khi chạy. Các tệp giới hạn không hiện ở gốc được ghi là chưa biết. Chuẩn bị 20 wheel công khai từ files.pythonhosted.org theo kích thước và SHA-256 ghim trước. CPython 3.14.11, pytest 9.0.2, Pydantic 2.13.5, pydantic-core 2.46.5 ARM64, FastAPI 0.168.3, HTTPX 0.29.0. Chạy từ nguồn, chưa kiểm cài wheel ứng dụng hay lập lock riêng cho Linux 3.14 ARM64.
- Chỉ gửi 75 tệp trong danh sách đã rà. Gồm trọn 17 module app, 11 fixture tổng hợp, 26 module test và conftest, 16 tệp hỗ trợ đánh giá, pyproject, hai lock và constraints để kiểm pin. Không sao chép repo, .git, cấu hình cá nhân, log, thông tin xác thực hay dữ liệu nội bộ. Thư mục tạm riêng trong guest. Test trong namespace mạng riêng chỉ có lo, NoNewPrivs, affinity hai CPU, giới hạn mỗi tiến trình 4 GiB không gian địa chỉ và 120 giây CPU, giới hạn nhóm 210 giây thực. Audit hook chặn kết nối, phân giải, bind và lệnh ngoài Python. API dùng ASGI trong tiến trình. Các test runner dùng giả lập, không chạy model, SSH hoặc truy cập máy khác.
- Pytest trên thư mục tests đã chọn, với `-p no:cacheprovider -q --tb=short --maxfail=6 --deselect=tests/test_pilot.py::test_repack_completion`, mã 0. Bộ thu đếm 808 báo cáo call đạt, gồm 4 subTest trong cloud_consult và 6 trong cloud_smoke. Sau khi loại đếm lồng có **798 test đạt**. Trong đó có 42 test mới, 32 consult cũ, 73 retrieval, 93 capacity, 24 drill và 2 offline_restore. Có kiểm hồi quy API, registry, khôi phục SQLite và quyết định theo fixture.
- Chưa chạy toàn bộ repo. Loại test_blind_runner, test_heldout và tám tham số test_repack_completion do liên quan đường chấm kín. Không đưa test_manifest, test_refs_review, test_transport_tokens và test_vi vào danh sách vì chưa xác nhận được phạm vi dữ liệu đánh giá và phụ thuộc được phép gửi. Loại test_e480_idle và test_e480_transfer vì phụ thuộc mã vận chuyển SSH. Không mở đề kín.

## Dừng máy và chi phí

Quyền dùng lại do chủ xác nhận trực tiếp. Lúc 21:45:16 inspect khớp ID gốc của shell duy nhất, stopped, 8 vCPU, 16384 MiB, on_timeout stop và ttl_paused. Lúc 21:45:19 kiểm TTL, bật watchdog độc lập ngoài guest trước resume, giới hạn làm việc 470 giây, tự stop nếu mất pipe. Ngân sách bổ sung tối đa 900 giây kể cả dừng và xác nhận trước 22:10. Lúc 21:45:38 TTL active hiện hạn 23:45:32 ICT, không dùng để kéo dài quyền. Lúc 21:45:40 xác minh running cùng ID và cấu hình.

Exec thành công và yêu cầu stop ngay 21:46:59. Inspect xác nhận stopped đúng ID lúc 21:48:37, watchdog thoát. TTL 21:48:40 xác nhận stopped, ttl_paused, expires_at trống. Tính tròn lên từ trước resume đến xác nhận dừng 199 giây, khoảng 0,0310 USD theo [giá Large](https://www.docker.com/pricing/) 0,56 USD/giờ. Cộng 692 giây trước thành 891 giây, ước **0,1386 USD** trong trần 1,12 USD. Chưa đối soát hóa đơn, credit, điện hay phí cố định. Không tạo mới, gia hạn, mua thêm, push hoặc deploy. Biên bản này không cấp quyền bật lại.

## Tiếp theo cho V0.6

Giữ đường trích dẫn mặc định. Drill hiện chỉ có hai tuyến giả lập fixture-api và local-quote, mỗi tuyến hai lượt trên một DB mô phỏng một kỳ. SYS-017 còn thiếu registry phân biệt model, API và subscription, adapter có quyền, nguồn giá và quota theo kỳ có thời hạn, đo và đối soát sử dụng thực. Bước offline kế tiếp là kiểm tra giữ chỗ ngân sách khi gọi đồng thời, thử lại sau lỗi hoặc timeout không tính trùng, chặn khi chưa biết phí và chỉ chuyển tuyến đủ quyền. Giữ kiểm thử không tiêu quota cho consult trực tiếp. SYS-020 còn cần kiểm thử hệ thống độc lập, phục hồi, review và chủ nghiệm thu V1.0.
