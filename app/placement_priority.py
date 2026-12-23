"""Offline, short-job placement advice. No provider, executor or account access."""
import argparse
import json
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from app import advisor, machine_capacity as mc
from app.contracts import Strict


class Work(Strict):
    kind: Literal["http", "cron", "repo-job", "generic"] | None = None
    repo: Literal["public", "private", "none"] | None = None
    sensitive: bool | None = None
    internal_network: bool | None = None
    ram_mb: Annotated[int, Field(gt=0, le=1_000_000_000)] | None = None
    minutes: Annotated[int, Field(gt=0)] | None = None
    worker_cpu_ms: Annotated[int, Field(ge=0)] | None = None
    requests_per_day: Annotated[int, Field(gt=0)] | None = None
    docker_credit_usd: Annotated[Decimal, Field(ge=0, max_digits=15, decimal_places=6, allow_inf_nan=False)] | None = None
    workers_quota_exhausted: bool = False
    private_compute_exhausted: bool = False


CF, DOCKER, GH = "cloudflare-workers-free", "docker-sandbox-cloud", "github-actions"
NAMES = {CF: "Cloudflare Workers Free", DOCKER: "Docker Sandbox cloud", GH: "GitHub Actions",
         "vps": "VPS", "thinkpad-e480": "ThinkPad", "mac": "Mac"}
DOCKER_BILLING_WARNING = ("Nếu hết credit giữa chừng, sandbox vẫn chạy và có thể bị tính phí; "
                          "hãy dừng sandbox khi xong việc.")
LABEL = {"suitable": "phù hợp", "unsuitable": "không phù hợp", "unknown": "chưa rõ"}
FIELDS = {"kind": "loại việc (HTTP nhẹ, cron, job của repo hay việc chung)",
          "repo": "repo public/private hay không dùng repo",
          "sensitive": "có dữ liệu riêng hoặc secret không", "internal_network": "có cần mạng nội bộ không",
          "ram_mb": "RAM cần (MB)", "minutes": "thời lượng (phút)"}


def _site(site, status, reason, *, conditional=False):
    row = dict(site=site, status=status, reason=reason, conditional=conditional)
    if site == DOCKER:
        row["billing_warning"] = DOCKER_BILLING_WARNING
    return row


def _workers(w):
    if w.kind not in ("http", "cron"):
        return _site(CF, "unsuitable", "chỉ xét HTTP nhẹ hoặc cron tương thích Workers")
    if w.ram_mb > 128:
        return _site(CF, "unsuitable", "vượt 128 MB RAM mỗi isolate")
    if w.kind == "cron" and w.minutes > 15:
        return _site(CF, "unsuitable", "cron vượt 15 phút thời gian thực mỗi lần")
    if w.worker_cpu_ms is not None and w.worker_cpu_ms > 10:
        return _site(CF, "unsuitable", "vượt 10 ms CPU mỗi lần gọi")
    if (w.requests_per_day is not None and w.requests_per_day > 100_000) or w.workers_quota_exhausted:
        return _site(CF, "unsuitable", "vượt hoặc đã hết hạn mức request trong ngày")
    missing = [label for value, label in [(w.worker_cpu_ms, "CPU mỗi lần gọi (ms)"),
                                           (w.requests_per_day, "số request cần mỗi ngày")] if value is None]
    if missing:
        return _site(CF, "unknown", "cần khai báo " + " và ".join(missing))
    return _site(CF, "unknown", "nằm trong trần của Workers Free; cần kiểm tra quota request còn lại",
                 conditional=True)


DOCKER_SIZES = (("micro", 1, 2), ("small", 2, 4), ("medium", 4, 8), ("large", 8, 16), ("xl", 16, 32))


def _required_bytes(w):
    return mc.capacity_job(w.ram_mb * 1_000_000, w.minutes).required_mib * advisor.BYTES_PER_MIB


