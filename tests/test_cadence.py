import importlib
import json
from pathlib import Path

import guide_mcp.server as server
from tests.helpers import registered_tools

FIXTURES = Path(__file__).parent / "fixtures"


def _cadence_with_env(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GUIDE_CADENCE", raising=False)
    else:
        monkeypatch.setenv("GUIDE_CADENCE", value)
    try:
        return importlib.reload(server).CADENCE
    finally:
        monkeypatch.undo()
        importlib.reload(server)


def test_default_cadence_is_daily(monkeypatch):
    assert _cadence_with_env(monkeypatch, None) == "daily"


def test_invalid_cadence_falls_back_to_daily(monkeypatch):
    assert _cadence_with_env(monkeypatch, "hourly") == "daily"


def test_daily_tool_set_unchanged():
    tools = registered_tools("daily")
    assert len(tools) == 24
    assert {"create_daily_note", "archive_daily_notes", "create_review"} <= tools
    assert not {"log_work", "set_weekly_focus", "file_note", "add_note"} & tools


def test_weekly_tool_set():
    tools = registered_tools("weekly")
    assert not {"create_daily_note", "archive_daily_notes", "create_review"} & tools
    assert {"morning_evaluate", "weekly_review", "monthly_evaluation"} <= tools
    assert {"log_work", "set_weekly_focus", "file_note", "add_note"} <= tools


def test_notebook_fixture(notebook):
    assert (notebook / "Goals").is_dir()
    assert server.CADENCE == "weekly"
    assert str(server._today()) == "2026-12-10"


# --- Task 7: templates and initialize_notebook(cadence) ---


def test_daily_template_unchanged():
    expected = (FIXTURES / "claude_md_daily.md").read_text(encoding="utf-8")
    assert server.claude_md_template("daily") == expected


def test_weekly_template_rules():
    t = server.claude_md_template("weekly")
    for name in ("log_work", "set_weekly_focus", "file_note", "Undertakings/"):
        assert name in t
    assert "create_daily_note" not in t and "archive_daily_notes" not in t
    shared_parts = (
        "add_tags",
        "remind_me",
        "complete_undertaking",
        "complete_goal",
        "monthly_evaluation",
        "## Tone",
    )
    for shared in shared_parts:
        assert shared in t
    assert "unused in weekly mode" in t
    assert "`add_note`" in t and "next_week=True" in t
    assert "Skip the weekly note itself" in t
    assert "Completed undertakings and goals go here." in t and "old daily notes" not in t
    assert "pass last week's Monday as `week_start`" in t


def test_initialize_writes_cadence(notebook):
    server.initialize_notebook("claude", cadence="weekly")
    cfg = json.loads((notebook / ".mcp.json").read_text())
    assert cfg["mcpServers"]["guide-notes"]["env"]["GUIDE_CADENCE"] == "weekly"
    assert "log_work" in (notebook / "CLAUDE.md").read_text()


def test_initialize_default_daily(notebook):
    server.initialize_notebook("claude")
    cfg = json.loads((notebook / ".mcp.json").read_text())
    assert cfg["mcpServers"]["guide-notes"]["env"]["GUIDE_CADENCE"] == "daily"
    expected = (FIXTURES / "claude_md_daily.md").read_text(encoding="utf-8")
    assert (notebook / "CLAUDE.md").read_text() == expected


def test_initialize_rejects_bad_cadence(notebook):
    assert "Unknown cadence" in server.initialize_notebook("claude", cadence="hourly")
