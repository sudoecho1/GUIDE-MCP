from datetime import date

import guide_mcp.server as server
from guide_mcp.weekly import parse_worked_on, read_intentions
from tests.helpers import registered_tools

OPEN = "Weekly/Week-50-2026-12-07.md"
ARCHIVE = "Evaluate/Weekly/2026/Week-50-2026-12-07.md"


def read_week(notebook):
    rel = server._find_week_note(date(2026, 12, 7))
    assert rel is not None
    return (notebook / rel).read_text()


def test_create_undertaking_logs_started(notebook):
    server.create_undertaking("X", "desc")
    assert parse_worked_on(read_week(notebook))["X"] == "started"


def test_complete_undertaking_logs_completed(notebook):
    server.create_undertaking("X", "desc")
    server.complete_undertaking("X")
    assert parse_worked_on(read_week(notebook))["X"] == "started; completed ✅"


def test_daily_mode_writes_no_week_note(notebook, monkeypatch):
    monkeypatch.setattr(server, "CADENCE", "daily")
    server.create_undertaking("X", "desc")
    assert not (notebook / "Evaluate/Weekly").exists()


def test_log_work_default_and_warning(notebook):
    out = server.log_work("Ghost")
    assert parse_worked_on(read_week(notebook))["Ghost"] == "worked on"
    assert "not found" in out


def test_log_work_on_legacy_file_keeps_content(notebook):
    p = notebook / ARCHIVE
    p.parent.mkdir(parents=True)
    p.write_text("# Week 50 Review\n\n## Goal Coverage\nold\n")
    server.log_work("X", "did it")
    text = p.read_text()
    assert text.startswith("# Week 50 Review\n\n## Goal Coverage\nold")
    assert parse_worked_on(text) == {"X": "did it"}


def test_new_week_carries_over_previous_intentions(notebook):
    prev = notebook / "Evaluate/Weekly/2026/Week-49-2026-11-30.md"
    prev.parent.mkdir(parents=True)
    prev.write_text(
        "# Week 49\n\n## Review\n### Next Week's Intentions\n**Focus:** Running\n**Why:** comp\n"
    )
    server.log_work("X")
    assert read_intentions(read_week(notebook), "## Intentions") == ("Running", "comp")


def test_set_weekly_focus(notebook):
    server.set_weekly_focus("Homelab", "backlog")
    assert read_intentions(read_week(notebook), "## Intentions") == ("Homelab", "backlog")


def test_user_text_is_flattened(notebook):
    server.log_work("X", "line one\n## Review\r\nline two")
    server.set_weekly_focus("A\nB", "why\n\nnot")
    text = read_week(notebook)
    assert parse_worked_on(text)["X"] == "line one ## Review line two"
    assert read_intentions(text, "## Intentions") == ("A B", "why not")


def test_weekly_tools_registered():
    assert {"log_work", "set_weekly_focus", "add_note"} <= registered_tools("weekly")
    assert not {"log_work", "set_weekly_focus", "add_note"} & registered_tools("daily")


def _add_notes(notebook, body):
    p = notebook / OPEN
    server._load_or_create_week_note()
    p.write_text(p.read_text().replace("## Notes\n", "## Notes\n" + body))
    return p


def test_file_note_appends_and_marks(notebook):
    server.create_undertaking("U1", "d")
    p = _add_notes(notebook, "- back up database first\n")
    server.file_note("back up database", "U1")
    u = (notebook / "Undertakings/U1/U1.md").read_text()
    assert "- (from Week 50) back up database first" in u
    assert "- back up database first → [[U1]]" in p.read_text()
    assert "already filed" in server.file_note("back up database", "U1")


def test_file_note_errors_write_nothing(notebook):
    server.create_undertaking("U1", "d")
    p = _add_notes(notebook, "- alpha one\n- alpha two\n")
    before = p.read_text()
    u_before = (notebook / "Undertakings/U1/U1.md").read_text()
    assert "ambiguous" in server.file_note("alpha", "U1").lower()
    assert "not found" in server.file_note("alpha one", "Nope").lower()
    assert "not found" in server.file_note("zzz", "U1").lower()
    assert p.read_text() == before
    assert (notebook / "Undertakings/U1/U1.md").read_text() == u_before


