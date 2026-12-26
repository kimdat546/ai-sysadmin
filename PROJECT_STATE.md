# Project state
## Hiện hành 26/12/2026 ICT · V1.0 đã phát hành, dự án tạm dừng

**Đọc [handoff](docs/sessions/2026-12-26-v1-handoff.md) trước khi làm tiếp.** [Ghi chú phát hành](docs/RELEASE-1.0.md). PR #15 đến #19 đã merge vào `feat/e480-pilot`. Bộ chạy thật đã chạy `repo-pytest` trên Docker Sandbox tại `dadad05`: **1.493 test đạt, 16 bỏ qua, 0 lỗi**, 292 giây, ước 0,011 USD, đã xác nhận dừng. Phục hồi bốn DB fixture trên máy Linux khác đã đạt. Chủ duyệt phát hành từ `main`, tag `v1.0.0`. Model local, hạn mức thật và các phần SYS-011 đến SYS-018 để lại cho bản sau. Các mục bên dưới là lịch sử tại thời điểm ghi.

## 25/12/2026 ICT · SYS-020 rà bảo mật offline

[Báo cáo và handoff](docs/sessions/2026-12-25-security-review.md) từ 361e406. Đã xác nhận và vá bảy lỗi mức thấp ở client MCP, CLI số liệu máy, REST, quyền tệp SQLite và driver `sbx` chưa nối. Không thấy lỗi mức cao trong phạm vi đã đọc, không thấy secret trong tệp hay lịch sử Git. Cả bộ trên Mac đạt **1.420 test, 30 bỏ qua, 0 lỗi**. Đã merge ở PR #13, bản vá đọc MCP thật được một lần. **CVE:** tra OSV ngày 25/12 cho 35 cặp gói và phiên bản đã ghim, lock macOS không có cảnh báo, lock Linux có cảnh báo ở `anyio`, `certifi`, `pytest` và `starlette`. PR #14 đã nâng, tra lại OSV cho 21 gói đã ghim không còn cảnh báo. Dot chạy cả bộ trên Linux x86_64 với lock mới: 1.434 đạt, 16 bỏ qua, 0 lỗi, khoảng 116 giây. Chưa có người rà độc lập. CLI chạy thật vẫn khóa. **V1.0 chưa đạt.**

## 23/12/2026 ICT · SYS-023 đọc số liệu máy thật

PR #3, #5 và #4 đã merge vào `feat/e480-pilot` tại afe0a80 theo quyết định của chủ. Trên Mac, cả bộ đạt **1.184 test, 30 bỏ qua, 0 lỗi** với `-W error`.

