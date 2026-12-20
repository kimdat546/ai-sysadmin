# 20/12 · Kiểm chứng telemetry và phục hồi offline

Bắt đầu tại af0559f trên feat/e480-pilot, tiếp [capacity](2026-12-20-capacity.md). Đã đọc quy tắc dự án và đối chiếu state, inventory, policies trên bản origin/main Infrastructure cục bộ 1f8d2a3. Không xác minh lại remote, dịch vụ hay quyền. Không mở đề kín, gọi model, SSH hay cloud.

## Hồi quy tuổi mẫu

[Machines.svelte](https://github.com/kimdat546/infrastructure/blob/1f8d2a3/apps/dashboard/src/lib/Machines.svelte) kiểm now − observed ≥ 900. Trước sửa, monitor, placement và đề xuất MCP còn chấp nhận đúng 900, khác capacity. Dùng cùng TTL cho telemetry từ lúc quan sát. Trạng thái dùng để quyết định khi quá hạn hoặc tương lai là unknown. Placement giữ nguyên trạng thái gốc trong evidence. Thời hạn ngắn hơn do job yêu cầu vẫn có hiệu lực. Hợp đồng V0.1 của advisor độc lập, registry, chi phí và quota giữ mốc quá 24 giờ. TTL là quy tắc đánh giá offline, không phê duyệt chính sách nguồn.

Giữ nguyên fixture monitor để thấy demo-a đúng 900 giây đổi sang quá hạn. Thêm ca trước 1 µs, đúng mốc và sau 1 µs cho cả hai sự kiện. Dời mốc kiểm các nhãn placement cũ sớm 1 µs và mẫu MCP hợp lệ sớm hơn về tuổi 1 giây để các ca dương vẫn thực sự kiểm được. Kiểm riêng từ chối tại 900, kể cả hết hạn giữa hai lần xét trong drill phải rollback. Dashboard kiểm UTC theo giây nguyên, tránh làm tròn mẫu tương lai. 268 kiểm thử monitor, placement, advisor, dashboard, capacity, drill và đề xuất MCP đạt. CLI monitor lúc 06:00 UTC ngày 19 trả demo-a quá hạn, demo-c mất kết nối. CLI placement lúc 05:15 UTC ngày 20 trả queue với stale, status_unknown và incident.