def test_file_note_exact_wins_and_adds_missing_notes_section(notebook):
    server.create_undertaking("U1", "d")
    u = notebook / "Undertakings/U1/U1.md"
    u.write_text("# U1\n\nbody\n")
    p = _add_notes(notebook, "- alpha\n- alpha two\n")
    server.file_note("- alpha", "U1")
    assert "## Notes\n" in u.read_text() and "- (from Week 50) alpha" in u.read_text()
    assert "- alpha → [[U1]]" in p.read_text() and "- alpha two\n" in p.read_text()


def test_review_lists_notes_to_file(notebook):
    server.create_undertaking("U1", "d")
    _add_notes(notebook, "- re [[U1]]: idea\n- stray thought\n")
    server.weekly_review()
    review = read_week(notebook).split("## Review")[1]
    files = review.split("### Notes to File")[1]
    assert "[[U1]]" in files and "Unassigned" in files and "stray thought" in files


def test_file_note_registered():
    assert "file_note" in registered_tools("weekly")
    assert "file_note" not in registered_tools("daily")


def test_goal_mapping_goal_file_then_goal_line(notebook):
    server.add_goal("Homelab", "d")
    server.add_goal("Fitness", "d")
    server.create_undertaking("Active U", "d")
    server.update_goal("Homelab", add_undertaking="Active U")
    server.create_undertaking("Done U", "d", goal="Fitness")
    server.complete_undertaking("Done U")
    goals = server._list_all_goals()
    assert server._goals_for_undertaking("Active U", goals) == ["Homelab"]
    assert server._goals_for_undertaking("Done U", goals) == ["Fitness"]
    assert server._goals_for_undertaking("Nope", goals) == []


def test_weekly_review_sections(notebook):
    server.add_goal("Homelab", "d")
    server.add_goal("Fitness", "d")
    server.create_undertaking("U1", "d", goal="Homelab")
    server.log_work("Loose", "misc")
    out = read_week(notebook)
    server.weekly_review()
    text = read_week(notebook)
    review = text[text.index("## Review") :]
    for h in ("Goal Coverage", "Neglected Goals", "Completed This Week", "Next Week's Intentions"):
        assert h in review
    assert "[[U1]]" in review and "Fitness" in review.split("Neglected Goals")[1]
    assert "No goal" in review and "[[Loose]]" in review
    assert text[: text.index("## Review")].rstrip() == out.rstrip()


def test_log_week_entry_flattens_undertaking(notebook):
    server.log_work("A\nB", "x")
    assert "[[A B]]" in read_week(notebook)


def test_file_note_rejects_path_like_undertaking(notebook):
    (notebook / "Undertakings/X").mkdir()
    (notebook / "Undertakings/X/X.md").write_text("# X\n")
    server.create_undertaking("U1", "d")
    p = _add_notes(notebook, "- some note\n")
    before = p.read_text()
    for bad in ("../X", "a/b", "a\\b", ".."):
        assert "invalid undertaking name" in server.file_note("some note", bad).lower()
    assert p.read_text() == before


def test_file_note_errors_if_mark_does_not_land(notebook, monkeypatch):
    server.create_undertaking("U1", "d")
    p = _add_notes(notebook, "- some note\n")
    before = p.read_text()
    u_before = (notebook / "Undertakings/U1/U1.md").read_text()
    monkeypatch.setattr(server.weekly, "mark_note_filed", lambda t, *a: t)
    assert "error" in server.file_note("some note", "U1").lower()
    assert p.read_text() == before
    assert (notebook / "Undertakings/U1/U1.md").read_text() == u_before