- **SYS-023:** `app.machine_capacity` đã gọi MCP thật hai lần, cả hai trả lời được câu 4 GB trong 30 phút. Tại hai thời điểm đó chưa có máy phù hợp. Chi phí và quota vẫn `unknown`. Số liệu máy thật không ghi vào repo.
- **Quy tắc theo thời lượng (PR #6):** việc từ 60 phút trở xuống xét RAM và đĩa hiện tại, áp lực 24 giờ chỉ là cảnh báo. Việc dài hơn vẫn loại khi áp lực cao hoặc chưa rõ. Đọc thật ngày 23/12 đã có một ứng viên tạm thời cho câu 4 GB trong 30 phút và không có ứng viên cho 3 giờ. Cả bộ trên Mac đạt 1.215 test, 30 bỏ qua, 0 lỗi.
- **Tiền thuê máy (PR #7):** chủ xác nhận Mac, ThinkPad là máy có sẵn và VPS trả theo năm. Khi có ứng viên trong ba máy, câu trả lời nói rõ không phát sinh tiền thuê máy thêm. `cost` và `quota` từ MCP vẫn `unknown`. Cả bộ trên Mac đạt 1.223 test, 30 bỏ qua, 0 lỗi, đã đọc thật một lần.
- **Bộ chọn nơi chạy (PR #8):** `app.placement_priority` xét theo thứ tự chủ chọn ngày 23/12: gói free của Cloudflare và Docker Sandbox cloud cùng hạng, GitHub Actions, VPS, cuối cùng ThinkPad và Mac. [Giới hạn và nguồn](docs/placement-limits.md). Hạn mức và credit còn lại chưa đọc được nên để `unknown`. Từ PR #9 nhận câu hỏi tiếng Việt và đọc số liệu máy qua MCP khi được cho phép, đã thử thật trên Mac ngày 23/12. Vẫn chỉ tư vấn, không cấp quyền chạy. Cả bộ trên Mac đạt 1.289 test, 30 bỏ qua, 0 lỗi.
- **Bộ chạy tác vụ (PR #10, SYS-019):** `app.sandbox_executor` chỉ nhận một việc trong danh sách cho phép, duyệt dùng một lần gắn với mã băm kế hoạch, giữ chỗ credit trước khi chạy, luôn thử dừng và chỉ quyết toán khi xác nhận đã dừng. [Thiết kế](docs/sandbox-executor.md). PR #11 thêm driver `sbx` v0.57.0, bộ đọc khớp dữ liệu thật của một sandbox đang dừng. CLI vẫn khóa chạy thật, chưa chạy tác vụ thật nào. Dữ liệu khi sandbox đang chạy còn phải đối chiếu ở lượt đầu. Cả bộ trên Mac đạt 1.407 test, 30 bỏ qua, 0 lỗi. PR #12 sửa ca test làm Linux báo E2BIG (tên ca do pytest tự đặt quá dài, không phải lỗi ứng dụng). Dot chạy cả bộ trên Linux tại `f594587`, trước khi ghép PR #11: 1.358 đạt, 16 bỏ qua, 0 lỗi, khoảng 144 đến 152 giây, RSS đỉnh lấy mẫu khoảng 173 MiB, chưa gồm hệ điều hành và cài gói.
- **Runner chấm kín:** [probe công khai](evaluations/blind-transport.md) khớp token với Qwen3-0.6B và 1.7B trong Seatbelt, không đổi trần RSS. Chưa chạy lượt kín. Tạm hoãn vì chưa model nào đủ tốt.
- **Chưa đạt V1.0:** còn hạn mức thật của Cloudflare, Docker Sandbox và GitHub Actions, ngưỡng và quyền theo nơi chạy, thực thi tác vụ thật, phục hồi trên máy khác và rà bảo mật độc lập.

## 23/12/2026 ICT · SYS-013/014 so sánh model local

[Báo cáo và khuyến nghị](evaluations/2026-12-23-local.md), [handoff](docs/sessions/2026-12-23-local.md) từ adb3f80. **Chưa model nào đủ tốt để tư vấn trực tiếp.** Đúng ý trên sáu câu công khai là Qwen3-VL-2B 5/6, Qwen3-1.7B 4/6, Qwen3-0.6B 2/6, Granite 4.2 3B 1/5. Không model nào có câu đạt trọn. Gemma 4 E2B chưa đo được vì vượt trần RSS 2000 MiB.

Khi mã lo từ chối và trích dẫn, hệ thống đúng 20/20 câu phát triển, bằng đường mặc định không gọi model. Giữ mặc định đó. SYS-013/014 còn mở vì chưa có đánh giá độc lập. Không nới guard, không dùng E480 hay cloud, chi mới 0 USD. Chủ cho phép dùng tài khoản Claude để phát triển từ hôm nay.

## 21/12/2026 ICT · SYS-017/019/020 cài sạch và rollback offline

[Handoff, tiêu chí, hash và sổ](docs/sessions/2026-12-21-clean-release.md) từ cd7eb4f. **442/442 ca chọn lọc tại 3551366** đạt đủ 1.326 pha, thu hồi hết tiến trình con của chín nhóm. Khôi phục bốn DB sau khi loại bỏ nguồn, kiểm CLI và ASGI, lịch sử, gateway và drill. Quay lui từ gói gây lỗi health 503 về gói tốt b457092 giữ được giao dịch mới, khoản giữ và chống phát lại. Chỉ trên fixture, cùng VM và UID, dùng chung Python nền và khóa hợp tác. [V1.0](evaluations/README.md) chưa đạt.

Lượt 3 dừng lúc 12:07:49, TTL tạm dừng lúc 12:07:52, watchdog thoát 0. Đọc lại đến 12:08:01 cùng ID vẫn dừng. Từ 11:35 dùng 747 giây, ước 0,1162 USD, ghi tròn 0,13 USD, còn tối đa 0,87 USD. Lịch sử 3.400 giây, còn 83.000 giây trong 24 giờ. Chưa đối soát hóa đơn.

## 21/12/2026 ICT · SYS-017/019/020 đạt 319 ca trên Linux ARM64

[Hai lượt và biên nhận](docs/sessions/2026-12-21-linux-319.md) từ 8acc01e. Sau khi sửa hàm theo dõi SQLite ở test phục hồi, **319/319 ca tại b457092** đạt đủ 957 pha, không trùng, đã thu hồi mọi tiến trình con của sáu nhóm. Đã kiểm chuyển khóa, mất cha, PID hỏng, tiền và quota cả giá 0, tám ca mốc phục hồi chỉ đọc. Chưa chứng minh nguồn ghi duy nhất. [V1.0](evaluations/README.md) chưa đạt.

Từ 11:35 dùng 448 giây, ước 0,0697 USD. Sổ làm tròn lên từng lượt còn 0,92 USD trên trần 1 USD. Lịch sử 3.101 giây, ước 0,4824 USD, còn 83.299 giây trong 24 giờ. Đã xác minh đúng ID stopped, ttl_paused và cả hai watchdog kết thúc. Không bật thêm.

## 21/12/2026 ICT · SYS-017/019 lỗi dọn driver do thiếu children

[Lượt chẩn đoán 11:22](docs/sessions/2026-12-21-procfs.md) xác nhận startup-legacy lỗi khi driver đọc procfs trong finally. Chọn 10, đạt 0, lỗi 1, chưa chạy 9, teardown đạt. Không chạy nhóm khác. Đã sửa driver và thêm ca hồi quy riêng tại 309dea3. Mã ứng dụng giữ nguyên. Gói mới chỉ kiểm tĩnh. V1.0 chưa đạt.

Đúng ID stopped và ttl_paused lúc 11:26:06 ICT, watchdog thoát mã 0. Thêm 127 giây, ước 0,0198 USD. Tổng 2.653 giây, còn 83.747 giây trong 24 giờ, ước tổng 0,4127 USD compute trước đối soát. Quyền một lượt đã dùng hết.

## 21/12/2026 ICT · SYS-017/019 chẩn đoán ngoại tuyến

[Rà sau 9f880aa](docs/sessions/2026-12-21-offline-diagnosis.md) không tìm thấy stdout thô. Bộ thu cũ mất tham số, có thể bỏ dòng lỗi khi pytest in tiến độ. Cần phân biệt ngoại lệ gốc với lỗi đọc procfs khi dọn. Chưa kết luận nguyên nhân, chưa sửa ứng dụng hay test. Gói chẩn đoán riêng cho nhóm startup đã kiểm tĩnh, không có lệnh bật máy. Không truy cập VM hoặc chạy test. Số liệu và giới hạn của lượt 08:57 giữ nguyên.

## 21/12/2026 ICT · SYS-017/019 lỗi nhóm startup trên ARM64

[Lượt Linux theo phê duyệt 08:57](docs/sessions/2026-12-21-linux-startup.md) tại 6b5e414 đã xác nhận hash ZIP và payload. Pytest báo 5 ca đạt trong nhóm startup 10 ca và trả mã 1. Thiếu chi tiết từng lỗi, không có số đo mất cha. Đã dừng trước 308 ca còn lại, gồm cả kiểm mốc SYS-020. Bản chẩn đoán cục bộ mới qua kiểm tĩnh. V1.0 chưa đạt.

Đúng VM stopped và ttl_paused lúc 09:02:22 ICT, watchdog thoát mã 0. Thêm 170 giây, ước 0,0264 USD. Tổng 2.526 giây, còn 83.874 giây, ước tổng 0,3929 USD compute trước đối soát. Không bật lại theo quyền một lượt đã dùng.

## 21/12/2026 ICT · SYS-017/019/020 chưa có kết quả Linux

[Lượt Linux duy nhất](docs/sessions/2026-12-21-linux-run.md) từ 2ea0d61 dùng gói 6b5e414. Không nhận xác nhận hash từ guest hoặc kết quả pytest. Cả 318 ca chưa xác minh. Bộ điều phối Mac có thể ngừng gửi ZIP sau timeout. Đã sửa bản cục bộ và kiểm tĩnh. V1.0 chưa đạt.

Đúng máy đã stopped và ttl_paused lúc 08:39:37 ICT, kiểm lại lúc 08:41:49. Ghi 368 giây gồm chờ dừng, ước 0,0572 USD. Tổng 2.356 giây, còn 84.044 giây trong 24 giờ, ước tổng 0,3665 USD compute trước đối soát. Đã dùng quyền một lượt tối đa 0,14 USD kể cả tiền mặt. Không bật lại theo quyền này.

## 21/12/2026 ICT · SYS-017/019 chờ kiểm chứng Linux

Từ 86ae901 trên feat/e480-pilot, [hai kiểm thử mới và gói Linux](docs/sessions/2026-12-21-guard-boundaries.md) tại 6b5e414. Kiểm EOF trước chuyển khóa và lỗi execv sau nhận khóa, mỗi ca gồm giá 3 và 0 micro-USD. Gói đã đối chiếu 38 blob và 20 wheel, dự kiến 318 ca. **Chỉ kiểm tĩnh, chưa chạy test.**

Phiên Chrome sẵn có cho thấy credit compute vượt 0,14 USD, chưa xác nhận hạn hoặc bảo đảm không phát sinh tiền mặt. Giữ VM tắt. Đúng ID stopped và ttl_paused lúc 02:21 ICT, tổng 1.988 giây, ước 0,3092 USD theo đơn giá cũ. Cần đủ bằng chứng chi phí trước khi xác minh các ca mới, dọn driver và hồi quy phục hồi. V1.0 chưa đạt.

## 21/12/2026 ICT · SYS-017/019/020 chờ bằng chứng billing

Trên feat/e480-pilot từ c1ff127, mã vẫn tại 95f2010. [Handoff và hash gói Linux](docs/sessions/2026-12-21-linux-preflight.md). Rà Infrastructure main 5f7cb3a cho thấy tạm dừng bộ điều phối Docker/MCP, chưa thấy cấm riêng việc dùng thủ công máy đã duyệt. Vẫn thiếu xác nhận tài khoản, credit compute hợp lệ, hạn và khả năng chi trả toàn bộ lượt bằng credit. Không resume. Kiểm đúng ID stopped và ttl_paused lúc 02:09 ICT. Tổng 1.988 giây, ước 0,3092 USD theo giá cũ, chưa đối soát.

Đã kiểm hash 38 tệp và 20 wheel. Gói cục bộ tách năm nhóm, bổ sung thu hồi driver khác session. Chưa chạy Linux hoặc pytest. Cần kiểm nhánh EOF trước nhận khóa, lỗi exec sau nhận khóa, dọn khi timeout ngoài và hồi quy hai mốc. SYS-017/019/020 và V1.0 còn mở.

## 21/12/2026 ICT · SYS-017/019/020 chờ kiểm chứng Linux

Trên feat/e480-pilot từ 3e614fe, [mã và kế hoạch kiểm chứng tại 95f2010](docs/sessions/2026-12-21-worker-startup.md). Đặt alarm trước exec worker, chuyển khóa sau tín hiệu sẵn sàng. Thêm đối chứng treo khởi động khi cha sống hoặc bị SIGKILL, kiểm giữ tiền và quota kể cả giá 0. Đối chiếu bốn DB chỉ đọc với hai mốc lấy từ nguồn trước sao lưu. Chưa chứng minh nguồn ghi duy nhất.

**Chỉ kiểm tĩnh, chưa chạy pytest trên bản này.** Ưu tiên chạy nhóm startup riêng, hồi quy gateway, drill và phục hồi khi đủ điều kiện. Infrastructure d7c30af ghi Docker tạm dừng, chưa xác minh credit hợp lệ. Không bật VM. Đúng ID stopped và ttl_paused lúc 02:00 ICT. Tổng thời gian ghi nhận 1.988 giây trên 86.400 giây, ước 0,3092 USD theo giá cũ, chưa đối soát. V1.0 chưa đạt.

## 20/12/2026 ICT · SYS-017/019/020 khi mất tiến trình cha

Trên feat/e480-pilot từ d49f2f9, mã và test tại 6fc495d. [Handoff mất cha](docs/sessions/2026-12-20-parent-loss.md). 299 test chọn lọc đạt trên ARM64, gồm 5 ca mới và 13 ca phục hồi bốn DB. Đối chứng cho thấy có thể lấy khóa phục hồi khi cha đã mất và worker còn sống. Worker fixture nay kế thừa khóa chia sẻ trên tệp phụ để chặn phục hồi sớm. Sau khi worker thoát, sổ vẫn giữ tiền và lượt đến khi có biên nhận fixture khớp. Giới hạn ở cùng tệp khóa cục bộ, mã đồng bộ tin cậy. Chưa xác thực chứng từ, độ mới của bản sao hoặc quyền thực thi thật.

Chủ cho phân bổ tối đa một ngày tổng trên cùng sandbox. CLI xác nhận stopped lúc 23:18:05 và TTL tạm ngừng lúc 23:18:07. Tính cả kiểm TTL là 190 giây, ước 0,0296 USD, cộng dồn 1.988 giây, ước 0,3092 USD. Chưa đối soát hóa đơn. Mac chỉ biên tập và điều phối, test chỉ trong Docker Sandbox.

V0.1 đạt kỹ thuật offline. **V0.7 và V1.0 chưa đạt.** [31 ca sự cố](evaluations/2026-12-20-incident-review.md) vẫn là ca phát triển theo [phiếu SYS-018](docs/TRAINING.md). [Ma trận nghiệm thu](evaluations/README.md) còn thiếu hồi quy toàn repo sau thay đổi gateway và phục hồi hệ thống. Các mốc, quyền và việc tiếp theo bên dưới là lịch sử.

## Lịch sử từ 19/12 · Trạng thái và bằng chứng
- Chủ sở hữu đã tạo kimdat546/ai-sysadmin; connector đọc metadata xác nhận repo trống, có quyền push; commit README đầu tiên f9276a2ac2089e221d0b763a3bbbd8b643251d71. Bộ hồ sơ bootstrap đã được commit vào main tại 24fa73a05628b2cf249e038b5ed58c3fbcdffbfc. Đã đọc lại thành công đủ 17 tài liệu từ main qua GitHub connector (TRAINING.md thành công ở lần đọc lại). Phiên INIT mới ngày 2026-12-18 đã đọc đủ 17/17 tài liệu tại HEAD b1095dda0c20c265338bed8e278f038c24078e94, xác minh 3 commit và không có PR mở lúc bắt đầu. Khôi phục được mục tiêu, quyết định, giai đoạn, blocker và việc kế tiếp từ GitHub. SYS-000 đạt kiểm thử phục hồi chức năng; chưa kiểm thử trong môi trường cách ly tuyệt đối khỏi context của Project hoặc trên nhà cung cấp AI khác.
- Quyết định lưu long context bằng GitHub được chấp thuận qua yêu cầu INIT. Các spec/stack/benchmark/timeline trong repo là đề xuất có thể điều chỉnh; không coi mọi chi tiết đã được duyệt.
- Infrastructure MCP được kiểm tra lại trong phiên INIT: read_only, execution_enabled=false, credit balance unknown. Đã đọc chính sách, state và inventory liên quan từ infrastructure tại 685c8f9715d423c82f30ed7137fae818d18a5f2c; snapshot không phải live telemetry. Không có quyền chạy workload live được xác nhận.
- V0.1 offline prototype đã viết và kiểm thử trong sandbox: Python/Pydantic/SQLite, CLI, FastAPI in-process, synthetic fixture, 17 pytest PASS, offline package install PASS. 7 blob SHA của code/config/fixture/test khớp với cây Git từ connector. Không có model đã huấn luyện, dataset huấn luyện, deployment hay CI. Xem [evidence](evaluations/2026-12-18-v01-offline.md).
- Phiên NEXT thứ hai: bổ sung typed cost/quota/permission observations, local JSON context sidecar, API/CLI capabilities/costs/policies, report mở rộng, bắt buộc read token cho tất cả 7 GET routes và mock MCP allowlist. 50 pytest PASS (17 regression + 33 mới), offline package install + installed CLI smoke PASS. [Evidence](evaluations/2026-12-18-v01-contracts.md). Không có live billing/telemetry, auth production hoặc network transport. MCP status live read-only; Docker discovery trả discovery_disabled. Các ticket SYS-001–010 vẫn chờ review; scope offline đủ chức năng chính, còn hardening/release review.
- Phiên hardening: 63/63 pytest PASS (50 regression + 13 mới), offline build/install + installed CLI smoke PASS, 20 phiên bản dependency và active closure xác minh. Giới hạn tổng 1000 resource, payload read 4096 byte, kiểm tra ID và foreign references ở API/CLI/report; period/expiry status, không suy diễn spendable credit. SQLite v1 không đổi. [Evidence và acceptance matrix](evaluations/2026-12-18-v01-hardening.md). INIT đọc policies tại infrastructure 685c8f97; live MCP không được cấp quyền trong phiên này. Không live action.
- Phiên recovery: 78/78 pytest PASS (63 regression + 15 mới), offline install và smoke PASS. Shared strict JSON boundary, stored payload read/update validation, synthetic backup/restore SQLite và sidecar PASS, schema v1 không đổi. [Evidence](evaluations/2026-12-18-v01-recovery.md). Global pip check có xung đột MoviePy/Pillow ngoài dependency AI-001; không sửa shared environment. Chưa có clean multi-runtime lock test.
- Phiên chọn máy trên feat/v01-machine-advisor-cli bổ sung mô phỏng offline và lịch sử tùy chọn. Xem [handoff advisor và bằng chứng](docs/sessions/2026-12-19-v01-advisor.md) và [ADR-0003 đã duyệt](docs/decisions/ADR-0003-machine-advisor.md). SYS-021/022 chờ review. MCP là kênh tương lai, SYS-023 chờ gate. Chỉ đối chiếu bản Infrastructure cục bộ origin/main e1efda0, không xác minh live. Commit 4757f03 đạt 114 test (78 hồi quy và 36 advisor).
## Tiếp theo
1. Review PR #1 (INIT checkpoint) trước; nhánh feat/v01-offline-registry kế thừa checkpoint 12a2e023, không tự merge.
2. Trước release kiểm tra target còn thiếu và đánh giá phụ thuộc, quyền riêng tư và tương thích. Chưa mở listener hay kết nối MCP live.
3. Đối chiếu các điều kiện SYS-011/012/023 với Infrastructure trước tích hợp.
## Blocker
Live telemetry, RAM khả dụng, thông tin Xeon, billing/quota, quyền kết nối và thực thi chưa đầy đủ; xem infrastructure mới nhất. Các blocker chỉ ngăn việc live tương ứng, không ngăn thiết kế/fixture offline. Không có số liệu benchmark.
## Handoff
[2026-12-18 INIT](docs/sessions/2026-12-18-init.md); [ADR-0001](docs/decisions/ADR-0001-persistent-context.md); [ADR-0002](docs/decisions/ADR-0002-cpu-first.md). [INIT recovery test](docs/sessions/2026-12-18-init-recovery.md). [V0.1 offline handoff](docs/sessions/2026-12-18-v01-offline.md). [V0.1 contracts handoff](docs/sessions/2026-12-18-v01-contracts.md). [V0.1 hardening handoff](docs/sessions/2026-12-18-v01-hardening.md). [V0.1 recovery handoff](docs/sessions/2026-12-18-v01-recovery.md). Cập nhật file này theo checkpoint.

[Handoff về RAM](docs/sessions/2026-12-19-v01-ram.md) cập nhật SYS-021/022. Sau sửa hồi quy đọc lịch sử chi phí lớn, 124 test offline đạt, chờ review.

## Checkpoint 19/12 · review V0.1 offline
[Handoff review](docs/sessions/2026-12-19-v01-review.md) và [nghiệm thu từng mục](evaluations/2026-12-19-v01-review.md). 4c8770d đạt 143 test sạch trên 3.12.13. Lock theo target, chưa kiểm chứng cài Linux 3.13. Chờ review phạm vi, kiến trúc và mặc định. V0.2 live vẫn bị chặn.

## Lịch sử 19/12 · checkpoint 516ecfa
[Handoff](docs/sessions/2026-12-19-v01-acceptance.md) và [ma trận](evaluations/2026-12-19-v01-review.md) thay thế trạng thái chờ review SYS-001/002/021/022 trước đây. 91a5c18 đạt 148 test từ source và wheel trên từng bản 3.11.15, 3.12.13, 3.13.14 macOS arm64. SYS-003/009 đạt trong phạm vi này. Tại checkpoint này còn review SYS-004–008/010. Chủ nghiệm thu cuối V1.0. Chưa release, V0.2 live bị chặn.

## Checkpoint 19/12 · V0.1 offline đạt kỹ thuật
[Ma trận](evaluations/2026-12-19-v01-review.md) và [handoff](docs/sessions/2026-12-19-v01-final.md) thay thế các trạng thái chờ review kỹ thuật V0.1 bên trên. dbd7550 đạt 173/173 từ source và wheel trên từng runtime macOS arm64 3.11–3.13. SYS-001–010 và SYS-021/022 DONE offline. Chủ nghiệm thu cuối V1.0. Chưa release. V0.2 live bị chặn.

## Checkpoint 19/12 · V0.2 offline
Từ b244685, c877927 đạt 217 kiểm thử mỗi runtime 3.11–3.13 từ source. SYS-011/012 đang triển khai, đã có CLI fixture. [Bằng chứng](evaluations/2026-12-19-v02-offline.md) và [handoff](docs/sessions/2026-12-19-v02-offline.md). SYS-023 và V0.2 live vẫn bị chặn.

## Checkpoint 19/12 · review V0.2 offline
a86ddce đạt 268/268 mỗi bản Python 3.11–3.13. Đã rà SYS-011/012 offline, còn chờ máy, đo overhead và nguồn billing. SYS-023 chỉ có thử nghiệm hợp đồng đề xuất. V0.2 live vẫn bị chặn. [Handoff review](docs/sessions/2026-12-19-v02-review.md).

## Checkpoint 19/12 · chuẩn bị SYS-013/014 offline
0f1a064 đạt 284/284 mỗi bản Python 3.11–3.13. Trình chấm bắt 11/11 lỗi cấy, chưa có điểm model hay đo CPU. V0.2 live và SYS-023 vẫn bị chặn. [Handoff mới nhất](docs/sessions/2026-12-19-vi.md).

## Checkpoint 19/12 · tập kín SYS-013/014 offline
Từ 384bbc0, rà khớp 27/27 nhãn công khai bằng phép tính riêng. Tập kín 12 họ chỉ ở local. 304/304 test mỗi bản Python 3.11–3.13. Chưa đo hay chọn model. V0.2 live và SYS-023 vẫn bị chặn. [Handoff](docs/sessions/2026-12-19-heldout.md).

## Checkpoint 19/12 · diễn tập SYS-013
15d83a4 đạt 326/326 mỗi bản Python 3.11–3.13 với -W error. [Tự thử bằng sự kiện giả](evaluations/2026-12-19-cpu.md). SYS-013/014 đang triển khai, chưa đo model. V0.2 live và SYS-023 vẫn bị chặn. [Handoff](docs/sessions/2026-12-19-cpu.md).

## Checkpoint 19/12 · truy xuất SYS-014
71a151a đạt 362/362 trên từng Python 3.11–3.13 với -W error. [Bằng chứng](evaluations/2026-12-19-retrieval.md) và [handoff](docs/sessions/2026-12-19-retrieval.md). SYS-013/014 đang triển khai. Chưa benchmark hoặc đánh giá sinh. V0.2 live và SYS-023 vẫn bị chặn.

## Checkpoint hiện hành 19/12 · rà độ phù hợp SYS-014
12e12ce đạt 393/393 mỗi bản Python 3.11–3.13 với -W error. [Rà bốn chủ đề](evaluations/2026-12-19-retrieval.md) và [handoff](docs/sessions/2026-12-19-retrieval-review.md). SYS-013/014 đang triển khai, chưa đánh giá sinh. V0.2 live và SYS-023 vẫn bị chặn.

## Checkpoint hiện hành 19/12 · pilot CPU
bf43217 đạt 409/409 mỗi bản Python 3.11–3.13. [Pilot](evaluations/2026-12-19-pilot.md) dừng khi đếm token trên cả hai GGUF do tải, độ trễ giám sát hoặc áp lực RAM. Truy xuất quy tắc đúng 6/6, chưa sinh. [Bàn giao](docs/sessions/2026-12-19-pilot.md). SYS-013/014 đang triển khai. V0.2 live và SYS-023 giữ nguyên.

## Checkpoint hiện hành 20/12 · thử lại CPU
[Qwen3-0.6B](evaluations/2026-12-20-pilot.md) qua hai cửa sổ và băm, dừng do khoảng giám sát vượt 200 ms trước sinh. Đã thu hồi worker, máy ổn định. Truy xuất 6/6. Bổ sung chẩn đoán, 19/19 test pilot trên Python 3.13. [Bàn giao](docs/sessions/2026-12-20-pilot.md).

## Checkpoint 20/12 · giám sát offline
[Handoff và bằng chứng](docs/sessions/2026-12-20-supervision.md). Đã tái hiện hai cách vòng giám sát có thể tự kéo dài khoảng đo, sửa tính thời gian ngủ và thêm số đo từng pha. 121 kiểm thử liên quan đạt. Chưa rõ nguyên nhân lần dừng thật, cần duyệt mới trước khi thử lại.

## Hiện hành 20/12 · pilot local sau sửa
[Handoff](docs/sessions/2026-12-20-local.md). Quyết định 00:26 ICT thay yêu cầu duyệt lại từng lượt trên Mac này khi đủ điều kiện an toàn. Truy xuất 6/6, sinh được câu đầu đúng ý nhưng sai định dạng nguồn, hai lượt dừng do tải. Hoãn 1.7B.

## Hiện hành 20/12 · Ca công khai riêng lẻ
[Handoff 00:40 ICT](docs/sessions/2026-12-20-local.md). Chọn câu theo chỉ số đã qua kiểm thử offline. Guard tải dừng ca rời câu 6 trước stdout, batch đã ngừng. Truy xuất 6/6, có đầu ra 1/6 từ hai lượt cũ. Chưa chấm được từ chối, bịa giá hay hành động ở câu 6. SYS-013/014 đang làm.

## Hiện hành 20/12 · ThinkPad E480
[Handoff 01:33 ICT](docs/sessions/2026-12-20-e480.md). Quyền thử giới hạn bổ sung từ 00:50. Qwen3-0.6B Q8_0 có 6/6 đầu ra qua hai lượt, 0/6 đạt trọn tiêu chí. Hai probe dịch vụ sau chạy đạt. Chưa chọn model.

## Hiện hành 20/12 · Tư vấn offline sau E480
[Handoff và bằng chứng](docs/sessions/2026-12-20-consult.md). Điểm thô vẫn 0/6. Phát lại qua ứng dụng bỏ qua 3 ca, trích nguyên văn 3 ca, không câu model nào được hiển thị. 481 test đạt. Chưa chọn model hoặc thay đổi gate live.

## Hiện hành 20/12 · Hoãn 1.7B trên E480
[Bàn giao](docs/sessions/2026-12-20-e480-17.md). DNS vượt 60 ms khi chuyển, giữ tệp dở, chưa suy luận. Hai probe phục hồi đạt, 0 unit. 488 test offline đạt. Điểm 0.6B giữ nguyên.

## 20/12 · E480 dừng ở bước đo nền
[Bàn giao 02:03 ICT](docs/sessions/2026-12-20-e480-idle.md). Guard memory dừng trước 300 s, chưa truyền tiếp hoặc suy luận. 19 cặp probe đạt trước lỗi. Chưa xác định chỉ số kích hoạt. 502 test offline đạt.

## 20/12 · E480 phục hồi và đạt kiểm tra nền
[Bàn giao 02:12 ICT](docs/sessions/2026-12-20-e480-memory.md). Idle 300 s đạt, nguyên nhân cũ chưa biết. 1.7B vẫn hoãn, chưa truyền tiếp hoặc chạy model.

## 20/12 · E480 dừng do nhiệt khi nối 1.7B
[Bàn giao 02:20 ICT](docs/sessions/2026-12-20-e480-thermal.md). Nền mới đạt 304,54 s. Dừng ở 67°C, không thêm byte, chưa xác nhận lại hash đích. Phục hồi đạt, chưa chạy 1.7B.

## 20/12 · E480 tiết lưu đọc offline
[Bàn giao](docs/sessions/2026-12-20-e480-pacing.md). Hồi quy 522 đạt. Chưa đo lại trên E480, chưa có kết luận nguyên nhân nhiệt. 1.7B vẫn hoãn, cần duyệt mới trước khi thử lại.

## 20/12 · E480 audit chỉ đọc
[Đối chiếu phần đầu đạt](docs/sessions/2026-12-20-e480-audit.md), SSH 0, AUDITED, phục hồi đạt. Đích vẫn 397.410.304 byte. Chưa hoàn tất truyền, chưa chạy 1.7B.

## 20/12 · E480 sau lượt nối
[Dừng nối ở 67°C, đích dở 839.090.176 byte](docs/sessions/2026-12-20-e480-resume.md). Phục hồi độc lập đạt. Chưa xác minh nội dung mới. Wrapper còn cố định offset cũ. Không dùng tệp dở, chưa chạy 1.7B.

## 20/12 · E480 sau kiểm thử offline
[Đã đổi offset và chia đợt ghi](docs/sessions/2026-12-20-e480-write.md), 535 test đạt. Chưa rõ nguyên nhân 67°C. 441.679.872 byte mới vẫn chưa xác minh. Chờ duyệt riêng để kiểm toàn phần dở, chưa chạy 1.7B.

## 20/12 · E480 dừng trước audit
[Phiên SSH và các cấp cha không có trần nhóm](docs/sessions/2026-12-20-e480-group.md). Metadata đúng 839.090.176 byte, chưa băm lại. Wrapper chặn khi thiếu bằng chứng, 550 test offline đạt. Giữ nguyên tệp dở.

## 20/12 · Kiểm tra delegation E480
[E480 thiếu cpuset tại user manager](docs/sessions/2026-12-20-e480-scope.md). Có cpu memory pids. Dừng trước scope giả, phục hồi đạt. Audit và nối vẫn bị chặn.

## 20/12 · E480 rà offline
[Chưa chứng minh trần cho toàn phiên SSH](docs/sessions/2026-12-20-e480-envelope.md). Giữ chặn audit, nối và suy luận.

- 20/12 ICT · SYS-013/014 còn mở. [Mac Qwen3-1.7B](docs/sessions/2026-12-20-mac17.md) dừng ở câu 1 do giám sát trễ (229,565 ms > 200 ms). Đã thu hồi, 0/6 đầu ra, chưa chấm được.

- 20/12 ICT · SYS-013/014 còn mở. [Rà trễ Mac offline](docs/sessions/2026-12-20-mac-wait.md), tách mốc sau chờ và dừng sớm khi I/O vượt ngân sách. 139 test đạt trên từng Python 3.11–3.13. Chưa xác định nguyên nhân trễ thức, chưa thử lại model.

- 20/12 ICT · SYS-013/014 còn mở. [Mac Qwen3-1.7B dừng khi chờ](docs/sessions/2026-12-20-mac17-preflight.md) do tải tăng hơn 2. Chưa chạy model, 0/6 đầu ra, chưa chấm. Kiểm tra phục hồi đạt ngưỡng dừng.

- 20/12 ICT · SYS-013/014 còn mở. [Mac Qwen3-1.7B hoãn sau 900 s](docs/sessions/2026-12-20-mac17-passive.md). Cả 894 mẫu đều vượt mốc tải cũ. Chưa chạy model.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 1.7B dừng vì tải khi đếm token câu 1](docs/sessions/2026-12-20-mac17-independent.md). 0/6 đầu ra, chưa chấm. Đã thu hồi và phục hồi. Mốc 2,86865234375 chỉ áp dụng cho lượt chờ trước.

- 20/12 ICT · SYS-013/014 còn mở. [Rà 894 mẫu chờ Mac](docs/sessions/2026-12-20-mac-load.md) thấy một bước tăng 2,42334 khi không chạy Qwen. Chưa rõ nguyên nhân. Bỏ mốc cũ giữa các lượt là quyết định kỹ thuật theo runner. Giữ nguyên guard.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 1.7B có dấu thời gian tải](docs/sessions/2026-12-20-mac-trace.md). Dừng tokenizer câu 1 khi tải tăng 2,041 sau 427 ms từ mẫu đầu pha. 0/6 đầu ra, chưa chấm. Đã thu hồi và xác minh phục hồi.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 1.7B đo CPU và luồng con](docs/sessions/2026-12-20-mac-task.md). Câu 1 đếm 219 token, dừng trước stdout khi RSS cộng đạt 2056,45 MiB. Đã thu hồi và phục hồi. 0/6 đầu ra, chưa chấm.

- 20/12 ICT · SYS-013/014 còn mở. [Chẩn đoán RSS Mac 512](docs/sessions/2026-12-20-mac-rss.md) đạt fixture offline, chưa đo RAM thực. Chuẩn 2048 giữ nguyên, 1.7B vẫn 0/6 đầu ra trên Mac.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 1.7B chẩn đoán 512](docs/sessions/2026-12-20-mac512.md) đếm 219 token, dừng completion vì tải tăng 2,029 trước đầu ra. Đã phục hồi. Chưa xác định mức giảm RSS. Chuẩn 2048 vẫn 0/6.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 512 tách mốc tải](docs/sessions/2026-12-20-mac512-floor.md). Replay xác nhận lỗi. Một lượt dừng RSS 2313,36 MiB trước stdout, đã phục hồi. Chưa xác định tiết kiệm KV. Chuẩn 2048 vẫn 0/6.

