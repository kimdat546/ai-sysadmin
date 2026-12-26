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

## SYS-018 · Phiếu rà trước huấn luyện

**Chưa đủ bằng chứng cho V0.7 tại 4338ff9.** Trong Git chỉ thấy [bộ kiểm metadata](../evaluations/manifest.py) và [ba dòng giả trong test](../tests/test_manifest.py) dùng các tham chiếu demo. Chưa thấy manifest được duyệt kèm bằng chứng quyền và nhãn, bộ chia độc lập hoặc thẻ model đã huấn luyện. Mốc 100–300 ca là hướng khởi đầu. Ba dòng chỉ là mức tối thiểu của schema.

### Nguồn công khai đã dùng trong phát triển

| Nguồn công khai | Nhãn, quan hệ giữa các ca và giới hạn sử dụng |
|---|---|
| [vi v1](../evaluations/vi.py) và [máy mẫu](../fixtures/machines.json) | v01–21 đối chiếu chọn máy với `recommend`, lấy một phần bằng chứng từ chính hàm này. v22 dùng mock, v23–27 kiểm từ chối. [Rà 27 object](../evaluations/2026-12-19-heldout.md) kiểm lại phép tính bởi cùng tác giả. Theo [giao thức v1](../evaluations/2026-12-19-vi.md), giữ cả họ ngoài train/dev và prompt. Dùng để kiểm trình chấm, không tuyên bố đánh giá độc lập. |
| [Năm đoạn hướng dẫn](../fixtures/runbooks.vi.json) và [sáu câu pilot](../evaluations/pilot.py) | Sổ tay, nguồn và giờ đều giả lập. Đã dùng cho truy xuất, ví dụ và nhiều lượt trên Mac, E480, ARM64. [Replay E480](../evaluations/replay.py) và [replay cloud](../evaluations/cloud_consult.py) dùng lại câu gốc. Đổi máy, khung prompt hay lần sinh không tạo ca độc lập. |
| [Đối chứng consult](../evaluations/consult-default.json) | `original` là sáu câu trên. Trong sáu `variants`, **3 và 4** đã dùng [chẩn đoán và sửa “phải”](../evaluations/2026-12-20-cloud-control.md) sau đăng ký. Tám `additional` cùng fixture. Cả 20 là ca phát triển dù đã [khóa nhãn](../evaluations/2026-12-20-consult-plan.md). Ca bổ sung 3 và 4 trùng câu, cách nhau 1 µs ở biên TTL, khác kết quả nhưng cùng họ. |
| [Bản ghi thử](../evaluations/2026-12-20-cloud-trial.jsonl) và [bản rút gọn](../evaluations/consult-control.jsonl) | Đối chiếu theo nhóm và chỉ số. Bản rút gọn lấy lại 12 hàng, bỏ smoke và số đo. `raw` là phản hồi, `final` có thể do quy tắc trích hoặc từ chối. Không lấy chúng làm nhãn đã xác minh hay suy quyền train từ việc công bố. |
| [31 ca sự cố](../fixtures/incidents.json) và [trình chấm](../evaluations/incidents.py) | Nhãn viết theo đặc tả tại 738f438. Cùng bộ đã chỉ ra 8 nhãn bị bỏ sót rồi dùng [đo lại sau sửa](sessions/2026-12-20-incidents.md). [Đối chiếu từng ca](../evaluations/2026-12-20-incident-review.md) ghi rõ ngưỡng giả định. Giữ cho hồi quy, chưa có nhãn lịch sử độc lập. |
| [Fixture khác](../fixtures), bài tập và [test](../tests) | Dữ kiện, ví dụ đã dạy và kỳ vọng kiểm thử có thể dùng chung máy, quy tắc hoặc tình huống. Không đếm mỗi tệp hay mỗi assertion thành một ca mới. Chưa có bằng chứng quyền train và xác minh nhãn theo từng đầu vào. |

**Trùng cơ chế dù khác câu.** Đối chiếu v01–04 với [ví dụ CLI](../README.md) và [test capacity](../tests/test_capacity.py) ở hai ngưỡng RAM 4578 và 4916 MiB. v13, v15 và v20 cũng kiểm thiếu quyền, giá và RAM trên các nguồn khác nhau. Khi rà v09–11, phân biệt hạn 24 giờ của advisor với mốc 900 giây của telemetry. Không chép nhãn giữa hai hợp đồng.

**Giờ xét khác giờ quan sát.** Cả 31 hàng sự cố dùng chung [mẫu Dashboard](../fixtures/dashboard.json), [giới hạn](../fixtures/capacity-limits.json) và [tài chính](../fixtures/capacity-finance.json) cho yêu cầu 4 GB trong 30 phút. Các ca `before-expiry`, `expiry` và `old` đổi giờ xét `now`. Giờ quan sát máy vẫn là 06:00 UTC ngày 20/12/2026 cho cả bộ. Chỉ với nguồn này không thể tách ba khoảng quan sát liên tiếp theo `audit`.

[Tập kín v1](../evaluations/2026-12-19-heldout.md) dành riêng cho giao thức đánh giá của nó. Giữ khóa, không nhập vào train/dev, RAG, ví dụ hay mặc nhiên coi là split test của classifier. Phiếu này chỉ dùng mô tả công khai, không xác nhận nội dung, nhãn hoặc tính độc lập của bộ kín.