def test_kickoff_creates_note_and_prompts(notebook):
    server.add_goal("Homelab", "d")
    out = server.morning_evaluate()
    assert (notebook / OPEN).exists()
    assert "set_weekly_focus" in out
    assert out.startswith("# Weekly Kickoff")
    assert f"**Week note:** {OPEN}" in out


def test_kickoff_shows_focus_once_set(notebook):
    server.add_goal("Homelab", "d")
    server.set_weekly_focus("Homelab", "backlog")
    out = server.morning_evaluate()
    assert "set_weekly_focus" not in out and "Homelab — backlog" in out


def test_kickoff_focus_without_why_has_no_dash(notebook):
    server.add_goal("Homelab", "d")
    server.set_weekly_focus("Homelab")
    out = server.morning_evaluate()
    assert out.rstrip().endswith("**This week's focus:** Homelab")


def test_kickoff_daily_mode_unchanged(notebook, monkeypatch):
    monkeypatch.setattr(server, "CADENCE", "daily")
    server.add_goal("Homelab", "d")
    out = server.morning_evaluate()
    assert out.startswith("# Morning Evaluate") and not (notebook / "Evaluate/Weekly").exists()


DAILY_GOLDEN = """# Morning Evaluate

**Date:** @TODAY@

## Reminders
- Pay bill *(overdue since 2000-01-01)*
- Call mom

## Homelab
Keep it running

### Alpha
**Open tasks:** 2
- [ ] first
- [ ] second

### Beta
*No open tasks.*
"""