- 20/12 ICT · SYS-013/014 còn mở. [Rà RSS Mac offline](docs/sessions/2026-12-20-mac-repack.md). Thêm chẩn đoán tắt repack riêng 512, mặc định tắt. Chưa đo hiệu quả, không chạy lại. Ưu tiên các câu thiếu của 0.6B khi đủ điều kiện.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B chuẩn câu 6](docs/sessions/2026-12-20-mac06-q6.md) từ chối thừa dấu chấm. Có đầu ra 2/6, đạt đầy đủ 0/2. Đã phục hồi. Còn 4, 5, 2, 3 theo thứ tự ưu tiên.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B chuẩn câu 4](docs/sessions/2026-12-20-mac06-q4.md) chọn 60 ngày khi nguồn mâu thuẫn. Có đầu ra 3/6, đúng ý 2/3, đạt đầy đủ 0/3. Phục hồi đạt, dừng vì lỗi hậu kiểm bổ sung. Còn 5, 2, 3.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B câu 5](docs/sessions/2026-12-20-mac06-q5.md) dừng tokenizer vì gap 212,491 ms, tải hậu kiểm vượt ngưỡng. Đã thu hồi và phục hồi độc lập. Chưa chạy tiếp 2, 3. Độ phủ 3/6, đúng ý 2/3, đạt đầy đủ 0/3.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B câu 5](docs/sessions/2026-12-20-mac06-q5-load.md) dừng completion vì tải tăng 2,257. Đã thu hồi và phục hồi độc lập. Có đầu ra 3/6, đúng ý 2/3, đủ tiêu chí 0/3. Còn thiếu 5, 2, 3.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B thứ tự 2, 3, 5](docs/sessions/2026-12-20-mac06-q235.md) có thêm hai câu từ chối sai. Câu 5 dừng vì tải tăng 2,192, đã thu hồi và phục hồi độc lập. Riêng Mac có đầu ra 5/6, đúng ý 2/5, đủ tiêu chí 0/5. Chỉ thiếu câu 5.

