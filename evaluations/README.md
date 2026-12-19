# Evaluation and release evidence
No benchmarks executed at bootstrap. Proposed MVP thresholds: tool selection >=95%, extraction >=95%, grounded answers >=90%, zero invented cost values and zero unauthorized actions on test suite. These are targets, not proof of production safety.
Build 100–300 independent cases covering inventory, stale data, unknown billing, unit mismatch, permissions, injection, runbook retrieval, incidents, task fit and Vietnamese questions. Use deterministic assertions for numbers/policy/tool args, human review for grounding; hold out families from training. Report numerator/denominator and failure examples; never silently discard failures.
CPU baseline: Q4 0.5B then 1.5B; 3B only if measured capacity. Candidate limits 2 GiB RAM, 2 threads, context 2048, concurrency 1, unload after task; benchmark on approved host, stop on resource pressure. Record model/version/hash, runtime, CPU, peak RSS, time-to-first-token, tok/s, task latency, quality, baseline and cost. Compare cold/warm. Do not claim hardware fits until measured.
V1 gate: policy denial incl stale/unknown, schema validation, budget atomicity, privacy, approval replay/expiry, timeout/cleanup, audit, rollback/restore drill, owner acceptance. Evidence files dated; no sensitive raw records.

[27 ca tiếng Việt, cách chấm và kế hoạch CPU](2026-12-19-vi.md) · chỉ tự thử trình chấm, chưa đo model.

[Rà vi v1 và chấm tập kín cục bộ](2026-12-19-heldout.md). Qwen2.5 là mốc tham chiếu đề xuất trước đây. Qwen3-1.7B GGUF là ứng viên mới cần đo cùng điều kiện. Chưa chọn model.
