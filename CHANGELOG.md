# Changelog
## 2026-12-18 — Sprint 0 / bootstrap
- Owner tạo repo và yêu cầu INIT, lưu long context suốt vòng đời.
- Commit README đầu tiên; chuẩn bị bộ tài liệu memory, state, roadmap, backlog, product/architecture, ADR, training/evaluation, operations và session handoff.
- Chưa chạy ứng dụng, CI, model training, workload hoặc deployment. Không thay đổi infrastructure. Xác minh tài liệu trên main và thử INIT mới là bước nghiệm thu bootstrap.

## 2026-12-18 — INIT recovery checkpoint
- Đọc 17/17 tài liệu từ main tại b1095dda; xác minh lịch sử 3 commit và 0 PR mở lúc bắt đầu.
- SYS-000: phục hồi chức năng thành công từ GitHub; chưa kiểm thử môi trường cách ly tuyệt đối hoặc cross-provider.
- Đối chiếu infrastructure và MCP read-only; execution disabled, credit unknown. Không thay đổi hạ tầng, không chạy ứng dụng/CI/model hay phát sinh workload.
- Bước tiếp: review/merge checkpoint, SYS-001/002 owner review phạm vi và kiến trúc V0.1 offline.

## 2026-12-18 — V0.1 offline development slice
- Prototype 0.1.0.dev0: strict resource schema, transactional SQLite v1 import, CLI, four in-process GET routes, synthetic fixture and JSON report.
- Sandbox: 17 pytest PASS, package install offline PASS, CLI import twice + health/report PASS; Git blob SHA match for all seven code/config/fixture/test files.
- Proposed 24h freshness, stale effective status unknown, no execution and unknown billing stays null. No private inventory, live connector integration, CI, deployment or model training.
- Stacked feature PR depends on PR #1; owner review and remaining V0.1 cost/policy/capability/MCP contracts pending.

## 2026-12-18 — V0.1 contracts / access boundary
- Added strict financial and permission observations from optional bounded read-only JSON sidecar; no mixed currency/unit aggregation, unknown remains null, UTC source/freshness.
- Added capabilities/costs/policies GET and CLI, expanded report. Explicit read token required on every GET route; deny missing/wrong/duplicate authorization headers.
- Added mock-only Infrastructure MCP status adapter; only get_system_status with empty object allowed, strict response, never grants execution. Real status read verified; discovery disabled.
- 50 pytest PASS, offline build/install and installed CLI report smoke PASS. No live deployment, external compute or CI.
- Same PR #2, review pending. Scope/architecture not approved merely by prototype; hardening next.

## 2026-12-18 — V0.1 hardening
- Bounded total registry rows and read payload; atomic over-limit rollback, ID checks, reference validation at CLI/API/report.
- Added half-open period status and credit expiry status; never infer spendable credit or verified billing.
- 63 pytest PASS (50 regression + 13 new), offline package install and smoke PASS, 20 observed pinned versions and dependency closure verified. Added acceptance matrix and handoff.
- SQLite schema v1 unchanged; no live MCP access granted, no paid compute, CI or deployment. Review/release and compatibility/restore work pending.

## 2026-12-18 — V0.1 recovery and JSON boundary
- Shared strict JSON parser across resource/context/mock MCP and stored payload validation for reads/updates.
- 78 pytest PASS (63 regression + 15 new), synthetic backup/restore and offline install/smoke PASS. SQLite v1 unchanged.
- Clean multi-runtime dependency lock and security/owner review pending; unrelated global pip check conflict recorded. No paid workload, CI or deployment.

## 2026-12-19 — V0.1 chọn máy offline
- Thêm CLI tiếng Việt, đầu ra JSON, fixture tổng hợp và kiểm thử chọn máy theo RAM, thời lượng, quyền, độ mới và chi phí. Mô phỏng có thể ghi lịch sử vào SQLite riêng.
- Ghi ADR-0003 và cập nhật kế hoạch tích hợp MCP của Infrastructure. Benchmark local vẫn ở V0.3. Chưa release.

