from datetime import date

from guide_mcp.weekly import (
    add_work_entry,
    mark_note_filed,
    parse_notes,
    replace_review,
    ensure_section,
    new_weekly_note,
    parse_worked_on,
    read_intentions,
    set_intentions,
    week_monday,
    weekly_note_relpath,
)


def test_relpath_regular_week():
    assert weekly_note_relpath(date(2026, 12, 7)) == "Evaluate/Weekly/2026/Week-50-2026-12-07.md"


def test_relpath_year_boundary():
    assert weekly_note_relpath(date(2025, 12, 29)) == "Evaluate/Weekly/2025/Week-01-2025-12-29.md"


def test_week_monday():
    assert week_monday(date(2026, 12, 10)) == date(2026, 12, 7)
    assert week_monday(date(2026, 12, 13)) == date(2026, 12, 7)  # Sunday


def test_new_note_has_sections_and_title():
    t = new_weekly_note(date(2026, 12, 7))
    assert t.startswith("# Week 50 — 2026-12-07 to 2026-12-13")
    assert "## Intentions" in t and "## Worked On" in t and "## Notes" in t


def test_new_note_with_intentions():
    t = new_weekly_note(date(2026, 12, 7), "Homelab", "backlog")
    assert read_intentions(t, "## Intentions") == ("Homelab", "backlog")


def test_add_entry_new_then_merge():
    t = add_work_entry(new_weekly_note(date(2026, 12, 7)), "Build Website", "started")
    t = add_work_entry(t, "Build Website", "wrote spec")
    assert parse_worked_on(t) == {"Build Website": "started; wrote spec"}
    assert t.count("[[Build Website]]") == 1


def test_add_entry_order_and_stays_in_section():
    t = add_work_entry(new_weekly_note(date(2026, 12, 7)), "A", "x")
    t = add_work_entry(t, "B", "y")
    assert list(parse_worked_on(t)) == ["A", "B"]
    assert t.index("[[B]]") < t.index("## Notes")


def test_add_entry_literal_names():
    t = add_work_entry(new_weekly_note(date(2026, 12, 7)), "C++ (v2)", "a")
    t = add_work_entry(t, "C++ (v2)", "b")
    t = add_work_entry(t, "C", "c")
    assert parse_worked_on(t) == {"C++ (v2)": "a; b", "C": "c"}


def test_parse_note_containing_dash():
    t = add_work_entry(new_weekly_note(date(2026, 12, 7)), "A", "fix — then test; ok")
    assert parse_worked_on(t)["A"] == "fix — then test; ok"


def test_ensure_section_before_review():
    t = "# Week 50\n\n## Review\nstuff\n"
    out = ensure_section(t, "## Worked On")
    assert out.index("## Worked On") < out.index("## Review")
    assert ensure_section(out, "## Worked On") == out


def test_ensure_section_appends_at_end():
    out = ensure_section("# Week 50 Review\nold\n", "## Intentions")
    assert out.startswith("# Week 50 Review\nold\n")
    assert out.rstrip().endswith("## Intentions")


def test_intentions_scoped_by_heading():
    t = set_intentions(new_weekly_note(date(2026, 12, 7)), "Homelab", "backlog")
    t += "\n## Review\n### Next Week's Intentions\n**Focus:** Running\n**Why:** comp\n"
    assert read_intentions(t, "## Intentions") == ("Homelab", "backlog")
    assert read_intentions(t, "### Next Week's Intentions") == ("Running", "comp")


def test_set_intentions_replaces_and_adds_missing():
    t = set_intentions(new_weekly_note(date(2026, 12, 7), "Old", "older"), "New", "newer")
    assert read_intentions(t, "## Intentions") == ("New", "newer")
    assert t.count("**Focus:**") == 1
    legacy = set_intentions("# Week 3 Review\nold\n", "F", "W")
    assert read_intentions(legacy, "## Intentions") == ("F", "W")
    assert legacy.startswith("# Week 3 Review\nold\n")


def test_read_intentions_absent():
    assert read_intentions("# x\n", "## Intentions") == ("", "")


def test_ensure_section_adds_blank_line_before_review():
    from guide_mcp.weekly import ensure_section

    out = ensure_section("# W\ntext\n## Review\nx\n", "## Worked On")
    assert out == "# W\ntext\n\n## Worked On\n\n## Review\nx\n"


def test_replace_review_appends_then_replaces_keeping_intentions():
    t = new_weekly_note(date(2026, 12, 7))
    t = replace_review(t, "## Review\n\nv1\n\n### Next Week's Intentions\n**Focus:**\n**Why:**\n")
    t = t.replace("**Focus:**\n**Why:**\n", "**Focus:** Running\n**Why:** comp\n")  # user types
    t = replace_review(t, "## Review\n\nv2\n\n### Next Week's Intentions\n**Focus:**\n**Why:**\n")
    assert "v1" not in t and "v2" in t and t.count("## Review") == 1
    assert read_intentions(t, "### Next Week's Intentions") == ("Running", "comp")
    assert t.startswith("# Week 50")


def test_parse_notes_bullets_paragraphs_and_filed():
    t = new_weekly_note(date(2026, 12, 7)).replace(
        "## Notes\n", "## Notes\n- one\n  more\n- two → [[X]]\n\nloose para\n"
    )
    assert parse_notes(t) == [
        ("- one\n  more", False),
        ("- two → [[X]]", True),
        ("loose para", False),
    ]


def test_mark_note_filed_only_in_notes():
    t = new_weekly_note(date(2026, 12, 7)).replace("## Notes\n", "## Notes\n- database backup\n")
    t = t.replace("## Worked On\n", "## Worked On\n- database backup\n")
    t = mark_note_filed(t, "- database backup", "U1")
    assert "- database backup → [[U1]]" in t and parse_notes(t)[0][1] is True
    assert t.count("→ [[U1]]") == 1


def test_replace_review_carry_over_only_in_intentions_section():
    t = new_weekly_note(date(2026, 12, 7))
    t = replace_review(t, "## Review\n\n### Next Week's Intentions\n**Focus:**\n**Why:**\n")
    t = t.replace("**Focus:**\n**Why:**\n", "**Focus:** Running\n**Why:** comp\n")
    new = (
        "## Review\n\n### Notes to File\n**Focus:** stray\n\n"
        "### Next Week's Intentions\n**Focus:**\n**Why:**\n"
    )
    t = replace_review(t, new)
    assert "**Focus:** stray" in t
    assert read_intentions(t, "### Next Week's Intentions") == ("Running", "comp")


def test_set_next_intentions():
    from guide_mcp.weekly import set_next_intentions

    assert set_next_intentions("# W\n\n## Notes\n", "A", "B") is None
    text = "# W\n\n## Review\n\n### Next Week's Intentions\n**Focus:**\n**Why:**\n\nGenerated: x\n"
    out = set_next_intentions(text, "A", "B")
    assert "### Next Week's Intentions\n**Focus:** A\n**Why:** B\n\nGenerated: x\n" in out
    bare = set_next_intentions("# W\n\n## Review\nstuff\n", "A", "")
    assert read_intentions(bare, "### Next Week's Intentions") == ("A", "")
    assert bare.startswith("# W\n\n## Review\nstuff\n")


def test_parse_notes_skips_tag_lines():
    text = "## Notes\n- real note\n\nTags: #a #b\n\n#tags: #c\n\ntags: #d\n\npara\n"
    assert parse_notes(text) == [("- real note", False), ("para", False)]
    marked = mark_note_filed(text, "para", "U")
    assert "para → [[U]]" in marked and "Tags: #a #b\n" in marked
