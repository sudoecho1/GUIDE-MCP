import sys
import types
from datetime import date

import pytest

from tests.helpers import registered_tools as _registered_tools


@pytest.fixture
def registered_tools():
    """Fixture returning the registered_tools(cadence) helper."""
    return _registered_tools


@pytest.fixture
def notebook(tmp_path, monkeypatch):
    """A temp notebook wired into guide_mcp.server in weekly mode, today = 2026-12-10."""
    rag_stub = types.ModuleType("guide_mcp.rag")
    rag_stub.index_directory = lambda *a, **k: (0, 0)
    rag_stub.index_file = lambda *a, **k: 0
    monkeypatch.setitem(sys.modules, "guide_mcp.rag", rag_stub)

    import guide_mcp.server as server

    for folder in ("Goals", "Undertakings", "Index", "Daily", "Weekly", "Evaluate"):
        (tmp_path / folder).mkdir()
    monkeypatch.setattr(server, "NOTEBOOK_PATH", tmp_path)
    monkeypatch.setattr(server, "CADENCE", "weekly")
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 10))
    return tmp_path
