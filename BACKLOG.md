# Backlog — cập nhật theo checkpoint
DONE ở V0.1 chỉ ghi nhận nghiệm thu kỹ thuật offline theo ủy quyền ngày 19/12. Chủ nghiệm thu cuối V1.0. Các gate live giữ nguyên.
| ID | Việc | Acceptance | State |
|---|---|---|---|
| SYS-000 | Bootstrap context + INIT test | Tài liệu tồn tại trên main; chat mới phục hồi trạng thái; [evidence](docs/sessions/2026-12-18-init-recovery.md) | DONE (functional test; checkpoint pending review/merge) |
| SYS-001 | Product spec | Review kỹ thuật scope, MVP, non-goals theo ủy quyền | DONE — Phạm vi V0.1, MVP V0.3 và non-goals đạt review kỹ thuật ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-002 | Architecture spec | ADR/contract, threat model, ownership | DONE — Đạt trong ranh giới offline, ADR-0002 vẫn là đề xuất ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-003 | Python scaffold | local install, CLI health, pytest | DONE — Build, cài wheel và CLI health trên ba runtime macOS ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-004 | Resource schema | strict validation, source/time, null unknown | DONE — UTC, đơn vị, null và thiếu trường ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-005 | Inventory importer | fixtures, idempotent upsert, reject invalid | DONE — Nhập lặp và rollback toàn lô ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-006 | SQLite registry | migrations, persistence, read query | DONE — Schema v1 và phục hồi cùng context ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-007 | REST/CLI read-only | list/detail/capability/cost/health; errors, auth boundary | DONE — Bảy GET có token và CLI đọc ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-008 | Existing MCP adapter | mock + read-only contract, no new transport unless justified | DONE — Mock chỉ đọc, chưa tích hợp live ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-009 | Tests | schema, stale, permission, unknown, regression; recorded result | DONE — 173 test mỗi runtime macOS 3.11–3.13 từ source và wheel ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-010 | Status report | sanitized report with source and timestamp | DONE — Nguồn, thời điểm và privacy trên fixture sạch ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-011 | Local collector & heartbeat | measured overhead; approved host; stale/offline | IN PROGRESS — [Đã đo bộ đọc local và nối pulse vào monitor](docs/sessions/2026-12-20-telemetry.md), chờ duyệt máy, đo trên nguồn, xác nhận retention và sự kiện kết nối |
| SYS-012 | Cost tracker & dashboard | manual snapshots + authorized providers; quota units | IN PROGRESS — [Kiểm đổi kỳ và reset trên fixture](docs/sessions/2026-12-20-telemetry.md), chờ giá, billing, quota có quyền và độ đầy đủ |
| SYS-013 | V0.3 CPU model benchmark | peak RSS, latency, quality; no disruption | IN PROGRESS — [so sánh bốn model có đầu ra trên Mac, chưa model nào đủ tốt để tư vấn trực tiếp](evaluations/2026-12-23-local.md), [Chuẩn bị đề kín](evaluations/2026-12-19-heldout.md), [đã tự thử công cụ đo](evaluations/2026-12-19-cpu.md), [0.6B dừng do trễ giám sát](evaluations/2026-12-20-pilot.md), [0.6B có đầu ra 1/6, ca rời câu 6 dừng vì tải trước stdout](evaluations/2026-12-20-local.md), [E480 6/6 đầu ra, 0/6 đạt trọn tiêu chí](evaluations/2026-12-20-e480.md), [1.7B hoãn khi chuyển do timeout DNS](evaluations/2026-12-20-e480-17.md), [lượt sau dừng ở nền do guard bộ nhớ](docs/sessions/2026-12-20-e480-idle.md), [phục hồi và idle 300 s đạt, 1.7B vẫn hoãn](docs/sessions/2026-12-20-e480-memory.md), [dừng nối ở 67°C, phục hồi đạt, chưa chạy 1.7B](docs/sessions/2026-12-20-e480-thermal.md), [tiết lưu đọc đạt offline, chờ duyệt trước thử lại](docs/sessions/2026-12-20-e480-pacing.md), [audit phần đầu đạt, truyền vẫn dở](docs/sessions/2026-12-20-e480-audit.md), [Dừng nối ở 67°C, đích dở 839.090.176 byte](docs/sessions/2026-12-20-e480-resume.md), [chia đợt ghi đạt offline, chờ duyệt kiểm toàn phần dở](docs/sessions/2026-12-20-e480-write.md), [audit bị chặn do thiếu giới hạn nhóm](docs/sessions/2026-12-20-e480-group.md), [E480 thiếu cpuset tại user manager](docs/sessions/2026-12-20-e480-scope.md) |
| SYS-014 | Advisor & RAG | grounded Vietnamese, constrained tools, abstain | IN PROGRESS — [so sánh bốn model có đầu ra trên Mac, chưa model nào đủ tốt để tư vấn trực tiếp](evaluations/2026-12-23-local.md), [Đã rà 27 nhãn và thử trình chấm kín](evaluations/2026-12-19-heldout.md), [đã rà ý định và từ chối trên bốn chủ đề fixture](evaluations/2026-12-19-retrieval.md), [6/6 truy xuất, chưa chấm sinh](evaluations/2026-12-20-pilot.md), [0.6B có đầu ra 1/6, ca rời câu 6 dừng vì tải trước stdout](evaluations/2026-12-20-local.md), [E480 6/6 đầu ra, 0/6 đạt trọn tiêu chí](evaluations/2026-12-20-e480.md), [phát lại offline và kiểm tra câu trích](docs/sessions/2026-12-20-consult.md), [1.7B hoãn khi chuyển do timeout DNS](evaluations/2026-12-20-e480-17.md), [lượt sau dừng ở nền do guard bộ nhớ](docs/sessions/2026-12-20-e480-idle.md), [phục hồi và idle 300 s đạt, 1.7B vẫn hoãn](docs/sessions/2026-12-20-e480-memory.md), [dừng nối ở 67°C, phục hồi đạt, chưa chạy 1.7B](docs/sessions/2026-12-20-e480-thermal.md), [tiết lưu đọc đạt offline, chờ duyệt trước thử lại](docs/sessions/2026-12-20-e480-pacing.md), [audit phần đầu đạt, truyền vẫn dở](docs/sessions/2026-12-20-e480-audit.md), [Dừng nối ở 67°C, đích dở 839.090.176 byte](docs/sessions/2026-12-20-e480-resume.md), [chia đợt ghi đạt offline, chờ duyệt kiểm toàn phần dở](docs/sessions/2026-12-20-e480-write.md), [audit bị chặn do thiếu giới hạn nhóm](docs/sessions/2026-12-20-e480-group.md), [E480 thiếu cpuset tại user manager](docs/sessions/2026-12-20-e480-scope.md) |
| SYS-015 | Incident engine | rule baseline and labeled fixture metrics | IN PROGRESS — [31/31 ca giả lập trong hồi quy](docs/sessions/2026-12-20-incidents.md), [đã rà nguồn và điều kiện từng ca](evaluations/2026-12-20-incident-review.md). Chờ ngưỡng theo máy và nhãn lịch sử độc lập |
| SYS-016 | Scheduler | dry-run placement and deny tests | IN PROGRESS — [Dry-run đã kiểm chọn lại, đồng hạng, queue và dữ liệu hết hạn](docs/sessions/2026-12-20-incidents.md), chờ chính sách và chứng cứ được duyệt từng máy |
| SYS-017 | Gateway | provider adapter and budget tests | IN PROGRESS — [Giữ chỗ](docs/sessions/2026-12-20-gateway.md), [đối soát sau crash](docs/sessions/2026-12-20-gateway-recovery.md) và [phục hồi chỉ đọc](docs/sessions/2026-12-20-gateway-restore.md) trên fixture. Đã [thu hồi worker mô phỏng treo](docs/sessions/2026-12-20-adapter-watchdog.md). Đã [chặn phục hồi sớm khi cha mất](docs/sessions/2026-12-20-parent-loss.md). Đã kiểm [khởi động và giữ tiền, quota ở cả giá 0](docs/sessions/2026-12-21-linux-319.md). Còn thiếu xác thực chứng từ, đo và đối soát sử dụng qua adapter được phép |
| SYS-018 | Dataset & training | rights, splits, verified labels, registry | IN PROGRESS — [Phiếu rà dữ liệu](docs/TRAINING.md). Mới kiểm metadata giả. Chờ quyền, nhãn và tập độc lập được xác minh trước train, sau đó so baseline và kiểm bản quay lui |
| SYS-019 | Controlled executor | approval, allowlist, TTL, idempotence, audit | IN PROGRESS — [Diễn tập](app/drill.py) đối chiếu audit và biên nhận giả lập. [Watchdog](docs/sessions/2026-12-20-adapter-watchdog.md) giới hạn worker gateway cố định. Đã kiểm thu hồi khi mất cha trong driver Linux riêng. Đã kiểm [chuyển khóa sau alarm, EOF, E2BIG và PID hỏng](docs/sessions/2026-12-21-linux-319.md). [Rà bảo mật](docs/sessions/2026-12-25-security-review.md) driver `sbx` chưa nối, còn điều kiện phải duyệt trước khi chạy thật. Thiếu xác thực, cách ly và kiểm soát tác vụ thật |
| SYS-020 | V1.0 release | E2E, restore/rollback, docs and owner signoff | IN PROGRESS — [Bốn DB tạm](docs/sessions/2026-12-20-four-db-restore.md) đã phục hồi cùng mã và fixture, gateway chỉ đọc. Đã kiểm bản sao khi worker mồ côi còn giữ khóa ở nguồn. Đạt [tám ca đối chiếu mốc fixture chỉ đọc](docs/sessions/2026-12-21-linux-319.md). [E2E, phục hồi cài sạch và rollback](docs/sessions/2026-12-21-clean-release.md) đã kiểm trên bản sao fixture cùng VM. [Rà bảo mật offline ngày 25/12](docs/sessions/2026-12-25-security-review.md) đã vá bảy lỗi mức thấp, còn tra CVE và rà độc lập. Cần chứng cứ độc lập về giao dịch, kiểm soát nguồn ghi liên máy, phục hồi trên máy mới, E2E tác vụ được cấp quyền, review và chủ duyệt |
| SYS-021 | Resource Matching và Simulation Mode | CLI tiếng Việt giải thích RAM, thời lượng, quyền, nguồn, độ mới và phí phát sinh, từ chối khi thiếu bằng chứng | DONE — Đạt với mặc định mô phỏng, loại khi thiếu tiền tệ ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-022 | Decision History | SQLite riêng, ghi tùy chọn cả khi không chọn được máy, xem chỉ đọc | DONE — Ghi riêng, đọc tương thích và kiểm tra thứ hạng với tập máy đủ điều kiện ([ma trận](evaluations/2026-12-19-v01-review.md)) |
| SYS-023 | Tích hợp MCP của Infrastructure | Xác minh schema, nguồn, freshness và quyền đọc trước tích hợp | DONE — Đọc thật `get_machine_capacity` v1 từ Mac ngày 23/12/2026, kiểm schema, tuổi số đo và quyền chỉ đọc ([client](app/capacity_mcp.py), [đề xuất ban đầu](docs/SYS-023.md)). Chi phí và quota vẫn `unknown`, theo dõi ở SYS-012 |
Mỗi ticket triển khai live phải ghi rõ prerequisite từ infrastructure. Có thể làm offline trước. Khi thêm scope tạo ID mới, không tái sử dụng ID.

