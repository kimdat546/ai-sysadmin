"""Read-only runbook lookup and offline capacity advice. Never display raw responses."""
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import TypeAdapter

from app import capacity, capacity_advice
from app.registry import UtcTimestamp, now_utc
from app.retrieval import Parser, retrieve


@dataclass(frozen=True)
class Final:
    kind: Literal["abstain", "quote", "model"]
    text: str
    reason: str | None
    as_of: str | None
    id: str | None = None
    source_ref: str | None = None
    observed_at: str | None = None


@dataclass(frozen=True)
class Review:
    final: Final
    called: bool = False
    raw: str | None = field(default=None, repr=False)


def consult(question: str, now: str, respond: Callable[[str], str] | None = None) -> Review:
    """Inject an offline responder accepting the budgeted retrieval frame."""
    try:
        data, frame = retrieve(question, now)
    except (ValueError, OSError):
        return Review(Final("abstain", "Thiếu căn cứ", "invalid_input_or_fixture", None))

    instant = data["as_of"]
    hits = data["evidence"]
    if data["status"] != "có dẫn chứng" or data["reason"] or not hits:
        return Review(Final("abstain", "Thiếu căn cứ", data["reason"], instant))

    def sourced(kind, text, passage, reason=None):
        return Final(kind, text, reason, instant, passage["id"],
                     passage["source_ref"], passage["observed_at"])

    def cited(passage):
        return f"{passage['excerpt']} [{passage['id']}]"

    # Only exact extractive answers are verifiable here. Never repair a citation.
    raw = None
    reason = "no_responder"
    if respond is not None:
        try:
            candidate = respond(frame)
        except Exception:
            reason = "responder_error"
        else:
            reason = "unverified"
            if type(candidate) is str:
                raw = candidate
                for passage in hits:
                    if raw == cited(passage):
                        return Review(sourced("model", raw, passage), True, raw)

    passage = hits[0]
    return Review(sourced("quote", cited(passage), passage, reason),
                  respond is not None, raw)


def _reply(args):
    request = capacity_advice.parse_request(args.question, allow_hours=bool(args.machine_capacity))
    incident_query = capacity_advice.asks_incidents(args.question)
    source = args.fixture or args.snapshot or args.machine_evidence or args.machine_capacity
    if not request and not incident_query and not (source or args.evidence or args.finance):
        return asdict(consult(args.question, args.now).final), 0
    if not request and not incident_query:
        reason = "unsupported_question"
        hint = "Hỏi “Máy nào đang có sự cố?” hoặc nêu RAM và thời lượng như “4 GB trong 30 phút”."
    elif args.machine_capacity and (incident_query or args.evidence or args.finance):
        reason = "unsupported_evidence_combination"
        hint = "Tệp machine_capacity chỉ dùng tư vấn RAM, không ghép chứng cứ giá hay quyền."
    elif args.machine_evidence and (incident_query or args.evidence or args.finance):
        reason = "unsupported_evidence_combination"
        hint = "Tệp M6 chỉ dùng để tư vấn lịch sử, không ghép quyền, hóa đơn hay chẩn đoán sự cố hiện tại."
    elif not source:
        reason = "missing_source"
        hint = "Cần mẫu máy từ --fixture, --snapshot hoặc --machine-evidence."
    else:
        try:
            if args.machine_capacity:
                from app import machine_capacity
                now = now_utc() if args.now is None else TypeAdapter(UtcTimestamp).validate_python(args.now)
                reply = machine_capacity.advise(machine_capacity.read_file(args.machine_capacity), args.question,
                                               now=int(now.timestamp()))
                return dict(kind="rules", source="offline_file", model_called=False, executed=False, **reply), 0
            if incident_query:
                return capacity_advice.incident_answer(capacity.diagnose(args)), 0
            result = capacity.assess(args, *request)
        except capacity.EvidenceError as exc:
            reason = str(exc)
            hint = {
                "invalid_samples": "Kiểm tra mẫu máy bị thiếu, trùng, sai định dạng hoặc ở tương lai.",
                "invalid_limits": "Kiểm tra chứng cứ quyền và giá, nguồn, mã máy và thời điểm lấy mẫu.",
                "invalid_finance": "Kiểm tra nguồn, thời điểm, dữ liệu phí và quota thiếu hoặc mâu thuẫn.",
                "finance_scope": "Nguồn, nhà cung cấp hoặc dự án không khớp chứng cứ tài chính.",
            }[reason]
        except OSError:
            reason, hint = "unavailable", "Không đọc được tệp chứng cứ."
        except (ValueError, OverflowError):
            reason, hint = "invalid_request", "Kiểm tra giờ UTC và giới hạn tài nguyên."
            if args.machine_capacity:
                reason = "invalid_machine_capacity_or_request"
                hint = "Kiểm tra định dạng machine_capacity v1, giờ UTC và yêu cầu RAM."
            elif args.machine_evidence:
                reason = "invalid_machine_evidence_or_request"
                hint = "Kiểm tra định dạng machine_evidence v1, đơn vị, ba mã máy, giờ UTC và yêu cầu."
        else:
            return capacity_advice.answer(result), 0
    return dict(kind="abstain", text=f"Thiếu căn cứ. {hint} Không chạy tác vụ.",
                reason=reason, executed=False, model_called=False, fallback=False,
                **({"reserved": False, "execution_authorized": False} if args.machine_evidence or args.machine_capacity else {})), 2


def main(argv=None):
    parser = Parser(allow_abbrev=False, description="Tra hướng dẫn hoặc mô phỏng chọn máy từ tệp")
    parser.add_argument("question", help="Ví dụ “Máy nào đủ 4 GB RAM trong 30 phút?”")
    capacity.add_sources(parser, offline_only=True)
    parser.add_argument("--text", action="store_true", help="Chỉ in câu trả lời tiếng Việt")
    args = parser.parse_args(argv)
    if args.now is None and not args.machine_capacity:
        parser.error("--now required for this source")
    reply, code = _reply(args)
    print(reply["text"] if args.text else json.dumps(reply, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
