"""Vietnamese questions and a minimal public view of an offline capacity assessment."""
import re
from decimal import Decimal

from app import advisor
from app.incidents import DISK_RESERVE, describe
from app.retrieval import fold

# Consume the entire question. Never drop an extra resource, condition or action.
_RAM = r"(?:ram )?(?P<size>[1-9][0-9]{0,6}) *(?P<unit>gib|gb)(?: ram)?"
_TIME = r"(?:(?P<minutes>[1-9][0-9]{0,4}) *(?:phut|p)|(?P<half>nua gio)|(?P<hours>[1-9][0-9]{0,2}) *gio)"
_JOIN = r"(?:, | */ *| (?:trong |va |voi |can |dung |chay )?)"
_JOB = r"(?:(?:mot )?(?:job|tac vu|cong viec|tien trinh) )?"
_MACHINE = r"(?:may(?: chu)?|node) nao"
_WHERE = rf"(?:o dau|tren {_MACHINE}|o {_MACHINE})"
_NEED = rf"{_JOB}(?:can |dung |voi |yeu cau )?"
_ASK_FIRST = (
    rf"(?:co )?{_MACHINE} (?:co the |du ram |du |co |phu hop |nhan duoc )?(?:chay (?:duoc )?|cho )?{_NEED}",
    rf"(?:chon|tim|de xuat) (?:giup (?:toi|minh) )?(?:{_MACHINE}|may)(?: de chay| cho)? {_NEED}",
)
_ASK_LAST = (
    rf"(?:nen |co the )?chay {_WHERE}",
    rf"(?:nen )?(?:chon |dung ){_MACHINE}",
    rf"(?:co )?{_MACHINE} (?:du|du ram|phu hop|dap ung|chay duoc|nhan duoc)(?: khong)?",
    rf"(?:nen )?{_WHERE}",
)
_TEMPLATES = (
    rf"(?:{'|'.join(_ASK_FIRST)}){{spec}}(?: duoc)?(?: khong| hay phai cho| hay phai queue)?",
    rf"(?:(?:toi|minh) (?:co )?|neu )?{_NEED}{{spec}},? (?:thi )?(?:{'|'.join(_ASK_LAST)})",
    rf"(?:nen |co the )?chay {_NEED}{{spec}} {_WHERE}",
    rf"{_NEED}{{spec}}",
)
_COST_QUESTION = r"(?:(?:,| va) (?:chi phi bao nhieu|co (?:(?:ton|mat) phi|phat sinh chi phi) khong|quota con bao nhieu))?"
_PATTERNS = tuple(re.compile(template.format(spec=spec) + _COST_QUESTION)
                  for template in _TEMPLATES
                  for spec in (_RAM + _JOIN + _TIME, _TIME + _JOIN + _RAM))


def parse_request(question, *, allow_hours=False):
    """Return the two explicit quantities or None. No default RAM or duration."""
    if not 1 <= len(question) <= 256 or not question.isprintable():
        return None
    query = fold(question).rstrip("?.! ")
    for pattern in _PATTERNS:
        match = pattern.fullmatch(query)
        if match:
            flag = "--ram-gib" if match["unit"] == "gib" else "--ram-decimal-gb"
            if match["hours"] and not allow_hours:
                continue
            minutes = (60 * int(match["hours"]) if match["hours"] else
                       30 if match["half"] else int(match["minutes"]))
            return advisor.ram_details(flag, int(match["size"])), minutes
    return None


def asks_incidents(question):
    return (0 < len(question) <= 256 and question.isprintable()
            and fold(question).rstrip("?.! ") in {
                "may nao dang co su co", "may nao co su co", "co su co gi",
                "kiem tra su co", "may nao dang qua tai", "may nao co canh bao",
            })


def incident_answer(report):
    lines = [f"Kiểm tra chỉ đọc trên {report['source']} lúc {report['as_of']}. "
             "Không xét chi phí, cấp quyền hay giao việc."]
    for row in report["machines"]:
        lines.append(f"{row['id']} [{row['source_ref']}] · {row['observed_at']}")
        if row["incidents"]:
            lines.extend(f"  {describe(item)}" for item in row["incidents"])
        else:
            lines.append("  Chưa thấy cảnh báo trong các chỉ số có dữ liệu.")
    return dict(kind="rules", text="\n".join(lines), model_called=False, fallback=False, **report)