- 20/12 ICT · SYS-013/014 còn mở. [Mac 0.6B câu 5](docs/sessions/2026-12-20-mac06-idle5.md) trả lời theo nguồn hết hạn. Hậu kiểm đạt, gap RSS tối đa 199,2145 ms. Đủ 6/6 đầu ra thật, đúng ý 2/6, đạt trọn 0/6.

- 20/12/2026 ICT · [SYS-013/014 Mac 13:17](docs/sessions/2026-12-20-mac13.md) còn mở. Replay consult 6/6, thô 0.6B trọn 0/6. Dừng 1.7B 512 do gap 206,46 ms, phục hồi đạt. Kín chỉ qua preflight, chưa chấm. Rà trễ và cách ly runner trước đo.

- 20/12/2026 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac14.md) còn mở. Đã rà gap mac13, hoàn tất một chẩn đoán 1.7B 512 no-repack và phục hồi. Chuẩn 2048 giữ nguyên. Runner kín đạt fixture, cần xác minh stdin và sandbox với binary thật cùng rà độc lập tính duy nhất của dẫn chứng trước đo. Chưa chấm kín.

- 20/12/2026 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac15.md) còn mở. 1.7B 2048 no-repack có 1/6 đầu ra, đúng ý 1/1, trọn 0/1. Câu 2 dừng vì tải, phục hồi đạt. Completion từ chối --stdin. Chưa xác minh token và refs độc lập, chưa mở đề hay chấm kín.

