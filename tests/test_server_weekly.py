from datetime import date

import guide_mcp.server as server
from guide_mcp.weekly import parse_worked_on, read_intentions
from tests.helpers import registered_tools

WEEK = "Evaluate/Weekly/2026/Week-50-2026-12-07.md"


def read_week(notebook):
    return (notebook / WEEK).read_text()


def test_create_undertaking_logs_started(notebook):
    server.create_undertaking("X", "desc")
    assert parse_worked_on(read_week(notebook))["X"] == "started"


def test_complete_undertaking_logs_completed(notebook):
    server.create_undertaking("X", "desc")
    server.complete_undertaking("X")
    assert parse_worked_on(read_week(notebook))["X"] == "started; completed ✅"


def test_daily_mode_writes_no_week_note(notebook, monkeypatch):
    monkeypatch.setattr(server, "CADENCE", "daily")
    server.create_undertaking("X", "desc")
    assert not (notebook / "Evaluate/Weekly").exists()


def test_log_work_default_and_warning(notebook):
    out = server.log_work("Ghost")
    assert parse_worked_on(read_week(notebook))["Ghost"] == "worked on"
    assert "not found" in out


def test_log_work_on_legacy_file_keeps_content(notebook):
    p = notebook / WEEK
    p.parent.mkdir(parents=True)
    p.write_text("# Week 50 Review\n\n## Goal Coverage\nold\n")
    server.log_work("X", "did it")
    text = p.read_text()
    assert text.startswith("# Week 50 Review\n\n## Goal Coverage\nold")
    assert parse_worked_on(text) == {"X": "did it"}


def test_new_week_carries_over_previous_intentions(notebook):
    prev = notebook / "Evaluate/Weekly/2026/Week-49-2026-11-30.md"
    prev.parent.mkdir(parents=True)
    prev.write_text("# Week 49\n\n## Review\n### Next Week's Intentions\n**Focus:** Running\n**Why:** comp\n")
    server.log_work("X")
    assert read_intentions(read_week(notebook), "## Intentions") == ("Running", "comp")


def test_set_weekly_focus(notebook):
    server.set_weekly_focus("Homelab", "backlog")
    assert read_intentions(read_week(notebook), "## Intentions") == ("Homelab", "backlog")


def test_user_text_is_flattened(notebook):
    server.log_work("X", "line one\n## Review\r\nline two")
    server.set_weekly_focus("A\nB", "why\n\nnot")
    text = read_week(notebook)
    assert parse_worked_on(text)["X"] == "line one ## Review line two"
    assert read_intentions(text, "## Intentions") == ("A B", "why not")


def test_weekly_tools_registered():
    assert {"log_work", "set_weekly_focus"} <= registered_tools("weekly")
    assert not {"log_work", "set_weekly_focus"} & registered_tools("daily")