## 2026-12-19 — Đơn vị RAM

CLI phân biệt GB và GiB, giữ tương thích cờ cũ và hiển thị đầu vào đã lưu trong lịch sử SQLite.

Sửa lỗi xem lịch sử khi ước tính chi phí vượt 20 chữ số. SQLite chỉ trích xuất job để kiểm tra bằng strict_json.

## 2026-12-19 — Review V0.1 offline
- Tách DB lịch sử khỏi registry, từ chối tóm tắt sai, bảo toàn job GB/GiB và ước tính lớn. Hạn chế lộ tham số lỗi advisor.
- Lock runtime và test theo nền tảng, dùng HTTPX ASGITransport. [143 test đạt trên 3.12.13 và giới hạn](evaluations/2026-12-19-v01-review.md). Chưa release.

## 2026-12-19 — Nghiệm thu kỹ thuật offline
- Loại máy thiếu tiền tệ fixed_sunk, từ chối thứ hạng lịch sử mâu thuẫn, đóng kết nối SQLite trong test trên 3.13. Không đổi schema.
- [Build và 148 test mỗi runtime macOS 3.11–3.13](evaluations/2026-12-19-v01-review.md) từ source và wheel. Chưa release.

## 2026-12-19 — Hoàn tất kỹ thuật V0.1 offline
- dbd7550 siết UTC registry và context, xác minh schema SQLite v1 trong giao dịch và ẩn đầu vào lỗi API/CLI. Thêm 25 ca hồi quy.
- [173/173 mỗi lượt trên macOS arm64 3.11–3.13 từ source và wheel](evaluations/2026-12-19-v01-review.md). Đạt SYS-004–008/010 offline. Chưa release hoặc cho phép V0.2 live.

## 2026-12-19 — V0.2 offline
- Thêm CLI báo cáo tiếng Việt cho heartbeat, chi phí và hạn mức tổng hợp. Tái sử dụng hợp đồng V0.1, giữ nguyên registry và SQLite. [44 ca mới và 173 ca hồi quy](evaluations/2026-12-19-v02-offline.md).

## 2026-12-19 — Review V0.2 offline
- Siết nguồn máy, định danh phí và phạm vi quota/credit trong fixture monitor. Thêm [đặc tả và mô phỏng MCP](docs/SYS-023.md) trong test. Không đổi allowlist. [Bằng chứng](evaluations/2026-12-19-v02-offline.md).

## 2026-12-19 — Chuẩn bị SYS-013/014 offline
- Thêm [ca tiếng Việt, trình chấm và quy trình đo CPU](evaluations/2026-12-19-vi.md). Cập nhật nguồn SYS-023. Giữ nguyên gate live.

## 2026-12-19 — Rà vi v1 và chuẩn bị đề kín
- Thêm trình chấm offline, test độc lập với dữ liệu kín và [bằng chứng tổng hợp](evaluations/2026-12-19-heldout.md). Sửa nguồn đối chiếu GitHub SYS-023, phân biệt ứng viên mới và mốc tham chiếu CPU.

## 2026-12-19 — Diễn tập SYS-013
- Thêm [công cụ đo mô phỏng và kiểm thử](evaluations/2026-12-19-cpu.md) cho lượt lạnh, ấm, nạp, làm nóng, thống kê độ trễ, RSS và dừng theo ngân sách giả.

## 2026-12-19 — Truy xuất SYS-014
- Thêm CLI tiếng Việt, năm đoạn giả lập công khai và [kiểm thử nguồn, độ mới, xung đột, giới hạn token giả](evaluations/2026-12-19-retrieval.md).

## 2026-12-19 — Rà truy xuất SYS-014
- Hỗ trợ câu hỏi tương đương về nội dung bàn giao có hoặc không dấu. Giới hạn mẫu theo từng chủ đề và thêm [31 ca hồi quy](evaluations/2026-12-19-retrieval.md).