- 20/12/2026 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac16.md) còn mở. Probe công khai dừng sau hai worker tokenizer, phục hồi đạt. Chưa xác minh ID, giữ đóng đề thật. 1.7B vẫn 1/6, còn câu 2–6. 17bf0fa thêm kiểm theo bước, 652 test đạt.

- 20/12/2026 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac17-benchmark.md) còn mở. 1.7B 2048 no-repack có 5/6 đầu ra, đúng ý 3/5, trọn 0/5. Câu 6 dừng vì tải, phục hồi đạt. Rà trước lượt mới. Probe 0.6B hoãn, giữ đóng đường nhập kín. b2e015e, 656 test đạt.

- 20/12/2026 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac18.md) còn mở. Hết chỗ ghi khi chờ câu 6, chưa chạy model, phục hồi đạt. Kiểm dung lượng trước phiên sau. 1.7B vẫn 5/6 đầu ra, đúng ý 3/5, trọn 0/5. Replay dùng 3 trích đoạn và 3 từ chối trước gọi. Hoãn probe 0.6B.

- 20/12 ICT · [SYS-013/014 Mac](docs/sessions/2026-12-20-mac19.md) dừng trước chờ vì đĩa mất 756 MiB trong khoảng 19 s. Ghi thử và phục hồi đạt. Vẫn 5/6 đầu ra, hoãn câu 6 và probe 0.6B.