def _candidate(row):
    fresh = row["freshness"] == "fresh"
    reasons = row["reasons"]
    citations = []

    def cite(kind, item, ref, source_ref=None):
        citations.append(dict(kind=kind, source_ref=source_ref or item["source_ref"], ref=ref,
                              observed_at=item["observed_at"], freshness=item["freshness"]))

    cite("máy", row, row["id"])
    limits = row["evidence"]["limits_ref"]
    if limits:
        cite("quyền và giá", row, row["id"], limits)
    if row["billing"]:
        cite("hóa đơn", row["billing"], row["billing"]["charge_ref"])
    if row["quota"]:
        cite("quota", row["quota"], row["quota"]["pool_ref"])

    # Only display an actionable quote or explain a budget denial.
    cost = row["cost"]
    price_ok = row["eligible"] or reasons == ["over_budget"]
    amount = cost["estimate_microunits"] if price_ok else None
    return dict(id=row["id"], eligible=row["eligible"], reasons=reasons,
                pressure_sensors=row["pressure_sensors"], incidents=row["incidents"],
                checks=[incident["check"] for incident in row["incidents"]],
                access=row["access"] if fresh else "unknown",
                free_cpu=row["evidence"]["free_cpu"] if fresh else None,
                disk_free_mib=row["evidence"]["disk_free_mib"] if fresh else None,
                privacy=row["evidence"]["privacy"] if fresh else "unknown",
                ram_available_mib=row["ram_available_mib"] if fresh else None,
                window_minutes=row["window_minutes"] if fresh else None,
                quota_minutes=row["quota"]["remaining"] if row["quota"] else None,
                estimate_microunits=amount, currency=cost["currency"] if amount is not None else None,
                rate_microunits_per_hour=cost["rate_microunits_per_hour"] if price_ok else None,
                basis=cost["basis"] if price_ok else "unknown", citations=citations)


def _quantity(value, unit):
    return "chưa rõ" if value is None else f"{value} {unit}"


def _money(micro, currency):
    return f"{Decimal(micro) / 1_000_000:f} {currency}"


def _describe(c, selected):
    tag = "chọn" if selected else ("đủ điều kiện" if c["eligible"] else "loại")
    why = ", ".join(advisor.CAPACITY_REASON_VI[r] for r in c["reasons"] if r != "incident")
    access = {"allow": "cho phép", "deny": "từ chối", "unknown": "chưa rõ"}[c["access"]]
    privacy = {"private": "riêng tư", "public": "công khai", "unknown": "chưa rõ"}[c["privacy"]]
    price = "chưa rõ"
    if c["estimate_microunits"] is not None:
        basis = "phí cố định"
        if c["basis"] == "metered":
            basis = _money(c["rate_microunits_per_hour"], c["currency"]) + "/giờ, làm tròn lên"
        price = f"{_money(c['estimate_microunits'], c['currency'])} ({basis})"
    lines = [
        f"{c['id']} [{tag}]" + (f" — {why}." if why else ""),
        f"  RAM khả dụng {_quantity(c['ram_available_mib'], 'MiB')}, "
        f"thời gian cho phép {_quantity(c['window_minutes'], 'phút')}, quyền ghi nhận {access}.",
        f"  CPU rảnh {_quantity(c['free_cpu'], 'CPU')}, đĩa trống {_quantity(c['disk_free_mib'], 'MiB')}, "
        f"mức bảo mật {privacy}.",
        f"  Quota còn lại {_quantity(c['quota_minutes'], 'phút')}. Phí phát sinh ước tính {price}.",
    ]
    lines.extend(f"  {describe(item)}" for item in c["incidents"])
    for item in c["citations"]:
        age = "mẫu còn mới" if item["freshness"] == "fresh" else "mẫu quá hạn"
        lines.append(f"  [{item['kind']}] {item['source_ref']}/{item['ref']} · {item['observed_at']} · {age}")
    return lines