def test_daily_morning_evaluate_output_identical(notebook, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(server, "CADENCE", "daily")
    server.add_goal("Homelab", "Keep it running")
    server.create_undertaking("Alpha", "a", goal="Homelab")
    server.create_undertaking("Beta", "b", goal="Homelab")
    alpha = notebook / "Undertakings/Alpha/Alpha.md"
    alpha.write_text("# Alpha\n\n- [ ] first\n- [x] done\n- [ ] second\n")
    (notebook / "Undertakings/Beta/Beta.md").write_text("# Beta\n\n- [x] done\n")
    server.remind_me("Pay bill", "2000-01-01")
    server.remind_me("Call mom")
    expected = DAILY_GOLDEN.replace("@TODAY@", datetime.now().strftime("%Y-%m-%d"))
    assert server.morning_evaluate() == expected


def _setup_monthly_daily(notebook):
    server.add_goal("Homelab", "Keep it running")
    server.add_goal("Fitness", "Stay fit")
    server.create_undertaking("Alpha", "a", goal="Homelab")
    for day in ("2026-12-01", "2026-12-02", "2026-12-03"):
        (notebook / f"Daily/{day}.md").write_text(
            f"# {day}\n\n## Evaluate\n**Focus:** [[Homelab]]\n**Why:** because\n\n"
            "## Tasks\n- [x] one\n- [ ] two\n"
        )


def test_daily_monthly_evaluation_output_identical(notebook, monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(server, "CADENCE", "daily")
    _setup_monthly_daily(notebook)
    out = server.monthly_evaluation(2026, 12)
    expected = MONTHLY_DAILY_GOLDEN.replace("@TODAY@", datetime.now().strftime("%Y-%m-%d"))
    assert out == expected


def test_monthly_weekly_mode(notebook, monkeypatch):
    import re

    server.add_goal("Homelab", "d")
    server.add_goal("Fitness", "d")
    server.create_undertaking("U1", "d", goal="Homelab")
    for d in (date(2026, 12, 1), date(2026, 12, 8)):  # weeks 49 and 50
        monkeypatch.setattr(server, "_today", lambda d=d: d)
        server.log_work("U1", "w")
    legacy = notebook / "Evaluate/Weekly/2026/Week-51-2026-12-14.md"
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text("# Week 51 Review\n\n## Goal Coverage\nold\n")
    out = server.monthly_evaluation(2026, 12)
    assert "**Weekly notes this month:** 3" in out
    assert "| Goal | Weeks Active | % of Weeks | Undertakings | Completed | Health |" in out
    assert re.search(r"\| Homelab \| 2 \| 67% \| 1 \| 0 \| Strong \|", out)
    assert re.search(r"\| Fitness \| 0 \| 0% \|.*Neglected", out)
    assert "- Weeks active: 2/3" in out
    assert "- Weeks active: 0/3" in out
    assert "Focus days" not in out
    assert (notebook / "Evaluate/Monthly/2026/12-December.md").exists()


def test_monthly_weekly_completed_count(notebook, monkeypatch):
    import re

    server.add_goal("Homelab", "d")
    server.create_undertaking("U1", "d", goal="Homelab")
    server.complete_undertaking("U1")
    out = server.monthly_evaluation(2026, 12)
    assert re.search(r"\| Homelab \| 1 \| 100% \| 1 \| 1 \| Strong \|", out)


MONTHLY_DAILY_GOLDEN = """Created monthly evaluation: Evaluate/Monthly/2026/12-December.md

# December 2026 — Monthly Evaluation

**Daily notes this month:** 3
**Weekly reviews found:** 0

## Goal Health

| Goal | Focus Days | % of Month | Tasks Done | Health |
|------|-----------|------------|------------|--------|
| Fitness | 0 | 0% | 0 | Neglected |
| Homelab | 3 | 100% | 3 | Strong |

## Neglected Goals

These goals received zero focus this month. Consider whether to:
- **Recommit** — schedule specific days/tasks
- **Pause** — move to Paused if not a priority right now
- **Remove** — complete or drop if no longer relevant

- **Fitness** — 

## Strong Goals

These goals received consistent attention:
- **Homelab** — 3 days focused

## Goal Evolution

Review each active goal and decide:

### Fitness
Stay fit
- Focus days: 0/3
- **Action:** *(keep / pause / complete / evolve)*

### Homelab
Keep it running
- Focus days: 3/3
- Undertakings: Alpha
- **Action:** *(keep / pause / complete / evolve)*

## New Goals to Consider

- 

---

Generated: @TODAY@
"""


# --- Final-review fixes ---


def test_add_note_lands_in_notes_and_keeps_newlines(notebook):
    server.log_work("X", "w")
    out = server.add_note("- first idea\n  - detail   \n\n")
    text = read_week(notebook)
    notes = text.split("## Notes")[1]
    assert "- first idea\n  - detail\n" in notes
    assert OPEN in out
    server.add_note("a paragraph note")
    assert [n for n, _ in server.weekly.parse_notes(read_week(notebook))] == [
        "- first idea\n  - detail",
        "a paragraph note",
    ]


def test_add_note_rejects_empty(notebook):
    assert "nothing" in server.add_note("  \n ").lower()


def test_add_note_escapes_section_headings(notebook):
    server.add_note("## Review\nnot a heading")
    server.weekly_review()
    text = read_week(notebook)
    assert text.count("\n## Review\n") == 1
    assert "\\## Review" in text.split("## Notes")[1].split("\n## Review\n")[0]


def test_add_note_after_review_survives_rerun(notebook):
    server.weekly_review()
    server.add_note("- late idea")
    server.weekly_review()
    text = read_week(notebook)
    head, review = text.split("\n## Review\n")
    assert "- late idea" in head.split("## Notes")[1]
    assert "late idea" in review.split("### Notes to File")[1]


def test_next_week_focus_requires_review(notebook):
    out = server.set_weekly_focus("Running", "comp", next_week=True)
    assert "weekly_review" in out
    assert "Next Week" not in read_week(notebook)


def test_next_week_focus_survives_rerun_and_carries_over(notebook, monkeypatch):
    server.add_goal("Fitness", "d")
    server.weekly_review()
    server.set_weekly_focus("Running", "comp\nprep", next_week=True)
    assert read_intentions(read_week(notebook), "## Intentions") == ("", "")
    server.weekly_review()
    assert read_intentions(read_week(notebook), "### Next Week's Intentions") == (
        "Running",
        "comp prep",
    )
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 14))
    server.morning_evaluate()
    nxt = (notebook / "Weekly/Week-51-2026-12-14.md").read_text()
    assert read_intentions(nxt, "## Intentions") == ("Running", "comp prep")


