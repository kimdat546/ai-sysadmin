"""Read-only public fixture advice. Only Final is intended for display."""
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Literal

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


def main(argv=None):
    parser = Parser(allow_abbrev=False)
    parser.add_argument("question")
    parser.add_argument("--now", required=True)
    args = parser.parse_args(argv)
    print(json.dumps(asdict(consult(args.question, args.now).final), ensure_ascii=False))


if __name__ == "__main__":
    main()
