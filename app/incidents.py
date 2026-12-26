"""Read-only findings. Only normalized measurements and fixed checks reach the UI."""
from app import dashboard

RAM_FLOOR = 512
DISK_RESERVE = 1024

RUNBOOK = {
    "future": ("unknown", "Đối chiếu đồng hồ UTC và giờ lấy mẫu ở nguồn."),
    "stale": ("unknown", "Đối chiếu giờ quan sát với hạn dùng và mẫu gần nhất tại nguồn."),
    "offline": ("critical", "Đối chiếu sự kiện mất kết nối với heartbeat gần nhất."),
    "oom": ("critical", "Xem bộ đếm OOM trong 15 phút và giới hạn RAM của nhóm."),
    "disk": ("warning", "Xem dung lượng trống của phân vùng gốc và mức tăng log."),
    "memory": ("warning", "Đối chiếu RAM khả dụng với dự phòng và số liệu swap."),
    "incomplete": ("unknown", "Kiểm tra trường thiếu trong bản ghi nguồn và giờ lấy mẫu."),
    "conflict": ("unknown", "Đối chiếu cảm biến, nền tảng và các cặp PSI cùng cửa sổ tại nguồn."),
    "pressure": ("warning", "Xem các mẫu liền trước trên Machines."),
}


HYPOTHESES = {
    "offline": "Có thể gián đoạn đường truyền hoặc luồng heartbeat.",
    "oom": "Có thể tiến trình đã vượt giới hạn RAM của nhóm.",
    "disk": "Có thể dữ liệu hoặc log tích lũy trên phân vùng gốc.",
    "memory": "Có thể nhu cầu RAM đang tăng.",
    "pressure": "Tài nguyên chịu áp lực có thể làm chậm tác vụ.",
}


PRESSURE_CHECKS = {
    "memory_psi_60s": "Xem PSI bộ nhớ some trung bình 60 giây.",
    "memory_psi_full": "So sánh PSI bộ nhớ full với some cùng cửa sổ.",
    "mem_pressure": "Đối chiếu áp lực bộ nhớ macOS với RAM và swap.",
    "thermal": "Xem trạng thái nhiệt macOS và giới hạn CPU.",
    "temp_dc": "Đối chiếu nhiệt độ CPU với các mẫu liền trước.",
    "cpu_limit_pct": "Xem giới hạn tốc độ CPU và trạng thái nhiệt hoặc nguồn điện.",
}


def fact(field, value, condition, source_ref, rule="offline"):
    return dict(field=field, value=value, condition=condition, source_ref=source_ref, rule=rule)


def finding(row, code, evidence, **details):
    severity, check = RUNBOOK[code]
    if code == "pressure":
        check = " ".join(PRESSURE_CHECKS[key] for key in details["signals"]) + " " + check
    return dict(code=code, severity=severity, check=check, hypothesis=HYPOTHESES.get(code), source=row.source,
                observed_at=row.observed_at.isoformat(), evidence=evidence, **details)


def classify(row, freshness, values, *, limits_ref=None):
    """Inspect only the fields this observation contract covers (monitor or placement)."""
    if freshness != "fresh":
        code = "future" if freshness == "unknown" else "stale"
        condition = "sau giờ xét" if code == "future" else "quá hạn tại giờ xét"
        return [finding(row, code, [fact("observed_at", row.observed_at.isoformat(),
                                        condition, row.source_ref, "telemetry")])]
    findings = []
    missing = []
    for key, value in values.items():
        ref = limits_ref if key in ("status", "oom_last_15m", "free_cpu") else row.source_ref
        if value is None or value == "unknown":
            missing.append(fact(key, value, "thiếu dữ liệu", ref))
            continue
        if key == "status" and value == "offline":
            code, condition = "offline", "mất kết nối"
        elif key == "oom_last_15m" and value > 0:
            code, condition = "oom", "> 0"
        elif key == "disk_free_mib" and value < DISK_RESERVE:
            code, condition = "disk", f"< {DISK_RESERVE} MiB"
        elif key == "ram_available_mib" and value < RAM_FLOOR:
            code, condition = "memory", f"< {RAM_FLOOR} MiB"
        else:
            continue
        findings.append(finding(row, code, [fact(key, value, condition, ref)]))
    if missing:
        findings.append(finding(row, "incomplete", missing))
    return findings