## Lịch sử theo lượt

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-clean-release.md) đạt 442 ca tại 3551366. Quay lui gói sau lỗi 503, giữ nguyên dữ liệu sau giao dịch mới. Các gate live và chủ nghiệm thu vẫn mở.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-linux-319.md) đạt 319 ca chọn lọc trên cùng mã b457092. Còn các điều kiện ngoài fixture và nghiệm thu V1.0.

- 21/12 ICT · [SYS-017/019](docs/sessions/2026-12-21-procfs.md) đã xác định lỗi đọc children khi dọn driver. Cần kiểm Linux bản 309dea3, gồm ca PID hỏng riêng ngoài 10 ca startup. Chưa xác minh chín ca sau.

- 21/12 ICT · [SYS-017/019](docs/sessions/2026-12-21-offline-diagnosis.md) đã rà ngoại tuyến bộ thu và đường dọn khi mất cha. Chưa xác định ca lỗi. Cần đối chiếu từng pha với traceback đã lọc và khả năng đọc procfs trong lượt kiểm chứng được phép sau này.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-linux-startup.md) đã xác nhận truyền gói, 5 ca đạt trong nhóm 10 ca startup, pytest mã 1. Cần báo cáo từng tham số. Chưa chạy 308 ca còn lại. VM đã dừng, quyền 08:57 đã dùng.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-linux-run.md) chưa có kết quả cho 318 ca. Lỗi truyền ZIP trong bộ điều phối đã sửa cục bộ, chỉ kiểm tĩnh. Đúng VM đã dừng và TTL đã tạm dừng. Cần quyền mới trước bất kỳ lượt tiếp theo.

