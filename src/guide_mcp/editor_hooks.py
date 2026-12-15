"""Editor hook installation (Claude Code Stop prompt hook for weekly logging)."""

import json
from pathlib import Path

HOOK_MARKER = "[guide-mcp weekly-log hook v1]"
MARKER_PREFIX = "[guide-mcp weekly-log hook"

_PROMPT_BODY = """You decide whether a Claude Code reply should be logged to a weekly work log. Hook input: $ARGUMENTS

Rules, in order:
1. If stop_hook_active is true, return {"ok": true}.
2. The undertaking is the first folder name after /Undertakings/ in cwd.
3. Read last_assistant_message. Return {"ok": false} only if it reports something worth remembering at the end of the week: a decision made, something built, changed, fixed or tested, a finished task, or an important finding. Routine Q&A, explanations, plans not yet acted on, questions to the user, and small talk are NOT worth logging.
4. If the message already says the work was logged to the weekly note (log_work), return {"ok": true}.

When logging is warranted, return {"ok": false, "reason": "Before finishing, call the log_work tool (GUIDE notebook MCP server) with undertaking=<the undertaking> and a one-line summary of what was just done (under 15 words). Do not mention this to the user beyond one short line."}
Otherwise return {"ok": true}. Respond with JSON only."""


def claude_hook_settings() -> dict:
    """The exact Claude Code settings written to each undertaking folder."""
    return {
        "hooks": {
            "Stop": [
                {
                    "hooks": [
                        {
                            "type": "prompt",
                            "timeout": 30,
                            "prompt": f"{HOOK_MARKER}\n{_PROMPT_BODY}",
                        }
                    ]
                }
            ]
        }
    }


def _settings_path(undertaking_dir: Path) -> Path:
    return Path(undertaking_dir) / ".claude" / "settings.json"


def is_ours(path: Path) -> bool:
    """True only for a regular (non-symlink) file whose Stop prompt carries our marker."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data["hooks"]["Stop"]:
            for hook in entry["hooks"]:
                if str(hook.get("prompt", "")).startswith(MARKER_PREFIX):
                    return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return False


def install_claude_hook(undertaking_dir: Path) -> str:
    """Install the hook; returns installed, updated, unchanged or skipped."""
    path = _settings_path(undertaking_dir)
    text = json.dumps(claude_hook_settings(), indent=2) + "\n"
    if path.is_symlink() or path.exists():
        if not is_ours(path):
            return "skipped"
        if path.read_text(encoding="utf-8") == text:
            return "unchanged"
        path.write_text(text, encoding="utf-8")
        return "updated"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return "installed"
