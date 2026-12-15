"""Pure text helpers for the weekly note. No filesystem access."""

import re
from datetime import date, timedelta

WEEKLY_FOLDER = "Evaluate/Weekly"
OPEN_WEEKLY_FOLDER = "Weekly"
_SEP = " — "


def week_monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def weekly_note_relpath(monday: date) -> str:
    """Archive path of a week's note (where it lives once reviewed)."""
    week = monday.isocalendar()[1]
    return f"{WEEKLY_FOLDER}/{monday.year}/Week-{week:02d}-{monday.isoformat()}.md"


def open_weekly_note_relpath(monday: date) -> str:
    """Path of a week's note while the week is still open (not yet reviewed)."""
    week = monday.isocalendar()[1]
    return f"{OPEN_WEEKLY_FOLDER}/Week-{week:02d}-{monday.isoformat()}.md"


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


def _bounds(
    lines: list[str], heading: str, within: tuple[int, int] | None = None
) -> tuple[int, int] | None:
    """(heading_index, end_index) of a section; end is the next heading of the same or
    higher level, or len(lines). `within` restricts the search to a line range."""
    level = _level(heading)
    lo, hi = within if within else (0, len(lines))
    for i in range(lo, hi):
        line = lines[i]
        if line.rstrip() == heading:
            for j in range(i + 1, hi):
                if 0 < _level(lines[j]) <= level:
                    return i, j
            return i, hi
    return None


def _scoped_bounds(lines: list[str], heading: str) -> tuple[int, int] | None:
    """_bounds, except that Next Week's Intentions is only looked for inside '## Review'
    (a goal heading in Worked On can share its name)."""
    if heading == _NEXT:
        review = _bounds(lines, _REVIEW)
        return _bounds(lines, heading, review) if review else None
    return _bounds(lines, heading)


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


NO_GOAL = "No goal"


def _goal_sort_key(name: str) -> tuple[int, str]:
    return (1, "") if name == NO_GOAL else (0, name.lower())


def add_work_entry(text: str, undertaking: str, note: str, goal: str | None = None) -> str:
    """Log work under '## Worked On'.

    An existing '- [[undertaking]] — ...' line (flat or under any '### Goal') gets '; note'
    appended and `goal` is ignored. Otherwise the line goes last under '### {goal}' ('### No
    goal' when goal is None); subsections are sorted by name, 'No goal' last."""
    text = ensure_section(text, "## Worked On")
    lines = text.split("\n")
    start, end = _bounds(lines, "## Worked On")
    prefix = f"- [[{undertaking}]]{_SEP}"
    for i in range(start + 1, end):
        if lines[i].startswith(prefix):
            lines[i] = f"{lines[i]}; {note}"
            return "\n".join(lines)
    body = lines[start + 1 : end]
    trailing = 0
    while body and not body[-1].strip():
        body.pop()
        trailing += 1
    heading = f"### {goal or NO_GOAL}"
    subs = [i for i, ln in enumerate(body) if _level(ln) == 3]
    entry = prefix + note
    existing = next((i for i in subs if body[i].rstrip().lower() == heading.lower()), None)
    if existing is not None:
        nxt = next((i for i in subs if i > existing), len(body))
        last = existing
        for i in range(existing + 1, nxt):
            if body[i].strip():
                last = i
        body.insert(last + 1, entry)
    else:
        key = _goal_sort_key(goal or NO_GOAL)
        at = next(
            (i for i in subs if _goal_sort_key(body[i][4:].strip()) > key),
            len(body),
        )
        body[at:at] = [heading, entry]
    lines[start + 1 : end] = body + [""] * trailing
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
    found = _scoped_bounds(lines, heading)
    focus = why = ""
    if found:
        for line in lines[found[0] + 1 : found[1]]:
            if line.startswith("**Focus:**"):
                focus = line[len("**Focus:**") :].strip()
            elif line.startswith("**Why:**"):
                why = line[len("**Why:**") :].strip()
    return focus, why


def _set_focus_why(text: str, heading: str, focus: str, why: str) -> str:
    """Set Focus/Why lines in an existing section, inserting missing ones after the heading."""
    lines = text.split("\n")
    start, end = _scoped_bounds(lines, heading)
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


def set_intentions(text: str, focus: str, why: str) -> str:
    return _set_focus_why(ensure_section(text, "## Intentions"), "## Intentions", focus, why)


_REVIEW = "## Review"
_NEXT = "### Next Week's Intentions"
_TAGS_RE = re.compile(r"#?tags:", re.IGNORECASE)
_FILED_RE = re.compile(r"\s*→ \[\[[^\]]*\]\]\s*$")