### Đối chiếu một ca với hồ sơ nguồn

Dùng cột cuối để ghi tham chiếu đã kiểm hoặc điều còn thiếu trong bản làm việc riêng. Đây là hướng dẫn đọc hồ sơ, không phải JSON để nạp. Không đưa nội dung riêng, nhãn kín hoặc chứng từ nhạy cảm vào Git.

| Mục | Đối chiếu với [Case và audit](../evaluations/manifest.py) | Kết quả của người rà |
|---|---|---|
| Nhận diện | `version` của manifest, `case_id`, `domain`, `family`. Lần về đúng phiên bản nguồn và đầu vào đã làm sạch. Với ca ghép, tính cả dữ kiện nền, thay đổi, giờ xét và tham số quyết định kết quả. | — |
| Quyền | Kiểm căn cứ sở hữu hoặc điều khoản cho phép **huấn luyện** với nguồn và phần dẫn xuất, kể cả đầu ra nhà cung cấp nếu có. Khớp đúng bộ `(source_ref, license_ref, input_sha256, rights_review)` trong `rights`. | — |
| Nhãn | So tool, đối số, nhãn hoặc đáp án và chứng cứ với phép kiểm thực tế. Đối chiếu đúng bộ `(input_sha256, label_sha256, verification, label_review)` trong `labels`. `verification` nhận `human`, `rule` hoặc `test`. Ghi rõ nếu cùng quy tắc vừa sinh vừa chấm nhãn. | — |
| Chia tập | `observed_at` UTC của quan sát, `split` và họ tình huống. So với các ca đã dạy, đã thử và đã dùng sửa mã ở trên. Gom cả biến thể đổi tên, viết lại, đổi đơn vị hoặc thời điểm mà vẫn cùng cơ chế. | — |

Hai tập bằng chứng do bên rà cung cấp độc lập với manifest. Không dựng chúng từ các dòng đang xét. Thiếu căn cứ thì để chưa xác minh. Với quyền và nhãn, `audit` chỉ kiểm tra hai bộ giá trị có trong các tập tương ứng. Hàm không đọc nội dung, xác thực người duyệt, giấy phép, cách gán họ hoặc tính lại hai SHA-256. Đối chiếu đúng chuỗi byte đã dùng để băm từng phần. Hash cả tệp, khung callback hay bản ghi sinh không thay được hai digest này.

### Kiểm cả phiên bản và tái lập kết quả

- [Schema](../app/contracts.py) cấm trường thừa. JSON UTF-8 tối đa 1.000.000 byte gồm `version` và `cases` (3–1000 hàng). [Slug](../app/registry.py) theo `^[a-z][a-z0-9-]{0,63}$`, SHA-256 gồm 64 ký tự hex thường. Nội dung, tool, đáp án và rủi ro nằm trong hồ sơ ca theo spec, không thêm vào JSON metadata.
- Toàn manifest phải có đủ ba tập, không lặp ID hoặc hash đầu vào kể cả trong một tập. Mỗi `family` chỉ ở một tập. Phải có `max(train) < min(dev)` và `max(dev) < min(test)` theo giờ quan sát. Không lấy giờ chạy lại hay dời giờ giả để qua kiểm tra. Khác hash vẫn có thể trùng nghĩa. Bộ kiểm không so với các phiên bản trước hay lịch sử phơi nhiễm. Giữ test độc lập và khóa khỏi quá trình tinh chỉnh.
- Đối chiếu `version`, `counts` từng tập và `digest` trả về. Digest là SHA-256 của JSON từ `model_dump(mode="json")`, sắp khóa, phân cách bằng dấu phẩy và hai chấm, mã hóa UTF-8, giữ thứ tự hàng. Đảo hàng đổi digest. Kể cả khi khớp, `training_authorized=False`.

### Khi có ứng viên

Đối chiếu [Candidate và compare](../evaluations/manifest.py) với thẻ model. Gắn `dataset_digest` với manifest, `artifact_digest` với SHA-256 kiểm từ artifact, `code_commit` với mã 40 hex, `hardware_ref`, `parameters_ref` và `evaluation_ref` với phần cứng, môi trường, tham số và kết quả có thể tái lập.

So baseline quy tắc và ứng viên trên **cùng nhiệm vụ, cùng ID của tập test đã khóa và cùng cách chấm**. Ví dụ, điểm trích dẫn của consult hay điểm phân loại đa nhãn sự cố không đo khả năng phân loại ý định. Giữ cả lỗi và ca thiếu trong mẫu số. Kiểm `baseline_correct`, `candidate_correct`, `evaluated` với kết quả từng ca. Mẫu số bằng nhau không chứng minh đã dùng cùng đề.

`compare` kiểm digest được truyền vào, giới hạn số đúng và mẫu số bằng số ca test. `version` phải khác `current_version`, `rollback_version` phải trỏ về đúng bản hiện hành. Đối chiếu bản đó còn dùng được để quay lui nếu suy giảm. Hàm không nạp artifact, chạy baseline hay thực hiện rollback. Tăng số đúng chỉ trả `review`, hòa hoặc giảm trả `retain`. Bản đang dùng giữ nguyên, `promoted=False`. Giá trị `rules` trong test chỉ là ví dụ.
