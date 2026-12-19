# AI Academy / training — proposed
Teacher AI supports curriculum, examples, code, review and exam design; student is a local small model or classical ML model. RAG and prompt examples do not change weights. No automatic retraining or assumption outputs are true. Use provider outputs for model training only when terms and rights permit; otherwise use owned data, licensed documentation, deterministic generators and human-authored labels. Keep private telemetry local.
## Curriculum
SYS101 Linux; SYS102 CPU/RAM/disk; SYS103 networking; SYS104 Docker; SYS105 logs/incidents; SYS106 cloud; SYS107 FinOps; SYS108 security/policy; SYS109 scheduling; SYS110 AI gateway; SYS111 infrastructure-specific; SYS112 mixed cases. Start 100–300 verified cases; 10,000 eventual illustrative scale only, not target required for release.
## Dataset and training
Record case_id, domain, source/license, sanitized input, expected tool/arguments, label/answer/evidence, verification method, risk, version, split. Separate train/dev/test by incident family/time to avoid leakage; lock held-out test. Human/rule/test validate, teacher not sole judge. No raw production data or secrets in Git. Dataset manifest/checksum, model card, hardware, code commit, hyperparameters, metrics and rollback pointer.
## Stages
1. Rules/FTS and deterministic tools. 2. CPU local LLM baseline (Qwen2.5 0.5B/1.5B/3B candidates; compare current alternatives when testing). 3. Train TF-IDF + logistic regression intent classifier, then anomaly/incident models and resource estimator only when data sufficient. 4. Compare with rules and held-out tests. 5. Optional LoRA/distillation if gains and rights/capacity justify. 6. Promote only after review; rollback to previous model on regression.
## Example synthetic case
RAM available 250/8192 MB, swap 85%, 2 recent OOM events: memory pressure suspected/critical per proposed rules; deny new jobs, investigate. CPU low does not prove healthy. Verify recency and policy. Label comes from testable rule, not teacher opinion.

## Bài tập chọn máy cho V0.3

Dùng fixture tổng hợp trong [hướng dẫn](V01_OFFLINE.md) làm bài tập giải thích. Yêu cầu học viên tính RAM dự phòng, so sánh hai máy cùng phí, giải thích vì sao phải loại máy thiếu giá và thử lại khi mọi quan sát đã cũ. Đối chiếu với các trường JSON `ranking`, `reasons`, `selected` và phép tính độc lập. Sai nếu gán giá 0 cho dữ liệu chưa rõ hoặc coi mô phỏng là quyền thực thi. Tách các ca đã dùng để dạy khỏi tập benchmark. Chưa huấn luyện hay đo model local trong V0.1.