def pressure(sample):
    """Return signals and data conflicts separately. No history inference from one point."""
    alarms, conflicts = {}, []
    ref = "dashboard-machines"
    if not isinstance(sample, dashboard.SampleV2):
        return alarms, conflicts, []
    # The synthetic lab has no platform binding. Do not interpret a mismatched
    # sensor as evidence of real pressure, even when its value looks alarming.
    incompatible = {
        "mac": ("psi_bp", "temp_dc"),
        "vps": ("mem_pressure", "thermal", "cpu_limit_pct"),
        "thinkpad-e480": ("mem_pressure", "thermal", "cpu_limit_pct"),
    }.get(sample.node, ())
    for field in incompatible:
        if getattr(sample, field) is not None:
            conflicts.append(fact(field, "present", "khác nền tảng", ref, "machine-telemetry"))

    sensors = []
    psi = sample.psi_bp
    if psi and "psi_bp" not in incompatible:
        if psi.memory:
            sensors.append("psi_bp.memory")
        for kind, series in (("memory", psi.memory), ("io", psi.io)):
            if not series:
                continue
            for i, seconds in enumerate((10, 60, 300)):
                some, full = series[i], series[i + 3]
                field = f"psi_bp.{kind}"
                if full > some:
                    conflicts.append(fact(f"{field}.{seconds}s", [some, full],
                                          "PSI full > some [some, full] bp", ref, "consistency"))
                    continue
                if kind == "memory" and seconds == 60 and some >= 1000:
                    alarms["memory_psi_60s"] = [fact(f"{field}.some_60s", some, "≥ 1000 bp", ref, "machines")]
                if kind == "memory" and full > 0:
                    alarms.setdefault("memory_psi_full", []).append(
                        fact(f"{field}.full_{seconds}s", full, "> 0 bp", ref, "machine-telemetry"))
    for field, triggered, condition, rule in (
        ("mem_pressure", sample.mem_pressure in ("warn", "critical"), "warn/critical", "machines"),
        ("thermal", sample.thermal in ("serious", "critical"), "serious/critical", "machines"),
        ("temp_dc", sample.temp_dc is not None and sample.temp_dc >= 900, "≥ 900 (90 °C)", "m6-offline"),
        ("cpu_limit_pct", sample.cpu_limit_pct is not None and sample.cpu_limit_pct < 100, "< 100%", "machines"),
    ):
        if field not in incompatible and getattr(sample, field) is not None:
            sensors.append(field)
            if triggered:
                alarms[field] = [fact(field, getattr(sample, field), condition, ref, rule)]
    return alarms, conflicts, sensors


def add_pressure(findings, row, sample):
    alarms, conflicts, sensors = pressure(sample)
    if conflicts:
        findings.append(finding(row, "conflict", conflicts))
    if alarms:
        evidence = [item for group in alarms.values() for item in group]
        findings.append(finding(row, "pressure", evidence, signals=list(alarms)))
    if not sensors:
        missing = fact("pressure", None, "thiếu cảm biến áp lực", row.source_ref)
        for item in findings:
            if item["code"] == "incomplete":
                item["evidence"].append(missing)
                break
        else:
            findings.append(finding(row, "incomplete", [missing]))
    return sensors


def describe(item):
    if item["code"] in ("future", "stale"):
        entry, = item["evidence"]
        return (f"[{item['severity']}/{item['code']}] {entry['source_ref']} · {item['observed_at']} "
                f"{entry['condition']}. {item['check']}")
    reasons = ", ".join(f"{e['field']}={e['value'] if e['value'] is not None else 'chưa rõ'} "
                        f"({e['condition']}, {e['source_ref'] or 'thiếu nguồn'})" for e in item["evidence"])
    hypothesis = f" {item['hypothesis']}" if item["hypothesis"] else ""
    return f"[{item['severity']}/{item['code']}] {item['observed_at']} · {reasons}.{hypothesis} {item['check']}"
