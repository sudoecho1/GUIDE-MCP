#!/usr/bin/env python3
"""MCP server for the GUIDE (Goals, Undertakings, Index, Daily, Evaluate) notebook system."""

import os
import re
from datetime import datetime, timedelta
from pathlib import Path
from fastmcp import FastMCP


# Configuration
NOTEBOOK_PATH = Path(os.getenv("GUIDE_NOTEBOOK_PATH", str(Path.home() / "Documents" / "MyNotebook")))

# GUIDE folder structure — each letter maps to a top-level folder
GUIDE_FOLDERS = {
    "goals": "Goals",
    "undertakings": "Undertakings",
    "index": "Index",
    "daily": "Daily",
    "evaluate": "Evaluate",
}

# Daily note template
DAILY_NOTE_TEMPLATE = """# {date}

## Evaluate
**Focus:**
**Why:**

## Planned
- [ ]

## Unplanned
-

---

## Notes

"""

# Initialize FastMCP server
mcp = FastMCP("GUIDE")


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


def _goals_path() -> str:
    return f"{GUIDE_FOLDERS['goals']}/README.md"


def _read_goals_content() -> str:
    return _read_note(_goals_path())


def _parse_goals(content: str) -> dict[str, list[dict]]:
    """Parse Goals/README.md into structured data.

    Returns dict with keys: 'Active', 'Paused', 'Completed'.
    Each value is a list of dicts: {'name', 'description', 'undertakings'}
    """
    sections: dict[str, list[dict]] = {"Active": [], "Paused": [], "Completed": []}
    current_section = None
    current_goal = None

    for line in content.split("\n"):
        stripped = line.strip()

        if stripped.startswith("## "):
            section_name = stripped[3:].strip()
            if section_name in sections:
                if current_goal and current_section:
                    sections[current_section].append(current_goal)
                current_section = section_name
                current_goal = None
            continue

        if current_section is None:
            continue

        if stripped.startswith("### "):
            if current_goal:
                sections[current_section].append(current_goal)
            current_goal = {"name": stripped[4:].strip(), "description": "", "undertakings": []}
            continue

        if current_goal is None:
            continue

        if stripped.startswith("- **Undertakings:**"):
            links_part = stripped.split("**Undertakings:**")[1].strip()
            if links_part and links_part != "\u2014":
                current_goal["undertakings"] = re.findall(r'\[\[([^\]]+)\]\]', links_part)
        elif stripped and not stripped.startswith("- **"):
            if current_goal["description"]:
                current_goal["description"] += " " + stripped
            else:
                current_goal["description"] = stripped

    if current_goal and current_section:
        sections[current_section].append(current_goal)

    return sections


def _rebuild_goals_file(sections: dict[str, list[dict]]) -> str:
    lines = ["# Goals", ""]

    for section_name in ["Active", "Paused", "Completed"]:
        lines.append(f"## {section_name}")
        lines.append("")
        for goal in sections.get(section_name, []):
            lines.append(f"### {goal['name']}")
            if goal["description"]:
                lines.append(goal["description"])
            if goal["undertakings"]:
                links = ", ".join(f"[[{u}]]" for u in goal["undertakings"])
                lines.append(f"- **Undertakings:** {links}")
            else:
                lines.append("- **Undertakings:** \u2014")
            lines.append("")

    return "\n".join(lines)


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
        "evaluate": [],
        "planned": [],
        "unplanned": [],
        "notes": [],
        "completed_tasks": [],
        "incomplete_tasks": [],
    }

    section = None
    for line in lines:
        line_stripped = line.strip()

        if "## Evaluate" in line:
            section = "evaluate"
        elif "## Planned" in line:
            section = "planned"
        elif "## Unplanned" in line:
            section = "unplanned"
        elif "## Notes" in line:
            section = "notes"
        elif line_stripped.startswith("##") or line_stripped.startswith("---"):
            section = None
        elif section and line_stripped and not line_stripped.startswith("#"):
            summary[section].append(line_stripped)
            if section in ["planned", "unplanned"]:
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


@mcp.tool()
def initialize_notebook() -> str:
    """Initialize a new GUIDE notebook structure with all required folders.

    Creates Goals/, Undertakings/, Index/, Daily/, Evaluate/.
    """
    for folder_name in GUIDE_FOLDERS.values():
        (NOTEBOOK_PATH / folder_name).mkdir(parents=True, exist_ok=True)

    # Index subfolders for archived content
    for subfolder in ["Undertakings", "Daily Notes"]:
        (NOTEBOOK_PATH / GUIDE_FOLDERS["index"] / subfolder).mkdir(parents=True, exist_ok=True)

    goals_file = NOTEBOOK_PATH / _goals_path()
    if not goals_file.exists():
        _write_note(_goals_path(), "# Goals\n\n## Active\n\n## Paused\n\n## Completed\n")

    return "Initialized GUIDE notebook: Goals/, Undertakings/, Index/, Daily/, Evaluate/"


@mcp.tool()
def create_daily_note(date: str | None = None) -> str:
    """Create a new daily note with the GUIDE template including the Evaluate section.

    Args:
        date: Date in YYYY-MM-DD format (optional, defaults to today)
    """
    date_str = date or format_date(datetime.now())
    note_path = f"{GUIDE_FOLDERS['daily']}/{date_str}.md"
    _write_note(note_path, DAILY_NOTE_TEMPLATE.format(date=date_str))
    return f"Created daily note: {note_path}"


@mcp.tool()
def read_goals() -> str:
    """Read the Goals file. Use this during your morning Evaluate to review active goals."""
    return _read_goals_content()