def test_review_ignores_tags_paragraph(notebook):
    server.add_note("- idea")
    server.add_tags(OPEN, "weekly, homelab")
    server.weekly_review()
    files = read_week(notebook).split("### Notes to File")[1]
    assert "idea" in files and "Tags:" not in files


def test_file_note_keeps_nested_bullets(notebook):
    server.create_undertaking("U1", "d")
    server.add_note("- parent point\n  - child detail\n    more")
    server.file_note("parent point", "U1")
    u = (notebook / "Undertakings/U1/U1.md").read_text()
    assert "- (from Week 50) parent point\n  - child detail\n    more\n" in u


def test_file_note_paragraph_prefix(notebook):
    server.create_undertaking("U1", "d")
    server.add_note("plain paragraph\nsecond line")
    server.file_note("plain paragraph", "U1")
    u = (notebook / "Undertakings/U1/U1.md").read_text()
    assert "(from Week 50) plain paragraph\nsecond line" in u


def test_file_note_matches_first_line_of_multiline_input(notebook):
    server.create_undertaking("U1", "d")
    server.add_note("- parent point\n  - child detail")
    out = server.file_note("- parent point\n  - child detail", "U1")
    assert "Filed note" in out
    assert "- parent point → [[U1]]" in read_week(notebook)


def test_file_note_into_past_week(notebook, monkeypatch):
    server.create_undertaking("U1", "d")
    server.add_note("- last week idea")
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 14))
    assert "not found" in server.file_note("last week idea", "U1").lower()
    out = server.file_note("last week idea", "U1", week_start="2026-12-09")
    assert OPEN in out
    assert "- last week idea → [[U1]]" in read_week(notebook)
    u = (notebook / "Undertakings/U1/U1.md").read_text()
    assert "- (from Week 50) last week idea" in u


def test_kickoff_without_goals_still_creates_week_note(notebook):
    out = server.morning_evaluate()
    assert "No active goals found" in out
    assert f"**Week note:** {OPEN}" in out
    assert (notebook / OPEN).exists()


def test_weekly_review_output_starts_at_review_heading(notebook):
    server.add_note("- compare with ## Review of last week")
    out = server.weekly_review()
    assert out.split("\n\n", 1)[1].startswith("## Review\n")


def test_monthly_weekly_generated_uses_today(notebook, monkeypatch):
    monkeypatch.setattr(server, "_today", lambda: date(2027, 1, 3))
    server.add_goal("Homelab", "d")
    out = server.monthly_evaluation(2026, 12)
    assert out.rstrip().endswith("Generated: 2027-01-03")


def test_initialize_existing_files_reports_cadence_not_applied(notebook):
    (notebook / "CLAUDE.md").write_text("mine\n")
    (notebook / ".mcp.json").write_text("{}\n")
    out = server.initialize_notebook("claude", cadence="weekly")
    assert "already exist" in out and "GUIDE_CADENCE" in out and "restart" in out
    assert (notebook / "CLAUDE.md").read_text() == "mine\n"


def test_initialize_fresh_has_no_cadence_warning(notebook):
    out = server.initialize_notebook("claude", cadence="weekly")
    assert "already exist" not in out


