"""Offline lookup in one reviewed synthetic Vietnamese fixture."""
import argparse
import json
import os
import re
import stat
import unicodedata
from datetime import timedelta
from hashlib import sha256
from pathlib import Path

from pydantic import Field, TypeAdapter

from app.contracts import Strict
from app.json_input import strict_json
from app.registry import Slug, UtcTimestamp

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DIGEST = "7d9970218c20764573dd43fafa193a4a4698caa67315e069fb693e69b1e31579"
MAX_BYTES = 8192
MAX_OUTPUT = 2048
TTL = timedelta(days=30)
CONTEXT = 2048
RESERVE = 256


class Passage(Strict):
    id: Slug
    source_ref: Slug
    observed_at: UtcTimestamp
    topic: str = Field(min_length=1, max_length=64)
    excerpt: str = Field(min_length=1, max_length=240)


def load_public():
    # No directory scan, caller-selected path or symlink traversal.
    directory = os.open(FIXTURES, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
        with os.fdopen(os.open("runbooks.vi.json", flags, dir_fd=directory), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError("expected regular file")
            raw = stream.read(MAX_BYTES + 1)
    finally:
        os.close(directory)
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("unreviewed fixture")
    return TypeAdapter(tuple[Passage, ...]).validate_json(strict_json(raw, max_bytes=MAX_BYTES))


def fold(text):
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def check_budget(input_tokens, output_tokens=0):
    """Synthetic counts only. Input includes the entire frame and evidence."""
    if type(input_tokens) is not int or not 1 <= input_tokens <= CONTEXT - RESERVE:
        raise ValueError("input exceeds synthetic budget or is invalid")
    if type(output_tokens) is not int or not 0 <= output_tokens <= RESERVE:
        raise ValueError("invalid synthetic response length")


def lookup(question, now):
    if not 1 <= len(question) <= 256 or not question.isprintable() or not question.strip():
        raise ValueError("invalid question")
    instant = TypeAdapter(UtcTimestamp).validate_python(now)
    query = fold(question).rstrip("?.! ")
    if re.fullmatch(r"(?:thoi han )?luu so truc(?: bao lau)?", query):
        query = "luu so truc"
    elif re.fullmatch(r"(?:khi )?ban giao ca can ghi gi", query):
        query = "ban giao ca"
    else:
        query = re.sub(r"^(?:cach|huong dan|quy trinh|khi) ", "", query)
        query = re.sub(r" (?:nhu the nao|ra sao|can lam gi|the nao)$", "", query)
    hits = [p for p in load_public() if fold(p.topic) == query]
    if not hits:
        reason = "không khớp"
    elif any(p.observed_at > instant for p in hits):
        reason = "nguồn ở tương lai"
    elif len({p.excerpt for p in hits}) > 1:
        reason = "nguồn mâu thuẫn"
    elif any(instant - p.observed_at > TTL for p in hits):
        reason = "nguồn quá hạn"
    else:
        reason = None

    result = {
        "status": "thiếu căn cứ" if reason else "có dẫn chứng",
        "reason": reason,
        "as_of": instant.isoformat(),
        "source": "fixture",
        "evidence": [p.model_dump(mode="json", exclude={"topic"}) for p in hits],
    }
    encoded = json.dumps(result, ensure_ascii=False)
    if len(encoded.encode()) + 1 > MAX_OUTPUT:
        raise ValueError("output too large")
    # One UTF-8 byte per fake token, including JSON framing.
    frame = json.dumps({"question": question, "data": result}, ensure_ascii=False)
    check_budget(len(frame.encode()))
    return encoded


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Câu hỏi, giờ UTC, dữ liệu hoặc giới hạn không hợp lệ.\n")


def main(argv=None):
    parser = Parser(allow_abbrev=False)
    parser.add_argument("question")
    parser.add_argument("--now", required=True)
    args = parser.parse_args(argv)
    try:
        print(lookup(args.question, args.now))
    except (ValueError, OSError):
        parser.error("invalid input")


if __name__ == "__main__":
    main()
