# SYS-015 · Đối chiếu 31 ca sự cố công khai

Rà tĩnh tại `337310c`, 20/12/2026 ICT. Đọc từng hàng [incidents.json](../fixtures/incidents.json#L2-L32) theo đường `capacity.assess`. Các tập nhãn hiện có đều giải thích được bằng mã. Một số chỉ dựa trên giả định mô phỏng. Giữ nguyên nhãn, chưa duyệt dữ liệu. Đây là bộ phát triển đã dùng sửa mã. [Kết quả chạy trước đây](../docs/sessions/2026-12-20-incidents.md) giữ nguyên.

## Cách đọc bằng chứng

[Trình chấm, dòng 35–55](incidents.py#L35-L55) thay các trường cấp ngoài trên cùng mẫu `lab` schema 2. Ghi đè `psi_bp` thay cả object. Mốc quan sát và giờ xét mặc định đều là 06:00 UTC ngày 20/12. Tiền tố dưới đây chỉ nguồn trường sau khi ghép, không phải nhãn mới.

- **D** là [Dashboard, dòng 3–8](../fixtures/dashboard.json#L3-L8), `source_ref=dashboard-machines`. RAM khả dụng 4578 MiB, đĩa 4096 MiB, `temp_dc=420`, PSI chỉ có CPU. [dashboard.py:54–71](../app/dashboard.py#L54-L71) lấy phần tử thứ hai của cặp bộ nhớ hoặc đĩa và chia lấy phần nguyên cho 1.048.576.
- **L** là [giới hạn, dòng 3–9](../fixtures/capacity-limits.json#L3-L9), `source_ref=demo-rules`. Mặc định heartbeat, OOM 0, CPU cấp được 1. [capacity.py:53–82](../app/capacity.py#L53-L82) ghép theo nguồn, máy và giờ quan sát. Trạng thái, OOM và CPU cấp được đến từ L, không suy từ D. [Tài chính](../fixtures/capacity-finance.json) chỉ tham gia quyết định đặt việc.
- [placement.py:45–88](../app/placement.py#L45-L88) tách sự cố khỏi điều kiện chạy. Tập nhãn rỗng `[]` chỉ cho biết không có cảnh báo theo các phép kiểm này. Với yêu cầu 4 GB, 30 phút, 1 CPU, đĩa 512 MiB, dữ liệu private, vẫn phải xét 4578 MiB RAM, 1536 MiB đĩa, quyền và tài chính. Xem thêm [advisor.py:115–145](../app/advisor.py#L115-L145).

## Nguồn quy tắc áp dụng

Đối chiếu bản Git cục bộ Infrastructure `1f8d2a3`. [Chính sách compute, dòng 99–108](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/policies/compute.json#L99-L108) nêu giới hạn đề xuất theo máy. Không áp các số đó cho `lab`. [Quy tắc nội bộ và hướng dẫn kiểm tra](../app/incidents.py#L4-L48) quy định mức độ và bước đọc tiếp. Mã dòng **I** trong bảng trỏ tới [app/incidents.py](../app/incidents.py).

- **Tuổi mẫu.** [Machines:72–73](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte#L72-L73) và [contracts.py:11–22](../app/contracts.py#L11-L22) thống nhất quá hạn từ giây 900. Chỉ xuất `stale` và bỏ xét áp lực là cách xử lý của SysAdmin (I53–57, placement:52).
- **Quy tắc offline.** [Đề xuất ban đầu](../docs/sessions/2026-12-20-offline.md#L9) và I4–5, 60–77 đặt sàn RAM, đĩa, xét OOM, sự kiện kết nối và trường thiếu. [Quy ước fixture](../docs/sessions/2026-12-20-incidents.md#L5-L12) bổ sung kiểm mâu thuẫn và thiếu cảm biến. Chưa có chính sách vận hành duyệt các ngưỡng này cho máy thật.
- **Runbook.** [MACHINE_TELEMETRY:34–50](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/runbooks/MACHINE_TELEMETRY.md#L34-L50) định nghĩa đơn vị và dấu hiệu quá tải. PSI bộ nhớ và I/O ghi ba giá trị `some` rồi ba `full` theo 10, 60, 300 giây. 1000 bp = 10%. [Machines:24–35](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte#L24-L35) tô cảnh báo theo bộ nhớ `some` 60 giây và các tín hiệu macOS. Điều kiện bộ nhớ `full > 0` đến từ runbook. Màu trên giao diện không bao quát điều kiện này.
- **Nhiệt độ.** [M6:16–26](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/crates/infra-finops-json/src/placement.rs#L16-L26) và [M6:61–80](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/crates/infra-finops-json/src/placement.rs#L61-L80) xét cực đại theo máy, mức vừa từ 80 °C và cao từ 90 °C. I121 chỉ mượn mốc cao cho một điểm. Không gán mức M6 từ fixture, kể cả mức đĩa. [Yêu cầu cửa sổ M6](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/PROJECT_STATE.md#L14) là ít nhất 288 mẫu mỗi máy trong cả ngày.

## Đối chiếu từng hàng

Số đầu dòng là dòng trong fixture. Cột cuối phân biệt điều phù hợp runbook, giả định nội bộ và phần dữ liệu không đủ kết luận. Với `lab`, tên ca không ràng buộc hệ điều hành (I85–96).

| Dòng và ID | Dữ kiện quyết định | Nhãn trong fixture | Đối chiếu |
|---|---|---|---|
| 2 `quiet` | D 42 °C, L heartbeat, các trường bắt buộc đủ | `[]` | I60–77, 118–139. Nhiệt độ đủ để có một cảm biến theo quy ước offline. PSI bộ nhớ chưa biết. |
| 3 `busy-not-capacity` | D CPU 100%, load 5 phút 20, swap dùng 500/600 triệu byte | `[]` | I98–128. Thiếu số lõi và chuỗi mẫu để kết luận tải kéo dài hoặc swap tăng theo runbook. L vẫn khai 1 CPU. |
| 4 `resource-floors` | D RAM 512, đĩa 1024 MiB | `[]` | I69–72 dùng dấu nhỏ hơn nghiêm ngặt. Đúng sàn offline nhưng thiếu cả RAM và đĩa cho job. |
| 5 `low-memory` | D 536870911 byte → 511 MiB | `memory` | I71–72. Dưới sàn giả định 512 MiB đúng một byte trước làm tròn. |
| 6 `low-disk` | D 1073741823 byte → 1023 MiB | `disk` | I69–70. Dưới sàn giả định 1024 MiB đúng một byte. |
| 7 `lost` | L `disconnected` còn hạn | `offline` | I65–66. Có sự kiện tường minh trong mô phỏng. |
| 8 `oom` | L `oom_last_15m=1` | `oom` | I67–68. Điều kiện nội bộ > 0. Chưa có căn cứ kết luận nguyên nhân. |
| 9 `unknown-event` | L sự kiện `unknown` | `incomplete` | I62–64, 76–77. Thiếu trạng thái kết nối, không suy mất kết nối. |
| 10 `no-counters` | L OOM và CPU cấp được đều null | `incomplete` | I61–64, 76–77. Hai dữ kiện thiếu cùng nguồn, một cảnh báo. |
| 11 `no-storage` | D cả hai cặp RAM và đĩa null | `incomplete` | I62–64, 76–77. Hai trường chưa biết, không áp ngưỡng cho số 0. |
| 12 `no-pressure-sensor` | D nhiệt độ và PSI null, ba trường macOS đều null | `incomplete` | I118–145. Không có cảm biến áp lực được hỗ trợ theo quy ước offline. |
| 13 `permission-only` | L `access=deny`, `privacy=unknown` | `[]` | I60–77. Hai trường nằm ngoài bộ phân loại. Advisor:132–133 và placement:69–70 vẫn loại máy. |
| 14 `before-expiry` | L mất kết nối, tuổi D 899,999999 giây | `offline` | I53–57, 65–66. Còn 1 µs tới hạn, sự kiện vẫn có hiệu lực. |
| 15 `expiry` | D đúng 900 giây, 95 °C, L mất kết nối và OOM 4 | `stale` | I53–57. Trả sớm, không dùng ba dấu hiệu cũ hay thêm nhãn thiếu. |
| 16 `old` | D 990 giây, RAM khả dụng 0 | `stale` | I53–57. Giá trị 0 đã quá hạn, không gán `memory`. |
| 17 `psi-windows` | D bộ nhớ some 3000/999/2000 bp, full đều 0 | `[]` | I106–117. Runbook chỉ so some ở 60 giây, thiếu 1 bp tới ngưỡng. |
| 18 `psi-threshold` | D some bộ nhớ 60 giây = 1000 bp | `memory_psi_60s` | I113–114. Đúng ngưỡng bao gồm dấu bằng của runbook và Machines. |
| 19 `full-short` | D bộ nhớ 10 giây [some, full] = [1, 1] bp | `memory_psi_full` | I109–117. Cặp hợp lệ, full dương theo runbook. |
| 20 `full-minute` | D bộ nhớ 60 giây [2, 1] bp | `memory_psi_full` | I109–117. Full dương, some dưới 1000. |
| 21 `full-long` | D bộ nhớ 300 giây [2, 2] bp | `memory_psi_full` | I109–117. Full bằng some vẫn hợp lệ và dương. |
| 22 `impossible-memory` | D bộ nhớ 10 giây [1, 2] bp | `conflict` | I106–112. Full vượt some. Bỏ cặp lỗi trước khi xét full theo quy ước nội bộ. |
| 23 `impossible-io` | D I/O 60 giây [1, 2] bp, bộ nhớ null | `conflict` | I101–112, 118–128. Cặp I/O mâu thuẫn. Nhiệt độ nền vẫn có, không thêm `incomplete`. |
| 24 `warm` | D `temp_dc=899` | `[]` | I121. 89,9 °C dưới mốc đơn mẫu đề xuất. Không kết luận nhiệt độ an toàn. |
| 25 `hot` | D `temp_dc=900` | `temp_dc` | I121. 90 °C chạm mốc đơn mẫu đề xuất. |
| 26 `mac-normal` | D normal, fair, giới hạn tốc độ CPU 100% | `[]` | I119–122. Không chạm ngưỡng runbook. [M6:97–100](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/crates/infra-finops-json/src/placement.rs#L97-L100) xét fair riêng trên lịch sử. |
| 27 `mac-warn` | D `mem_pressure=warn` | `mem_pressure` | I119. Khớp runbook. Hai chỉ số macOS còn lại chưa biết. |
| 28 `mac-thermal` | D `thermal=serious` | `thermal` | I120. Khớp runbook, không cần suy nhiệt độ °C. |
| 29 `mac-limit` | D `cpu_limit_pct=99` | `cpu_limit_pct` | I122. Dưới 100% theo runbook. Đây là giới hạn tốc độ CPU. |
| 30 `mac-combined` | D áp lực bộ nhớ critical, nhiệt critical, giới hạn CPU 0% | `mem_pressure`, `thermal`, `cpu_limit_pct` | I119–137. Khớp cả ba điều kiện runbook. Số 0 có mặt, một cảnh báo pressure chứa ba tín hiệu. |
| 31 `linux-combined` | L mất kết nối, OOM 3, CPU null. D đĩa và RAM đều 0, bộ nhớ 60 giây [1200, 100] bp, 91 °C | `offline`, `oom`, `incomplete`, `disk`, `memory`, `memory_psi_60s`, `memory_psi_full`, `temp_dc` | I60–77, 106–137. Năm nhãn nội bộ gồm một trường thiếu. Hai tín hiệu PSI hợp lệ theo runbook và một ngưỡng nhiệt giả định. Tổng sáu cảnh báo, tám nhãn. |
| 32 `mixed-quality` | L OOM 2. D bộ nhớ 10 giây [1, 2] bp, 93,5 °C | `oom`, `conflict`, `temp_dc` | I67–68, 109–112, 121–137. Giữ OOM và nhiệt độ độc lập. Không tính full từ cặp lỗi. |

## Giới hạn và điều cần kiểm thử

Không chuyển nguyên bảng sang [monitor.py:90–122](../app/monitor.py#L90-L122). Monitor xét heartbeat và RAM với nguồn, thời điểm riêng từng chuỗi. Không có mẫu RAM trong thời gian lưu chỉ sinh dòng báo chưa biết. Điều này khác dòng 11 của fixture, nơi một mẫu Dashboard có hai trường null được chuyển cho `classify`.

[test_incidents.py:8–23](../tests/test_incidents.py#L8-L23) kiểm 31 ID và 35 cặp ca–nhãn. Phép so tập hợp bỏ thứ tự và số lần lặp. [Trình chấm:51–55](incidents.py#L51-L55) tách `pressure.signals`, kiểm chặn đặt việc khi có nhãn, không so từng nguồn, mức độ, hướng dẫn hay quyết định cho mọi ca rỗng. [test_capacity.py:438–463](../tests/test_capacity.py#L438-L463) có kiểm nguồn và nhiều cửa sổ trên một mẫu khác.

Khi được phép thử fixture, ghép từng hàng như trên và kiểm cả `incidents[].evidence` theo trường, giá trị, nguồn, giờ và điều kiện. Ưu tiên dòng 10–11 giữ đủ hai trường thiếu, 4 và 13 vẫn queue, 15 chỉ stale, 30–32 giữ đúng các nhóm chứng cứ. Đối chiếu thêm cặp PSI mâu thuẫn ở một cửa sổ cùng cặp hợp lệ ở cửa sổ khác để kiểm phạm vi bỏ qua của I112. Chưa chạy các phép kiểm bổ sung. Không suy độ chính xác trên lịch sử thật từ bảng này.