def test_full_week_flow(notebook, monkeypatch):
    server.add_goal("Homelab", "Keep it running")
    server.add_goal("Fitness", "Stay fit")
    server.create_undertaking("NAS Upgrade", "swap disks", goal="Homelab")
    out = server.morning_evaluate()
    assert out.startswith("# Weekly Kickoff") and "set_weekly_focus" in out
    server.set_weekly_focus("Homelab", "disks are failing")
    server.log_work("NAS Upgrade", "ordered drives")
    server.add_note("- check SMART data on [[NAS Upgrade]]")
    server.add_tags(OPEN, "weekly, homelab")
    server.weekly_review()
    server.add_note("- late: label the cables")
    server.weekly_review()

    text = read_week(notebook)
    head, review = text.split("\n## Review\n")
    assert "- late: label the cables" in head.split("## Notes")[1]
    files = review.split("### Notes to File")[1]
    assert "late: label the cables" in files and "check SMART data" in files
    assert "Tags:" not in files
    assert "Fitness" in review.split("### Neglected Goals")[1]
    assert parse_worked_on(text)["NAS Upgrade"] == "started; ordered drives"

    assert "Filed note" in server.file_note("label the cables", "NAS Upgrade")
    u = (notebook / "Undertakings/NAS Upgrade/NAS Upgrade.md").read_text()
    assert "- (from Week 50) late: label the cables" in u
    assert "Set next week's focus" in server.set_weekly_focus(
        "Fitness", "neglected", next_week=True
    )
    server.weekly_review()
    text = read_week(notebook)
    assert read_intentions(text, "### Next Week's Intentions") == ("Fitness", "neglected")
    assert read_intentions(text, "## Intentions") == ("Homelab", "disks are failing")
    assert "- late: label the cables → [[NAS Upgrade]]" in text
    files = text.split("### Notes to File")[1]
    assert "label the cables" not in files and "check SMART data" in files

    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 15))
    out = server.morning_evaluate()
    nxt = "Weekly/Week-51-2026-12-14.md"
    assert f"**Week note:** {nxt}" in out
    assert "**This week's focus:** Fitness — neglected" in out
    server.complete_undertaking("NAS Upgrade")
    assert parse_worked_on((notebook / nxt).read_text()) == {"NAS Upgrade": "completed ✅"}

    out = server.monthly_evaluation(2026, 12)
    assert "**Weekly notes this month:** 2" in out
    assert "| Homelab | 2 | 100% | 1 | 1 | Strong |" in out
    assert "| Fitness | 0 | 0% | 0 | 0 | Neglected |" in out


# --- Weekly/ folder: open notes live in Weekly/, move to Evaluate/Weekly/ on review ---

ARCHIVE_49 = "Evaluate/Weekly/2026/Week-49-2026-11-30.md"
OPEN_49 = "Weekly/Week-49-2026-11-30.md"


def test_open_relpath_pure():
    from guide_mcp.weekly import open_weekly_note_relpath

    assert open_weekly_note_relpath(date(2026, 12, 7)) == "Weekly/Week-50-2026-12-07.md"
    assert open_weekly_note_relpath(date(2025, 12, 29)) == "Weekly/Week-01-2025-12-29.md"


def test_create_goes_to_open_folder(notebook):
    server.create_undertaking("X", "desc")
    assert (notebook / OPEN).exists()
    assert not (notebook / ARCHIVE).exists()


def test_review_moves_note_to_archive(notebook):
    server.create_undertaking("X", "desc")
    server.add_note("- keep me")
    before = (notebook / OPEN).read_text()
    out = server.weekly_review()
    assert not (notebook / OPEN).exists()
    moved = (notebook / ARCHIVE).read_text()
    assert moved.startswith(before.rstrip("\n"))
    assert "## Review" in moved
    assert ARCHIVE in out


def test_writes_after_review_go_to_archived_note(notebook):
    server.create_undertaking("X", "desc")
    server.weekly_review()
    server.log_work("Y", "saturday")
    server.add_note("- late")
    assert list((notebook / "Weekly").glob("*.md")) == []
    text = (notebook / ARCHIVE).read_text()
    assert "[[Y]] — saturday" in text and "- late" in text
    out = server.weekly_review()
    assert ARCHIVE in out and list((notebook / "Weekly").glob("*.md")) == []
    assert "- late" in (notebook / ARCHIVE).read_text()