def set_next_intentions(text: str, focus: str, why: str) -> str | None:
    """Set Focus/Why under '### Next Week's Intentions' inside '## Review'.

    Returns None if the note has no '## Review' yet. A missing Next Week's Intentions heading
    is appended at the end of the file (the Review is always the last section)."""
    lines = text.split("\n")
    if not _bounds(lines, _REVIEW):
        return None
    if not _scoped_bounds(lines, _NEXT):
        text = f"{text.rstrip(chr(10))}\n\n{_NEXT}\n"
    return _set_focus_why(text, _NEXT, focus, why)


def replace_review(text: str, review_body: str) -> str:
    """Replace everything from an existing '## Review' to EOF (or append the body).

    Non-empty Focus/Why under the old Next Week's Intentions carry into the new body."""
    focus, why = read_intentions(text, _NEXT)
    body_lines = review_body.split("\n")
    found = _bounds(body_lines, _NEXT)
    if found:
        for label, value in (("**Focus:**", focus), ("**Why:**", why)):
            if not value:
                continue
            for i in range(found[0] + 1, found[1]):
                if body_lines[i].startswith(label):
                    body_lines[i] = f"{label} {value}"
                    break
        review_body = "\n".join(body_lines)
    lines = text.split("\n")
    idx = next((i for i, line in enumerate(lines) if line.rstrip() == _REVIEW), None)
    head = "\n".join(lines[:idx]) if idx is not None else text
    head = head.rstrip("\n")
    body = review_body if review_body.endswith("\n") else review_body + "\n"
    return f"{head}\n\n{body}" if head else body


def _note_spans(lines: list[str], start: int, end: int) -> list[tuple[int, int]]:
    """(first, last_exclusive) line spans of the notes between start and end."""
    spans: list[tuple[int, int]] = []
    cur: list[int] | None = None  # [first, last_exclusive, is_bullet]
    for i in range(start, end):
        line = lines[i]
        if not line.strip():
            if cur:
                spans.append((cur[0], cur[1]))
            cur = None
        elif line.startswith("- "):
            if cur:
                spans.append((cur[0], cur[1]))
            cur = [i, i + 1, 1]
        elif cur and (line[0] in " \t" or not cur[2]):
            cur[1] = i + 1
        else:
            if cur:
                spans.append((cur[0], cur[1]))
            cur = [i, i + 1, 0]
    if cur:
        spans.append((cur[0], cur[1]))
    # A 'Tags:' / '#tags:' paragraph (written by add_tags) is metadata, not a note.
    return [(a, b) for a, b in spans if not _TAGS_RE.match(lines[a])]


def parse_notes(text: str) -> list[tuple[str, bool]]:
    lines = text.split("\n")
    found = _bounds(lines, "## Notes")
    if not found:
        return []
    notes = []
    for a, b in _note_spans(lines, found[0] + 1, found[1]):
        notes.append(("\n".join(lines[a:b]), bool(_FILED_RE.search(lines[a]))))
    return notes


def strip_filed_marker(line: str) -> str:
    return _FILED_RE.sub("", line)


def mark_note_filed(text: str, first_line: str, undertaking: str) -> str:
    lines = text.split("\n")
    found = _bounds(lines, "## Notes")
    if found:
        for a, _b in _note_spans(lines, found[0] + 1, found[1]):
            if lines[a].rstrip() == first_line.rstrip():
                lines[a] = f"{lines[a].rstrip()} → [[{undertaking}]]"
                break
    return "\n".join(lines)


def _escape_headings(block: str) -> str:
    """Escape level-1/2 heading lines so a note can't start a new section of the weekly note."""
    return "\n".join("\\" + ln if 0 < _level(ln) <= 2 else ln for ln in block.split("\n"))


def add_note(text: str, block: str) -> str:
    """Append a note to '## Notes' (inserted before '## Review' if the section is missing).

    Paragraph notes, and bullets that follow a paragraph, get a blank line before them so they
    parse as a separate note; consecutive bullets stay together."""
    block = _escape_headings(block)
    text = ensure_section(text, "## Notes")
    lines = text.split("\n")
    start, end = _bounds(lines, "## Notes")
    last = start
    for i in range(start + 1, end):
        if lines[i].strip():
            last = i
    prev = lines[last]
    in_bullet = prev.startswith("- ") or prev[:1] in (" ", "\t")
    sep = [] if last == start or (block.startswith("- ") and in_bullet) else [""]
    after = [""] if last + 1 < len(lines) and lines[last + 1].strip() else []
    lines[last + 1 : last + 1] = sep + block.split("\n") + after
    return "\n".join(lines)


def append_to_section(text: str, heading: str, block: str) -> str:
    """Insert block after the last non-blank line of a section (heading added at EOF if absent)."""
    text = ensure_section(text, heading)
    lines = text.split("\n")
    start, end = _bounds(lines, heading)
    last = start
    for i in range(start + 1, end):
        if lines[i].strip():
            last = i
    lines[last + 1 : last + 1] = block.split("\n")
    return "\n".join(lines)