## 2026-12-19 — Pilot CPU công khai
- Thêm runner CLI macOS, kiểm tra SHA-256 và ngân sách token, giám sát và thu hồi worker. [Năm lượt dừng trước sinh](evaluations/2026-12-19-pilot.md). Chưa đánh giá được chất lượng model.

## 2026-12-20 — Pilot CPU
- [Thử lại 0.6B](evaluations/2026-12-20-pilot.md) dừng trước sinh. Thêm số đo phân biệt trễ lúc khởi động, giữa các vòng và trong bước lấy mẫu, giữ nguyên ngưỡng.

## 2026-12-20 — Giám sát pilot offline
- [Kiểm thử worker giả](docs/sessions/2026-12-20-supervision.md). Tính ngân sách ngủ sát lúc gọi, tránh sleep(0), tách số đo từng pha và kiểm tra lần đọc cuối. Giữ nhịp 100 ms và ngưỡng 200 ms.

## 2026-12-20 — Pilot local sau sửa
- Ghi quyền tự thử lại có điều kiện và [hai lượt Qwen3-0.6B](evaluations/2026-12-20-local.md). Khớp 219 token câu đầu. Cả hai dừng ở câu hai khi tải tăng hơn 2.

## 2026-12-20 — Chọn từng câu pilot
- Thêm `--question` và đếm câu riêng biệt có đầu ra từ log cũ và mới. 131 kiểm thử liên quan đạt. [Ca rời câu 6](evaluations/2026-12-20-local.md) dừng vì tải, độ phủ vẫn 1/6.

## 2026-12-20 — SYS-013/014 ThinkPad
- Thêm runner Linux systemd user, kiểm thử guard, manifest CPU và [kết quả sáu câu công khai](evaluations/2026-12-20-e480.md). Ghi quyền giới hạn bổ sung. Không deploy.

## 2026-12-20 · SYS-014
- Thêm CLI tư vấn chỉ đọc dùng chung retrieval, tách phản hồi thô khỏi câu hiển thị và kiểm tra nguyên văn kèm mã. [Phát lại E480 và ca mô phỏng độc lập](docs/sessions/2026-12-20-consult.md). Giữ nguyên benchmark gốc.

## 2026-12-20 · SYS-013/014
- Rà biến thể tiếng Việt và giới hạn nguyên văn. Tách đường chạy 1.7B, kiểm tra tệp dở và tín hiệu worker giả. [Hoãn trước suy luận do timeout DNS](evaluations/2026-12-20-e480-17.md).
- Thêm wrapper nối tệp có kiểm tra SSH và thời gian probe. [Dừng ở bước đo nền do guard bộ nhớ](docs/sessions/2026-12-20-e480-idle.md), chưa ghi thêm dữ liệu.
- Tách bộ đếm swap và ghi điều kiện dừng. [E480 phục hồi và qua một cửa sổ idle 300 s](evaluations/2026-12-20-e480-memory.md). 45 kiểm thử E480 đạt.
- [Lượt nối E480 dừng ở 67°C](docs/sessions/2026-12-20-e480-thermal.md). Tệp không tăng kích thước. Đã xác minh phục hồi, chưa có kết quả 1.7B.
- [Tiết lưu băm đích E480](evaluations/2026-12-20-e480-pacing.md), thêm đối chiếu chỉ đọc và tách bằng chứng theo giai đoạn khỏi xác nhận giao dịch. 522 kiểm thử offline đạt.
- [Audit E480 chỉ đọc](docs/sessions/2026-12-20-e480-audit.md) khớp SHA-256 phần đầu với Mac, đỉnh quan sát khi đọc 50°C. Đã kiểm tra thu hồi và phục hồi.
- [Dừng nối ở 67°C, đích dở 839.090.176 byte](docs/sessions/2026-12-20-e480-resume.md). Đã kiểm tra nhả khóa, thu hồi và phục hồi. 56 test E480 offline đạt.
- [E480 chia đợt ghi và kiểm lại nguồn sau READY](docs/sessions/2026-12-20-e480-write.md). 535 test offline đạt, chưa đo hiệu quả nhiệt.
- [Chặn audit và nối E480 khi thiếu giới hạn nhóm](docs/sessions/2026-12-20-e480-group.md). Kiểm tra SSH chỉ đọc, chưa băm. 550 test offline đạt.
- [E480 thiếu cpuset tại user manager](docs/sessions/2026-12-20-e480-scope.md). Kiểm tra SSH chỉ đọc, không tạo scope hay sửa wrapper.