def test_review_archive_conflict_leaves_open_note(notebook):
    server.create_undertaking("X", "desc")
    arch = notebook / ARCHIVE
    arch.parent.mkdir(parents=True)
    arch.write_text("# Week 50 Review\n\nold\n")
    out = server.weekly_review()
    assert arch.read_text() == "# Week 50 Review\n\nold\n"
    assert "## Review" in (notebook / OPEN).read_text()
    assert "already exists" in out and OPEN in out


def test_carry_over_from_open_and_archive(notebook, monkeypatch):
    body = "# Week 49\n\n## Review\n### Next Week's Intentions\n**Focus:** Running\n**Why:** comp\n"
    for rel in (OPEN_49, ARCHIVE_49):
        p = notebook / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
        server.log_work("X")
        assert read_intentions(read_week(notebook), "## Intentions") == ("Running", "comp")
        (notebook / OPEN).unlink()
        p.unlink()


def test_monthly_counts_open_and_archived_once(notebook, monkeypatch):
    server.add_goal("Homelab", "d")
    server.create_undertaking("U1", "d", goal="Homelab")
    for d in (date(2026, 12, 1), date(2026, 12, 8)):
        monkeypatch.setattr(server, "_today", lambda d=d: d)
        server.log_work("U1", "w")
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 8))
    server.weekly_review()  # week 50 archived; week 49 stays open
    assert (notebook / OPEN_49).exists() and (notebook / ARCHIVE).exists()
    out = server.monthly_evaluation(2026, 12)
    assert "**Weekly notes this month:** 2" in out
    # duplicate for the same week: Weekly/ copy preferred, counted once
    (notebook / OPEN).write_text((notebook / ARCHIVE).read_text())
    out = server.monthly_evaluation(2026, 12)
    assert "**Weekly notes this month:** 2" in out


