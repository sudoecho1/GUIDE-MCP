import asyncio
from datetime import date

import guide_mcp.server as server
from tests.helpers import registered_prompts, registered_tools

OPEN = "Weekly/Week-50-2026-12-07.md"
ARCHIVE = "Evaluate/Weekly/2026/Week-50-2026-12-07.md"

NOTE = """# Week 50 — 2026-12-07 to 2026-12-13

## Worked On
- [[Alpha]] — did a thing
- Fixed the printer, no project yet

## Notes
- First loose note
- Idea about [[New Thing]] and [[Alpha]] and [[Fitness]]
- Already filed note → [[Alpha]]

Tags: #foo
"""


def setup_notebook(nb):
    (nb / "Undertakings/Alpha").mkdir()
    (nb / "Undertakings/Alpha/Alpha.md").write_text("# Alpha\n\n## Notes\n")
    (nb / "Index/Undertakings/Old").mkdir(parents=True)
    (nb / "Goals/Fitness.md").write_text(
        "# Fitness\n\nStay strong\n\n**Status:** Active\n\n## Undertakings\n- [[Alpha]]\n"
    )
    (nb / OPEN).write_text(NOTE)


def test_registration(registered_tools):
    assert "triage_week" in registered_tools("weekly")
    assert "triage_week" not in registered_tools("daily")
    assert "triage_week" in registered_prompts("weekly")
    assert "triage_week" not in registered_prompts("daily")


def test_context_sections(notebook):
    setup_notebook(notebook)
    out = server.triage_week()
    assert "N1. - First loose note" in out
    assert "Idea about [[New Thing]]" in out
    assert "Already filed note" not in out.split("## Worked On")[0]
    assert "#foo" not in out
    assert "W1. - [[Alpha]] — did a thing" in out
    assert "W2. - Fixed the printer, no project yet" in out
    links = out.split("## Unknown Links")[1].split("## Active Undertakings")[0]
    assert "L1. [[New Thing]]" in links
    assert "[[Alpha]]" not in links and "[[Fitness]]" not in links
    und = out.split("## Active Undertakings")[1].split("## Active Goals")[0]
    assert "- [[Alpha]] — Fitness" in und
    assert "- Fitness — Stay strong" in out.split("## Active Goals")[1]
    instr = out.split("## Instructions")[1]
    for name in ("file_note", "create_undertaking", "remind_me", "week_start"):
        assert name in instr


def test_empty_sections_omitted(notebook):
    (notebook / OPEN).write_text("# Week 50\n\n## Worked On\n\n## Notes\n\n")
    out = server.triage_week()
    for h in ("## Unfiled Notes", "## Worked On", "## Unknown Links"):
        assert h not in out
    assert "## Instructions" in out


def test_past_week_from_archive(notebook, monkeypatch):
    setup_notebook(notebook)
    (notebook / OPEN).unlink()
    (notebook / ARCHIVE).parent.mkdir(parents=True)
    (notebook / ARCHIVE).write_text(NOTE)
    monkeypatch.setattr(server, "_today", lambda: date(2026, 12, 17))
    out = server.triage_week(week_start="2026-12-07")
    assert "First loose note" in out


def test_no_note_creates_nothing(notebook):
    out = server.triage_week()
    assert "No weekly note for Week 50" in out
    assert not list((notebook / "Weekly").iterdir())
    assert not (notebook / "Evaluate/Weekly").exists()


def test_prompt_matches_tool(notebook):
    setup_notebook(notebook)
    # the module may have been imported in daily mode; register the prompt function directly
    server.mcp.prompt(name="triage_week")(server.triage_week_prompt)
    result = asyncio.run(server.mcp.render_prompt("triage_week", {}))
    assert result.messages[0].content.text == server.triage_week()
    result = asyncio.run(server.mcp.render_prompt("triage_week", {"week_start": "2026-12-07"}))
    assert result.messages[0].content.text == server.triage_week("2026-12-07")


def test_weekly_template_mentions_triage():
    t = server.claude_md_template("weekly")
    assert "triage_week" in t and "/mcp__guide-notes__triage_week" in t


def test_instructions_check_archive_and_link_related(notebook):
    server.log_work("X", "did a thing")
    instr = server.triage_week().split("## Instructions")[1]
    assert "search_index" in instr
    assert "related=" in instr


def test_create_undertaking_related_links(notebook):
    server.create_undertaking("Upgrade NAS", "d", related="NAS Rebuild, Old Backup ")
    text = (notebook / "Undertakings/Upgrade NAS/Upgrade NAS.md").read_text()
    assert "**Related:** [[NAS Rebuild]], [[Old Backup]]\n" in text
    assert text.index("**Goal:**") < text.index("**Related:**") < text.index("**Status:**")


def test_create_undertaking_without_related_unchanged(notebook):
    server.create_undertaking("Plain", "d")
    text = (notebook / "Undertakings/Plain/Plain.md").read_text()
    assert "**Related:**" not in text
    assert "**Goal:** —\n**Status:** Active\n" in text
