import json
from pathlib import Path

import pytest

from app.monitor import main, report

FIXTURE = Path("fixtures/monitor.json")
NOW = "2026-12-19T06:00:00Z"


@pytest.fixture
def data():
    return json.loads(FIXTURE.read_bytes())


@pytest.fixture
def render(tmp_path):
    def run(data, now=NOW):
        path = tmp_path / "sample.json"
        path.write_text(json.dumps(data))
        return report(path, now=now)
    return run


def test_cli(capsys):
    before = FIXTURE.read_bytes()
    main([str(FIXTURE), "--now", NOW])
    text = capsys.readouterr().out
    assert FIXTURE.read_bytes() == before
    for expected in ("demo-a — quá hạn", "demo-b — quá hạn", "demo-c — mất kết nối",
                     "demo-d — chưa biết", "fixture/demo-events @ 2026-12-19T05:45:00",
                     "cố định (micro-USD) đã lập hóa đơn 5000000",
                     "phát sinh (micro-USD) đã lập hóa đơn chưa biết, tích lũy 300, ước tính 600",
                     "credit 50 (hết hạn", "requests đã dùng 70, hạn mức 100, còn lại 30"):
        assert expected in text


def test_late_and_repeated(data, render):
    expected = render(data)
    for kind in ("signals", "costs", "quotas"):
        rows = data[kind]
        rows.extend(rows.copy())
        rows.reverse()
    data["costs"].append(dict(data["costs"][0], observed_at="2026-12-18T00:00:00Z",
                              billed_microunits=999))
    assert render(data) == expected


def test_old_disconnect_and_expiry(data, render):
    assert "demo-c — quá hạn" in render(data, "2026-12-19T06:14:00.000001Z")
    assert "đang diễn ra, còn mới" in render(data, "2026-12-20T06:00:00Z")
    assert "đang diễn ra, quá hạn" in render(data, "2026-12-20T06:00:00.000001Z")
    assert "đã kết thúc" in render(data, "2027-01-01T00:00:00Z")


@pytest.mark.parametrize("value", ["2026-12-19T06:00:00.000001Z", "2026-12-19T05:00:00",
                                   "2026-02-30T00:00:00Z", "2026-12-19T05:00:00.1234567Z",
                                   "2026-12-19T06:00:00+07:00", None, 123])
@pytest.mark.parametrize("kind", ["signals", "costs", "quotas"])
def test_bad_time(data, render, kind, value):
    data[kind][0]["observed_at"] = value
    with pytest.raises(ValueError):
        render(data)


@pytest.mark.parametrize("kind,field,value", [
    ("signals", "event", "disconnected"), ("signals", "id", "ghost"),
    ("signals", "source", "sanitized-export"), ("signals", "source_ref", "other"),
    ("costs", "currency", "EUR"), ("costs", "provider", "ghost"),
    ("costs", "accrued_microunits", 999), ("quotas", "used", -1),
    ("quotas", "included", True), ("quotas", "unit", "seconds"),
])
def test_conflict_or_missing(data, render, kind, field, value):
    row = data[kind][0]
    data[kind].append({**row, field: value})
    with pytest.raises(ValueError):
        render(data)
    data[kind].pop()
    del row[field]
    with pytest.raises(ValueError):
        render(data)


@pytest.mark.parametrize("change", [dict(currency="EUR"), dict(project="other"),
                                    dict(period_end="2026-12-20T00:00:00Z"),
                                    dict(source_ref="other"), dict(observed_at="2026-12-18T06:00:00Z")])
def test_separate_costs(data, render, change):
    data["costs"][1].update(change)
    text = render(data)
    assert "tích lũy 100," in text and "tích lũy 200," in text


def test_partial_and_zero(data, render):
    data["costs"][1]["estimated_microunits"] = None
    quota = data["quotas"][0]
    data["quotas"].extend([dict(quota, id="extra", pool_ref="extra", used=30, included=0),
                           dict(quota, id="cpu", pool_ref="cpu", unit="seconds", used=0, included=None),
                           dict(quota, id="day", pool_ref="day", period_start="2026-12-19T00:00:00Z",
                                used=None)])
    text = render(data)
    assert "tích lũy 300, ước tính chưa biết" in text
    assert "requests đã dùng 70, hạn mức 100, còn lại 30" in text
    assert "requests đã dùng 30, hạn mức 0, còn lại -30" in text
    assert "seconds đã dùng 0, hạn mức chưa biết, còn lại chưa biết" in text
    assert "requests đã dùng chưa biết, hạn mức 100, còn lại chưa biết" in text


def test_sanitized_error(tmp_path, capsys):
    path = tmp_path / "private-value"
    path.write_text('{"hosts":[],"hosts":["private-value"]}')
    with pytest.raises(SystemExit) as error:
        main([str(path), "--now", NOW])
    captured = capsys.readouterr()
    assert error.value.code == 2 and not captured.out
    assert "private-value" not in captured.err


