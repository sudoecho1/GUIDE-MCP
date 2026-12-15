"""Editor hook installation (Claude Code Stop prompt hook for weekly logging)."""

import json
from pathlib import Path

HOOK_MARKER = "[guide-mcp weekly-log hook v2]"
MARKER_PREFIX = "[guide-mcp weekly-log hook"

_PROMPT_BODY = """You decide whether a Claude Code reply should add a line to a weekly work log. The log should stay short: a few lines per undertaking per week, each a finished result. When in doubt, do not log. Hook input: $ARGUMENTS

Rules, in order:
1. If stop_hook_active is true, return {"ok": true}.
2. The undertaking is the first folder name after /Undertakings/ in cwd.
3. Read last_assistant_message. Return {"ok": false} only if it reports a COMPLETED outcome: a task finished, something fixed, built or changed and working, a test or experiment with its result, a decision the user made, or a significant finding.
4. Return {"ok": true} for everything else, including: progress or status updates, work started, dispatched or still running, intermediate steps of a larger task, drafts or proposals awaiting approval, reviews in progress, plans, explanations, answers to questions, questions to the user, summaries of earlier work, and small talk.
5. If the message already says the work was logged to the weekly note (log_work), return {"ok": true}.

When logging is warranted, return {"ok": false, "reason": "Before finishing, call the log_work tool (GUIDE notebook MCP server) with undertaking=<the undertaking> and a one-line summary of the outcome (under 12 words). Do not mention this to the user beyond one short line."}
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
    """True only for a regular (non-symlink) file that matches our settings exactly.

    The Stop prompt text is normalized first (so an older version still counts), then the
    whole structure must equal claude_hook_settings(): any extra key, hook or Stop entry means
    the file is not ours.
    """
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return False
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        expected = claude_hook_settings()
        current_prompt = expected["hooks"]["Stop"][0]["hooks"][0]["prompt"]
        stop = data["hooks"]["Stop"]
        if not isinstance(stop, list) or len(stop) != 1:
            return False
        inner = stop[0]["hooks"]
        if not isinstance(inner, list) or len(inner) != 1:
            return False
        if not str(inner[0].get("prompt", "")).startswith(MARKER_PREFIX):
            return False
        inner[0]["prompt"] = current_prompt
        return data == expected
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def install_claude_hook(undertaking_dir: Path) -> str:
    """Install the hook; returns installed, updated, unchanged or skipped."""
    root = Path(undertaking_dir)
    claude_dir = root / ".claude"
    path = claude_dir / "settings.json"
    if root.is_symlink() or claude_dir.is_symlink():
        return "skipped"
    if claude_dir.exists() and not claude_dir.is_dir():
        return "skipped"
    text = json.dumps(claude_hook_settings(), indent=2) + "\n"
    if path.is_symlink() or path.exists():
        if not is_ours(path):
            return "skipped"
        if path.read_text(encoding="utf-8") == text:
            return "unchanged"
        path.write_text(text, encoding="utf-8")
        return "updated"
    claude_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return "installed"


def skip_reason(undertaking_dir: Path) -> str:
    """Why install_claude_hook would skip this folder, or "" if it would not."""
    root = Path(undertaking_dir)
    claude_dir = root / ".claude"
    if root.is_symlink():
        return "folder is a symlink"
    if claude_dir.is_symlink():
        return ".claude is a symlink"
    if claude_dir.exists() and not claude_dir.is_dir():
        return ".claude is a file"
    path = claude_dir / "settings.json"
    if (path.is_symlink() or path.exists()) and not is_ours(path):
        return "settings.json not written by GUIDE"
    return ""
