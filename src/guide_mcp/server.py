#!/usr/bin/env python3
"""MCP server for the GUIDE (Goals, Undertakings, Index, Daily, Evaluate) notebook system."""

import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from fastmcp import FastMCP

from guide_mcp import editor_hooks, weekly

# Configuration
NOTEBOOK_PATH = Path(os.getenv("GUIDE_NOTEBOOK_PATH", str(Path.home() / "Documents" / "MyNotebook")))

# Cadence: "daily" (default) or "weekly". Controls which tools are registered.
CADENCE = os.getenv("GUIDE_CADENCE", "daily").strip().lower()
if CADENCE not in ("daily", "weekly"):
    CADENCE = "daily"

EDITOR_HOOKS = {
    e.strip().lower() for e in os.getenv("GUIDE_EDITOR_HOOKS", "").split(",") if e.strip()
}


def _hooks_enabled() -> bool:
    """Claude Code logging hook is on: weekly mode and GUIDE_EDITOR_HOOKS includes claude."""
    return CADENCE == "weekly" and "claude" in EDITOR_HOOKS


def _today():
    """Single source of 'today' for weekly code (monkeypatchable in tests)."""
    return datetime.now().date()


# GUIDE folder structure — each letter maps to a top-level folder
GUIDE_FOLDERS = {
    "goals": "Goals",
    "undertakings": "Undertakings",
    "index": "Index",
    "daily": "Daily",
    "evaluate": "Evaluate",
}

# Instruction-file template, shared body plus cadence-specific parts
_CLAUDE_MD_SHARED = """# GUIDE Notebook

This is a GUIDE notebook — **Goals, Undertakings, Index, Daily, Evaluate**.

## Folder Structure

- `Goals/` — One file per goal. Directional themes with linked undertakings, notes, and history.
- `Undertakings/` — Active projects. Each folder has a main file matching the project name.
@@FOLDERS@@
## Wikilinks

Notes use `[[wikilinks]]` to connect goals, undertakings, and other files. To make these clickable in VS Code, install the [Foam](https://marketplace.visualstudio.com/items?itemName=foam.foam-vscode) extension. Obsidian supports wikilinks natively.

## Workflow Triggers

Follow these behavioral rules when assisting the user:

@@KICKOFF@@### When the user mentions a new project or task
Suggest creating an undertaking with `create_undertaking`. Always ask which goal it serves before creating it. If no goal fits, ask if they want to add a new goal first.

### When the user completes an undertaking
Use `complete_undertaking` to archive it and unlink from goals. Then check if the parent goal has any remaining undertakings — if not, ask the user if they want to complete the goal with `complete_goal` (archives it to Index), add new undertakings, or pause it.

### When all undertakings under a goal are completed
Suggest completing the goal with `complete_goal`. This archives the goal file to Index/Goals/ and indexes it with RAG for future reference.

@@FRIDAY@@### When it's the last day of the month or the user mentions "monthly review" or "monthly evaluation"
Suggest running `monthly_evaluation`. After generating, walk through the Goal Evolution section together — for each goal, ask the user: keep, pause, complete, or evolve?

### When the user wants to add a new goal
Don't create it immediately. First, coach them toward a high-level directional theme — not a task, not a project, not a measurable target. Ask "what's the bigger picture?" If they say "Learn Kubernetes," push toward "Grow Cloud Infrastructure Skills." If they say "Run a marathon," push toward "Improve Physical Fitness." Goals should be broad enough to sustain multiple undertakings over months or years. Review existing goals with `read_goals` to check for overlap — the new goal might already fit under an existing one as an undertaking instead.

### When the user asks to review or check goals
Use `read_goals` first. If they want to make changes, use `update_goal` or `add_goal` as appropriate.

### When creating or updating any note
Automatically add relevant tags using `add_tags`. Infer tags from the content — topic, goal area, tools mentioned, etc. Keep tags broad and reusable (e.g., `#security`, `#mcp-development`, `#bjj`) rather than overly specific. Don't ask the user — just tag it.@@TAGS@@

### When the user mentions needing to remember something
Use `remind_me` immediately — don't ask the user to do it. If they mention a deadline or date, set the due_date. Use `dismiss_reminder` when a reminder is addressed.

@@ARCHIVE@@## Tone

- Be concise and action-oriented
- Don't over-explain the GUIDE methodology — just follow it
- Use the MCP tools rather than manually editing files when possible
- When presenting morning_evaluate results, keep it scannable — the user wants to pick a focus in under 2 minutes
"""

_CLAUDE_MD_PARTS = {
    "daily": {
        'tags': "",
        'folders': """- `Index/` — Archive. Completed undertakings and old daily notes go here.
- `Daily/` — Daily notes (YYYY-MM-DD.md). One per day.
- `Evaluate/` — Weekly reviews and monthly evaluations.
""",
        'kickoff': """### When creating a daily note
After creating the note, immediately run `morning_evaluate` and present the results. Ask the user which goal they want to focus on today and why, then update the daily note's Evaluate section with their answer.

""",
        'friday': """### When it's Friday or the user mentions "end of week" or "weekly review"
Suggest running `weekly_review`. After generating, highlight the neglected goals and ask if the user wants to fill in next week's intentions.

""",
        'archive': """### When archiving daily notes
Use `archive_daily_notes` with the date range. Suggest running a weekly review first if one hasn't been generated for that period.

""",
    },
    "weekly": {
        'tags': " Skip weekly notes (`Weekly/`, and reviewed ones in `Evaluate/Weekly/`): they're running logs, not topic notes.",
        'folders': """- `Index/` — Archive. Completed undertakings and goals go here.
- `Weekly/` — Open weekly notes (running log). Moved to `Evaluate/Weekly/` when reviewed.
- `Evaluate/` — Reviewed weekly notes and monthly evaluations.
""",
        'kickoff': """### At the first session of a week
Run `morning_evaluate` and present the results. Ask the user which goal or undertakings they want to focus on this week and why, then save the answer with `set_weekly_focus`. Running it again later in the week is harmless — don't re-ask once the focus is set.

### When working inside an undertaking folder (`Undertakings/X/`)
Call `log_work("X", "<one-line summary>")` whenever something real happens: a decision, a change, a finished task. Don't ask the user, and don't log every message — keep the summary short.

### When the user says they worked on an undertaking (main chat)
Call `log_work` with the undertaking name and a one-line summary. Don't ask first.

### When the user shares a loose note about their work
Save it with `add_note` (not `update_note`), which puts it under `## Notes` in this week's note rather than straight into an undertaking. It gets filed during the Friday review. The user can also triage the week at any time with the `triage_week` tool or the `/mcp__guide-notes__triage_week` prompt.

""",
        'friday': """### When it's Friday or the user mentions "end of week" or "weekly review"
Suggest running `weekly_review`. After generating, highlight the neglected goals. Then call the `triage_week` tool (same `week_start`) and follow its instructions: propose one numbered list (file, new undertaking, reminder, or leave), get a single approval, and execute only the approved items. Finally, ask for next week's Focus and Why and save them with `set_weekly_focus(focus, why, next_week=True)`.

If the week has already ended (e.g. reviewing on Monday), pass last week's Monday as `week_start` to `weekly_review`, `triage_week` and `file_note`, and save the Focus and Why for the new week with plain `set_weekly_focus(focus, why)`.

""",
        'archive': """### When archiving undertakings and goals
Use `complete_undertaking` and `complete_goal`, which archive to Index and unlink. Don't archive anything else unprompted.

""",
    },
}


def claude_md_template(cadence: str = "daily") -> str:
    """Return the instruction-file text for a cadence ("daily" or "weekly")."""
    text = _CLAUDE_MD_SHARED
    for key, value in _CLAUDE_MD_PARTS[cadence].items():
        text = text.replace(f"@@{key.upper()}@@", value)
    return text


CLAUDE_MD_TEMPLATE = claude_md_template("daily")

DAILY_NOTE_TEMPLATE = """# {date}

## Evaluate
**Focus:** [[]]
**Why:**

## Tasks
- [ ]

---

## Notes


## Reflections

"""

# Initialize FastMCP server
mcp = FastMCP("GUIDE")


def _tool(*cadences: str):
    """Register a function as an MCP tool only when the active CADENCE is listed."""

    def decorator(fn):
        if CADENCE in cadences:
            return mcp.tool()(fn)
        return fn

    return decorator


def _prompt(*cadences: str, name: str | None = None):
    """Register a function as an MCP prompt only when the active CADENCE is listed."""

    def decorator(fn):
        if CADENCE in cadences:
            return mcp.prompt(name=name)(fn)
        return fn

    return decorator


# --- Internal helpers ---


def format_date(date: datetime) -> str:
    return date.strftime("%Y-%m-%d")


def parse_date(date_str: str) -> datetime:
    return datetime.strptime(date_str, "%Y-%m-%d")


def _read_note(note_path: str) -> str:
    full_path = NOTEBOOK_PATH / note_path
    return full_path.read_text(encoding="utf-8")


def _write_note(note_path: str, content: str) -> None:
    full_path = NOTEBOOK_PATH / note_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(content, encoding="utf-8")


def _move_note(source_path: str, dest_path: str) -> None:
    full_source = NOTEBOOK_PATH / source_path
    full_dest = NOTEBOOK_PATH / dest_path
    full_dest.parent.mkdir(parents=True, exist_ok=True)
    full_source.rename(full_dest)


def _list_notes_in_folder(folder_path: str) -> list[str]:
    full_path = NOTEBOOK_PATH / folder_path
    if not full_path.exists():
        return []
    return [f.name for f in full_path.iterdir() if f.is_file() and f.suffix == ".md"]


def _goals_dir() -> Path:
    return NOTEBOOK_PATH / GUIDE_FOLDERS["goals"]


def _goal_file_path(name: str) -> str:
    """Return relative path for a goal file."""
    return f"{GUIDE_FOLDERS['goals']}/{name}.md"