- 21/12 ICT · [SYS-017/019](docs/sessions/2026-12-21-guard-boundaries.md) đã thêm hai kiểm thử EOF và execv ở hai mức giá. Chờ xác minh hạn credit và điều kiện không chi tiền mặt để chạy gói 318 ca và kiểm dọn driver.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-linux-preflight.md) có gói Linux đã kiểm hash, chưa đủ chứng cứ credit để bật máy. Khi đủ điều kiện, kiểm thu hồi driver khác session, bổ sung đối chứng EOF và lỗi exec, chạy hồi quy gateway, drill và bốn DB.

Các việc tiếp theo bên dưới phản ánh thời điểm từng lượt. Xem [handoff hiện hành](docs/sessions/2026-12-21-linux-319.md) trước khi tiếp tục.

SYS-013/014 vẫn chờ [bằng chứng giới hạn cả SSH từ đầu](docs/sessions/2026-12-20-e480-envelope.md).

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

- 20/12 · [SYS-011/016](docs/sessions/2026-12-20-telemetry.md) thống nhất telemetry quá hạn từ giây 900, 268 test liên quan đạt. Chưa nghiệm thu live.

- 20/12 · [Kiểm cuối SYS-011/012/020](docs/sessions/2026-12-20-telemetry.md) 825 test đạt. Chờ các gate máy nguồn, quyền billing, phục hồi hệ thống và nghiệm thu.

