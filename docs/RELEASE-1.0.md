# Ghi chú phát hành V1.0

Phát hành ngày 26/12/2026 ICT, chủ duyệt. [Handoff để làm tiếp](sessions/2026-12-26-v1-handoff.md).

## V1.0 làm được gì
- **Tư vấn nơi chạy** cho việc tối đa 60 phút bằng quy tắc cố định: Cloudflare free và Docker Sandbox, GitHub Actions, VPS, cuối cùng ThinkPad và Mac. Trả lời tiếng Việt, nêu lý do, chi phí và dữ liệu còn thiếu.
- **Đọc số liệu máy thật** qua MCP chỉ đọc của Infrastructure.
- **Chạy một việc thật có kiểm soát:** `repo-pytest` của chính repo này trên Docker Sandbox. Có duyệt dùng một lần, trần chi phí, hạn giờ, tự dừng, đối chiếu và bằng chứng. [Cách chạy](sandbox-executor.md).

## Lượt chạy thật ngày 26/12/2026
| Mục | Kết quả |
|---|---|
| Commit | `dadad05`, nhánh `feat/e480-pilot` |
| Máy | small, 2 vCPU, 4 GiB, Linux x86_64, Python 3.13 |
| Test | 1.493 đạt, 16 bỏ qua, 0 lỗi, pytest 157 giây |
| Tổng thời gian | 292 giây, gồm bật và dừng |
| Chi phí ước tính | 11.356 micro-USD (khoảng 0,011 USD), chưa đối soát hóa đơn |
| Dừng | Công cụ xác nhận đúng ID đã dừng, danh sách cloud đọc riêng từ ngoài cũng báo dừng |

Trước đó có hai lượt bị từ chối ngay ở máy khách: chưa đăng nhập Docker và sai tổ hợp cờ `create`. Không có sandbox nào được tạo. Chủ cho phép quyết toán hai lượt ở mức 0. Hai lần chạy tay để đo vòng đời tốn khoảng 0,013 USD theo ước tính, nằm ngoài sổ của công cụ.

## Kiểm chứng khác
- [Rà bảo mật offline](sessions/2026-12-25-security-review.md) và một lượt AI rà độc lập trước lượt chạy thật: không có lỗi mức cao. Bốn lỗi mức trung bình đã vá ở PR #19. Chưa có người rà.
- [Phục hồi bốn DB fixture từ Mac sang máy Linux khác](sessions/2026-12-26-recovery-other-machine.md).
- Tra OSV: các gói đã ghim không còn cảnh báo tại thời điểm tra.

## Chuyển sang bản sau
Đây là thu hẹp phạm vi so với [ROADMAP](../ROADMAP.md) và [PRODUCT](PRODUCT.md), được chủ duyệt cùng bản phát hành:
- **SYS-013/014:** model AI local. Chưa model nào đủ tốt, V1.0 không gọi model. Lượt chấm kín tạm hoãn.
- **SYS-011/012:** thu thập liên tục, đọc hạn mức và credit thật. Hiện vẫn `unknown`.
- **SYS-015/016/017/018:** sự cố, lập lịch, gateway và huấn luyện mới đạt trên fixture.
- **SYS-019 mở rộng:** thêm loại việc khác ngoài `repo-pytest`.

## Giới hạn cần biết
- Trần chi phí là sổ của công cụ, không phải trần của Docker. Hết credit, Docker vẫn có thể tính tiền.
- Mạng của sandbox theo chính sách tài khoản (đang cho phép tất cả). Không đưa secret hay dữ liệu riêng vào.
- Sandbox đã dừng có `auto_resume=true`. Xem bằng chứng xong thì xóa đúng ID.
- Chưa kiểm trên sandbox thật: hết TTL, tắt công cụ giữa chừng và đối chiếu lại sau khi mất kết nối. Các ca này mới đạt với chương trình giả.

## Quay lui
Bản này không chạy dịch vụ nền. Muốn quay lui thì checkout commit trước và cài lại theo lock tương ứng. Không xóa sổ chạy thật.