@mcp.tool()
def add_goal(name: str, description: str, status: str = "Active") -> str:
    """Add a new goal to the Goals file.

    Args:
        name: Goal name (e.g., "Grow Technical Skills")
        description: One-line directional description
        status: Active, Paused, or Completed (default: Active)
    """
    if status not in ("Active", "Paused", "Completed"):
        return f"Invalid status '{status}'. Must be Active, Paused, or Completed."

    content = _read_goals_content()
    sections = _parse_goals(content)

    for section_goals in sections.values():
        for goal in section_goals:
            if goal["name"].lower() == name.lower():
                return f"Goal '{name}' already exists."

    sections[status].append({"name": name, "description": description, "undertakings": []})
    _write_note(_goals_path(), _rebuild_goals_file(sections))
    return f"Added goal '{name}' under {status}."


@mcp.tool()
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
    content = _read_goals_content()
    sections = _parse_goals(content)

    found_section = None
    found_goal = None
    for section_name, goals in sections.items():
        for goal in goals:
            if goal["name"].lower() == name.lower():
                found_section = section_name
                found_goal = goal
                break
        if found_goal:
            break

    if not found_goal:
        return f"Goal '{name}' not found."

    changes = []

    if add_undertaking and add_undertaking not in found_goal["undertakings"]:
        found_goal["undertakings"].append(add_undertaking)
        changes.append(f"linked [[{add_undertaking}]]")

    if remove_undertaking and remove_undertaking in found_goal["undertakings"]:
        found_goal["undertakings"].remove(remove_undertaking)
        changes.append(f"unlinked [[{remove_undertaking}]]")

    if status and status != found_section:
        if status not in ("Active", "Paused", "Completed"):
            return f"Invalid status '{status}'. Must be Active, Paused, or Completed."
        sections[found_section].remove(found_goal)
        sections[status].append(found_goal)
        changes.append(f"moved to {status}")

    if not changes:
        return f"No changes made to goal '{name}'."

    _write_note(_goals_path(), _rebuild_goals_file(sections))
    return f"Updated goal '{name}': {', '.join(changes)}."


@mcp.tool()
def morning_evaluate() -> str:
    """Run the morning Evaluate ritual.

    Reads all active goals and their linked undertakings, returning a structured
    summary with open tasks. Use this to decide your focus for the day.
    """
    content = _read_goals_content()
    sections = _parse_goals(content)
    active_goals = sections.get("Active", [])

    if not active_goals:
        return "No active goals found. Add goals with the add_goal tool."

    lines = ["# Morning Evaluate", "", f"**Date:** {format_date(datetime.now())}", ""]

    for goal in active_goals:
        lines.append(f"## {goal['name']}")
        lines.append(goal["description"])
        lines.append("")

        if not goal["undertakings"]:
            lines.append("*No linked undertakings.*")
            lines.append("")
            continue

        for uname in goal["undertakings"]:
            readme_path = f"{GUIDE_FOLDERS['undertakings']}/{uname}/README.md"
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

    return "\n".join(lines)


@mcp.tool()
def create_undertaking(name: str, description: str, goal: str | None = None, tags: str | None = None) -> str:
    """Create a new undertaking with a README.

    If a goal is specified, links are created in both directions.

    Args:
        name: Undertaking name
        description: Brief description
        goal: Name of the parent goal (optional)
        tags: Comma-separated tags (optional)
    """
    readme_path = f"{GUIDE_FOLDERS['undertakings']}/{name}/README.md"
    goal_line = f"**Goal:** [[{goal}]]" if goal else "**Goal:** \u2014"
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
        try:
            goals_content = _read_goals_content()
            sections = _parse_goals(goals_content)
            for section_goals in sections.values():
                for g in section_goals:
                    if g["name"].lower() == goal.lower():
                        if name not in g["undertakings"]:
                            g["undertakings"].append(name)
                        break
            _write_note(_goals_path(), _rebuild_goals_file(sections))
        except FileNotFoundError:
            pass

    return f"Created undertaking: {readme_path}"


@mcp.tool()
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

    try:
        goals_content = _read_goals_content()
        sections = _parse_goals(goals_content)
        for section_goals in sections.values():
            for goal in section_goals:
                if name in goal["undertakings"]:
                    goal["undertakings"].remove(name)
        _write_note(_goals_path(), _rebuild_goals_file(sections))
    except FileNotFoundError:
        pass

    return f"Completed '{name}': moved to {dest} and unlinked from goals."


@mcp.tool()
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


@mcp.tool()
def read_note(note_path: str) -> str:
    """Read the contents of a note.

    Args:
        note_path: Relative path from notebook root
    """
    return _read_note(note_path)


@mcp.tool()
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

    _write_note(note_path, full_content)
    return f"Updated note: {note_path} ({mode})"


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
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


@mcp.tool()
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

    for note_path, content in notes:
        basename = Path(note_path).name
        _move_note(note_path, f"{archive_base}/{basename}")

    period_name = f"Archived: {from_date} to {to_date}"
    summary = generate_period_summary(from_date, to_date, period_name)

    readme = f"# Archived Daily Notes \u2014 {from_date} to {to_date}\n\n"
    readme += f"This folder contains {len(notes)} daily notes.\n\n---\n\n"
    readme += summary
    _write_note(f"{archive_base}/README.md", readme)

    return f"Archived {len(notes)} daily notes to {archive_base}"


@mcp.tool()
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


def main():
    mcp.run()


if __name__ == "__main__":
    main()