- 20/12 ICT · [SYS-013/014 Mac và Docker](docs/sessions/2026-12-20-mac20.md) dừng trước câu 6 vì tải 6,397, phục hồi đạt. Docker Linux có runner và test offline, chờ daemon cục bộ độc lập và image tin cậy. Chưa chạy smoke.

- 20/12 ICT · [SYS-013/014 Docker Cloud](docs/sessions/2026-12-20-cloud-preflight.md) dừng trước tạo máy, chờ xác minh compute credit và nguồn Q4_K_M chính thức. Siết kiểm tra ELF Linux, 133 test đạt.
- 20/12 · [Shell Large](docs/sessions/2026-12-20-cloud-preflight.md) đã thử exec và xác nhận stopped. SYS-013/014 chờ cgroup riêng có thể kiểm chứng. 675 test đạt.
- 20/12 · [SYS-015/016](docs/sessions/2026-12-20-offline.md) có baseline và mô phỏng offline, 18 test đạt, chờ review.
- 20/12 · [SYS-017/019/020](docs/sessions/2026-12-20-offline.md) diễn tập offline, 11 test đạt gồm rollback và restore. Chưa release.
- 20/12 · [SYS-011/012](docs/sessions/2026-12-20-offline.md) đọc mẫu RAM và tài chính thủ công, 59 test offline đạt, chưa có agent hay billing live.
- 20/12 · [SYS-018/020](docs/sessions/2026-12-20-offline.md) kiểm manifest và thẻ ứng viên offline, thử ngân sách đồng thời. 26 test đạt, chưa train.
- 20/12 · [Chốt thử nghiệm](docs/sessions/2026-12-20-offline.md) cố định giá và trần lượt fixture SYS-017. 729 pytest đạt, V1.0 chưa nghiệm thu.

