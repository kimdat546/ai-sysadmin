# Operations and release policy — proposed
Autonomy: L0 read/report; L1 advise; L2 plan/dry-run; L3 execute after approval; L4 pre-authorized bounded routine. MVP L0/L1. V1 aims L3 and selected L4, never general shell.
For each live connector: verified identity, least privilege, read allowed/other actions denied, no secrets in logs; owner approves install/network changes. For executor: allowlisted typed task, immutable approval scope/hash, budget reservation and cap, deadline/TTL, idempotency, isolation, concurrency limit, healthcheck, audit, cleanup and rollback. Fail closed on missing/expired/unknown. No production DNS/deletion/firewall/restart or paid action without explicit approval.
Cost: USD 0 incremental cash goal, not guarantee; track subscriptions, existing VPS, energy, usage, actual/accrued/estimated and credits by currency and period; quota units separate. Unknown billing blocks potentially billable work; no account rotation/quota evasion. Subscription UI access distinct from API. Check provider-side caps, terms and reset dates.
Reliability: backup SQLite/config securely outside public Git; test restore; redact logs, restrict retention, record timestamps; stop inference on RAM pressure; no competition with existing production services.
Release checklist: scope and acceptance; tests recorded; privacy/security review; resource/cost verification; backup/rollback; owner approval for live deployment; post-deploy health/evidence; docs update. Offline development can proceed with fixtures even when live gates unmet.

## Diễn tập phục hồi ứng dụng offline

Phạm vi dưới đây gồm registry, lịch sử quyết định và drill. Gateway có sổ riêng. Nếu worker bị ngắt, xem [đối soát khoản giữ theo kỳ](sessions/2026-12-20-gateway-recovery.md) trước khi kết luận về số dư. [Ma trận nghiệm thu](../evaluations/README.md) phân biệt các lần diễn tập với phục hồi hệ thống.

Từ gốc repo, dùng môi trường test hiện có. Lệnh dưới chỉ dùng dữ liệu công khai và DB tạm tự tạo. Không đưa đường dẫn DB thật vào diễn tập.

    mkdir -p .local/tmp
    TMPDIR="$PWD/.local/tmp" .venv/bin/python -B -W error -m pytest -q -p no:cacheprovider tests/test_offline_restore.py tests/test_drill.py

[Quy trình và phạm vi kiểm chứng](sessions/2026-12-20-telemetry.md). Chỉ sao lưu khi các writer đã đóng. Phục hồi vào nơi trống, kiểm digest, toàn vẹn SQLite và đối chiếu chức năng trước khi dùng. Nếu lỗi, giữ nguyên nguồn và không chuyển sang bản khôi phục. Không tự động cắt lịch sử theo giờ phát lại.
