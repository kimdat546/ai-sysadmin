"""Translate only the pressure vocabulary emitted by Infrastructure placement::classify.

Upstream v1 has fixed phrases and a few numeric templates, not stable IDs.
Canonicalize to local finite codes before any rendering or cache write.
"""
import re

_LABELS = {
    "disk_lt20": "đĩa từng còn dưới 20 GB", "disk_lt50": "đĩa từng còn dưới 50 GB",
    "ram_ge85": "RAM từng dùng ít nhất 85%", "ram_ge70": "RAM từng dùng ít nhất 70%",
    "swap_quarter": "swap từng dùng ít nhất 25%", "swap_256mib": "swap từng dùng ít nhất 256 MiB",
    "mac_memory": "macOS từng cảnh báo áp lực bộ nhớ", "mac_thermal_serious": "macOS từng báo nhiệt cao",
    "mac_thermal_fair": "macOS từng báo nhiệt tăng", "mac_cpu_limit": "CPU từng bị giới hạn tốc độ",
    "cpu_medium": "CPU trung bình đạt ít nhất 40%", "cpu_high": "CPU trung bình đạt ít nhất 70%",
    "psi_memory_medium": "áp lực chờ bộ nhớ từng đạt 1%", "psi_memory_high": "áp lực chờ bộ nhớ từng đạt 10%",
    "psi_io_medium": "áp lực chờ I/O từng đạt 5%", "psi_io_high": "áp lực chờ I/O từng đạt 20%",
    "temp_medium": "nhiệt CPU từng đạt 80°C", "temp_high": "nhiệt CPU từng đạt 90°C",
    "other": "lý do khác",
}
_EXACT = {
    "minimum free disk < 20 GB": "disk_lt20", "minimum free disk < 50 GB": "disk_lt50",
    "peak memory used ≥ 85%": "ram_ge85", "peak memory used ≥ 70%": "ram_ge70",
    "swap used ≥ 25% of contemporaneous total": "swap_quarter", "swap used ≥ 256 MiB": "swap_256mib",
    "macOS memory pressure 1 ≥ warn": "mac_memory", "macOS memory pressure 2 ≥ warn": "mac_memory",
    "macOS thermal state 2 ≥ serious": "mac_thermal_serious", "macOS thermal state 3 ≥ serious": "mac_thermal_serious",
    "macOS thermal state fair": "mac_thermal_fair",
}
_METRICS = {"average CPU %": ("cpu", 40, 70, 100), "peak PSI memory some %": ("psi_memory", 1, 10, 100),
            "peak PSI io some %": ("psi_io", 5, 20, 100), "peak CPU temperature °C": ("temp", 80, 90, 150)}
_NUMBER = r"((?:0|[1-9][0-9]{0,2})(?:\.[0-9]+)?)"


def _wire_code(text):
    if text in _EXACT:
        return _EXACT[text]
    match = re.fullmatch(r"CPU speed limit " + _NUMBER + r"% < 100", text)
    if match and float(match[1]) < 100:
        return "mac_cpu_limit"
    for label, (code, medium, high, maximum) in _METRICS.items():
        match = re.fullmatch(re.escape(label) + " " + _NUMBER + r" ≥ ([0-9]{1,2})", text)
        if match:
            actual, threshold = float(match[1]), match[2]
            if high <= actual <= maximum and threshold == str(high):
                return code + "_high"
            if medium <= actual < high and threshold == str(medium):
                return code + "_medium"
    return "other"


def codes(strings, *, cached):
    # Cache stores only canonical IDs (including one generic placeholder).
    return list(dict.fromkeys((s if s in _LABELS else "other") if cached else _wire_code(s) for s in strings))


def describe(code):
    return _LABELS.get(code, "lý do khác")