- [Rà nguồn gate E480 và mô phỏng ngân sách cả SSH](docs/sessions/2026-12-20-e480-envelope.md). Chỉ thêm fixture offline.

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
- 20/12/2026 · [Luồng capacity](docs/sessions/2026-12-20-capacity.md) nối Dashboard, monitor, placement và lịch sử SQLite. 4 GB trong 30 phút cho queue trên live và recommend trên fixture. 797 test đạt, đã thử phục hồi lịch sử.

- 20/12 · [SYS-011/016](docs/sessions/2026-12-20-telemetry.md) thống nhất telemetry quá hạn từ giây 900, 268 test liên quan đạt. Chưa nghiệm thu live.

- 20/12 · [SYS-011/012](docs/sessions/2026-12-20-telemetry.md) thêm RAM vào monitor, kiểm reset quota và đo CLI trên fixture, gồm tăng trưởng lịch sử SQLite tạm.

- 20/12 · [SYS-017/019/020](docs/sessions/2026-12-20-telemetry.md) thử phục hồi ứng dụng, rollback retention giả lập và chặn biên nhận không khớp giá hoặc audit.

- 20/12 · [Kiểm cuối](docs/sessions/2026-12-20-telemetry.md) bổ sung TTL trong kết quả placement, kiểm nhất quán khi đọc lại trạng thái quá hạn và đo lại CLI. 825 test đạt.

- 20/12 ICT · [SYS-013/014](docs/sessions/2026-12-20-consult-capacity.md) bỏ lượt Mac trước chờ do đĩa dưới 8192 MiB. Câu 6 vẫn thiếu, giữ nguyên điểm model.
- 20/12 ICT · [SYS-014](docs/sessions/2026-12-20-consult-capacity.md) thêm truy vấn chọn máy tiếng Việt và --text vào app.consult, tách kết quả quy tắc khỏi phản hồi model. 864 kiểm thử đạt.

- 20/12 ICT · [SYS-015/016](docs/sessions/2026-12-20-incidents.md) chốt 31 ca công khai giả lập theo đặc tả. Baseline 130ae2a khớp 23/31, thiếu 8 nhãn.

- 20/12 ICT · [SYS-015](docs/sessions/2026-12-20-incidents.md) bổ sung PSI full, xung đột, thiếu cảm biến, chứng cứ và hướng dẫn chỉ đọc qua monitor, placement, capacity và consult. 31/31 ca giả lập khớp, 256 test liên quan đạt.

- 20/12 ICT · [SYS-015/016](docs/sessions/2026-12-20-incidents.md) dùng chung chẩn đoán cho câu hỏi sự cố và chọn máy, phân biệt giả thuyết với số đo, chặn nguồn trộn lẫn, ẩn quyền và giá quá hạn. 880 test đạt.

- 20/12 ICT · [SYS-013/014](docs/sessions/2026-12-20-cloud-arm64.md) thêm runner sbx shell Linux ARM64 riêng và 10 test đã chạy trong microVM. Kiểm tra cgroup, digest, worker một CPU, namespace mạng, seccomp, rlimit, giám sát và thu hồi. Smoke Qwen3-1.7B sinh được văn bản. Sáu câu công khai đạt trọn 0/6. Không sửa runner local.