def _parse_goal_file(content: str) -> dict:
    """Parse an individual goal file into structured data.

    Returns dict: {'name', 'description', 'status', 'undertakings', 'notes', 'history'}
    """
    goal = {"name": "", "description": "", "status": "Active", "undertakings": [], "notes": "", "history": ""}

    section = None
    for line in content.split("\n"):
        stripped = line.strip()

        if stripped.startswith("# ") and not stripped.startswith("## "):
            goal["name"] = stripped[2:].strip()
            continue

        if stripped.startswith("**Status:**"):
            goal["status"] = stripped.replace("**Status:**", "").strip()
            continue

        if stripped.startswith("## Undertakings"):
            section = "undertakings"
            continue
        elif stripped.startswith("## Notes"):
            section = "notes"
            continue
        elif stripped.startswith("## History"):
            section = "history"
            continue
        elif stripped.startswith("## "):
            section = None
            continue

        if section is None:
            # Lines before any section heading are the description
            if stripped and not stripped.startswith("**") and goal["name"]:
                if goal["description"]:
                    goal["description"] += " " + stripped
                else:
                    goal["description"] = stripped
        elif section == "undertakings":
            links = re.findall(r'\[\[([^\]]+)\]\]', stripped)
            goal["undertakings"].extend(links)
        elif section == "notes":
            goal["notes"] += line + "\n"
        elif section == "history":
            goal["history"] += line + "\n"

    goal["notes"] = goal["notes"].strip()
    goal["history"] = goal["history"].strip()
    return goal


def _build_goal_file(goal: dict) -> str:
    """Build markdown content for an individual goal file."""
    lines = [f"# {goal['name']}", ""]
    if goal.get("description"):
        lines.append(goal["description"])
        lines.append("")

    lines.append(f"**Status:** {goal.get('status', 'Active')}")
    lines.append("")

    lines.append("## Undertakings")
    if goal.get("undertakings"):
        for u in goal["undertakings"]:
            lines.append(f"- [[{u}]]")
    else:
        lines.append("*(none)*")
    lines.append("")

    lines.append("## Notes")
    lines.append(goal.get("notes", ""))
    lines.append("")

    lines.append("## History")
    lines.append(goal.get("history", ""))
    lines.append("")

    return "\n".join(lines)


def _read_goal(name: str) -> dict | None:
    """Read and parse a single goal file. Returns None if not found."""
    path = NOTEBOOK_PATH / _goal_file_path(name)
    if not path.exists():
        return None
    content = path.read_text(encoding="utf-8")
    return _parse_goal_file(content)


def _write_goal(goal: dict) -> None:
    """Write a goal dict to its file."""
    _write_note(_goal_file_path(goal["name"]), _build_goal_file(goal))


def _list_all_goals() -> list[dict]:
    """Read all goal files and return parsed dicts."""
    goals_dir = _goals_dir()
    if not goals_dir.exists():
        return []
    goals = []
    for f in sorted(goals_dir.iterdir()):
        if f.is_file() and f.suffix == ".md":
            content = f.read_text(encoding="utf-8")
            goals.append(_parse_goal_file(content))
    return goals


def _goals_by_status() -> dict[str, list[dict]]:
    """Return all goals grouped by status."""
    result: dict[str, list[dict]] = {"Active": [], "Paused": [], "Completed": []}
    for goal in _list_all_goals():
        status = goal.get("status", "Active")
        if status not in result:
            result[status] = []
        result[status].append(goal)
    return result


def get_daily_notes_in_range(from_date: str, to_date: str) -> list[tuple[str, str]]:
    start = parse_date(from_date)
    end = parse_date(to_date)
    notes = []
    current = start
    while current <= end:
        date_str = format_date(current)
        note_path = f"{GUIDE_FOLDERS['daily']}/{date_str}.md"
        full_path = NOTEBOOK_PATH / note_path
        if full_path.exists():
            content = full_path.read_text(encoding="utf-8")
            notes.append((note_path, content))
        current += timedelta(days=1)
    return notes


def summarize_daily_note(filename: str, content: str) -> dict[str, any]:
    lines = content.split("\n")
    summary = {
        "filename": filename,
        "focus_goal": "",
        "focus_why": "",
        "evaluate": [],
        "tasks": [],
        "notes": [],
        "reflections": [],
        "completed_tasks": [],
        "incomplete_tasks": [],
    }

    section = None
    for line in lines:
        line_stripped = line.strip()

        if "## Evaluate" in line:
            section = "evaluate"
        elif line_stripped in ("## Tasks", "## Planned"):
            section = "tasks"
        elif "## Notes" in line:
            section = "notes"
        elif "## Reflections" in line:
            section = "reflections"
        elif line_stripped.startswith("## Unplanned"):
            section = "tasks"  # backwards compat: fold into tasks
        elif line_stripped.startswith("##") or line_stripped.startswith("---"):
            section = None
        elif section and line_stripped and not line_stripped.startswith("#"):
            summary[section].append(line_stripped)

            if section == "evaluate":
                if line_stripped.startswith("**Focus:**"):
                    raw = line_stripped.replace("**Focus:**", "").strip()
                    # Extract goal name from wikilink if present
                    match = re.search(r'\[\[([^\]]+)\]\]', raw)
                    summary["focus_goal"] = match.group(1) if match else raw
                elif line_stripped.startswith("**Why:**"):
                    summary["focus_why"] = line_stripped.replace("**Why:**", "").strip()

            if section == "tasks":
                if line_stripped.startswith("- [x]") or line_stripped.startswith("[x]"):
                    summary["completed_tasks"].append(line_stripped)
                elif line_stripped.startswith("- [ ]") or line_stripped.startswith("[ ]"):
                    summary["incomplete_tasks"].append(line_stripped)

    return summary


def generate_period_summary(from_date: str, to_date: str, period_name: str) -> str:
    notes = get_daily_notes_in_range(from_date, to_date)
    if not notes:
        return f"No daily notes found for {period_name}"

    all_completed = []
    all_incomplete = []
    all_focus = []
    all_notes_highlights = []
    tags_found = set()

    for filename, content in notes:
        summary = summarize_daily_note(filename, content)
        all_completed.extend(summary["completed_tasks"])
        all_incomplete.extend(summary["incomplete_tasks"])
        all_focus.extend(summary["evaluate"])
        for note_line in summary["notes"]:
            if "###" in note_line or "**" in note_line or note_line.startswith("-"):
                all_notes_highlights.append((filename, note_line))
        tag_matches = re.findall(r'#[\w-]+', content)
        tags_found.update(tag_matches)

    tags_found.discard("#daily")

    out = f"# {period_name} Review\n\n"
    out += f"**Period:** {from_date} to {to_date}\n"
    out += f"**Daily Notes:** {len(notes)}\n\n"

    total_tasks = len(all_completed) + len(all_incomplete)
    completion_rate = (len(all_completed) / total_tasks * 100) if total_tasks > 0 else 0
    out += "## Summary\n\n"
    out += f"- **Total Tasks:** {total_tasks}\n"
    out += f"- **Completed:** {len(all_completed)} ({completion_rate:.1f}%)\n"
    out += f"- **Incomplete:** {len(all_incomplete)}\n\n"

    if all_focus:
        out += "## Focus Areas\n\n"
        unique_focus = list(dict.fromkeys([f for f in all_focus if f and f != "-"]))
        for focus in unique_focus[:10]:
            out += f"- {focus}\n"
        out += "\n"

    if all_completed:
        out += "## Key Accomplishments\n\n"
        for task in all_completed[:15]:
            clean_task = task.replace("- [x]", "").replace("[x]", "").strip()
            out += f"- {clean_task}\n"
        if len(all_completed) > 15:
            out += f"\n...and {len(all_completed) - 15} more completed tasks\n"
        out += "\n"

    if all_notes_highlights:
        out += "## Highlights\n\n"
        for filename, highlight in all_notes_highlights[:10]:
            date = filename.replace(".md", "")
            clean_highlight = highlight.replace("###", "").strip()
            out += f"- **{date}:** {clean_highlight}\n"
        if len(all_notes_highlights) > 10:
            out += f"\n...and {len(all_notes_highlights) - 10} more highlights\n"
        out += "\n"

    if all_incomplete:
        out += "## Incomplete Tasks\n\n"
        for task in all_incomplete[:10]:
            clean_task = task.replace("- [ ]", "").replace("[ ]", "").strip()
            out += f"- [ ] {clean_task}\n"
        if len(all_incomplete) > 10:
            out += f"\n...and {len(all_incomplete) - 10} more incomplete tasks\n"
        out += "\n"

    if tags_found:
        out += "## Topics & Tags\n\n"
        out += " ".join(sorted(tags_found)) + "\n\n"

    out += "---\n\n"
    out += f"Generated: {format_date(datetime.now())}\n"
    return out


# --- MCP Tool definitions ---


