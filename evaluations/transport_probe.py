"""Mac parser probe only. Public constant, no model or heldout file access."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

from evaluations import blind_runner as r
from evaluations.heldout import require

p = r.p
TEXT = r.blind.frame(dict(question="  Vườn  🌿 e\u0301?", facts=["  Một   hai. "]))
FD = "/dev/fd/0"


def probe(root, exe, args, allow_fd):
    profile = r.profile(exe, root / "empty")
    if allow_fd:
        profile += f'(allow file-read* (literal "{FD}"))'
    cmd = ["/usr/bin/sandbox-exec", "-p", profile, str(exe)]
    if exe in p.HASHES:
        cmd.extend(["--offline", "-t", "1", "-tb", "1", "-ngl", "0", "--device", "none",
                    "--no-escape", *args, "--help"])
    else:
        require(exe == Path("/bin/cat"))
        cmd.extend(args)
    env = p.ENV | dict(HOME=str(root), TMPDIR=str(root))
    require("Vườn" not in repr((cmd, env)))
    with p.worker_input(TEXT) as channel:
        with subprocess.Popen(cmd, cwd=root, env=env, stdin=channel,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                out, err = child.communicate(timeout=5)
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
        left = channel.read()
    require(channel.closed and child.stdout.closed and child.stderr.closed)
    try:
        os.waitpid(child.pid, os.WNOHANG)
    except ChildProcessError:
        pass
    else:
        raise RuntimeError("unexpected child")
    if exe in p.HASHES:
        require(all(s.encode() not in out + err for s in ("Vườn", "🌿", "Một", "e\u0301")))
    return child.returncode, out, err, left


def main():
    local = Path(__file__).resolve().parents[1] / ".local"
    root = Path(tempfile.mkdtemp(dir=local, prefix="parser-"))
    (root / "empty").touch()
    raw = TEXT.encode()
    cat = Path("/bin/cat")
    require(probe(root, cat, [FD], True) == (0, raw, b"", b""))
    for exe, expected in p.HASHES.items():
        require(hashlib.sha256(exe.read_bytes()).hexdigest() == expected)
        code, out, err, left = probe(root, exe, ["--stdin"], False)
        require(left == raw)
        if exe.name == "llama-tokenize":
            require(code == 0 and b"--stdin" in out)
        else:
            require(code == 1 and b"invalid argument: --stdin" in err)
        args = ["--binary-file", FD]
        code, out, err, left = probe(root, exe, args, False)
        require(code != 0 and left == raw)
        code, out, err, left = probe(root, exe, args, True)
        require(code == 0 and not left and
                f"Read {len(raw)} bytes from binary file {FD}".encode() in err)
    print("Parser checks passed. Completion rejects --stdin. Token equivalence unknown.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Parser probe blocked") from None