- 20/12 ICT · [SYS-013/014](docs/sessions/2026-12-20-cloud-consult.md) ghim phản hồi cloud và đối chiếu câu hỏi, nguồn, frame khi replay qua consult. Tách model trực tiếp, trích dự phòng và từ chối trước gọi. Test biến thể dừng lượt trước suy luận.

- 20/12 ICT · [SYS-013/014 ARM64](docs/sessions/2026-12-20-cloud-results.md) nhận thêm “phải” cho kiểm kê cáp và lưu sổ trực, giữ đối sánh toàn câu. Thêm test phủ định, đối chiếu ID token và kết quả cấu hình đăng ký trước. 93 test đạt. Ứng dụng đúng 12/12 ca công khai bằng quy tắc, 0/6 phản hồi được nhận trực tiếp.

- 20/12 ICT · [SYS-014/017](docs/sessions/2026-12-20-consult-default.md) thêm 42 test đối chứng và CLI, bảo vệ đường tra hướng dẫn khỏi gọi model và dùng sổ quota. 798 test trong phạm vi an toàn đạt trên ARM64. Không đổi mã ứng dụng hoặc điểm model.

- 20/12 ICT · [SYS-017](docs/sessions/2026-12-20-gateway.md) thêm gateway mô phỏng theo kỳ với dự toán, giữ chỗ nguyên tử, đối soát timeout và kiểm lại điều kiện chuyển tuyến. Giữ nguyên consult và schema lịch sử cũ. 392 test liên quan đạt trên ARM64, gồm 35 test gateway. Chưa kết nối billing.

- 20/12 ICT · [SYS-017/020](docs/sessions/2026-12-20-gateway-recovery.md) thêm tra cứu khoản giữ mọi kỳ và đối soát ngoại tuyến sau khi tiến trình thoát đột ngột. Khóa riêng chặn đối soát reserved khi worker còn chạy. 65 test gateway và drill đạt trên ARM64. Không đổi schema.

- 20/12 ICT · [Rà SYS-018/020](docs/sessions/2026-12-20-release-review.md) thêm [phiếu đối chiếu trước train](docs/TRAINING.md) và cập nhật [ma trận nghiệm thu](evaluations/README.md) theo phạm vi kiểm thử và phục hồi thực tế. Chỉ sửa tài liệu, không chạy lại test hay model.

- 20/12 ICT · [Rà SYS-015/017/020](docs/sessions/2026-12-20-evidence-review.md) đối chiếu nguồn từng ca sự cố, bổ sung cách xử lý bản sao gateway có thể thiếu giao dịch và sửa nguồn xác nhận trạng thái sandbox. Giữ nguyên mã và nhãn.

- 20/12 ICT · [SYS-017/020](docs/sessions/2026-12-20-gateway-restore.md) thêm `open_restore` chỉ đọc cho bản sao gateway mô phỏng. 419 test chọn lọc đạt trên ARM64, gồm 21 ca mới. Giữ nguyên quy tắc giá, ngân sách và quota.

- 20/12 ICT · [SYS-020](docs/sessions/2026-12-20-four-db-restore.md) thêm gateway vào diễn tập phục hồi ứng dụng cùng registry, lịch sử và drill. Kiểm hai mốc sao lưu, tệp sai hoặc thiếu và bản cũ vẫn khớp hash. 871 test chọn lọc đạt trên ARM64. Giữ nguyên mã ứng dụng.

- 20/12 ICT · [SYS-017/019](docs/sessions/2026-12-20-adapter-watchdog.md) thêm watchdog một giây cho worker gateway mô phỏng, thu hồi khi treo và giữ nguyên khoản chưa rõ. 113 test đạt trên ARM64, gồm 14 ca mới và hồi quy phục hồi bốn DB.