@pytest.mark.parametrize("change", [dict(project=None), dict(category="unknown")])
def test_unknown_scope_is_not_additive(data, render, change):
    for row in data["costs"][:2]:
        row.update(change)
    text = render(data)
    assert "tích lũy 100," in text and "tích lũy 200," in text


def test_empty_batch(data, render):
    data.update(signals=[], costs=[], quotas=[])
    assert render(data).endswith("Chi phí\nchưa biết\nHạn mức\nchưa biết")


@pytest.mark.parametrize("kind,change", [
    ("signals", {"source_ref": "other"}),
    ("costs", {"id": "alias"}),
    ("costs", {"charge_ref": "other"}),
    ("costs", {"credit_scope": "demo-credit"}),
    ("quotas", {"id": "alias"}),
    ("quotas", {"pool_ref": "other"}),
])
def test_identity_across_times(data, render, kind, change):
    rows = data[kind]
    rows.append(dict(rows[0], observed_at="2026-12-19T05:40:00Z", **change))
    with pytest.raises(ValueError):
        render(data)


def test_unscoped_credit_and_missing_provider(data, render):
    data["costs"][1]["credit_scope"] = None
    data["providers"].append("other")
    text = render(data)
    assert "credit 50" not in text
    assert text.count("other — chưa biết") == 2


def test_quota_not_current(data, render):
    assert "hạn mức 100, còn lại chưa biết" in render(data, "2026-12-21T06:00:00Z")
    data["quotas"][0]["period_end"] = NOW
    assert "hạn mức 100, còn lại chưa biết" in render(data)


def test_manual_finance(tmp_path, data):
    path = tmp_path / "snapshot.json"
    del data["hosts"], data["signals"], data["memory"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        report(path, now=NOW, manual=True)
    for item in data["costs"] + data["quotas"]:
        item["source"] = "sanitized-export"
    path.write_text(json.dumps(data))
    text = report(path, now=NOW, manual=True)
    assert "chưa xác minh billing" in text and "requests" in text and "Heartbeat" not in text
    with pytest.raises(ValueError):
        report(path, now=NOW)
    data["hosts"] = ["demo-a"]
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        report(path, now=NOW, manual=True)


@pytest.mark.parametrize("event,label", [("heartbeat", "còn mới"), ("disconnected", "mất kết nối")])
def test_signal_expires_at_900_seconds(data, render, event, label):
    signal = data["signals"][0]
    signal.update(event=event, observed_at=NOW)
    assert f"demo-a — {label}" in render(data, "2026-12-19T06:14:59.999999Z")
    for stamp in ("06:15:00", "06:15:00.000001"):
        assert "demo-a — quá hạn, kết nối chưa biết" in render(data, f"2026-12-19T{stamp}Z")


def test_memory_does_not_supply_heartbeat(data, render):
    item = data["memory"][0]
    earlier = dict(item, meta=dict(item["meta"], observed_at="2026-12-19T05:58:00Z"),
                   meminfo=item["meminfo"].replace("4194304", "0"))
    data["memory"] += [earlier, item, earlier]
    text = render(data)
    assert "demo-d — chưa biết (không có mẫu)" in text
    assert "demo-d — RAM khả dụng 4096/8192 MiB (2 mẫu" in text
    assert "RAM quá hạn, khả dụng chưa biết" in render(data, "2026-12-19T06:14:00Z")
    assert "demo-d — RAM chưa biết" in render(data, "2026-12-20T05:59:00Z")
    data["memory"].append(dict(earlier, meminfo=item["meminfo"]))
    with pytest.raises(ValueError):
        render(data, "2026-12-20T05:59:00Z")


@pytest.mark.parametrize("change", [{"id": "ghost"}, {"source": "sanitized-export"},
                                    {"observed_at": "2026-12-19T06:00:00.000001Z"}])
def test_memory_binding(data, render, change):
    data["memory"][0]["meta"].update(change)
    with pytest.raises(ValueError):
        render(data)


def test_snapshot_cli(data, tmp_path, capsys):
    path = tmp_path / "batch.json"
    path.write_text(json.dumps(data).replace('"fixture"', '"sanitized-export"'))
    main([str(path), "--snapshot", "--now", NOW])
    text = capsys.readouterr().out
    assert "chưa xác minh billing" in text and "sanitized-export/demo-memory" in text
    assert "demo-c — mất kết nối (chưa xác minh)" in text and "còn lại 30" in text


def test_reset_requires_distinct_series(data, render):
    old = data["quotas"][0]
    old["period_end"] = NOW
    new = dict(old, period_start=NOW, period_end="2027-01-01T00:00:00Z", used=0)
    data["quotas"].insert(0, new)
    for field in ("id", "pool_ref"):
        with pytest.raises(ValueError):
            render(data)
        new[field] = "new"
    text = render(data)
    assert "đã dùng 0, hạn mức 100, còn lại 100" in text
    assert "đã dùng 70, hạn mức 100, còn lại chưa biết" in text
