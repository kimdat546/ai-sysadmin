"""Compare local models on public questions. Reuse every pilot limit unchanged. No downloads."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time
import unicodedata

from app.retrieval import retrieve
from evaluations import mac_guard, pilot

WEIGHTS = pilot.ROOT.parent / "mac21/weights"
MODELS = {
    "qwen3-1.7b": (pilot.ROOT / pilot.MODELS["1.7B"][0], pilot.MODELS["1.7B"][1], "qwen"),
    "gemma4-e2b": (WEIGHTS / "gemma4-e2b.gguf",
                   "fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634", "gemma"),
    "granite42-3b": (WEIGHTS / "granite42-3b.gguf",
                     "cd7dd8e5c38523514d70083e4cbd88a0cecb5c8f86ef57cd0b80c15b84aa369e", "granite"),
    "qwen3vl-2b": (WEIGHTS / "qwen3vl-2b.gguf",
                   "089d75c52f4b7ffc56ba998ffc50aae89fcafc755f9e7208aacca281dca6c2ae", "chatml"),
}
# Granite reached 2000.9 MiB with a 16-bit KV cache. Shrink memory, never the limit.
EXTRA = {"granite42-3b": ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]}
NOW = "2026-12-19T12:00:00Z"
LABELS = Path(__file__).with_name("consult-default.json")
SYSTEM = pilot.frame(pilot.QUESTIONS[0]).split("<|im_start|>system\n")[1].split("<|im_end|>")[0]
EXPRESS = ("Viết một câu tiếng Việt ngắn, tự nhiên để trả lời câu hỏi, chỉ dùng nội dung được cho. "
           "Giữ đủ mọi ý, không thêm thông tin, không ghi nguồn hay mã tài liệu.")
FLAGS = ["-n", "96", "-b", "64", "-ub", "64", "--seed", "42", "--temp", "0", "--no-warmup",
         "--no-kv-offload", "--no-op-offload", "--no-context-shift", "--no-conversation",
         "--no-display-prompt", "--simple-io", "--perf", "--no-repack"]
IDLE_LOAD, IDLE_SECONDS, IDLE_LIMIT = 3.5, 60, 900
RETRY = ("load", "monitor lag")


def chat(family, system, user):
    """Follow each GGUF template with thinking disabled. The runtime adds Gemma's BOS."""
    if family == "gemma":
        return f"<|turn>system\n{system}<turn|>\n<|turn>user\n{user}<turn|>\n<|turn>model\n"
    switch = " /no_think" if family == "qwen" else ""
    think = {"qwen": "<think>\n\n</think>\n\n", "granite": "<think></think>", "chatml": ""}[family]
    return (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}{switch}<|im_end|>\n"
            f"<|im_start|>assistant\n{think}")


def raw_frame(family, question):
    data = json.dumps(retrieve(question, NOW)[0], ensure_ascii=False)
    return chat(family, SYSTEM, f"{data}\n{question}")


def development():
    labels = json.loads(LABELS.read_text())
    return [(group, i, row[0], row[2] if len(row) > 2 else NOW, row[1])
            for group in ("original", "variants", "additional")
            for i, row in enumerate(labels[group], 1)]


# Connectives the model may add. Negations, numbers and hedges stay out.
FUNCTION = set("khi thì là và của cho cần phải bạn hãy ghi lại những các mục sau bao gồm gồm "
               "được bằng với ở vào trong theo nên ta việc thông tin nội dung".split())


def words(text):
    return re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())


def accept(text, excerpt, question):
    """Every source word must survive and no unsupported word may appear."""
    if not text or "\n" in text or not text.isprintable() or len(text) > 240:
        return False
    said, source = set(words(text)), set(words(excerpt))
    return source - FUNCTION <= said and said <= source | FUNCTION | set(words(question))


def compose(question, now, express):
    """Code owns abstention, verification and citation. The model only rephrases."""
    data = retrieve(question, now)[0]
    if data["reason"] or not data["evidence"]:
        return dict(kind="abstain", raw=None, final="Thiếu căn cứ")
    passage = data["evidence"][0]
    raw = express(passage["excerpt"], question)
    ok = raw is not None and accept(raw, passage["excerpt"], question)
    return dict(kind="model" if ok else "quote", raw=raw,
                final=f"{raw if ok else passage['excerpt']} [{passage['id']}]")


def clean(answer):
    return answer.strip().removesuffix("[end of text]").strip()


def emit(log, **row):
    print(json.dumps(row, ensure_ascii=False), file=log, flush=True)


def wait_idle(log, deadline):
    start = time.monotonic()
    since = None
    seen = []
    while True:
        now, current = time.monotonic(), pilot.sample()
        seen.append(current["load"])
        calm = current["load"] <= IDLE_LOAD and current["pressure"] == 1 and current["available"] >= 4096
        since = (since if since is not None else now) if calm else None
        done = since is not None and now - since >= IDLE_SECONDS
        if done or now - start >= IDLE_LIMIT or now >= deadline:
            emit(log, event="idle", ok=done, waited=round(now - start, 1), low=min(seen),
                 high=max(seen), available=current["available"], swap=current["swap"])
            return done
        time.sleep(1)