- 20/12 ICT · [SYS-013/014](docs/sessions/2026-12-20-consult-capacity.md) bỏ lượt Mac trước chờ do đĩa dưới 8192 MiB. Câu 6 vẫn thiếu, giữ nguyên điểm model.
- 20/12 ICT · [SYS-014](docs/sessions/2026-12-20-consult-capacity.md) đã kiểm CLI tiếng Việt trên capacity offline, gồm nguồn, quyền, giá, quota và từ chối. Còn thiếu đánh giá ngôn ngữ độc lập và benchmark SYS-013.

- 20/12 ICT · [SYS-015/016](docs/sessions/2026-12-20-incidents.md) chốt 31 ca công khai giả lập theo đặc tả. Baseline 130ae2a khớp 23/31, thiếu 8 nhãn.

- 20/12 ICT · [SYS-013/014 Cloud ARM64](docs/sessions/2026-12-20-cloud-arm64.md) có 6/6 đầu ra công khai, 4/6 đúng ý, 0/6 trọn. Cần kiểm lại cách ép trích dẫn và từ chối khi mâu thuẫn hoặc quá hạn bằng quy tắc. Giữ riêng kết quả Mac. Chưa chọn model, chưa duyệt chạy thêm.

- 20/12 ICT · [SYS-013/014 replay cloud](docs/sessions/2026-12-20-cloud-consult.md) còn mở. Kiểm chứng bản sửa “phải”, chạy lại test lỗi, đối chiếu ID tokenizer với completion và thử cấu hình đăng ký trước khi có quyền mới. Không đổi điểm thô, không tự bật máy.

- 20/12 ICT · [SYS-013/014 thử nghiệm cloud](docs/sessions/2026-12-20-cloud-results.md) đã kiểm chứng sửa “phải”, token và callback. Còn mở. Chưa chứng minh lợi ích của model cho trích nguyên văn. Giữ đường quy tắc và ưu tiên đánh giá độc lập trước khi chọn model.

- 20/12 ICT · [SYS-014/017 tư vấn mặc định](docs/sessions/2026-12-20-consult-default.md) đã kiểm tra 20 ca phát triển và CLI thật, giữ đường trích dẫn không gọi model. Còn mở. V0.6 cần tách registry model, API, subscription và kiểm soát quota, giá, đo sử dụng, chống tính trùng và chuyển tuyến đủ quyền. Chưa có adapter thật.