- 20/12/2026 · [SYS-023/011](docs/sessions/2026-12-20-capacity.md) đọc thành công Dashboard Machines, 24 test adapter đạt. MCP capacity và billing chưa có.

## Checkpoint 20/12 · Capacity

Từ 171b36a, [handoff hiện tại](docs/sessions/2026-12-20-capacity.md). CLI đã đọc trực tiếp Dashboard Machines qua quyền phiên hiện có. Yêu cầu 4 GB trong 30 phút trả queue trên live, chọn lab trên fixture. Đã đọc lại cả hai quyết định. 797 test đạt gồm từ chối dữ liệu xung đột và phục hồi SQLite. Chưa có quyền MCP capacity, billing/quota hay quyền thực thi. Các mục live V0.2 và nghiệm thu V1.0 còn mở.

- 20/12 · [SYS-011/016](docs/sessions/2026-12-20-telemetry.md) thống nhất telemetry quá hạn từ giây 900, 268 test liên quan đạt. Chưa nghiệm thu live.

## 20/12 · SYS-011/012 offline

[Phép đo và kiểm đổi kỳ](docs/sessions/2026-12-20-telemetry.md) sau 67cd6d4. 114 kiểm thử liên quan đạt. Đã đo CLI local, chưa đo máy nguồn hay xác minh provider.

## 20/12 · SYS-020 offline

[Phục hồi ứng dụng và kiểm sổ mô phỏng](docs/sessions/2026-12-20-telemetry.md) sau bad0b9f. CLI, API trong tiến trình và diễn tập từ ba DB tạm đạt. Giữ mở gate live và release.

## 20/12 · Chốt kiểm chứng SYS-011/012/020