def answer(result):
    """Project only checked fields. Never render raw cost notes or ledger payloads."""
    if result["source"] == "offline_unattested_m6_aggregate":
        return _historical_answer(result)
    selected = result["selected"]
    job = result["job"]
    candidates = [_candidate(row) for row in result["candidates"]]
    decision = f"Đề xuất máy {selected}." if selected else "Nên chờ (queue). Chưa có máy đủ điều kiện."
    privacy = "riêng tư" if job["privacy"] == "private" else "công khai"
    lines = [
        f"{decision} Mô phỏng theo quy tắc, chưa xếp hàng hay chạy tác vụ.",
        f"{job['ram_value']} {job['ram_unit']} RAM trong {job['minutes']} phút cần "
        f"{job['ram_mib']} + {job['headroom_mib']} dự phòng = {job['required_mib_with_headroom']} MiB.",
        f"Yêu cầu {job['cpu']} CPU, {job['disk_mib']} MiB đĩa cộng {DISK_RESERVE} MiB dự phòng, dữ liệu {privacy}. "
        "Ngân sách không cho phép phát sinh thêm phí.",
        f"Nguồn {result['source']}, xét tại {result['as_of']}. Mẫu máy hết hạn từ giây {result['telemetry_ttl_seconds']}.",
    ]
    if len(result["ranking"]) > 1:
        lines.append("Ưu tiên phí phát sinh thấp, rồi RAM dư nhiều, rồi mã máy tăng dần.")
    for candidate in candidates:
        lines.extend(_describe(candidate, candidate["id"] == selected))
    lines.append("Chưa xác minh với nhà cung cấp. Điện và phí cố định tính riêng. Không cấp quyền.")
    return dict(kind="rules", text="\n".join(lines), candidates=candidates,
                permissions_are_authorization=False,
                model_called=False, fallback=False, **{
                    key: result[key] for key in ("decision", "selected", "ranking", "source", "clock", "as_of",
                                                 "mode", "executed", "execution_enabled", "billing_verified", "job")
                })


def _historical_answer(result):
    from app.machine_evidence import REASONS

    job = result["job"]
    lines = [f"Chưa chọn máy cho tác vụ {job['ram_value']} {job['ram_unit']} ({job['ram_bytes']} byte)"
             f" trong {job['minutes']} phút. Chi phí phát sinh chưa rõ.",
             f"RAM yêu cầu kể cả dự phòng: {job['required_mib_with_headroom']} MiB."]
    rows = []
    for row in result["candidates"]:
        w = row["window_24h"]
        reasons = w["reasons"]
        note = "; ".join(REASONS[key] for key in reasons)
        if not reasons:
            if not w["ram_meets_request"]:
                note = "thấp hơn mức RAM yêu cầu"
            elif not w["ram_meets_request_with_headroom"]:
                note = "đạt yêu cầu gốc nhưng chưa đủ khi tính dự phòng"
            else:
                note = "đạt mức RAM kể cả dự phòng trong lịch sử"
        lines.append(f"{row['id']}: RAM khả dụng thấp nhất 24 giờ {_quantity(w['ram_available_min_bytes'], 'byte')}; "
                     f"CPU đã dùng trung bình {_quantity(w['cpu_used_avg_pct'], '%')}; {note}.")
        rows.append(dict(id=row["id"], eligible=row["eligible"], reasons=row["reasons"], window_24h=w))
    lines.append("Đây là lịch sử ngoại tuyến chưa xác thực, không phải RAM có thể cấp phát. "
                 "Thiếu bằng chứng cấp phát cho toàn thời lượng và chi phí. Không giữ chỗ, không cấp quyền chạy.")
    return dict(kind="rules", text="\n".join(lines), candidates=rows, model_called=False, fallback=False,
                **{key: result[key] for key in ("decision", "selected", "ranking", "source", "clock", "as_of",
                                                 "mode", "executed", "execution_enabled", "billing_verified", "job",
                                                 "cost", "evaluated_at_utc_s", "reserved", "execution_authorized")})
