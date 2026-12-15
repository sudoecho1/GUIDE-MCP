import json

import guide_mcp.server as server
from guide_mcp import editor_hooks as eh
from tests.helpers import registered_tools


def _prompt(settings):
    return settings["hooks"]["Stop"][0]["hooks"][0]["prompt"]


def test_settings_shape_and_roundtrip():
    s = eh.claude_hook_settings()
    assert json.loads(json.dumps(s)) == s
    hook = s["hooks"]["Stop"][0]["hooks"][0]
    assert hook["type"] == "prompt" and hook["timeout"] == 30
    assert _prompt(s).startswith(eh.HOOK_MARKER + "\n")
    assert "$ARGUMENTS" in _prompt(s)
    assert "guide-notes" not in _prompt(s)  # server-name agnostic
    assert "guide-notes" not in _prompt(s)


def test_install_lifecycle(tmp_path):
    d = tmp_path / "U"
    d.mkdir()
    f = d / ".claude" / "settings.json"
    assert eh.install_claude_hook(d) == "installed"
    assert f.read_text().endswith("}\n")
    assert json.loads(f.read_text()) == eh.claude_hook_settings()
    assert eh.is_ours(f)
    assert eh.install_claude_hook(d) == "unchanged"

    old = eh.claude_hook_settings()
    old["hooks"]["Stop"][0]["hooks"][0]["prompt"] = "[guide-mcp weekly-log hook v0]\nold"
    f.write_text(json.dumps(old))
    assert eh.is_ours(f)
    assert eh.install_claude_hook(d) == "updated"
    assert json.loads(f.read_text()) == eh.claude_hook_settings()


def test_install_skips_foreign(tmp_path):
    d = tmp_path / "U"
    (d / ".claude").mkdir(parents=True)
    f = d / ".claude" / "settings.json"
    f.write_bytes(b'{"permissions": {}}')
    assert not eh.is_ours(f)
    assert eh.install_claude_hook(d) == "skipped"
    assert f.read_bytes() == b'{"permissions": {}}'
    f.write_bytes(b"not json")
    assert eh.install_claude_hook(d) == "skipped"
    assert f.read_bytes() == b"not json"


def test_install_skips_symlink(tmp_path):
    d = tmp_path / "U"
    (d / ".claude").mkdir(parents=True)
    target = tmp_path / "shared.json"
    target.write_text(json.dumps(eh.claude_hook_settings()))
    before = target.read_bytes()
    (d / ".claude" / "settings.json").symlink_to(target)
    assert not eh.is_ours(d / ".claude" / "settings.json")
    assert eh.install_claude_hook(d) == "skipped"
    assert (d / ".claude" / "settings.json").is_symlink()
    assert target.read_bytes() == before