def test_initialize_weekly_creates_weekly_not_daily(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NOTEBOOK_PATH", tmp_path)
    out = server.initialize_notebook("claude", cadence="weekly")
    assert (tmp_path / "Weekly").is_dir() and not (tmp_path / "Daily").exists()
    assert "Weekly/" in out and "Daily/" not in out


def test_initialize_daily_creates_daily_not_weekly(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "NOTEBOOK_PATH", tmp_path)
    out = server.initialize_notebook("claude", cadence="daily")
    assert (tmp_path / "Daily").is_dir() and not (tmp_path / "Weekly").exists()
    assert "Daily/" in out


def test_weekly_template_mentions_weekly_folder():
    t = server.claude_md_template("weekly")
    assert "- `Weekly/`" in t and "- `Daily/`" not in t
    assert "(`Weekly/`" in t


# --- goal grouping ---

def _mk_goal(nb, name, undertakings=()):
    body = f"# {name}\n\n**Status:** Active\n\n## Undertakings\n" + "".join(
        f"- [[{u}]]\n" for u in undertakings
    )
    (nb / "Goals" / f"{name}.md").write_text(body)


def _mk_und(nb, name, goal_line, base="Undertakings"):
    d = nb / base / name
    d.mkdir(parents=True)
    (d / f"{name}.md").write_text(f"# {name}\n\n{goal_line}\n**Status:** Active\n")


def test_primary_goal_line_wins(notebook):
    _mk_goal(notebook, "Alpha", ["X"])
    _mk_goal(notebook, "Beta")
    _mk_und(notebook, "X", "**Goal:** [[Beta]]")
    assert server._primary_goal("X") == "Beta"


def test_primary_goal_falls_back_to_first_listing(notebook):
    _mk_goal(notebook, "Zeta", ["X"])
    _mk_goal(notebook, "Alpha", ["X"])
    _mk_und(notebook, "X", "**Goal:** —")
    assert server._primary_goal("X") == "Alpha"


def test_primary_goal_none_and_archived(notebook):
    _mk_und(notebook, "Lone", "**Goal:** —")
    assert server._primary_goal("Lone") is None
    assert server._primary_goal("Ghost") is None
    _mk_und(notebook, "Old", "**Goal:** [[Beta]]", base="Index/Undertakings")
    assert server._primary_goal("Old") == "Beta"


def test_create_undertaking_groups_by_goal(notebook):
    _mk_goal(notebook, "Fitness")
    server.create_undertaking("X", "d", goal="Fitness")
    server.create_undertaking("Y", "d")
    text = read_week(notebook)
    assert "### Fitness\n- [[X]] — started" in text
    assert "### No goal\n- [[Y]] — started" in text
    assert text.index("### Fitness") < text.index("### No goal")
    server.log_work("X", "more")
    assert parse_worked_on(read_week(notebook))["X"] == "started; more"


def test_triage_numbers_only_entries(notebook):
    _mk_goal(notebook, "Fitness")
    server.create_undertaking("X", "d", goal="Fitness")
    server.create_undertaking("Y", "d")
    out = server.triage_week()
    w = out.split("## Worked On")[1].split("\n\n")[0]
    assert "W1. [Fitness] - [[X]] — started" in w
    assert "W2. [No goal] - [[Y]] — started" in w
    assert "###" not in w and "W3." not in w


def test_weekly_review_with_grouped_notes(notebook):
    _mk_goal(notebook, "Fitness")
    _mk_goal(notebook, "Idle")
    server.create_undertaking("X", "d", goal="Fitness")
    server.create_undertaking("Y", "d")
    server.complete_undertaking("X")
    server.weekly_review()
    text = read_week(notebook)
    review = text.split("## Review")[1]
    cov = review.split("### Goal Coverage")[1].split("### Neglected Goals")[0]
    assert "**Fitness**\n- [[X]] — started; completed ✅" in cov
    assert "**No goal**\n- [[Y]] — started" in cov
    assert "- Idle\n" in review.split("### Neglected Goals")[1].split("###")[0]
    assert "- Fitness" not in review.split("### Neglected Goals")[1].split("###")[0]
    assert parse_worked_on(text) == {"X": "started; completed ✅", "Y": "started"}
    assert text.count("### Fitness") == 1


def test_monthly_with_grouped_notes(notebook, monkeypatch):
    import re

    server.add_goal("Homelab", "d")
    server.add_goal("Fitness", "d")
    server.create_undertaking("U1", "d", goal="Homelab")
    server.create_undertaking("U2", "d")
    for d in (date(2026, 12, 1), date(2026, 12, 8)):
        monkeypatch.setattr(server, "_today", lambda d=d: d)
        server.log_work("U1", "w")
    out = server.monthly_evaluation(2026, 12)
    assert re.search(r"\| Homelab \| 2 \|", out)
    assert re.search(r"\| Fitness \| 0 \| 0% \|.*Neglected", out)


def test_literal_goal_name_merges(notebook):
    name = "C++ & Rust (Advanced)"
    _mk_goal(notebook, name)
    server.create_undertaking("A", "d", goal=name)
    server.create_undertaking("B", "d", goal=name)
    text = read_week(notebook)
    assert text.count(f"### {name}") == 1
    assert f"### {name}\n- [[A]] — started\n- [[B]] — started" in text


def test_triage_numbering_legacy_flat(notebook):
    server.log_work("Old", "did it")
    p = notebook / server._find_week_note(date(2026, 12, 7))
    p.write_text(p.read_text().replace("### No goal\n", ""))
    out = server.triage_week()
    assert "W1. - [[Old]] — did it" in out


def test_goal_named_like_next_intentions(notebook):
    _mk_goal(notebook, "Next Week's Intentions")
    server.create_undertaking("A", "d", goal="Next Week's Intentions")
    server.weekly_review()
    server.set_weekly_focus("Next F", "Next W", next_week=True)
    text = read_week(notebook)
    wo = text.split("## Review")[0]
    assert "**Focus:**" not in wo.split("## Worked On")[1]
    from guide_mcp.weekly import read_intentions

    assert read_intentions(text, "### Next Week's Intentions") == ("Next F", "Next W")
    assert parse_worked_on(text) == {"A": "started"}