@_tool("daily", "weekly")
def initialize_notebook(editor: str = "claude", cadence: str = "daily") -> str:
    """Initialize a new GUIDE notebook structure with all required folders.

    Creates Goals/, Undertakings/, Index/, Daily/ (Weekly/ in weekly mode), Evaluate/ and writes
    the appropriate LLM instruction file and MCP server config.

    Args:
        editor: Which editor to configure — claude, copilot, cursor, or windsurf (default: claude)
        cadence: "daily" (default) or "weekly". Written to GUIDE_CADENCE in the MCP config
                 and selects the matching instruction template. Existing files are not overwritten.
    """
    # LLM instruction file paths
    llm_configs = {
        "claude": {
            "instructions": "CLAUDE.md",
            "mcp_path": ".mcp.json",
            "mcp_key": "mcpServers",
        },
        "copilot": {
            "instructions": ".github/copilot-instructions.md",
            "mcp_path": ".vscode/mcp.json",
            "mcp_key": "servers",
        },
        "cursor": {
            "instructions": ".cursorrules",
            "mcp_path": ".cursor/mcp.json",
            "mcp_key": "mcpServers",
        },
        "windsurf": {
            "instructions": ".windsurfrules",
            "mcp_path": ".windsurf/mcp.json",
            "mcp_key": "mcpServers",
        },
    }

    editor = editor.lower()
    if editor not in llm_configs:
        return f"Unknown editor '{editor}'. Supported: {', '.join(llm_configs.keys())}"

    cadence = cadence.lower()
    if cadence not in ("daily", "weekly"):
        return f"Unknown cadence '{cadence}'. Supported: daily, weekly"

    config = llm_configs[editor]

    folders = dict(GUIDE_FOLDERS)
    if cadence == "weekly":
        folders["daily"] = weekly.OPEN_WEEKLY_FOLDER
    for folder_name in folders.values():
        (NOTEBOOK_PATH / folder_name).mkdir(parents=True, exist_ok=True)

    # Index subfolders for archived content
    for subfolder in ["Undertakings", "Daily Notes"]:
        (NOTEBOOK_PATH / GUIDE_FOLDERS["index"] / subfolder).mkdir(parents=True, exist_ok=True)

    # Goals/ folder is created above with the other GUIDE folders — no README needed

    # Write LLM instruction file
    instructions_path = NOTEBOOK_PATH / config["instructions"]
    existing = []
    if instructions_path.exists():
        existing.append(config["instructions"])
    else:
        instructions_path.parent.mkdir(parents=True, exist_ok=True)
        instructions_path.write_text(claude_md_template(cadence), encoding="utf-8")

    # Write MCP server config
    # Detect the guide-mcp executable path from the running process
    guide_mcp_bin = shutil.which("guide-mcp")
    if not guide_mcp_bin:
        # Fallback: derive from this file's location (installed in same venv)
        venv_bin = Path(sys.executable).parent
        guide_mcp_bin = str(venv_bin / "guide-mcp")

    mcp_config_path = NOTEBOOK_PATH / config["mcp_path"]
    mcp_written = not mcp_config_path.exists()
    if mcp_config_path.exists():
        existing.append(config["mcp_path"])
    else:
        mcp_data = {
            config["mcp_key"]: {
                "guide-notes": {
                    "type": "stdio",
                    "command": guide_mcp_bin,
                    "env": {
                        "GUIDE_NOTEBOOK_PATH": str(NOTEBOOK_PATH),
                        "GUIDE_CADENCE": cadence,
                        **(
                            {"GUIDE_EDITOR_HOOKS": "claude"}
                            if editor == "claude" and cadence == "weekly"
                            else {}
                        ),
                    }
                }
            }
        }
        mcp_config_path.parent.mkdir(parents=True, exist_ok=True)
        mcp_config_path.write_text(json.dumps(mcp_data, indent=2) + "\n", encoding="utf-8")

    created = [
        "Goals/", "Undertakings/", "Index/", f"{folders['daily']}/", "Evaluate/",
        config["instructions"], config["mcp_path"],
    ]
    msg = "Initialized GUIDE notebook:\n" + "\n".join(f"  - {f}" for f in created)
    if existing:
        msg += (
            f"\n\nNote: {', '.join(existing)} already exist and were not changed, so cadence "
            f"'{cadence}' was not applied to them. To switch cadence, set GUIDE_CADENCE in the "
            "MCP config's env block, update the instruction file's workflow section, and "
            "restart the MCP server."
        )
    if editor == "claude" and cadence == "weekly":
        if mcp_written:
            msg += (
                "\n\nClaude Code logging hook enabled (GUIDE_EDITOR_HOOKS=claude). It is "
                "installed into each undertaking folder by create_undertaking; run "
                "install_editor_hooks to add it to existing undertakings."
            )
        else:
            msg += (
                "\n\nTo enable the Claude Code logging hook, add GUIDE_EDITOR_HOOKS=claude to "
                f"the env block of the existing {config['mcp_path']} manually and restart the "
                "server, then run install_editor_hooks."
            )
    return msg


@_tool("daily")
def create_daily_note(date: str | None = None) -> str:
    """Create a new daily note with the GUIDE template including the Evaluate section.

    Args:
        date: Date in YYYY-MM-DD format (optional, defaults to today)
    """
    date_str = date or format_date(datetime.now())
    note_path = f"{GUIDE_FOLDERS['daily']}/{date_str}.md"
    _write_note(note_path, DAILY_NOTE_TEMPLATE.format(date=date_str))
    return f"Created daily note: {note_path}"


@_tool("daily", "weekly")
def read_goals() -> str:
    """List all goals grouped by status. Use during morning Evaluate to review active goals."""
    sections = _goals_by_status()
    lines = []

    for status in ["Active", "Paused", "Completed"]:
        goals = sections.get(status, [])
        if not goals:
            continue
        lines.append(f"## {status}")
        lines.append("")
        for g in goals:
            u_count = len(g["undertakings"])
            u_label = f"{u_count} undertaking{'s' if u_count != 1 else ''}" if u_count else "no undertakings"
            lines.append(f"- **{g['name']}** — {g['description']} ({u_label})")
        lines.append("")

    return "\n".join(lines) if lines else "No goals found. Add goals with the add_goal tool."


@_tool("daily", "weekly")
def add_goal(name: str, description: str, status: str = "Active") -> str:
    """Add a new goal.

    Creates a new goal file in Goals/.

    Args:
        name: Goal name (e.g., "Grow Technical Skills")
        description: One-line directional description
        status: Active, Paused, or Completed (default: Active)
    """
    if status not in ("Active", "Paused", "Completed"):
        return f"Invalid status '{status}'. Must be Active, Paused, or Completed."

    existing = _read_goal(name)
    if existing:
        return f"Goal '{name}' already exists."

    goal = {
        "name": name,
        "description": description,
        "status": status,
        "undertakings": [],
        "notes": "",
        "history": f"- {format_date(datetime.now())}: Created",
    }
    _write_goal(goal)
    return f"Added goal '{name}' ({status}): {_goal_file_path(name)}"


@_tool("daily", "weekly")
def update_goal(
    name: str,
    status: str | None = None,
    add_undertaking: str | None = None,
    remove_undertaking: str | None = None,
) -> str:
    """Update an existing goal — change status or link/unlink undertakings.

    Args:
        name: Name of the goal to update
        status: Move goal to this status (Active, Paused, Completed)
        add_undertaking: Name of an undertaking to link
        remove_undertaking: Name of an undertaking to unlink
    """
    goal = _read_goal(name)
    if not goal:
        return f"Goal '{name}' not found."

    changes = []
    today = format_date(datetime.now())

    if add_undertaking and add_undertaking not in goal["undertakings"]:
        goal["undertakings"].append(add_undertaking)
        changes.append(f"linked [[{add_undertaking}]]")

    if remove_undertaking and remove_undertaking in goal["undertakings"]:
        goal["undertakings"].remove(remove_undertaking)
        changes.append(f"unlinked [[{remove_undertaking}]]")

    if status and status != goal["status"]:
        if status not in ("Active", "Paused", "Completed"):
            return f"Invalid status '{status}'. Must be Active, Paused, or Completed."
        goal["status"] = status
        changes.append(f"moved to {status}")

    if not changes:
        return f"No changes made to goal '{name}'."

    # Append to history
    history_entry = f"- {today}: {', '.join(changes)}"
    if goal["history"]:
        goal["history"] = history_entry + "\n" + goal["history"]
    else:
        goal["history"] = history_entry

    _write_goal(goal)
    return f"Updated goal '{name}': {', '.join(changes)}."


REMINDERS_PATH = "REMINDERS.md"


def _read_reminders() -> list[dict]:
    """Parse Reminders.md into a list of dicts with 'text', 'due', 'done'."""
    full_path = NOTEBOOK_PATH / REMINDERS_PATH
    if not full_path.exists():
        return []
    reminders = []
    for line in full_path.read_text(encoding="utf-8").split("\n"):
        line = line.strip()
        if not line.startswith("- "):
            continue
        done = line.startswith("- [x]")
        text = re.sub(r"^- \[[ x]\] ", "", line)
        due_match = re.search(r"<!--\s*due:\s*(\d{4}-\d{2}-\d{2})\s*-->", text)
        due = due_match.group(1) if due_match else None
        text = re.sub(r"\s*<!--.*?-->", "", text).strip()
        reminders.append({"text": text, "due": due, "done": done})
    return reminders


def _write_reminders(reminders: list[dict]) -> None:
    """Write reminders list back to Reminders.md."""
    lines = ["# Reminders", ""]
    for r in reminders:
        check = "x" if r["done"] else " "
        due_tag = f" <!-- due: {r['due']} -->" if r.get("due") else ""
        lines.append(f"- [{check}] {r['text']}{due_tag}")
    lines.append("")
    full_path = NOTEBOOK_PATH / REMINDERS_PATH
    full_path.write_text("\n".join(lines), encoding="utf-8")


@_tool("daily", "weekly")
def remind_me(text: str, due_date: str | None = None) -> str:
    """Add a reminder to Reminders.md.

    Args:
        text: The reminder text
        due_date: Optional due date in YYYY-MM-DD format
    """
    if due_date:
        try:
            parse_date(due_date)
        except ValueError:
            return f"Invalid due_date '{due_date}'. Use YYYY-MM-DD format."

    reminders = _read_reminders()
    reminders.append({"text": text, "due": due_date, "done": False})
    _write_reminders(reminders)

    msg = f"Reminder added: '{text}'"
    if due_date:
        msg += f" (due {due_date})"
    return msg


@_tool("daily", "weekly")
def dismiss_reminder(text: str) -> str:
    """Dismiss (remove) a reminder from Reminders.md by matching its text.

    Args:
        text: The reminder text to dismiss (partial match is fine)
    """
    reminders = _read_reminders()
    matches = [r for r in reminders if text.lower() in r["text"].lower()]
    if not matches:
        return f"No reminder found matching '{text}'."
    for r in matches:
        reminders.remove(r)
    _write_reminders(reminders)
    removed = ", ".join(f"'{r['text']}'" for r in matches)
    return f"Dismissed reminder(s): {removed}"


