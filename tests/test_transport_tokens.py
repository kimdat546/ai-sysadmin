"""Public-only transport rehearsal. No model, real questions or labels."""
import sys

import pytest

from evaluations import transport_probe as t


@pytest.mark.parametrize("candidate", ["[1,2,3]", "[2,1,3]", "[1,2]", "[1,true,3]", "[]"])
def test_public_probe(candidate, capsys):
    stages = []
    calls = []
    channels = []

    def phase(tool, flags, binary):
        with t.p.worker_input(t.TEXT) as pipe:
            channels.append(pipe)
            raw = pipe.read()
        assert raw == t.TEXT.encode("utf-8")
        assert raw.endswith(b"</think>\n\n") and b"<|im_end|>" in raw
        assert "  Vườn  🌿 e\u0301?".encode() in raw
        calls.append((tool, flags, binary))
        if len(calls) == 1:
            return "[1, 2, 3]"
        if len(calls) == 2:
            return candidate
        return t.TEXT

    if candidate == "[1,2,3]":
        assert t.check_public_tokens(phase, stages.append) is None
        assert stages[-3:] == ["tokenizer_match", "completion_worker", "completion_ids_unknown"]
        assert calls[2:] == [("llama-completion", t.r.FLAGS, True)]
    else:
        with pytest.raises(ValueError):
            t.check_public_tokens(phase, stages.append)
        assert len(calls) == 2
        invalid = candidate in ("[]", "[1,true,3]")
        assert stages[-1] == ("fd_validation_failed" if invalid else "token_mismatch")
    assert calls[:2] == [("llama-tokenize", ["--ids"], mode) for mode in (False, True)]
    assert all(pipe.closed for pipe in channels)
    assert capsys.readouterr() == ("", "")


@pytest.mark.skipif(sys.platform != "darwin", reason="Seatbelt")
def test_public_fd_bytes(tmp_path):
    (tmp_path / "empty").touch()
    cat = t.Path("/bin/cat")
    for args, allow_fd in [([], False), ([t.FD], True)]:
        code, out, err, left = t.probe(tmp_path, cat, args, allow_fd)
        assert code == 0 and not err and not left
        assert out == t.TEXT.encode("utf-8")


def test_completion_failure_after_match(capsys):
    stages = []

    def phase(tool, flags, binary):
        if tool == "llama-completion":
            raise RuntimeError("worker failed")
        return "[42]"

    with pytest.raises(RuntimeError, match="completion failed"):
        t.check_public_tokens(phase, stages.append)
    assert stages[-3:] == ["tokenizer_match", "completion_worker", "completion_worker_failed"]
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("source", ["stdin", "fd"])
@pytest.mark.parametrize("step", ["worker", "validation"])
def test_tokenizer_failure_is_redacted(source, step, capsys):
    stages = []

    def phase(tool, flags, binary):
        assert tool == "llama-tokenize"
        if binary != (source == "fd"):
            return "[123456]"
        if step == "worker":
            raise RuntimeError(t.TEXT)
        return "[123456," + t.TEXT

    with pytest.raises((RuntimeError, ValueError)) as error:
        t.check_public_tokens(phase, stages.append)
    assert stages[-1] == f"{source}_{step}_failed"
    assert str(error.value) in {"tokenizer failed", "invalid tokenizer output"}
    assert "123456" not in repr(stages) and t.TEXT not in repr(stages)
    assert capsys.readouterr() == ("", "")