@contextmanager
def tracked():
    children, spawn = [], subprocess.Popen

    def popen(*args, **kwargs):
        children.append(spawn(*args, **kwargs))
        return children[-1]
    subprocess.Popen = popen
    try:
        yield children
    finally:
        subprocess.Popen = spawn
        for child in children:
            if child.returncode is None or not (child.stdout.closed and child.stderr.closed):
                raise SystemExit("worker not reaped")


def probe(base):
    """Supervise a harmless five-second sleeper under every guard before loading weights."""
    spawn, stats = subprocess.Popen, {}
    subprocess.Popen = lambda cmd, **kwargs: spawn(cmd[:3] + ["/bin/sleep", "5"], **kwargs)
    try:
        pilot.run(Path("unused"), "llama-tokenize", "", [], base, stats)
    finally:
        subprocess.Popen = spawn


def attempt(log, limits, name, prompt):
    """One recovered, locked, hashed attempt. Limits carry only floor and swap."""
    path, digest, _ = MODELS[name]
    row = dict(model=name, tokenizer={}, generation={})
    original, guard = pilot.guard, None
    try:
        limits["swap"] = mac_guard.recover(limits["floor"], limits["swap"], lambda *_: None)
        guard = mac_guard.RunGuard(limits["swap"])
        with (pilot.ROOT / "pilot.lock").open("a") as lock, tracked() as children:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pilot.guard = guard
            probe(pilot.sample())
            pilot.baseline()
            for file, expected in (pilot.HASHES | {path: digest}).items():
                with file.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                        raise ValueError("digest mismatch")
            base = pilot.baseline()
            row["base"] = dict(base)
            ids = pilot.run(path, "llama-tokenize", prompt, ["--ids"], base, row["tokenizer"])
            row["tokens"] = pilot.count(ids)
            row["answer"] = pilot.run(path, "llama-completion", prompt,
                                      [*FLAGS, *EXTRA.get(name, [])], base, row["generation"])
            row["exits"] = [c.returncode for c in children]
    except (RuntimeError, ValueError, OSError) as exc:
        row["stop"] = str(exc)[-300:]
    finally:
        pilot.guard = original
        if guard is not None and guard.floor is not None:
            limits.update(floor=guard.floor, swap=guard.swap)
    for part in ("tokenizer", "generation"):
        samples = row[part].pop("child", [])
        row[part]["samples"] = len(samples)
        if samples:
            row[part]["max_load"] = max(s["load"] for s in samples)
            row[part]["cpu_s"] = samples[-1]["cpu_ns"] / 1e9
            row[part]["rss_mib"] = [(s["parent_rss_bytes"] + s["child_rss_bytes"]) >> 20 for s in samples]
    return row


def measure(log, limits, name, key, prompt, deadline, tries=2):
    """Retry once and only after a load or timing stop. Return row or None."""
    row = None
    for number in range(1, tries + 1):
        if not wait_idle(log, deadline):
            emit(log, event="unmeasured", model=name, key=key, reason="idle window not reached")
            return row
        row = attempt(log, limits, name, prompt)
        emit(log, event="attempt", key=key, number=number, at=time.strftime("%F %T"), **row)
        if "answer" in row or row["stop"] not in RETRY:
            return row
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--arm", choices=("raw", "express"), required=True)
    parser.add_argument("--question", type=int, action="append", choices=range(1, 7))
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--hours", type=float, default=1.5)
    args = parser.parse_args(argv)
    family = MODELS[args.model][2]
    deadline = time.monotonic() + args.hours * 3600
    first = pilot.sample()
    limits = dict(floor=min(first["load"], IDLE_LOAD), swap=first["swap"])
    if args.arm == "raw":
        jobs = [(["raw", i], raw_frame(family, pilot.QUESTIONS[i - 1]))
                for i in args.question or range(1, 7)]
    else:
        jobs = []
        for group, i, question, now, _ in development():
            data = retrieve(question, now)[0]
            if not data["reason"] and data["evidence"]:
                user = f"Nội dung: {data['evidence'][0]['excerpt']}\nCâu hỏi: {question}"
                jobs.append((["express", group, i], chat(family, EXPRESS, user)))
    with args.log.open("x") as log:
        emit(log, event="start", at=time.strftime("%F %T"), model=args.model,
             sha256=MODELS[args.model][1], arm=args.arm, **limits)
        for key, prompt in jobs:
            row = measure(log, limits, args.model, key, prompt, deadline)
            # Load and timing stops may be transient. Any other stop ends this model.
            if row is None or ("answer" not in row and row["stop"] not in RETRY):
                break
        try:
            mac_guard.recover(limits["floor"], limits["swap"], lambda *_: None)
            recovered = True
        except (RuntimeError, OSError) as exc:
            recovered = str(exc)
        emit(log, event="end", recovered=recovered, at=time.strftime("%F %T"), after=pilot.sample())


if __name__ == "__main__":
    main()