def _evaluate_body(today: str) -> list[str]:
    """Reminders plus goals/undertakings/open tasks, shared by both cadences."""
    sections = _goals_by_status()
    active_goals = sections.get("Active", [])
    lines: list[str] = []

    # Surface due/overdue reminders at the top
    reminders = [r for r in _read_reminders() if not r["done"]]
    due_reminders = [r for r in reminders if r["due"] and r["due"] <= today]
    undated_reminders = [r for r in reminders if not r["due"]]

    if due_reminders or undated_reminders:
        lines.append("## Reminders")
        for r in due_reminders:
            overdue = r["due"] < today
            tag = f" *(overdue since {r['due']})*" if overdue else " *(due today)*"
            lines.append(f"- {r['text']}{tag}")
        for r in undated_reminders:
            lines.append(f"- {r['text']}")
        lines.append("")

    for goal in active_goals:
        lines.append(f"## {goal['name']}")
        lines.append(goal["description"])
        lines.append("")

        if not goal["undertakings"]:
            lines.append("*No linked undertakings.*")
            lines.append("")
            continue

        for uname in goal["undertakings"]:
            readme_path = f"{GUIDE_FOLDERS['undertakings']}/{uname}/{uname}.md"
            full_path = NOTEBOOK_PATH / readme_path

            if not full_path.exists():
                lines.append(f"### {uname}")
                lines.append("*(not found)*")
                lines.append("")
                continue

            ucontent = full_path.read_text(encoding="utf-8")
            open_tasks = [l.strip() for l in ucontent.split("\n") if l.strip().startswith("- [ ]")]

            lines.append(f"### {uname}")
            if open_tasks:
                lines.append(f"**Open tasks:** {len(open_tasks)}")
                for task in open_tasks[:10]:
                    lines.append(task)
                if len(open_tasks) > 10:
                    lines.append(f"...and {len(open_tasks) - 10} more")
            else:
                lines.append("*No open tasks.*")
            lines.append("")

    return lines


@_tool("daily", "weekly")
def morning_evaluate() -> str:
    """Run the morning Evaluate ritual (the weekly kickoff in weekly mode).

    Reads all active goals and their linked undertakings, returning a structured
    summary with open tasks. Use this to decide your focus for the day or week.
    """
    if CADENCE == "weekly":
        rel, text = _load_or_create_week_note()
        if not _goals_by_status().get("Active", []):
            return (
                "No active goals found. Add goals with the add_goal tool.\n\n"
                f"**Week note:** {rel}"
            )
        today = format_date(datetime.combine(_today(), datetime.min.time()))
        lines = ["# Weekly Kickoff", "", f"**Date:** {today}", f"**Week note:** {rel}", ""]
        lines += _evaluate_body(today)
        focus, why = weekly.read_intentions(text, "## Intentions")
        if focus:
            lines.append(f"**This week's focus:** {focus}" + (f" — {why}" if why else ""))
        else:
            lines += [
                "## This Week's Focus",
                "No focus set yet. Which goal or undertakings will you focus on this week, "
                "and why? Save with set_weekly_focus.",
            ]
        return "\n".join(lines)

    if not _goals_by_status().get("Active", []):
        return "No active goals found. Add goals with the add_goal tool."

    today = format_date(datetime.now())
    lines = ["# Morning Evaluate", "", f"**Date:** {today}", ""]
    lines += _evaluate_body(today)
    return "\n".join(lines)


# --- Weekly note helpers ---
#
# Weekly-note writers do an unlocked read-modify-write of the whole file. Several server
# processes (one per chat) can write the same week's note; there is no cross-process locking.
# The window is tiny (read, edit in memory, write), so a lost update is possible but unlikely.


def _flatten(text: str) -> str:
    """Collapse newlines so user text stays on one line of the weekly note."""
    return re.sub(r"[\r\n]+", " ", text).strip()


def _find_week_note(monday: date) -> str | None:
    """Relpath of the week's note: the Weekly/ copy if present, else the archived copy, else None."""
    for rel in (weekly.open_weekly_note_relpath(monday), weekly.weekly_note_relpath(monday)):
        if (NOTEBOOK_PATH / rel).is_file():
            return rel
    return None


def _week_note_path(monday: date | None = None) -> str:
    """Where the week's note is, or (if it doesn't exist yet) where it will be created."""
    monday = monday or weekly.week_monday(_today())
    return _find_week_note(monday) or weekly.open_weekly_note_relpath(monday)


def _load_or_create_week_note(monday: date | None = None) -> tuple[str, str]:
    """Return (relpath, text) of the week's note, creating it in Weekly/ if missing.

    A new note carries over Focus/Why from the previous week's Next Week's Intentions.
    """
    monday = monday or weekly.week_monday(_today())
    rel = _week_note_path(monday)
    full = NOTEBOOK_PATH / rel
    if full.exists():
        return rel, full.read_text(encoding="utf-8")
    focus = why = ""
    prev_rel = _find_week_note(monday - timedelta(days=7))
    if prev_rel:
        focus, why = weekly.read_intentions(
            (NOTEBOOK_PATH / prev_rel).read_text(encoding="utf-8"), "### Next Week's Intentions"
        )
    text = weekly.new_weekly_note(monday, focus, why)
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(text, encoding="utf-8")
    return rel, text


def _log_week_entry(undertaking: str, note: str) -> str:
    """Append a Worked On entry to this week's note; returns the note's relpath."""
    rel, text = _load_or_create_week_note()
    goal = _primary_goal(_flatten(undertaking))
    text = weekly.add_work_entry(
        text, _flatten(undertaking), _flatten(note) or "worked on", goal=_flatten(goal) if goal else None
    )
    (NOTEBOOK_PATH / rel).write_text(text, encoding="utf-8")
    return rel