def test_tool_disabled_message(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", set())
    msg = server.install_editor_hooks()
    assert "GUIDE_EDITOR_HOOKS=claude" in msg
    assert not list(notebook.rglob(".claude"))


def test_tool_enabled_counts(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    for n in ("A", "B", "C"):
        (notebook / "Undertakings" / n).mkdir()
    (notebook / "Undertakings" / "C" / ".claude").mkdir()
    (notebook / "Undertakings" / "C" / ".claude" / "settings.json").write_text("{}")
    server.install_editor_hooks()  # first pass
    (notebook / "Undertakings" / "D").mkdir()
    msg = server.install_editor_hooks()
    assert "installed: 1" in msg and "unchanged: 2" in msg and "skipped: 1" in msg
    assert "C" in msg.split("skipped")[1]
    assert "left alone" in msg and "restart" in msg.lower()


def test_create_undertaking_installs_when_enabled(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    msg = server.create_undertaking("X", "d")
    assert "Claude Code logging hook installed." in msg
    f = notebook / "Undertakings" / "X" / ".claude" / "settings.json"
    assert eh.is_ours(f)


def test_create_undertaking_disabled_or_daily(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", set())
    server.create_undertaking("X", "d")
    assert not (notebook / "Undertakings" / "X" / ".claude").exists()
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    monkeypatch.setattr(server, "CADENCE", "daily")
    server.create_undertaking("Y", "d")
    assert not (notebook / "Undertakings" / "Y" / ".claude").exists()


def _env(notebook, path=".mcp.json", key="mcpServers"):
    return json.loads((notebook / path).read_text())[key]["guide-notes"]["env"]


def test_initialize_writes_hooks_env(notebook):
    msg = server.initialize_notebook("claude", cadence="weekly")
    assert _env(notebook)["GUIDE_EDITOR_HOOKS"] == "claude"
    assert "install_editor_hooks" in msg


def test_initialize_no_hooks_env_otherwise(notebook):
    server.initialize_notebook("claude", cadence="daily")
    assert "GUIDE_EDITOR_HOOKS" not in _env(notebook)
    server.initialize_notebook("cursor", cadence="weekly")
    assert "GUIDE_EDITOR_HOOKS" not in _env(notebook, ".cursor/mcp.json")


def test_install_editor_hooks_weekly_only():
    assert "install_editor_hooks" in registered_tools("weekly")
    assert "install_editor_hooks" not in registered_tools("daily")


# --- review fixes ---


def _ours_file(d):
    eh.install_claude_hook(d)
    return d / ".claude" / "settings.json"


def test_ours_plus_extra_key_is_skipped(tmp_path):
    d = tmp_path / "U"
    d.mkdir()
    f = _ours_file(d)
    data = json.loads(f.read_text())
    data["permissions"] = {"allow": ["Bash"]}
    f.write_text(json.dumps(data))
    before = f.read_bytes()
    assert not eh.is_ours(f)
    assert eh.install_claude_hook(d) == "skipped"
    assert f.read_bytes() == before


def test_ours_plus_second_hook_is_skipped(tmp_path):
    d = tmp_path / "U"
    d.mkdir()
    f = _ours_file(d)
    data = json.loads(f.read_text())
    data["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "echo hi"})
    f.write_text(json.dumps(data))
    before = f.read_bytes()
    assert eh.install_claude_hook(d) == "skipped"
    data = eh.claude_hook_settings()
    data["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "x"}]})
    f.write_text(json.dumps(data))
    before = f.read_bytes()
    assert eh.install_claude_hook(d) == "skipped"
    assert f.read_bytes() == before


def test_symlinked_claude_dir_skipped(tmp_path):
    d = tmp_path / "U"
    d.mkdir()
    target = tmp_path / "elsewhere"
    target.mkdir()
    (d / ".claude").symlink_to(target)
    assert eh.install_claude_hook(d) == "skipped"
    assert list(target.iterdir()) == []


def test_dangling_settings_symlink_skipped(tmp_path):
    d = tmp_path / "U"
    (d / ".claude").mkdir(parents=True)
    (d / ".claude" / "settings.json").symlink_to(tmp_path / "missing.json")
    assert eh.install_claude_hook(d) == "skipped"
    assert not (tmp_path / "missing.json").exists()


def test_claude_file_and_settings_dir_skipped(tmp_path):
    a = tmp_path / "A"
    a.mkdir()
    (a / ".claude").write_text("x")
    assert eh.install_claude_hook(a) == "skipped"
    b = tmp_path / "B"
    (b / ".claude" / "settings.json").mkdir(parents=True)
    assert eh.install_claude_hook(b) == "skipped"


def test_symlinked_undertaking_dir_skipped(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    assert eh.install_claude_hook(link) == "skipped"
    assert not (real / ".claude").exists()


def test_tool_survives_oserror(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    for n in ("A", "B"):
        (notebook / "Undertakings" / n).mkdir()
    real = eh.install_claude_hook

    def boom(d):
        if d.name == "A":
            raise PermissionError("denied")
        return real(d)

    monkeypatch.setattr(server.editor_hooks, "install_claude_hook", boom)
    msg = server.install_editor_hooks()
    assert "installed: 1" in msg and "skipped: 1" in msg
    assert "A" in msg and "denied" in msg


def test_initialize_message_when_mcp_json_exists(notebook):
    (notebook / ".mcp.json").write_text("{}")
    msg = server.initialize_notebook("claude", cadence="weekly")
    assert "GUIDE_EDITOR_HOOKS=claude" in msg and "manually" in msg
    assert "hook enabled" not in msg
    assert (notebook / ".mcp.json").read_text() == "{}"


def test_initialize_message_when_written(notebook):
    msg = server.initialize_notebook("claude", cadence="weekly")
    assert "hook enabled" in msg


def test_create_undertaking_rejects_bad_names(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    for bad in ("../X", "a/b", "a\\b", "..", ""):
        msg = server.create_undertaking(bad, "d")
        assert "Invalid undertaking name" in msg
    assert not (notebook.parent / "X").exists()
    assert not list((notebook / "Undertakings").iterdir())
    assert not list(notebook.rglob(".claude"))


# --- follow-ups ---


def test_bad_name_rule(notebook):
    for ok in ("Phase 2...", "v1..v2"):
        assert "Created undertaking" in server.create_undertaking(ok, "d")
    for bad in (".", "..", "  ", "a/b"):
        assert "Invalid undertaking name" in server.create_undertaking(bad, "d")


def test_skip_reasons(tmp_path):
    a = tmp_path / "A"
    (a / ".claude").mkdir(parents=True)
    (a / ".claude" / "settings.json").write_text("{}")
    assert eh.skip_reason(a) == "settings.json not written by GUIDE"
    b = tmp_path / "B"
    b.mkdir()
    (b / ".claude").symlink_to(tmp_path)
    assert eh.skip_reason(b) == ".claude is a symlink"
    c = tmp_path / "C"
    c.mkdir()
    (c / ".claude").write_text("x")
    assert eh.skip_reason(c) == ".claude is a file"
    d = tmp_path / "D"
    d.symlink_to(a)
    assert eh.skip_reason(d) == "folder is a symlink"


def test_tool_and_create_show_reasons(notebook, monkeypatch):
    monkeypatch.setattr(server, "EDITOR_HOOKS", {"claude"})
    u = notebook / "Undertakings"
    (u / "F" / ".claude").mkdir(parents=True)
    (u / "F" / ".claude" / "settings.json").write_text("{}")
    (u / "G").mkdir()
    (u / "G" / ".claude").write_text("x")
    (u / "L").symlink_to(notebook / "Goals")
    msg = server.install_editor_hooks()
    assert "F: settings.json not written by GUIDE" in msg
    assert "G: .claude is a file" in msg
    assert "L: folder is a symlink" in msg
    (u / "H").mkdir()
    (u / "H" / ".claude").write_text("x")
    assert ".claude is a file" in server.create_undertaking("H", "d")


def test_prompt_logs_only_completed_outcomes():
    p = _prompt(eh.claude_hook_settings())
    assert "COMPLETED outcome" in p and "When in doubt" in p
    for skip in ("Progress updates", "drafts", "explanations"):
        assert skip in p
    assert "log_work('<undertaking>'" in p  # one-line reason the user sees
    assert len(p.splitlines()) <= 6  # keep the visible hook feedback short
