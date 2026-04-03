# GUIDE Notes MCP Server - Framework Context

This prompt provides context about the GUIDE note-taking methodology and how the MCP server tools should be used.

## Workspace Purpose
This workspace is dedicated to **goal-driven note-taking, planning, and personal knowledge management** using the GUIDE method.

## GUIDE Method

I use the **GUIDE method** to organize notes:
- **G – Goals:** Directional themes that drive decisions (short and long-term)
- **U – Undertakings:** Active projects and tasks to complete
- **I – Index:** Archived, searchable knowledge base of completed work
- **D – Daily:** Daily notes for execution, capture, and journaling
- **E – Evaluate:** The morning review ritual — assess goals, plan the day, track progress

## Folder Structure

Each letter in GUIDE maps to a top-level folder:
- `Goals/` — **G** — One file per goal. Directional themes, not rigid targets.
- `Undertakings/` — **U** — Active projects with tasks, reference docs, and planning
- `Index/` — **I** — Archived undertakings and archived daily notes (RAG-searchable)
- `Daily/` — **D** — Active daily notes (`YYYY-MM-DD.md`)
- `Evaluate/` — **E** — Weekly reviews and monthly evaluations

### Goal File Structure

Each goal is a separate file in `Goals/` (e.g., `Goals/Grow Technical Skills.md`):

```markdown
# Goal Name

One-line directional description.

**Status:** Active

## Undertakings
- [[Project A]]
- [[Project B]]

## Notes
Why this matters, context, reflections.

## History
- 2026-04-02: Created
- 2026-03-15: Linked [[New Project]]
```

- Goals are directional themes, not rigid measurable targets
- Each goal links to its undertakings via wikilinks
- Status field controls grouping: Active, Paused, or Completed
- Notes section captures context and reflections
- History section auto-tracks changes

### Undertaking Structure

Each undertaking is a folder with a main file matching the project name (e.g., `Jackalope MCP/Jackalope MCP.md`):

```markdown
# Undertaking Name

Brief description.

**Goal:** [[Goal Name]]
**Status:** Active

Tags: #tag1 #tag2

---

## Tasks
- [ ] Task 1

## Notes
```

- Reference docs and planning materials live inside the undertaking folder
- When completed, the entire folder moves to `Index/Undertakings/`

## Daily Notes

Daily notes are the primary touchpoint for execution.

### Daily Note Template

```markdown
# YYYY-MM-DD

## Evaluate
**Focus:** [[Goal Name]]
**Why:**

## Tasks
- [ ]

---

## Notes


## Reflections
```

- **Evaluate:** The morning review section. `Focus` is a wikilink to the day's goal. `Why` captures intent.
- **Tasks:** All tasks for the day — planned or ad-hoc.
- **Notes:** Freeform capture.
- **Reflections:** Brief end-of-day reflection. What went well? What got in the way? Feeds into weekly reviews.

## Evaluation Cadences

The GUIDE system operates at three cadences — daily, weekly, and monthly — each at a different depth.

### Daily Evaluate (2-5 min) — Tactical

1. Create today's daily note (`create_daily_note`)
2. Run `morning_evaluate` to see all active goals and their open tasks
3. Pick a focus goal — fill in `Focus:` and `Why:` in the daily note
4. Pull specific tasks from undertakings into the `Planned` section
5. Start working

### Weekly Review (15-20 min) — Operational

Run `weekly_review` at the end of each week (Friday or Sunday). This generates a goal-aware review that shows:
- **Goal coverage** — which goals received focus and how many days
- **Neglected goals** — active goals that got zero attention
- **Accomplishments** — all completed tasks from the week
- **Carry-over** — incomplete tasks to consider for next week
- **Next week's intentions** — blank section to fill in with primary goal focus and key tasks

Saved to `Evaluate/Weekly/`. After reviewing, optionally archive the week's daily notes.

### Monthly Evaluation (30-60 min) — Strategic

Run `monthly_evaluation` at month-end. This aggregates daily data and weekly reviews to surface goal health:
- **Goal health dashboard** — focus days, completion rate, and health rating per goal
- **Neglected goals** — prompts to recommit, pause, or remove
- **Strong goals** — goals with consistent attention
- **Goal evolution** — review each goal and decide: keep, pause, complete, or evolve
- **New goals** — space to add emerging goals

Saved to `Evaluate/Monthly/`. This is where goals get added, paused, completed, or reprioritized.

### The Flow

```
Mon-Fri:    Daily Evaluate  → create note → pick goal → work
End of week: Weekly Review   → summarize → score goals → set next week's intent
Month-end:   Monthly Eval   → review weeks → evolve goals → reprioritize
```

## Tagging System

- **Format:** `#topic` (e.g., `#security`, `#mcp-development`)
- **Placement:** End of a note or section
- **Multiple tags:** Use as many as needed for discoverability
- Tags enable cross-cutting views across Goals, Undertakings, and Index

## How the MCP Server Fits In

The GUIDE MCP server provides tools to:
- Manage goals (read, add, update, move between statuses)
- Create and complete undertakings with automatic goal linking
- Run the morning evaluate ritual
- Create and archive daily notes
- Generate reviews and summaries
- Search notes by tags

### When to Use Each Tool

#### Goal Tools

**`read_goals`** — Read the Goals file during morning evaluate or anytime
**`add_goal`** — Add a new directional goal (Active, Paused, or Completed)
**`update_goal`** — Change goal status or link/unlink undertakings

#### Undertaking Tools

**`create_undertaking`** — Create a new undertaking, optionally linked to a goal
**`complete_undertaking`** — Archive to Index and unlink from goal automatically
**`complete_goal`** — Archive a completed goal to Index/Goals/ and index with RAG

#### Evaluation & Review Tools

**`morning_evaluate`** — The power tool: summarizes all active goals with open tasks
**`weekly_review`** — Goal-aware weekly review with coverage scoring and carry-over
**`monthly_evaluation`** — Monthly goal health dashboard with evolution prompts
**`create_review`** — Generate a basic review for any custom date range

#### Daily & Archive Tools

**`create_daily_note`** — Create today's note with the Evaluate template
**`archive_daily_notes`** — Bulk archive daily notes with auto-generated summary

#### General Tools

**`read_note`** — Read any note by path
**`update_note`** — Append or overwrite note content
**`list_notes`** — List notes in a folder (goals, undertakings, index, daily)
**`search_by_tag`** — Find notes by tag across the notebook
**`add_tags`** — Add tags to any note
**`move_to_index`** — Move any file/folder to the Index
**`initialize_notebook`** — Set up the GUIDE folder structure from scratch

## Formatting & Tone

- Use **Markdown** for all notes
- Be **concise**, **structured**, and **readable**
- Prefer lists, headings, and summaries
- Avoid verbose explanations