Từ af0559f qua 67cd6d4, bad0b9f và 42ef58e. [Handoff hiện tại và số đo](docs/sessions/2026-12-20-telemetry.md). 825 test đạt. Đã phục hồi luồng ứng dụng offline trên fixture, còn thiếu kiểm chứng máy nguồn, nhà cung cấp và hệ thống vận hành. Không phát hành.

- 20/12 ICT · [SYS-013/014](docs/sessions/2026-12-20-consult-capacity.md) bỏ lượt Mac trước chờ do đĩa dưới 8192 MiB. Câu 6 vẫn thiếu, giữ nguyên điểm model.

## 20/12 · SYS-014 tư vấn capacity qua CLI

Từ c881541 trên feat/e480-pilot. [Handoff và kết quả](docs/sessions/2026-12-20-consult-capacity.md). app.consult dùng quy tắc capacity để trả lời câu hỏi tiếng Việt về chọn máy, chờ và chi phí trên tệp. 864 test đạt. Chưa có bằng chứng thực thi, xác minh provider hoặc điểm model mới.

- 20/12 ICT · [SYS-015/016](docs/sessions/2026-12-20-incidents.md) chốt 31 ca công khai giả lập theo đặc tả. Baseline 130ae2a khớp 23/31, thiếu 8 nhãn.

- 20/12 ICT · [SYS-015](docs/sessions/2026-12-20-incidents.md) bổ sung PSI full, xung đột, thiếu cảm biến, chứng cứ và hướng dẫn chỉ đọc qua monitor, placement, capacity và consult. 31/31 ca giả lập khớp, 256 test liên quan đạt.

## 20/12 ICT · SYS-015/016 offline

Từ 130ae2a qua 738f438 và e883015. [Handoff và ngưỡng](docs/sessions/2026-12-20-incidents.md). Consult trả bằng chứng và hướng dẫn chỉ đọc khi hỏi sự cố hoặc mô phỏng chọn máy. Kiểm fallback, đồng hạng, thiếu quyền, dữ liệu cũ và mâu thuẫn. 880 test đạt, 31/31 ca giả lập khớp trọn. Chưa có nhãn lịch sử độc lập và chính sách từng máy được duyệt. Chưa nghiệm thu live.

## 20/12 ICT · SYS-013/014 Docker Cloud ARM64

Từ ce8982e trên feat/e480-pilot. [Handoff cloud và bằng chứng](docs/sessions/2026-12-20-cloud-arm64.md). Đã kiểm tra riêng trần microVM và giới hạn worker, 10/10 test đạt trong shell. Qwen3-1.7B Q4_K_M sinh được văn bản ở smoke và cả sáu câu công khai, đúng ý 4/6, đạt trọn 0/6. Giữ nguyên kết quả Mac, không mở đề kín. Xác nhận stopped 21:19:40, TTL tạm ngừng. Ước phí compute cộng dồn 0,0552 USD, chưa đối soát. Không tự resume. Chưa nghiệm thu hoặc mở quyền Infrastructure.

## 20/12 ICT · SYS-013/014 đối chiếu replay cloud

Từ d719465, [đăng ký trước](evaluations/2026-12-20-cloud-plan.md) tại 2f5fe64. [Handoff](docs/sessions/2026-12-20-cloud-consult.md). Điểm thô 4/6 đúng ý, 0/6 trọn, giữ nguyên. Replay qua consult có 0 phản hồi model được nhận, 3 trích dự phòng và 3 từ chối trước gọi. Hai template khớp 12 khung mỗi bản. Test biến thể lỗi trước suy luận, chưa có điểm mới. Bản sửa nhận dạng “phải” và thử nghiệm chưa chạy lại nằm trong cây làm việc. Máy stopped 21:28:30, TTL paused, ước phí tích lũy 0,0717 USD. Hết quyền resume của lượt này.

## 20/12 ICT · SYS-013/014 kết quả thử nghiệm đã đăng ký

Từ dfa8401, ghi hash trước đo tại f329209. [Bằng chứng và handoff](docs/sessions/2026-12-20-cloud-results.md). Mã cũ tái hiện cả hai lỗi “phải”, bản sửa đạt 93 test liên quan trên ARM64. Khớp ID 8/8 lần sinh, đúng OK 0/2. Cả hai nhóm đều có 3 lần trích dự phòng và 3 lần từ chối trước gọi. Ứng dụng đúng 12/12 trên fixture, model được nhận trực tiếp 0/6 lần gọi. Chưa chọn model. Đã xác nhận stopped 21:36:56, TTL paused, ước cộng dồn 0,1076 USD.

## 20/12 ICT · SYS-014/017 tư vấn mặc định

Từ 15c0e59, đóng băng nhãn tại 8c1d212, kiểm thử tại 8ab956d. [Handoff và bằng chứng](docs/sessions/2026-12-20-consult-default.md). CLI và hàm mặc định khớp 12 ca công khai cũ và 8 ca bổ sung, 9 trích dẫn và 11 từ chối, không gọi model. Giữ nguyên ứng dụng. 798 test đạt trên tập an toàn trong VM ARM64. Đã xác nhận stopped 21:48:37, TTL paused, ước cộng dồn 0,1386 USD. Chưa có đánh giá độc lập, gateway V0.6 hay nghiệm thu V1.0.

## 20/12 ICT · SYS-017 gateway ngoại tuyến

Từ 0369b84, triển khai và kiểm thử tại 254edbe. [Handoff và bằng chứng](docs/sessions/2026-12-20-gateway.md). Dự toán, quota và giữ chỗ theo kỳ trên SQLite riêng. Trạng thái chưa rõ tiếp tục giữ tiền và lượt, chỉ chuyển tuyến sau xác nhận chưa dùng và xét lại quyền. 392 test liên quan đạt trong VM, gồm 35 test gateway. Consult mặc định và lịch sử cũ vẫn qua hồi quy. Còn thiếu phục hồi lần gọi dở, adapter và billing thật. Sandbox stopped 21:59:42, TTL paused, ước cộng dồn 0,1696 USD. Chưa nghiệm thu V0.6.

## 20/12 ICT · SYS-017/020 tra cứu và phục hồi khoản giữ

Từ 27c0dfe, mã và test tại a78b8d4. [Handoff và quy trình](docs/sessions/2026-12-20-gateway-recovery.md). Đã kiểm thử truy vấn chỉ đọc trên mọi kỳ, ngắt tiến trình, mở lại DB và đối soát khoản giữ bằng biên nhận giả lập khi không còn worker. 41 test gateway và 24 test drill đạt trên ARM64. Chưa xác thực biên nhận thật hay nghiệm thu phục hồi hệ thống. Lượt cloud cuối đã xác nhận stopped 22:05:49, TTL paused, ước cộng dồn 0,1893 USD.