@_tool("daily", "weekly")
def create_undertaking(
    name: str,
    description: str,
    goal: str | None = None,
    tags: str | None = None,
    related: str | None = None,
) -> str:
    """Create a new undertaking with a README.

    If a goal is specified, links are created in both directions.

    Args:
        name: Undertaking name
        description: Brief description
        goal: Name of the parent goal (optional)
        tags: Comma-separated tags (optional)
        related: Comma-separated names of related (e.g. archived) undertakings to link (optional)
    """
    if _bad_name(name):
        return f"Invalid undertaking name '{name}'. Nothing written."
    readme_path = f"{GUIDE_FOLDERS['undertakings']}/{name}/{name}.md"
    goal_line = f"**Goal:** [[{goal}]]" if goal else "**Goal:** \u2014"
    related_names = [_flatten(r) for r in (related or "").split(",") if r.strip()]
    if related_names:
        goal_line += "\n**Related:** " + ", ".join(f"[[{r}]]" for r in related_names)
    tag_line = ""
    if tags:
        formatted_tags = " ".join(f"#{t.strip()}" for t in tags.split(","))
        tag_line = f"\nTags: {formatted_tags}"

    content = f"""# {name}

{description}

{goal_line}
**Status:** Active{tag_line}

---

## Tasks
- [ ]

## Notes
"""
    _write_note(readme_path, content)

    if goal:
        g = _read_goal(goal)
        if g and name not in g["undertakings"]:
            g["undertakings"].append(name)
            _write_goal(g)

    msg = f"Created undertaking: {readme_path}"
    if CADENCE == "weekly":
        msg += f" Logged to {_log_week_entry(name, 'started')}."
    if _hooks_enabled():
        status, reason = _install_hook_safely(NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"] / name)
        if status == "skipped":
            msg += f" Claude Code logging hook skipped ({reason})."
        else:
            msg += " Claude Code logging hook installed."
    return msg


def _install_hook_safely(folder: Path) -> tuple[str, str]:
    """Install the hook for one undertaking folder; never raises. Returns (status, reason)."""
    try:
        root = (NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"]).resolve()
        if not folder.is_symlink() and folder.resolve().parent != root:
            return "skipped", "outside Undertakings/"
        reason = editor_hooks.skip_reason(folder)
        status = editor_hooks.install_claude_hook(folder)
    except (OSError, RuntimeError) as e:
        return "skipped", f"error: {e}"
    return status, (reason if status == "skipped" else "")


@_tool("weekly")
def install_editor_hooks() -> str:
    """Install or update the Claude Code logging hook in every undertaking folder.

    Requires GUIDE_EDITOR_HOOKS=claude. Never overwrites a settings.json that GUIDE did not write.
    """
    if not _hooks_enabled():
        return (
            "Editor hooks are not enabled. Set GUIDE_EDITOR_HOOKS=claude in the MCP server's env "
            "block and restart the server, then run this again."
        )
    root = NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"]
    results: dict[str, list[str]] = {"installed": [], "updated": [], "unchanged": [], "skipped": []}
    reasons: dict[str, str] = {}
    for d in sorted(p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        status, reason = _install_hook_safely(d)
        results[status].append(d.name)
        if reason:
            reasons[d.name] = reason
    lines = [f"{k}: {len(v)}" for k, v in results.items()]
    msg = "Claude Code logging hook: " + ", ".join(lines) + "."
    if results["skipped"]:
        msg += "\nSkipped (left alone):\n" + "\n".join(
            f"  - {n}: {reasons.get(n, 'left alone')}" for n in results["skipped"]
        )
    msg += "\nChats already open must be restarted to load the hook."
    return msg


@_tool("daily", "weekly")
def complete_undertaking(name: str) -> str:
    """Complete an undertaking: move it to Index and unlink it from its goal.

    Args:
        name: Name of the undertaking to complete
    """
    source = f"{GUIDE_FOLDERS['undertakings']}/{name}"
    dest = f"{GUIDE_FOLDERS['index']}/Undertakings/{name}"

    source_full = NOTEBOOK_PATH / source
    if not source_full.exists():
        return f"Undertaking '{name}' not found at {source}."

    dest_full = NOTEBOOK_PATH / dest
    dest_full.parent.mkdir(parents=True, exist_ok=True)
    source_full.rename(dest_full)

    # Unlink from all goals that reference this undertaking
    for g in _list_all_goals():
        if name in g["undertakings"]:
            g["undertakings"].remove(name)
            _write_goal(g)

    # Auto-index the archived undertaking
    indexed = 0
    try:
        from guide_mcp.rag import index_directory
        _, indexed = index_directory(NOTEBOOK_PATH, dest)
    except Exception:
        pass

    msg = f"Completed '{name}': moved to {dest} and unlinked from goals."
    if indexed:
        msg += f" Indexed {indexed} chunks into RAG."
    if CADENCE == "weekly":
        msg += f" Logged to {_log_week_entry(name, 'completed ✅')}."
    return msg


@_tool("daily", "weekly")
def complete_goal(name: str) -> str:
    """Complete a goal: archive it to Index/Goals/ and index with RAG.

    Checks that all linked undertakings are completed first. If any are still
    active, returns an error listing them so the user can decide what to do.

    Args:
        name: Name of the goal to complete
    """
    goal = _read_goal(name)
    if not goal:
        return f"Goal '{name}' not found."

    if goal["status"] == "Completed":
        return f"Goal '{name}' is already completed."

    # Check for remaining active undertakings
    active_undertakings = []
    for u_name in goal["undertakings"]:
        u_path = NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"] / u_name
        if u_path.exists():
            active_undertakings.append(u_name)

    if active_undertakings:
        listing = ", ".join(f"[[{u}]]" for u in active_undertakings)
        return (
            f"Goal '{name}' still has active undertakings: {listing}. "
            f"Complete or unlink them first, or use update_goal to unlink them "
            f"if you want to complete the goal anyway."
        )

    # Update status and add history entry
    today = format_date(datetime.now())
    goal["status"] = "Completed"
    history_entry = f"- {today}: Completed and archived"
    if goal["history"]:
        goal["history"] = history_entry + "\n" + goal["history"]
    else:
        goal["history"] = history_entry

    # Write the updated file, then move to Index/Goals/
    _write_goal(goal)

    source = _goal_file_path(name)
    dest = f"{GUIDE_FOLDERS['index']}/Goals/{name}.md"
    dest_full = NOTEBOOK_PATH / dest
    dest_full.parent.mkdir(parents=True, exist_ok=True)
    (NOTEBOOK_PATH / source).rename(dest_full)

    # Auto-index with RAG
    indexed = 0
    try:
        from guide_mcp.rag import index_file
        indexed = index_file(NOTEBOOK_PATH, dest)
    except Exception:
        pass

    msg = f"Completed goal '{name}': archived to {dest}."
    if indexed:
        msg += f" Indexed {indexed} chunks into RAG."
    return msg


@_tool("weekly")
def log_work(undertaking: str, note: str = "") -> str:
    """Log work on an undertaking to this week's note (Worked On section).

    Call this from an undertaking's own chat whenever a decision is made, something
    changes, or a task is finished. In the main chat, call it when the user reports work
    they did. One line per undertaking per week; repeated calls append to it.

    Args:
        undertaking: Undertaking name
        note: Short description of the work (defaults to "worked on")
    """
    rel = _log_week_entry(undertaking, note)
    msg = f"Logged '{undertaking}' to {rel}."
    active = NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"] / undertaking
    archived = NOTEBOOK_PATH / GUIDE_FOLDERS["index"] / "Undertakings" / undertaking
    if not active.exists() and not archived.exists():
        msg += f" Warning: undertaking '{undertaking}' not found in Undertakings or Index."
    return msg


@_tool("weekly")
def set_weekly_focus(focus: str, why: str = "", next_week: bool = False) -> str:
    """Set the week's focus (and optionally why) in the weekly note.

    By default writes this week's `## Intentions`. With next_week=True, writes the Focus/Why
    under `### Next Week's Intentions` in this week's `## Review` (run weekly_review first);
    they carry over into next week's note when it is created and survive review reruns.

    Args:
        focus: The goal or theme to focus on
        why: Why it matters (optional)
        next_week: Write next week's intentions in the Review instead of this week's
    """
    rel, text = _load_or_create_week_note()
    if next_week:
        new = weekly.set_next_intentions(text, _flatten(focus), _flatten(why))
        if new is None:
            return (
                f"{rel} has no ## Review yet. Run weekly_review first, then set next week's "
                "focus. (If the week has already ended, set this week's focus with "
                "set_weekly_focus(focus, why) instead.) Nothing written."
            )
        (NOTEBOOK_PATH / rel).write_text(new, encoding="utf-8")
        return f"Set next week's focus in {rel}."
    text = weekly.set_intentions(text, _flatten(focus), _flatten(why))
    (NOTEBOOK_PATH / rel).write_text(text, encoding="utf-8")
    return f"Set weekly focus in {rel}."


@_tool("weekly")
def add_note(text: str) -> str:
    """Add a loose note to this week's `## Notes` section (offered for filing at the review).

    Use this instead of update_note for the weekly note: it always lands in Notes (before any
    `## Review`), so a weekly_review rerun can't remove it. Multi-line notes are kept as-is;
    a top-level `- ` bullet with indented lines, or a paragraph, counts as one note.

    Args:
        text: The note text
    """
    block = "\n".join(line.rstrip() for line in text.strip("\r\n").split("\n")).rstrip()
    block = block.replace("\r", "")
    if not block.strip():
        return "Empty note. Nothing written."
    rel, week_text = _load_or_create_week_note()
    (NOTEBOOK_PATH / rel).write_text(weekly.add_note(week_text, block), encoding="utf-8")
    return f"Added note to {rel}."


@_tool("daily", "weekly")
def move_to_index(source_path: str, dest_path: str | None = None) -> str:
    """Move a file or folder to the Index.

    Args:
        source_path: Relative path from notebook root
        dest_path: Destination path in Index (optional, auto-determined if omitted)
    """
    if dest_path:
        final_dest = dest_path
    else:
        final_dest = f"{GUIDE_FOLDERS['index']}/{Path(source_path).name}"

    _move_note(source_path, final_dest)
    return f"Moved {source_path} to {final_dest}"


@_tool("daily", "weekly")
def read_note(note_path: str) -> str:
    """Read the contents of a note.

    Args:
        note_path: Relative path from notebook root
    """
    return _read_note(note_path)


@_tool("daily", "weekly")
def update_note(note_path: str, content: str, mode: str = "append") -> str:
    """Update or append content to an existing note.

    Args:
        note_path: Relative path from notebook root
        content: Content to write or append
        mode: 'overwrite' or 'append' (default: append)
    """
    if mode == "append":
        existing = _read_note(note_path)
        full_content = existing + "\n" + content
    else:
        full_content = content

    full_path = NOTEBOOK_PATH / note_path
    _write_note(note_path, full_content)

    # Verify the write took effect (size check, not content — avoids token bloat)
    written_size = full_path.stat().st_size
    expected_size = len(full_content.encode("utf-8"))
    if written_size != expected_size:
        return f"ERROR: Write verification failed for {full_path} (expected {expected_size} bytes, got {written_size})"

    return f"Updated note: {note_path} ({mode})"


@_tool("daily", "weekly")
def list_notes(folder: str, subfolder: str | None = None) -> str:
    """List all notes in a GUIDE folder.

    Args:
        folder: goals, undertakings, index, daily, or evaluate
        subfolder: Optional subfolder path
    """
    if folder in GUIDE_FOLDERS:
        folder_path = GUIDE_FOLDERS[folder]
    else:
        return f"Invalid folder '{folder}'. Use: goals, undertakings, index, daily, evaluate"

    if subfolder:
        folder_path = str(Path(folder_path) / subfolder)

    notes = _list_notes_in_folder(folder_path)
    return "\n".join(notes) if notes else f"No notes found in {folder_path or 'root'}"


@_tool("daily", "weekly")
def search_by_tag(tag: str) -> str:
    """Search notes by tag across the entire notebook.

    Args:
        tag: Tag to search for (with or without #)
    """
    search_tag = tag if tag.startswith("#") else f"#{tag}"
    results = []

    def search_dir(dir_path: Path) -> None:
        for entry in dir_path.iterdir():
            if entry.is_dir():
                search_dir(entry)
            elif entry.is_file() and entry.suffix == ".md":
                content = entry.read_text(encoding="utf-8")
                if search_tag in content:
                    results.append(str(entry.relative_to(NOTEBOOK_PATH)))

    search_dir(NOTEBOOK_PATH)
    if results:
        return f"Found {len(results)} notes with tag {search_tag}:\n" + "\n".join(results)
    return f"No notes found with tag {search_tag}"


@_tool("daily", "weekly")
def add_tags(note_path: str, tags: str) -> str:
    """Add tags to an existing note.

    Args:
        note_path: Relative path from notebook root
        tags: Comma-separated tags to add
    """
    content = _read_note(note_path)
    formatted_tags = " ".join(f"#{t.strip()}" for t in tags.split(","))

    if "\nTags:" in content or "\n#tags:" in content:
        updated = re.sub(r"(\n(?:Tags|#tags):.*)", rf"\1 {formatted_tags}", content)
    else:
        updated = f"{content}\n\nTags: {formatted_tags}\n"

    _write_note(note_path, updated)
    return f"Added tags to {note_path}: {formatted_tags}"


@_tool("daily")
def archive_daily_notes(from_date: str, to_date: str) -> str:
    """Archive a range of daily notes to the Index with a summary README.

    Args:
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format
    """
    notes = get_daily_notes_in_range(from_date, to_date)
    if not notes:
        return f"No daily notes found between {from_date} and {to_date}"

    start_date = parse_date(from_date)
    year = start_date.year
    month = start_date.strftime("%m")
    date_range = f"{from_date}_to_{to_date}"
    archive_base = f"{GUIDE_FOLDERS['index']}/Daily Notes/{year}/{month}/{date_range}"

    for note_path, _ in notes:
        basename = Path(note_path).name
        _move_note(note_path, f"{archive_base}/{basename}")

    period_name = f"Archived: {from_date} to {to_date}"
    summary = generate_period_summary(from_date, to_date, period_name)

    readme = f"# Archived Daily Notes \u2014 {from_date} to {to_date}\n\n"
    readme += f"This folder contains {len(notes)} daily notes.\n\n---\n\n"
    readme += summary
    _write_note(f"{archive_base}/README.md", readme)

    # Auto-index the archived daily notes
    indexed = 0
    try:
        from guide_mcp.rag import index_directory
        _, indexed = index_directory(NOTEBOOK_PATH, archive_base)
    except Exception:
        pass

    msg = f"Archived {len(notes)} daily notes to {archive_base}"
    if indexed:
        msg += f". Indexed {indexed} chunks into RAG."
    return msg


@_tool("daily")
def create_review(from_date: str, to_date: str, review_name: str | None = None) -> str:
    """Generate a review/summary for a date range. Saves to Index/Reviews/.

    Args:
        from_date: Start date in YYYY-MM-DD format
        to_date: End date in YYYY-MM-DD format
        review_name: Optional name (e.g., "Week 3", "March 2026")
    """
    if not review_name:
        review_name = f"{from_date} to {to_date}"

    summary = generate_period_summary(from_date, to_date, review_name)

    start = parse_date(from_date)
    end = parse_date(to_date)
    days_diff = (end - start).days + 1
    year = start.year
    reviews_base = GUIDE_FOLDERS["evaluate"]

    if days_diff <= 7:
        week_num = start.isocalendar()[1]
        path = f"{reviews_base}/Weekly/{year}/Week-{week_num:02d}-{from_date}.md"
    elif days_diff <= 31:
        month_name = start.strftime("%B")
        path = f"{reviews_base}/Monthly/{year}/{start.month:02d}-{month_name}.md"
    elif days_diff >= 365:
        path = f"{reviews_base}/Yearly/{year}-Year-Review.md"
    else:
        path = f"{reviews_base}/Custom/{from_date}_to_{to_date}.md"

    _write_note(path, summary)
    return f"Created review: {path}"


def _goal_line_link(name: str) -> str | None:
    """First link on the undertaking file's '**Goal:**' line (active, else archived)."""
    for base in (GUIDE_FOLDERS["undertakings"], f"{GUIDE_FOLDERS['index']}/Undertakings"):
        path = NOTEBOOK_PATH / base / name / f"{name}.md"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").split("\n"):
                if line.startswith("**Goal:**"):
                    m = re.search(r"\[\[([^\]|]+)", line)
                    return m.group(1) if m else None
            return None
    return None


def _goals_for_undertaking(name: str, goals: list[dict]) -> list[str]:
    """Goals listing the undertaking; else the first link on its '**Goal:**' line; else []."""
    found = [g["name"] for g in goals if name in g["undertakings"]]
    if found:
        return found
    link = _goal_line_link(name)
    return [link] if link else []


def _primary_goal(name: str) -> str | None:
    """The goal an undertaking is filed under: its '**Goal:**' link, else the alphabetically
    first goal listing it, else None."""
    link = _goal_line_link(name)
    if link:
        return link
    listed = sorted(g["name"] for g in _list_all_goals() if name in g["undertakings"])
    return listed[0] if listed else None


def _bad_name(name: str) -> bool:
    """True for an empty name or one that could escape its folder."""
    return name.strip() in ("", ".", "..") or "/" in name or "\\" in name


def _undertaking_file(name: str) -> str | None:
    if _bad_name(name):
        return None
    for base in (GUIDE_FOLDERS["undertakings"], f"{GUIDE_FOLDERS['index']}/Undertakings"):
        rel = f"{base}/{name}/{name}.md"
        if (NOTEBOOK_PATH / rel).is_file():
            return rel
    return None


def _weekly_review_weekly(monday: date) -> str:
    rel, text = _load_or_create_week_note(monday)
    worked = weekly.parse_worked_on(text)
    goals = _list_all_goals()
    active = [g["name"] for g in goals if g.get("status", "Active") == "Active"]

    by_goal: dict[str, list[str]] = {}
    no_goal: list[str] = []
    for u in worked:
        mapped = _goals_for_undertaking(u, goals)
        for gname in mapped:
            by_goal.setdefault(gname, []).append(u)
        if not mapped:
            no_goal.append(u)

    def line(u: str) -> str:
        return f"- [[{u}]] — {worked[u]}"

    body = "## Review\n\n### Goal Coverage\n"
    shown = False
    for gname in active + [g for g in by_goal if g not in active]:
        if gname in by_goal:
            shown = True
            label = gname if gname in active else f"{gname} (not active)"
            body += f"\n**{label}**\n" + "\n".join(line(u) for u in by_goal[gname]) + "\n"
    if no_goal:
        shown = True
        body += "\n**No goal**\n" + "\n".join(line(u) for u in no_goal) + "\n"
    if not shown:
        body += "\n_No work logged this week._\n"

    neglected = [g for g in active if g not in by_goal]
    body += "\n### Neglected Goals\n"
    body += "".join(f"- {g}\n" for g in neglected) if neglected else "None.\n"

    done = [u for u, n in worked.items() if "completed ✅" in n]
    body += "\n### Completed This Week\n"
    body += "".join(f"- [[{u}]] ✅\n" for u in done) if done else "None.\n"

    unfiled = [n for n, filed in weekly.parse_notes(text) if not filed]
    if unfiled:
        groups: dict[str, list[str]] = {}
        unassigned: list[str] = []
        for n in unfiled:
            target = next(
                (
                    m.group(1).strip()
                    for m in re.finditer(r"\[\[([^\]|]+)", n)
                    if _undertaking_file(m.group(1).strip())
                ),
                None,
            )
            if target:
                groups.setdefault(target, []).append(n)
            else:
                unassigned.append(n)
        body += "\n### Notes to File\n"
        for target, notes in groups.items():
            body += f"\n#### [[{target}]]\n" + "\n".join(notes) + "\n"
        if unassigned:
            body += "\n#### Unassigned\n" + "\n".join(unassigned) + "\n"

    body += f"\n{weekly._NEXT}\n**Focus:**\n**Why:**\n\nGenerated: {_today().isoformat()}\n"
    (NOTEBOOK_PATH / rel).write_text(weekly.replace_review(text, body), encoding="utf-8")
    final = (NOTEBOOK_PATH / rel).read_text(encoding="utf-8")
    review = re.search(r"^## Review[ \t]*$", final, re.MULTILINE)
    note = ""
    open_rel = weekly.open_weekly_note_relpath(monday)
    if rel == open_rel:
        archive_rel = weekly.weekly_note_relpath(monday)
        if (NOTEBOOK_PATH / archive_rel).exists():
            note = (
                f"\n\nNot moved: {archive_rel} already exists, so the reviewed note stays "
                f"in {rel}. Resolve the duplicate by hand."
            )
        else:
            (NOTEBOOK_PATH / archive_rel).parent.mkdir(parents=True, exist_ok=True)
            (NOTEBOOK_PATH / rel).rename(NOTEBOOK_PATH / archive_rel)
            rel = archive_rel
    return (
        f"Updated weekly review: {rel}\n\n{final[review.start() if review else 0:]}{note}"
    )


@_tool("weekly")
def file_note(note: str, undertaking: str, week_start: str | None = None) -> str:
    """File a note from a week's Notes into an undertaking's Notes section.

    The note is matched by its first line (exact, else a unique substring); if `note` has
    several lines only its first line is used. Its text is appended to the undertaking's Notes
    with a "(from Week NN)" prefix, and the weekly note's line is marked with a link to the
    undertaking.

    Args:
        note: Exact first line, or a unique substring of it, of a note in the week's Notes
        undertaking: Name of the undertaking to file it into
        week_start: Any date (YYYY-MM-DD) in the week whose note to use, normally its Monday.
                    Defaults to this week. Pass last week's Monday when reviewing late.
    """
    target_day = parse_date(week_start).date() if week_start else _today()
    monday = weekly.week_monday(target_day)
    rel, text = _load_or_create_week_note(monday)
    notes = weekly.parse_notes(text)
    firsts = [weekly.strip_filed_marker(n.split("\n")[0]) for n, _ in notes]
    note = note.strip().split("\n")[0].strip()
    hits = [i for i, f in enumerate(firsts) if f.strip() == note]
    if not hits:
        hits = [i for i, f in enumerate(firsts) if note and note in f]
    if not hits:
        return f"Note not found in the Notes of {rel}: '{note}'. Nothing written."
    if len(hits) > 1:
        options = "; ".join(f"'{firsts[i]}'" for i in hits)
        return f"Note '{note}' is ambiguous ({len(hits)} matches): {options}. Nothing written."
    full, filed = notes[hits[0]]
    if filed:
        return f"Note '{firsts[hits[0]]}' is already filed. Nothing written."
    if _bad_name(undertaking):
        return f"Invalid undertaking name '{undertaking}'. Nothing written."
    target = _undertaking_file(undertaking)
    if not target:
        return f"Undertaking '{undertaking}' not found in Undertakings or Index. Nothing written."
    label = f"(from Week {monday.isocalendar()[1]:02d})"
    first, nl, rest = full.partition("\n")
    if first.startswith("- "):
        block = f"- {label} {first[2:]}{nl}{rest}"
    else:
        block = f"{label} {full}"
    utext = (NOTEBOOK_PATH / target).read_text(encoding="utf-8")
    new_utext = weekly.append_to_section(utext, "## Notes", block)
    new_text = weekly.mark_note_filed(text, full.split("\n")[0], undertaking)
    if new_text == text or new_utext == utext:
        return "Error: could not mark the note as filed. Nothing written."
    (NOTEBOOK_PATH / target).write_text(new_utext, encoding="utf-8")
    (NOTEBOOK_PATH / rel).write_text(new_text, encoding="utf-8")
    return f"Filed note into [[{undertaking}]] ({target}) and marked it in {rel}."


_TRIAGE_INSTRUCTIONS = """For each unfiled note (N), Worked On line (W) and unknown link (L) above, propose exactly one of:
- **file** into an existing undertaking: `file_note(note, undertaking)`
- **new undertaking**, with a proposed name and goal: `create_undertaking`, then `file_note` for a note
- **reminder**: `remind_me`, with `due_date` if a date is mentioned
- **leave**

Before proposing a file or a new undertaking, call `search_index` with the item's gist to check the archive for related past undertakings. Mention a strong match in the proposal (e.g. "related: archived [[X]]"), and when creating the new undertaking pass it as `create_undertaking(..., related="X")` so the two are linked. Ignore weak matches.
Skip Worked On lines that are plainly just progress on their own undertaking. Present one numbered proposal list referencing the N/W/L ids. The user approves or edits it in one reply; then execute only the approved items. Never create undertakings, file notes or set reminders without that approval.
When triaging a past week, pass `week_start` through to `file_note`."""


def _triage_context(monday: date) -> str:
    """Markdown context for triaging a week's notes, Worked On lines and unknown links."""
    week = monday.isocalendar()[1]
    rel = _find_week_note(monday)
    if not rel:
        return f"No weekly note for Week {week:02d} ({monday.isoformat()}). Nothing to triage."
    text = (NOTEBOOK_PATH / rel).read_text(encoding="utf-8")
    index = GUIDE_FOLDERS["index"]

    def numbered(prefix: str, items: list[str]) -> list[str]:
        out = []
        for i, item in enumerate(items, 1):
            first, _, rest = item.partition("\n")
            out.append(f"{prefix}{i}. {first}")
            out.extend(f"    {ln}" for ln in rest.split("\n") if rest)
        return out

    sections: list[str] = []
    unfiled = [n for n, filed in weekly.parse_notes(text) if not filed]
    if unfiled:
        sections.append("## Unfiled Notes\n" + "\n".join(numbered("N", unfiled)))
    lines = text.split("\n")
    found = weekly._bounds(lines, "## Worked On")
    worked: list[str] = []
    if found:
        heading = ""
        for ln in lines[found[0] + 1 : found[1]]:
            if weekly._level(ln) == 3:
                heading = ln[4:].strip()
            elif ln.strip():
                worked.append(f"[{heading}] {ln}" if heading else ln)
    if worked:
        sections.append("## Worked On\n" + "\n".join(numbered("W", worked)))

    all_goals = _list_all_goals()
    goal_names = {g["name"] for g in all_goals}
    archived_goals = NOTEBOOK_PATH / index / "Goals"
    if archived_goals.is_dir():
        goal_names |= {f.stem for f in archived_goals.glob("*.md")}
    unknown: list[str] = []
    for m in re.finditer(r"\[\[([^\]|#]+)", text):
        name = m.group(1).strip()
        if name in unknown or name in goal_names:
            continue
        if any(
            (NOTEBOOK_PATH / base / name).is_dir()
            for base in (GUIDE_FOLDERS["undertakings"], f"{index}/Undertakings")
        ):
            continue
        unknown.append(f"[[{name}]]")
    if unknown:
        sections.append("## Unknown Links\n" + "\n".join(numbered("L", unknown)))

    active = [g for g in all_goals if g.get("status", "Active") == "Active"]
    base = NOTEBOOK_PATH / GUIDE_FOLDERS["undertakings"]
    names = sorted(d.name for d in base.iterdir() if d.is_dir()) if base.is_dir() else []
    if names:
        rows = []
        for name in names:
            goals = _goals_for_undertaking(name, all_goals)
            rows.append(f"- [[{name}]] — {', '.join(goals) if goals else 'no goal'}")
        sections.append("## Active Undertakings\n" + "\n".join(rows))
    if active:
        rows = [f"- {g['name']} — {g['description']}" if g["description"] else f"- {g['name']}" for g in active]
        sections.append("## Active Goals\n" + "\n".join(rows))
    sections.append("## Instructions\n" + _TRIAGE_INSTRUCTIONS)
    return f"# Triage: Week {week:02d} ({rel})\n\n" + "\n\n".join(sections)


def _triage_monday(week_start: str | None) -> date:
    return weekly.week_monday(parse_date(week_start).date() if week_start else _today())


@_tool("weekly")
def triage_week(week_start: str | None = None) -> str:
    """Gather a week's unfiled notes, Worked On lines and unknown links for triage.

    Returns context plus instructions: propose filing each item into an undertaking, creating
    a new undertaking, setting a reminder, or leaving it, then act only on the user's approval.

    Args:
        week_start: Any date (YYYY-MM-DD) in the week to triage, normally its Monday.
                    Defaults to this week.
    """
    return _triage_context(_triage_monday(week_start))


@_prompt("weekly", name="triage_week")
def triage_week_prompt(week_start: str | None = None) -> str:
    """Triage this week's notes: file them, start undertakings, or set reminders."""
    return _triage_context(_triage_monday(week_start))


@_tool("daily", "weekly")
def weekly_review(week_start: str | None = None) -> str:
    """Run a goal-aware weekly review.

    Daily mode: analyzes the past 7 days of daily notes and shows which goals received
    focus (and how many days), completed and incomplete tasks by focus goal, neglected goals,
    and space for next week's intentions. Saves to Evaluate/Weekly/.

    Weekly mode: appends (or replaces) a "## Review" section in the week's note, built from
    its Worked On log: goal coverage, neglected goals, completed undertakings, notes to file,
    and next week's intentions. Then moves the note from Weekly/ to Evaluate/Weekly/YYYY/.

    Args:
        week_start: Monday of the review week in YYYY-MM-DD format.
                    Defaults to the most recent Monday.
    """
    if CADENCE == "weekly":
        target = parse_date(week_start).date() if week_start else _today()
        return _weekly_review_weekly(weekly.week_monday(target))
    if week_start:
        monday = parse_date(week_start)
    else:
        today = datetime.now()
        monday = today - timedelta(days=today.weekday())

    sunday = monday + timedelta(days=6)
    from_date = format_date(monday)
    to_date = format_date(sunday)
    week_num = monday.isocalendar()[1]

    notes = get_daily_notes_in_range(from_date, to_date)

    # Parse all daily summaries
    summaries = []
    for filename, content in notes:
        summaries.append(summarize_daily_note(filename, content))

    # Track goal focus across the week
    goal_days: dict[str, list[str]] = {}  # goal_name -> [dates]
    goal_completed: dict[str, list[str]] = {}
    goal_incomplete: dict[str, list[str]] = {}
    unfocused_completed = []
    unfocused_incomplete = []

    for s in summaries:
        date = s["filename"].replace(f"{GUIDE_FOLDERS['daily']}/", "").replace(".md", "")
        focus = s["focus_goal"]

        if focus:
            goal_days.setdefault(focus, []).append(date)
            goal_completed.setdefault(focus, []).extend(s["completed_tasks"])
            goal_incomplete.setdefault(focus, []).extend(s["incomplete_tasks"])
        else:
            unfocused_completed.extend(s["completed_tasks"])
            unfocused_incomplete.extend(s["incomplete_tasks"])

    # Get all active goals to identify neglected ones
    sections = _goals_by_status()
    active_goal_names = [g["name"] for g in sections.get("Active", [])]

    focused_goals = set(goal_days.keys())
    neglected_goals = [g for g in active_goal_names if g not in focused_goals]

    # Build the review
    out = f"# Week {week_num} Review\n\n"
    out += f"**Period:** {from_date} to {to_date}\n"
    out += f"**Daily Notes:** {len(notes)} / 7\n\n"

    # Goal coverage summary
    out += "## Goal Coverage\n\n"
    if goal_days:
        out += "| Goal | Days | Completed | Incomplete |\n"
        out += "|------|------|-----------|------------|\n"
        for goal_name in active_goal_names:
            if goal_name in goal_days:
                days = len(goal_days[goal_name])
                done = len(goal_completed.get(goal_name, []))
                remaining = len(goal_incomplete.get(goal_name, []))
                out += f"| {goal_name} | {days} | {done} | {remaining} |\n"
        # Include goals focused on that aren't in active list (edge case)
        for goal_name in goal_days:
            if goal_name not in active_goal_names:
                days = len(goal_days[goal_name])
                done = len(goal_completed.get(goal_name, []))
                remaining = len(goal_incomplete.get(goal_name, []))
                out += f"| {goal_name} *(not in active goals)* | {days} | {done} | {remaining} |\n"
        out += "\n"
    else:
        out += "*No goals were focused on this week.*\n\n"

    # Neglected goals
    if neglected_goals:
        out += "## Neglected Goals\n\n"
        out += "These active goals received no focus this week:\n"
        for g in neglected_goals:
            out += f"- {g}\n"
        out += "\n"

    # Accomplishments
    all_completed = []
    for tasks in goal_completed.values():
        all_completed.extend(tasks)
    all_completed.extend(unfocused_completed)

    if all_completed:
        out += "## Accomplishments\n\n"
        for task in all_completed:
            clean = task.replace("- [x]", "").replace("[x]", "").strip()
            out += f"- {clean}\n"
        out += "\n"

    # Carry-over (incomplete tasks)
    all_incomplete = []
    for tasks in goal_incomplete.values():
        all_incomplete.extend(tasks)
    all_incomplete.extend(unfocused_incomplete)

    if all_incomplete:
        out += "## Carry-Over\n\n"
        out += "Incomplete tasks to consider for next week:\n"
        for task in all_incomplete:
            clean = task.replace("- [ ]", "").replace("[ ]", "").strip()
            out += f"- [ ] {clean}\n"
        out += "\n"

    # Next week intentions (blank for user to fill)
    out += "## Next Week's Intentions\n\n"
    out += "**Primary goal focus:**\n\n"
    out += "**Key tasks:**\n- [ ] \n\n"

    out += "---\n\n"
    out += f"Generated: {format_date(datetime.now())}\n"

    # Save
    year = monday.year
    path = f"{GUIDE_FOLDERS['evaluate']}/Weekly/{year}/Week-{week_num:02d}-{from_date}.md"
    _write_note(path, out)

    return f"Created weekly review: {path}\n\n{out}"


def _monthly_evaluation_weekly(
    year: int, month: int, month_name: str, weekly_notes: list[tuple[str, str]]
) -> str:
    """Weekly-mode monthly evaluation: goal health by weeks active."""
    total = len(weekly_notes)
    all_goals = _list_all_goals()
    active_goals = _goals_by_status().get("Active", [])
    active_names = [g["name"] for g in active_goals]

    weeks_active: dict[str, int] = {}
    touched: dict[str, set[str]] = {}
    completed: dict[str, set[str]] = {}
    for _name, text in weekly_notes:
        seen: set[str] = set()
        for u, note in weekly.parse_worked_on(text).items():
            for gname in _goals_for_undertaking(u, all_goals):
                seen.add(gname)
                touched.setdefault(gname, set()).add(u)
                if "completed ✅" in note:
                    completed.setdefault(gname, set()).add(u)
        for gname in seen:
            weeks_active[gname] = weeks_active.get(gname, 0) + 1

    out = f"# {month_name} {year} — Monthly Evaluation\n\n"
    out += f"**Weekly notes this month:** {total}\n\n"
    out += "## Goal Health\n\n"
    out += "| Goal | Weeks Active | % of Weeks | Undertakings | Completed | Health |\n"
    out += "|------|--------------|------------|--------------|-----------|--------|\n"
    for g in active_names:
        weeks = weeks_active.get(g, 0)
        pct = (weeks / total * 100) if total > 0 else 0
        if weeks == 0:
            health = "Neglected"
        elif pct < 25:
            health = "Low"
        elif pct < 50:
            health = "Moderate"
        else:
            health = "Strong"
        out += (
            f"| {g} | {weeks} | {pct:.0f}% | {len(touched.get(g, ()))} "
            f"| {len(completed.get(g, ()))} | {health} |\n"
        )
    out += "\n"

    neglected = [g for g in active_names if weeks_active.get(g, 0) == 0]
    if neglected:
        out += "## Neglected Goals\n\n"
        out += "These goals received zero attention this month. Consider whether to:\n"
        out += "- **Recommit** — schedule specific work\n"
        out += "- **Pause** — move to Paused if not a priority right now\n"
        out += "- **Remove** — complete or drop if no longer relevant\n\n"
        for g in neglected:
            out += f"- **{g}** — \n"
        out += "\n"

    out += "## Goal Evolution\n\n"
    out += "Review each active goal and decide:\n\n"
    for goal in active_goals:
        out += f"### {goal['name']}\n"
        out += f"{goal['description']}\n"
        out += f"- Weeks active: {weeks_active.get(goal['name'], 0)}/{total}\n"
        if goal["undertakings"]:
            out += f"- Undertakings: {', '.join(goal['undertakings'])}\n"
        out += "- **Action:** *(keep / pause / complete / evolve)*\n\n"

    out += "## New Goals to Consider\n\n"
    out += "- \n\n"
    out += "---\n\n"
    out += f"Generated: {_today().isoformat()}\n"

    path = f"{GUIDE_FOLDERS['evaluate']}/Monthly/{year}/{month:02d}-{month_name}.md"
    _write_note(path, out)
    return f"Created monthly evaluation: {path}\n\n{out}"


@_tool("daily", "weekly")
def monthly_evaluation(year: int, month: int) -> str:
    """Run a monthly goal evaluation.

    Reads all weekly reviews/notes from the month and aggregates goal health:
    - Daily mode: total focus days per goal across the month
    - Weekly mode: weeks active per goal (weeks with logged undertaking work), the
      undertakings touched and completed
    - Weeks each goal was neglected
    - Goal momentum (trending up/down/flat)
    - Prompts for goal evolution (add, pause, complete, reprioritize)

    Saves to Evaluate/Monthly/.

    Args:
        year: Year (e.g., 2026)
        month: Month number (1-12)
    """
    month_name = datetime(year, month, 1).strftime("%B")

    # Find all weekly review files for this month
    weekly_dir = NOTEBOOK_PATH / GUIDE_FOLDERS["evaluate"] / "Weekly" / str(year)
    weekly_reviews = []
    _archived = []

    if weekly_dir.exists():
        for f in sorted(weekly_dir.iterdir()):
            if f.is_file() and f.suffix == ".md":
                # Check if the week falls in this month
                # Filename format: Week-NN-YYYY-MM-DD.md
                match = re.match(r'Week-(\d+)-(\d{4}-\d{2}-\d{2})\.md', f.name)
                if match:
                    week_date = parse_date(match.group(2))
                    if week_date.month == month or (week_date + timedelta(days=6)).month == month:
                        text = f.read_text(encoding="utf-8")
                        weekly_reviews.append((f.name, text))
                        _archived.append((f.name, text, match.group(2)))

    if CADENCE == "weekly":
        by_monday = {m: (n, t) for n, t, m in _archived}
        open_dir = NOTEBOOK_PATH / weekly.OPEN_WEEKLY_FOLDER
        if open_dir.is_dir():
            for f in sorted(open_dir.glob("Week-*.md")):
                match = re.match(r'Week-(\d+)-(\d{4}-\d{2}-\d{2})\.md', f.name)
                if match:
                    d = parse_date(match.group(2))
                    if d.month == month or (d + timedelta(days=6)).month == month:
                        by_monday[match.group(2)] = (f.name, f.read_text(encoding="utf-8"))
        return _monthly_evaluation_weekly(
            year, month, month_name, [by_monday[k] for k in sorted(by_monday)]
        )

    # Also gather daily notes for the full month to get raw data
    first_day = f"{year}-{month:02d}-01"
    if month == 12:
        last_day = f"{year + 1}-01-01"
    else:
        last_day = f"{year}-{month + 1:02d}-01"
    last_day_dt = parse_date(last_day) - timedelta(days=1)
    last_day = format_date(last_day_dt)

    daily_notes = get_daily_notes_in_range(first_day, last_day)
    daily_summaries = [summarize_daily_note(fn, content) for fn, content in daily_notes]

    # Aggregate goal focus across the month from daily notes
    goal_total_days: dict[str, int] = {}
    goal_total_completed: dict[str, int] = {}
    total_days_with_notes = len(daily_summaries)

    for s in daily_summaries:
        focus = s["focus_goal"]
        if focus:
            goal_total_days[focus] = goal_total_days.get(focus, 0) + 1
            goal_total_completed[focus] = goal_total_completed.get(focus, 0) + len(s["completed_tasks"])

    # Get active goals
    sections = _goals_by_status()
    active_goals = sections.get("Active", [])
    active_goal_names = [g["name"] for g in active_goals]

    # Build the evaluation
    out = f"# {month_name} {year} — Monthly Evaluation\n\n"
    out += f"**Daily notes this month:** {total_days_with_notes}\n"
    out += f"**Weekly reviews found:** {len(weekly_reviews)}\n\n"

    # Goal health dashboard
    out += "## Goal Health\n\n"
    out += "| Goal | Focus Days | % of Month | Tasks Done | Health |\n"
    out += "|------|-----------|------------|------------|--------|\n"

    for goal_name in active_goal_names:
        days = goal_total_days.get(goal_name, 0)
        pct = (days / total_days_with_notes * 100) if total_days_with_notes > 0 else 0
        completed = goal_total_completed.get(goal_name, 0)

        if days == 0:
            health = "Neglected"
        elif pct < 10:
            health = "Low"
        elif pct < 25:
            health = "Moderate"
        else:
            health = "Strong"

        out += f"| {goal_name} | {days} | {pct:.0f}% | {completed} | {health} |\n"

    out += "\n"

    # Neglected goals (zero focus days)
    neglected = [g for g in active_goal_names if goal_total_days.get(g, 0) == 0]
    if neglected:
        out += "## Neglected Goals\n\n"
        out += "These goals received zero focus this month. Consider whether to:\n"
        out += "- **Recommit** — schedule specific days/tasks\n"
        out += "- **Pause** — move to Paused if not a priority right now\n"
        out += "- **Remove** — complete or drop if no longer relevant\n\n"
        for g in neglected:
            out += f"- **{g}** — \n"
        out += "\n"

    # Strong goals
    strong = [g for g in active_goal_names if goal_total_days.get(g, 0) >= total_days_with_notes * 0.25]
    if strong:
        out += "## Strong Goals\n\n"
        out += "These goals received consistent attention:\n"
        for g in strong:
            days = goal_total_days[g]
            out += f"- **{g}** — {days} days focused\n"
        out += "\n"

    # Goal evolution prompts
    out += "## Goal Evolution\n\n"
    out += "Review each active goal and decide:\n\n"
    for goal in active_goals:
        days = goal_total_days.get(goal["name"], 0)
        out += f"### {goal['name']}\n"
        out += f"{goal['description']}\n"
        out += f"- Focus days: {days}/{total_days_with_notes}\n"
        if goal["undertakings"]:
            out += f"- Undertakings: {', '.join(goal['undertakings'])}\n"
        out += f"- **Action:** *(keep / pause / complete / evolve)*\n\n"

    out += "## New Goals to Consider\n\n"
    out += "- \n\n"

    out += "---\n\n"
    out += f"Generated: {format_date(datetime.now())}\n"

    # Save
    path = f"{GUIDE_FOLDERS['evaluate']}/Monthly/{year}/{month:02d}-{month_name}.md"
    _write_note(path, out)

    return f"Created monthly evaluation: {path}\n\n{out}"


@_tool("daily", "weekly")
def reindex_archive() -> str:
    """Rebuild the RAG index by scanning all files in Index/.

    Use this after migrating content into Index/ or if the index seems stale.
    The first run will download the embedding model (~80MB) which may take a moment.
    """
    from guide_mcp.rag import index_directory

    files, chunks = index_directory(NOTEBOOK_PATH, GUIDE_FOLDERS["index"])
    return f"Indexed {files} files ({chunks} chunks) from {GUIDE_FOLDERS['index']}/"


@_tool("daily", "weekly")
def search_index(query: str, n_results: int = 5) -> str:
    """Search the Index/ archive using natural language.

    Finds relevant content from completed undertakings, archived daily notes,
    and reviews using semantic similarity.

    Args:
        query: Natural language search query (e.g., "S3 bucket setup", "fuzzing harness")
        n_results: Number of results to return (default: 5)
    """
    from guide_mcp.rag import search, get_stats

    stats = get_stats(NOTEBOOK_PATH)
    if stats["total_chunks"] == 0:
        return "The RAG index is empty. Run `reindex_archive` first to index the Index/ folder."

    results = search(NOTEBOOK_PATH, query, n_results=n_results)

    if not results:
        return f"No results found for: {query}"

    out = f"## Search Results for: {query}\n\n"
    for i, r in enumerate(results, 1):
        # Lower distance = better match. Show as relevance percentage.
        relevance = max(0, (2 - r['distance']) / 2 * 100)
        out += f"### {i}. {r['source']} (relevance: {relevance:.0f}%)\n\n"
        # Truncate long chunks for readability
        chunk = r["chunk"]
        if len(chunk) > 500:
            chunk = chunk[:500] + "..."
        out += f"{chunk}\n\n"

    out += f"---\n*Index: {stats['total_files']} files, {stats['total_chunks']} chunks*\n"
    return out


@_tool("daily", "weekly")
def index_stats() -> str:
    """Show statistics about the RAG index."""
    from guide_mcp.rag import get_stats

    stats = get_stats(NOTEBOOK_PATH)
    if stats["total_chunks"] == 0:
        return "The RAG index is empty. Run `reindex_archive` to build it."

    out = f"## RAG Index Stats\n\n"
    out += f"- **Files indexed:** {stats['total_files']}\n"
    out += f"- **Total chunks:** {stats['total_chunks']}\n\n"
    out += f"### Indexed Files\n\n"
    for source in stats["sources"]:
        out += f"- {source}\n"
    return out


def main():
    mcp.run()


if __name__ == "__main__":
    main()