- 20/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-20-parent-loss.md) giữ khóa phục hồi khi cha bị SIGKILL và worker fixture vẫn sống. 299 test chọn lọc đạt trên ARM64, gồm 5 ca mới và hồi quy phục hồi bốn DB.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-worker-startup.md) chuyển khóa sau khi đặt alarm trước exec worker. Thêm đối chứng khởi động, lỗi chuyển khóa và so hai mốc giao dịch ngoài bản sao. Chỉ kiểm tĩnh, chưa chạy pytest vì chưa đủ điều kiện bật VM.

- 21/12 ICT · [Kiểm tra trước lượt Linux](docs/sessions/2026-12-21-linux-preflight.md) làm rõ phạm vi tạm dừng và điều kiện chi phí. Ghi hash gói 95f2010 cùng 20 wheel và rủi ro dọn tiến trình khác session. Không bật VM, không chạy test.

- 21/12 ICT · [SYS-017/019](docs/sessions/2026-12-21-guard-boundaries.md) bổ sung bốn ca Linux có tham số cho EOF trước gửi khóa và E2BIG sau nhận khóa. Đã rà tĩnh và kiểm hash gói 6b5e414. Chưa chạy test, VM vẫn dừng.

- 21/12 ICT · [Lượt Linux tại 6b5e414](docs/sessions/2026-12-21-linux-run.md) dừng trước khi nhận xác nhận ZIP, chưa có kết quả pytest. Đã xác minh stopped và ttl_paused, ghi thêm 368 giây. Chỉ kiểm tĩnh bản sửa điều phối cục bộ. Quyền một lượt đã dùng hết.

- 21/12 ICT · [Lượt Linux 08:57](docs/sessions/2026-12-21-linux-startup.md) xác nhận hash ZIP và payload tại 6b5e414. Nhóm startup có 5 ca đạt, pytest trả mã 1. Dừng trước 308 ca khác. Xác minh stopped, ttl_paused và watchdog kết thúc. Ghi thêm 170 giây.

- 21/12 ICT · [Rà ngoại tuyến kết quả startup](docs/sessions/2026-12-21-offline-diagnosis.md) ghi giới hạn của log cũ và hash bộ chẩn đoán cục bộ tách khỏi tiến độ pytest. Chỉ kiểm tĩnh, không có kết quả test mới.

- 21/12 ICT · [SYS-017/019](docs/sessions/2026-12-21-procfs.md) dừng sau lỗi startup-legacy. Đã sửa driver để thu hồi con khi thiếu children và thêm đối chứng PID hỏng ở 309dea3. Chỉ kiểm tĩnh bản sửa. Ghi thêm 127 giây, đã xác minh dừng và TTL.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-linux-319.md) sửa trùng tên đối số uri trong kiểm thử SQLite, kiểm bốn URI chỉ đọc ngay khi phục hồi. Đạt 319/319 ca tại b457092 trên ARM64. Hai lượt dùng 448 giây, đã xác nhận dừng và TTL tạm dừng.

- 21/12 ICT · [SYS-017/019/020](docs/sessions/2026-12-21-clean-release.md) thêm gói cài sạch và diễn tập E2E trên fixture, kiểm hai mốc bốn DB và rollback 200 → 503 → 200 giữ giao dịch mới. Đạt 442/442 ca chọn lọc tại 3551366 trên ARM64. Đã dừng đúng VM, thêm 299 giây, còn 0,87 USD theo sổ.

- 23/12 ICT · [SYS-013/014](evaluations/2026-12-23-local.md) thêm runner so sánh model local dùng lại guard của pilot, bản ghi 38 lượt và phát lại nhánh hệ thống. Qwen3-VL-2B đúng ý 5/6, chưa model nào đủ tốt để tư vấn trực tiếp. Giữ `consult` mặc định không gọi model.

