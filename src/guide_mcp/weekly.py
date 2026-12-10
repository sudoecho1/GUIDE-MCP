"""Pure text helpers for the weekly note. No filesystem access."""

from datetime import date, timedelta

WEEKLY_FOLDER = "Evaluate/Weekly"
_SEP = " — "


def week_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly_note_relpath(monday: date) -> str:
    week = monday.isocalendar()[1]
    return f"{WEEKLY_FOLDER}/{monday.year}/Week-{week:02d}-{monday.isoformat()}.md"


def new_weekly_note(monday: date, focus: str = "", why: str = "") -> str:
    week = monday.isocalendar()[1]
    sunday = monday + timedelta(days=6)
    return (
        f"# Week {week:02d} — {monday.isoformat()} to {sunday.isoformat()}\n\n"
        "## Intentions\n"
        f"**Focus:**{' ' + focus if focus else ''}\n"
        f"**Why:**{' ' + why if why else ''}\n\n"
        "## Worked On\n\n"
        "## Notes\n\n"
    )


def _level(line: str) -> int:
    """Heading level of a line ('## x' -> 2), or 0 if it is not a heading."""
    hashes = len(line) - len(line.lstrip("#"))
    return hashes if 0 < hashes < len(line) and line[hashes] == " " else 0


def _bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    """(heading_index, end_index) of a section; end is the next heading of the same or
    higher level, or len(lines)."""
    level = _level(heading)
    for i, line in enumerate(lines):
        if line.rstrip() == heading:
            for j in range(i + 1, len(lines)):
                if 0 < _level(lines[j]) <= level:
                    return i, j
            return i, len(lines)
    return None


def ensure_section(text: str, heading: str) -> str:
    lines = text.split("\n")
    if _bounds(lines, heading):
        return text
    review = _bounds(lines, "## Review")
    if review:
        i = review[0]
        pad = [""] if i > 0 and lines[i - 1].strip() else []
        return "\n".join(lines[:i] + pad + [heading, ""] + lines[i:])
    base = text.rstrip("\n")
    return f"{base}\n\n{heading}\n" if base else f"{heading}\n"


def add_work_entry(text: str, undertaking: str, note: str) -> str:
    text = ensure_section(text, "## Worked On")
    lines = text.split("\n")
    start, end = _bounds(lines, "## Worked On")
    prefix = f"- [[{undertaking}]]{_SEP}"
    for i in range(start + 1, end):
        if lines[i].startswith(prefix):
            lines[i] = f"{lines[i]}; {note}"
            return "\n".join(lines)
    last = start
    for i in range(start + 1, end):
        if lines[i].strip():
            last = i
    lines.insert(last + 1, prefix + note)
    return "\n".join(lines)


def parse_worked_on(text: str) -> dict[str, str]:
    lines = text.split("\n")
    found = _bounds(lines, "## Worked On")
    entries: dict[str, str] = {}
    if not found:
        return entries
    for line in lines[found[0] + 1 : found[1]]:
        if line.startswith("- [[") and "]]" + _SEP in line:
            name, _, rest = line[4:].partition("]]" + _SEP)
            entries[name] = rest.strip()
    return entries


def read_intentions(text: str, heading: str) -> tuple[str, str]:
    lines = text.split("\n")
    found = _bounds(lines, heading)
    focus = why = ""
    if found:
        for line in lines[found[0] + 1 : found[1]]:
            if line.startswith("**Focus:**"):
                focus = line[len("**Focus:**") :].strip()
            elif line.startswith("**Why:**"):
                why = line[len("**Why:**") :].strip()
    return focus, why


def set_intentions(text: str, focus: str, why: str) -> str:
    text = ensure_section(text, "## Intentions")
    lines = text.split("\n")
    start, end = _bounds(lines, "## Intentions")
    for label, value in (("**Focus:**", focus), ("**Why:**", why)):
        new = f"{label} {value}".rstrip()
        idx = next((i for i in range(start + 1, end) if lines[i].startswith(label)), None)
        if idx is not None:
            lines[idx] = new
        else:
            # Focus goes right after the heading, Why right after Focus.
            at = start + 1
            if label == "**Why:**":
                at = next(
                    (i + 1 for i in range(start + 1, end) if lines[i].startswith("**Focus:**")),
                    at,
                )
            lines.insert(at, new)
            end += 1
    return "\n".join(lines)
