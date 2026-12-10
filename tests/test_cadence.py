import importlib

import guide_mcp.server as server_mod
from tests.helpers import registered_tools


def _cadence_with_env(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GUIDE_CADENCE", raising=False)
    else:
        monkeypatch.setenv("GUIDE_CADENCE", value)
    try:
        return importlib.reload(server_mod).CADENCE
    finally:
        monkeypatch.undo()
        importlib.reload(server_mod)


def test_default_cadence_is_daily(monkeypatch):
    assert _cadence_with_env(monkeypatch, None) == "daily"


def test_invalid_cadence_falls_back_to_daily(monkeypatch):
    assert _cadence_with_env(monkeypatch, "hourly") == "daily"


def test_daily_tool_set_unchanged():
    tools = registered_tools("daily")
    assert len(tools) == 24
    assert {"create_daily_note", "archive_daily_notes", "create_review"} <= tools
    assert not {"log_work", "set_weekly_focus"} & tools


def test_weekly_tool_set():
    tools = registered_tools("weekly")
    assert not {"create_daily_note", "archive_daily_notes", "create_review"} & tools
    assert {"morning_evaluate", "weekly_review", "monthly_evaluation"} <= tools


def test_notebook_fixture(notebook):
    assert (notebook / "Goals").is_dir()
    assert server_mod.CADENCE == "weekly"
    assert str(server_mod._today()) == "2026-12-10"
