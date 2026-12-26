"""Shared strict, bounded JSON boundary for offline inputs."""
import json
import math

MAX_DEPTH = 16


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _integer(value, digits):
    if len(value.lstrip("-")) > digits:
        raise ValueError("JSON integer too large")
    return int(value)


def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("nonfinite JSON number")
    return number


def _constant(value):
    raise ValueError("nonfinite JSON number")


def strict_json(raw, *, max_bytes, integer_digits=20):
    """Normalize valid UTF-8 JSON; reject ambiguous or excessively deep input."""
    try:
        if isinstance(raw, str):
            raw = raw.encode("utf-8")
        if not isinstance(raw, bytes) or len(raw) > max_bytes:
            raise ValueError("JSON input too large or invalid type")
        parsed = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                            parse_int=lambda token: _integer(token, integer_digits), parse_float=_finite, parse_constant=_constant)
        stack = [(parsed, 1)]
        while stack:
            value, depth = stack.pop()
            if depth > MAX_DEPTH:
                raise ValueError("JSON nesting too deep")
            if isinstance(value, dict):
                for key in value:
                    key.encode("utf-8")
                stack.extend((item, depth + 1) for item in value.values())
            elif isinstance(value, list):
                stack.extend((item, depth + 1) for item in value)
            elif isinstance(value, str):
                value.encode("utf-8")
        return json.dumps(parsed, ensure_ascii=False, allow_nan=False)
    except (UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("invalid JSON encoding or nesting") from exc