- 23/12 ICT · SYS-023 đọc `get_machine_capacity` v1 thật qua MCP chỉ đọc, thêm bộ đọc lịch sử 24 giờ và tư vấn theo áp lực máy (PR #3, #5). Runner chấm kín chạy được trong Seatbelt trên chuỗi công khai (PR #4). Cả bộ 1.184 test đạt trên Mac. Chi phí và quota vẫn `unknown`.

- 23/12 ICT · SYS-023 tách quy tắc cho việc ngắn và việc dài, sửa lỗi loại oan máy từng có áp lực cao trong 24 giờ (PR #6).

- 23/12 ICT · SYS-023 trả lời rõ phần tiền thuê khi có ứng viên trong ba máy có sẵn (PR #7), tách khỏi `cost` và `quota` của MCP. Ghi nhận thứ tự nơi chạy chủ chọn: Cloudflare free, GitHub Actions, VPS, ThinkPad và Mac.

- 23/12 ICT · Thêm `app.placement_priority` chọn nơi chạy cho việc tối đa 60 phút theo thứ tự chủ chọn, bổ sung Docker Sandbox cloud cùng hạng Cloudflare (PR #8). Việc có dữ liệu riêng, secret hoặc cần mạng nội bộ bỏ qua cả ba dịch vụ cloud.

- 23/12 ICT · `app.placement_priority` nhận câu hỏi tiếng Việt và đọc số liệu máy qua MCP chỉ đọc (PR #9). Thiếu thông tin hoặc trên 60 phút thì không gọi mạng. MCP lỗi thì vẫn tư vấn phần cloud, ba máy ghi chưa rõ.

- 24/12 ICT · SYS-019 thêm sổ duyệt, sổ ngân sách và bộ chạy tác vụ trên driver giả (PR #10). Driver `sbx` thật vẫn khóa, không phát sinh chi phí.

- 24/12 ICT · SYS-019 thêm driver `sbx` v0.57.0 chưa nối vào CLI, sổ thật tách khỏi sổ giả và lệnh chủ tự xác nhận sandbox đã dừng (PR #11). Test Ctrl-C chạy đúng cả khi pytest chạy nền.

- 24/12 ICT · Đặt tên ngắn cho sáu ca `test_bad_batch` để cả bộ test chạy được trên Linux (PR #12). Dữ liệu và điều kiện kiểm giữ nguyên.

- 25/12 ICT · SYS-020 rà bảo mật offline ([báo cáo](docs/sessions/2026-12-25-security-review.md)). Hạn đọc MCP áp cho cả header và chunk, CLI số liệu máy không in lại tham số sai, REST không chuyển hướng trước xác thực, tệp registry và lịch sử mới có quyền 0600, driver `sbx` thu hồi đúng tiến trình đã thoát trên macOS và từ chối tệp chạy mà người khác ghi được. V1.0 chưa đạt.

- 25/12 ICT · Merge PR #13. Tra CVE qua OSV: lock macOS không có cảnh báo, lock Linux cần nâng `anyio`, `certifi`, `pytest`, `starlette`.

- 26/12 ICT · Nâng lock Linux và constraints lên bản không còn cảnh báo OSV (PR #14). Test driver `sbx` chạy được khi repo nằm ở đường dẫn có dấu cách.

- 26/12 ICT · SYS-020 thêm diễn tập phục hồi bốn DB fixture từ Mac sang máy Linux khác (PR #15, #18).

- 26/12 ICT · SYS-023 client MCP dùng CA của certifi, một hạn chung gồm cả DNS, giới hạn Retry-After một giờ, bỏ bộ đọc dashboard (PR #16).

- 26/12 ICT · SYS-019 mở CLI chạy thật có duyệt và trần chi phí (PR #17), vá 13 mục từ lượt rà độc lập và lần đo thật (PR #19), nhận đúng thông báo từ chối của `sbx`. Lượt thật đầu tiên bằng công cụ đạt 1.493 test. [Ghi chú phát hành V1.0](docs/RELEASE-1.0.md), phiên bản `1.0.0rc1`.

- 26/12 ICT · Phát hành `1.0.0` theo quyết định của chủ, phạm vi thu hẹp. Thêm [handoff](docs/sessions/2026-12-26-v1-handoff.md), dự án tạm dừng.
