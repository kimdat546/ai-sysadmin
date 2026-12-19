# AI SysAdmin — AI nhà trồng 001

Trợ lý quản trị hạ tầng và điều phối tài nguyên cá nhân, CPU-first, ưu tiên tận dụng tài nguyên hiện có và kiểm soát chi phí.

## Bắt đầu phiên làm việc
Đọc [AGENTS.md](AGENTS.md), [PROJECT_STATE.md](PROJECT_STATE.md), [MEMORY.md](MEMORY.md), [ROADMAP.md](ROADMAP.md), [BACKLOG.md](BACKLOG.md), sau đó đọc ADR và handoff được chỉ định trong PROJECT_STATE.md. Đối chiếu chính sách và inventory mới nhất tại [infrastructure](https://github.com/kimdat546/infrastructure).

## Tài liệu
- [Product specification](docs/PRODUCT.md) và [Architecture](docs/ARCHITECTURE.md)
- [Quy trình lưu context](docs/CONTEXT.md)
- [Quy trình đào tạo AI](docs/TRAINING.md) và [Evaluation](evaluations/README.md)
- [Quy trình vận hành và nghiệm thu](docs/OPERATIONS.md)
- [Changelog](CHANGELOG.md)

Nguồn sự thật về thiết kế, mã nguồn, quyết định, tiến độ và đánh giá SysAdmin là repo này; nguồn sự thật về tài nguyên, quyền và chi phí là infrastructure. AI Academy là ý tưởng tương lai, chưa cần repository riêng.

Khởi tạo 2026-12-18. Prototype V0.1 offline [đạt nghiệm thu kỹ thuật](evaluations/2026-12-19-v01-review.md); chưa có deployment hoặc model đã huấn luyện. Không lưu bí mật hoặc dữ liệu vận hành nhạy cảm ở đây.

## Chạy prototype offline (không triển khai)
Xem [V0.1 offline guide](docs/V01_OFFLINE.md) và [test evidence (slice 1)](evaluations/2026-12-18-v01-offline.md), [test evidence (contracts)](evaluations/2026-12-18-v01-contracts.md).

Lịch sử hardening: [63-test evidence and acceptance matrix](evaluations/2026-12-18-v01-hardening.md), [handoff](docs/sessions/2026-12-18-v01-hardening.md).

### Mô phỏng chọn máy cho 4 GB RAM trong 30 phút

    python -m app.advisor --machines fixtures/machines.json --ram-decimal-gb 4 --minutes 30 --now 2026-12-19T06:00:00Z

Kỳ vọng chọn demo-xeon. 4 GB = 4.000.000.000 byte, làm tròn lên 3815 MiB, cộng 763 MiB dự phòng thành 4578 MiB.

[Chuyển đổi GB và GiB, cách tính chi phí và lịch sử SQLite](docs/V01_OFFLINE.md#chọn-máy-bằng-cli-tiếng-việt). Chỉ dùng fixture, không thực thi.