def _docker(w):
    demand = _required_bytes(w)
    size = next((s for s in DOCKER_SIZES if s[2] * 2**30 >= demand), None)
    if size is None:
        return _site(DOCKER, "unsuitable", "RAM kể cả dự phòng vượt cỡ lớn nhất (32 GiB)")
    name, cpus, gib = size
    seconds = 60 * w.minutes
    # USD 0.07/vCPU-hour; integer arithmetic, round up to one microdollar.
    micros = -(-(70_000 * cpus * seconds) // 3600)
    estimate = format(Decimal(micros) / 1_000_000, "f")
    why = f"{name} ({cpus} vCPU, {gib} GiB), ước dùng {estimate.replace('.', ',')} USD credit compute"
    if w.docker_credit_usd is None:
        row = _site(DOCKER, "unknown", why + "; cần kiểm tra credit còn lại", conditional=True)
    elif w.docker_credit_usd * 1_000_000 < micros:
        row = _site(DOCKER, "unsuitable", why + "; credit khai báo không đủ, bỏ qua")
    else:
        row = _site(DOCKER, "suitable", why + "; credit khai báo đủ cho ước tính")
    return {**row, "estimate": {"size": name, "vcpus": cpus, "ram_gib": gib, "seconds": seconds,
                                 "required_bytes_with_headroom": demand, "credit_usd": estimate}}


def _actions(w):
    if w.kind != "repo-job" or w.repo == "none":
        return _site(GH, "unsuitable", "không phải job phát triển phần mềm của chính repo")
    ram_gb = 16 if w.repo == "public" else 8
    if _required_bytes(w) > ram_gb * 10**9:
        return _site(GH, "unsuitable", f"RAM kể cả dự phòng vượt {ram_gb} GB của runner Linux chuẩn")
    if w.repo == "public":
        return _site(GH, "suitable", "job của repo public vừa runner Linux chuẩn; compute không tính phí")
    if w.private_compute_exhausted:
        return _site(GH, "unsuitable", "đã hết phần compute bao gồm cho repo private")
    return _site(GH, "unknown", "job vừa runner Linux chuẩn nhưng chưa biết quota compute còn lại cho repo private",
                 conditional=True)


def _locals(report, w, now):
    if report is None:
        return ([_site(k, "unknown", "thiếu báo cáo machine_capacity v1") for k in ("vps", "thinkpad-e480", "mac")],
                None)
    data = mc.advise(report, mc.ByteDemand(ram_bytes=w.ram_mb * 1_000_000, minutes=w.minutes), now=now)
    indexed = {r["id"]: r for r in data["candidates"]}
    # VPS gets its own priority tier. Within the last tier do not sort qualified peers again.
    ids = ["vps"] + [k for k in data["ranking"] if k != "vps"]
    ids += [k for k in ("thinkpad-e480", "mac") if k not in ids]
    rows = []
    for k in ids:
        r = indexed[k]
        if r["tentative"]:
            status = "suitable"
        elif r["freshness"] != "fresh" or r["reason"].startswith("thiếu"):
            status = "unknown"
        else:
            status = "unsuitable"
        rows.append(_site(k, status, r["reason"]))
    return rows, data["local_machine_rental"]


def choose(w: Work, report, *, now):
    """Return advice for the explicit request, using only the supplied evidence and clock."""
    missing = [v for k, v in FIELDS.items() if getattr(w, k) is None]
    scope = "ok"
    rental = None
    if w.minutes is not None and w.minutes > 60:
        scope, reason = "unsupported_duration", "bộ chọn chỉ hỗ trợ tối đa 60 phút"
    elif missing:
        scope, reason = "missing_input", "thiếu: " + "; ".join(missing)
    if scope != "ok":
        sites = [_site(k, "unknown", reason) for k in NAMES]
    else:
        if w.sensitive or w.internal_network:
            clouds = [_site(k, "unsuitable", "bỏ qua vì có dữ liệu riêng/secret hoặc cần mạng nội bộ")
                      for k in (CF, DOCKER, GH)]
        else:
            clouds = [_workers(w), _docker(w), _actions(w)]
        machines, rental = _locals(report, w, now)
        sites = clouds + machines
    first = next((s for s in sites if s["status"] == "suitable" or s["conditional"]), None)
    fallback = (next((s["site"] for s in sites if s["status"] == "suitable"), None)
                if first and first["conditional"] else None)
    return dict(scope=scope, recommendation=first["site"] if first else None, fallback=fallback,
                sites=sites, quota={"workers_daily_requests": "exhausted" if w.workers_quota_exhausted else "unknown",
                                    "actions_private_compute": "exhausted" if w.private_compute_exhausted else "unknown",
                                    "docker_compute_credit": ("unknown" if w.docker_credit_usd is None else
                                                              "exhausted" if w.docker_credit_usd == 0 else "declared")},
                local_machine_rental=rental, reserved=False, execution_authorized=False)


def render(out):
    sites = out["sites"]
    pick = next((s for s in sites if s["site"] == out["recommendation"]), None)
    if pick:
        qualifier = " có điều kiện" if pick["conditional"] else ""
        lines = [f'Đề xuất{qualifier}: {NAMES[pick["site"]]}. Lý do: {pick["reason"]}.']
        if pick["conditional"]:
            fallback = out["fallback"]
            lines.append(f'Nếu hạn mức hoặc credit không đủ: {NAMES[fallback]} phù hợp theo số liệu hiện có.'
                         if fallback else "Chưa có nơi dự phòng đủ bằng chứng.")
        if DOCKER in (pick["site"], out["fallback"]):
            lines.append(next(s["billing_warning"] for s in sites if s["site"] == DOCKER))
    elif out["scope"] != "ok":
        lines = ["Chưa đề xuất: " + sites[0]["reason"] + "."]
    else:
        lines = ["Chưa có nơi đủ bằng chứng phù hợp."]
    if out["scope"] == "ok":
        lines.extend(f'{NAMES[s["site"]]}: {LABEL[s["status"]]} ({s["reason"]}).' for s in sites if s != pick)
        if rental := out["local_machine_rental"]:
            names = ", ".join(NAMES[k] for k in rental["machine_ids"])
            lines.append(f"Không phát sinh tiền thuê máy thêm trên {names}; không gồm điện hay dịch vụ tác vụ tự gọi.")
    lines.append("Chỉ tư vấn, không giữ chỗ. execution_authorized: false")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    p.add_argument("--kind", choices=("http", "cron", "repo-job", "generic"),
                   help="repo-job: build/test hoặc việc hợp lệ của chính dự án trong repo")
    p.add_argument("--repo", choices=("public", "private", "none"))
    for key in ("sensitive", "internal-network"):
        p.add_argument("--" + key, choices=("yes", "no"))
    for key in ("ram-mb", "minutes", "worker-cpu-ms", "requests-per-day"):
        p.add_argument("--" + key, type=int)
    p.add_argument("--docker-credit-usd", help="Credit compute còn lại do người dùng khai báo; không tự tra")
    p.add_argument("--workers-quota-exhausted", action="store_true")
    p.add_argument("--private-compute-exhausted", action="store_true")
    p.add_argument("--file", type=Path, help="Tệp machine_capacity v1 ngoại tuyến")
    p.add_argument("--replay-at", type=int, help="UTC giả lập; chỉ dùng để tái hiện mẫu")
    p.add_argument("--text", action="store_true")
    args = vars(p.parse_args(argv))
    path, replay, as_text = args.pop("file"), args.pop("replay_at"), args.pop("text")
    for key in ("sensitive", "internal_network"):
        if args[key] is not None:
            args[key] = args[key] == "yes"
    try:
        if args["docker_credit_usd"] is not None:
            args["docker_credit_usd"] = Decimal(args["docker_credit_usd"])
        report = mc.read_file(path) if path else None
        result = choose(Work(**args), report, now=int(time.time()) if replay is None else replay)
    except (ValueError, OSError, InvalidOperation):
        error = {"error": "invalid_input", "execution_authorized": False}
        print("Dữ liệu không hợp lệ. execution_authorized: false" if as_text else json.dumps(error))
        return 2
    print(render(result) if as_text else json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
