# GUIDE MCP

An MCP server for the **GUIDE** personal knowledge management system.

GUIDE is a goal-driven alternative to PARA that puts your goals at the center of daily work. Instead of organizing by *type of information* (projects, areas, resources), GUIDE organizes around *what you're trying to achieve*.

## The GUIDE Method

**G — Goals**: Directional themes that drive your decisions. Not rigid targets — more like "Grow Technical Skills" or "Improve at BJJ". Each goal has its own file with linked undertakings, notes, and a change history.

**U — Undertakings**: Active projects and tasks. These are the concrete work items that move goals forward. Each undertaking lives in a folder with its own docs and reference material.

**I — Index**: The archive. Completed undertakings and old daily notes go here, indexed by a RAG system for semantic search. You never need to browse the Index — just search it.

**D — Daily**: One note per day. The primary touchpoint for execution. Each note starts with an Evaluate section that links to a goal, followed by tasks, notes, and reflections.

**E — Evaluate**: Reviews and retrospectives at three cadences — daily, weekly, and monthly — each at increasing depth.

## Evaluation Cadences

**Daily Evaluate** (2-5 min) — Create today's note, scan your goals, pick a focus, plan tasks.

**Weekly Review** (15-20 min) — Which goals got attention? Which were neglected? What carries over to next week?

**Monthly Evaluation** (30-60 min) — Goal health dashboard. For each goal: keep, pause, complete, or evolve?

## Folder Structure

```
Notebook/
  Goals/              # One file per goal
  Undertakings/       # Active projects (one folder each)
  Index/              # Archive (completed undertakings, old daily notes)
  Daily/              # Daily notes (YYYY-MM-DD.md)
  Evaluate/           # Weekly and monthly reviews
                      # (weekly mode: Weekly/ holds open weeks, Evaluate/Weekly/ the reviewed ones)
```

## Quick Start

### Install

```bash
git clone https://github.com/sudoecho1/GUIDE-MCP.git
cd GUIDE-MCP
python -m venv venv
source venv/bin/activate
pip install -e .
```

### Initialize a Notebook

The MCP server needs a notebook directory. Set it via environment variable:

```bash
export GUIDE_NOTEBOOK_PATH=/path/to/your/notebook
```

Then use the `initialize_notebook` tool to create the folder structure, LLM instruction file, and MCP config:

```
initialize_notebook(editor="claude")                    # or copilot, cursor, windsurf
initialize_notebook(editor="claude", cadence="weekly")  # weekly mode (see below)
```

This creates:
- All five GUIDE folders
- A `CLAUDE.md` (or equivalent) with workflow triggers
- An MCP server config file (`.mcp.json` or equivalent), with `GUIDE_CADENCE` set

### Configuration

| Variable | Description |
|----------|-------------|
| `GUIDE_NOTEBOOK_PATH` | Path to the notebook directory |
| `GUIDE_CADENCE` | `daily` (default) or `weekly`. Unset or invalid values fall back to `daily`. |
| `GUIDE_EDITOR_HOOKS` | Optional, weekly mode only. Comma list of editors to install a logging hook for; only `claude` is supported. Unset means off. See [Claude Code logging hook](#claude-code-logging-hook-optional). |

Set these in the `env` block of the MCP server config. `initialize_notebook` writes them for you.

## Weekly Mode

Set `GUIDE_CADENCE=weekly` if a note per day is more ceremony than you want. `Weekly/` replaces `Daily/`. There is one note per week, at `Weekly/Week-NN-YYYY-MM-DD.md`, created automatically the first time anything writes to it. When `weekly_review` runs, the note moves to `Evaluate/Weekly/YYYY/Week-NN-YYYY-MM-DD.md` (unreviewed weeks stay in `Weekly/`, a visible sign a review is owed; if the archive file already exists, the note stays put and the review says so):

```markdown
# Week 50 — 2026-12-07 to 2026-12-13

## Intentions
**Focus:**
**Why:**

## Worked On
### Goal One
- [[Undertaking A]] — started
- [[Undertaking B]] — scoped the redesign; wrote spec
### No goal
- [[Undertaking C]] — fixed a loose end

## Notes
```

**How entries arrive.** You never log by hand. `create_undertaking` and `complete_undertaking` add entries automatically. The instruction file tells the LLM to call `log_work` from an undertaking's own chat (a session started inside `Undertakings/X/`) when a decision, change, or finished task happens, and from the main chat when you say you worked on something. There is one line per undertaking per week; repeat entries append to it. Entries are grouped under a `### <Goal>` subheading (the undertaking's `**Goal:**` link, else the first goal listing it), sorted by name, with `### No goal` last. Notes created before grouping keep their flat lines.

**Kickoff.** At the first session of the week, `morning_evaluate` shows goals, undertakings, and open tasks, then asks for the week's focus. The answer is saved with `set_weekly_focus`. Running it again later is harmless.

**Notes.** Loose notes about your work go under `## Notes` in the week's note via `add_note` (not `update_note`, which appends at the end of the file and so lands inside the Review once one exists). A note is a top-level `- ` bullet with its indented lines, or a paragraph; multi-line notes are kept as written.

**Friday review.** `weekly_review` adds a `## Review` section to the same note: goal coverage, neglected goals, completed undertakings, and notes to file. On Friday the LLM then calls `triage_week` (below) and proposes one list for the whole week. After you approve, `file_note` copies each note into the undertaking's Notes section and links it from the weekly note. Then next week's Focus and Why are saved with `set_weekly_focus(focus, why, next_week=True)`, which writes them under `### Next Week's Intentions` in the Review. They survive review reruns and become the next week's Intentions when that note is created.

**Triage.** `triage_week` gathers the week's unfiled notes, Worked On lines and unknown `[[links]]` (neither an undertaking nor a goal), plus active undertakings and goals. The LLM proposes one numbered list: file a note into an undertaking (`file_note`), create a new undertaking (`create_undertaking`), set a reminder (`remind_me`), or leave it. Before proposing a file or new undertaking, the LLM checks the archive with `search_index`. When a past undertaking is a strong match it says so, and passes it as `create_undertaking(..., related="Old Undertaking")` so the new undertaking gets a `**Related:** [[Old Undertaking]]` line. You approve or edit the list in one reply and only approved items are executed. Run it any time, either as the `triage_week` tool or as the MCP prompt (in Claude Code: `/mcp__guide-notes__triage_week`). Both take an optional `week_start`.

**Late reviews.** If the week has already ended (say, reviewing on Monday), pass last week's Monday as `week_start` to `weekly_review`, `triage_week` and `file_note`, and set the new week's focus with plain `set_weekly_focus`.

**Monthly.** `monthly_evaluation` scores each goal by weeks active (weeks where one of its undertakings was worked on) instead of focus days.

### Claude Code logging hook (optional)

In weekly mode, chats inside an undertaking folder often forget to call `log_work`. This optional hook fixes that: when Claude Code finishes a reply, a small model judges whether the reply reports real work (a decision, a change, a finished task, a finding). If it does and nothing was logged, Claude is asked to call `log_work` with a one-line summary. It only logs finished outcomes: progress updates, explanations, drafts and work still in progress are ignored, so the weekly note stays short.

**What is written.** For each undertaking, one file: `Undertakings/<name>/.claude/settings.json`. It holds a single prompt-type `Stop` hook (`"type": "prompt"`, 30 second timeout). It runs no shell commands. The file is a copy, not a symlink, and its prompt begins with the marker line `[guide-mcp weekly-log hook v2]`, which is how the server recognizes its own files. Claude Code loads project settings only from the folder a chat starts in, which is why the file goes in each undertaking folder.

**Enable it.** Set `GUIDE_EDITOR_HOOKS=claude` in the MCP server's `env` block and restart (`initialize_notebook("claude", cadence="weekly")` writes it for new notebooks). New undertakings then get the hook from `create_undertaking`. For existing undertakings, run `install_editor_hooks`. It installs missing hooks, updates out-of-date ones the server wrote, leaves current ones alone, and never overwrites a `settings.json` it did not write (including symlinks). It lists any folders it skipped. Chats that are already open must be restarted to load the hook.

**Cost.** One small-model call per reply in undertaking chats.

**Other editors.** GitHub Copilot also reads `.claude/settings.json`, but it does not support prompt hooks and ignores the file. Cursor, Copilot and Windsurf hooks run commands, not models, so there they rely on the instruction file's `log_work` rule and the Friday triage. OpenCode support is planned.

### Switching an existing notebook

`initialize_notebook` never overwrites existing files, so switching is manual:

1. Add `"GUIDE_CADENCE": "weekly"` to the `env` block of the MCP config and restart the server.
2. Replace the workflow section of the instruction file (`CLAUDE.md` or equivalent) with the weekly one. `initialize_notebook` writes only into `GUIDE_NOTEBOOK_PATH` and skips existing files, so copy the weekly rules from `_CLAUDE_MD_PARTS["weekly"]` in `src/guide_mcp/server.py`, or generate a full file by running a server with `GUIDE_NOTEBOOK_PATH` set to an empty folder and calling `initialize_notebook(cadence="weekly")` there.
3. In daily mode, first archive remaining notes with `archive_daily_notes`, since that tool is not available in weekly mode.

Existing weekly review files stay in place; weekly mode appends missing sections rather than rewriting them.

Switching back from weekly to daily is not supported: daily-mode `weekly_review` and `create_review` overwrite the files at the weekly-note path.

### Wikilinks

Notes use `[[wikilinks]]` to connect goals and undertakings. For clickable links in VS Code, install [Foam](https://marketplace.visualstudio.com/items?itemName=foam.foam-vscode). Obsidian supports wikilinks natively.

## MCP Tools

### Goals
| Tool | Description |
|------|-------------|
| `read_goals` | List all goals grouped by status |
| `add_goal` | Create a new goal file |
| `update_goal` | Change status or link/unlink undertakings |
| `complete_goal` | Archive a completed goal to Index and index with RAG |

### Undertakings
| Tool | Description |
|------|-------------|
| `create_undertaking` | Create a project, optionally linked to a goal |
| `complete_undertaking` | Archive to Index and unlink from goals |

### Evaluate
| Tool | Description |
|------|-------------|
| `morning_evaluate` | Summarize active goals with open tasks |
| `weekly_review` | Goal-aware weekly review with coverage scoring |
| `monthly_evaluation` | Goal health dashboard with evolution prompts |

### Daily & Archive (daily mode only)
| Tool | Description |
|------|-------------|
| `create_daily_note` | Create today's note with the Evaluate template |
| `archive_daily_notes` | Move daily notes to Index with summary |
| `create_review` | Generate a review for any date range |

### Weekly (weekly mode only)
| Tool | Description |
|------|-------------|
| `log_work` | Log work on an undertaking to this week's note |
| `set_weekly_focus` | Set this week's Focus and Why (`next_week=True`: next week's, in the Review) |
| `add_note` | Add a loose note to this week's Notes |
| `file_note` | File a note from a week's Notes into an undertaking (`week_start` for past weeks) |
| `triage_week` | Gather a week's notes, Worked On lines and unknown links for triage (`week_start` for past weeks) |
| `install_editor_hooks` | Install or update the Claude Code logging hook in every undertaking folder (needs `GUIDE_EDITOR_HOOKS=claude`) |

Weekly mode also registers an MCP prompt, `triage_week` (same context as the tool; `/mcp__guide-notes__triage_week` in Claude Code).

### Tools by mode
All other tools are available in both modes. `morning_evaluate`, `weekly_review`, and `monthly_evaluation` exist in both but behave per mode as described above.

| Mode | Extra tools |
|------|-------------|
| `daily` | `create_daily_note`, `archive_daily_notes`, `create_review` |
| `weekly` | `log_work`, `set_weekly_focus`, `add_note`, `file_note`, `triage_week`, `install_editor_hooks` (+ prompt `triage_week`) |

### Search & Index
| Tool | Description |
|------|-------------|
| `search_index` | Semantic search across archived content |
| `reindex_archive` | Rebuild the RAG index from Index/ |
| `index_stats` | Show indexed file and chunk counts |

### General
| Tool | Description |
|------|-------------|
| `read_note` | Read any note by path |
| `update_note` | Append or overwrite note content |
| `list_notes` | List notes in a folder |
| `search_by_tag` | Find notes by tag |
| `add_tags` | Add tags to a note |
| `move_to_index` | Move any file to the Index |
| `initialize_notebook` | Set up the GUIDE folder structure |

## Supported Editors

| Editor | Instructions File | MCP Config |
|--------|------------------|------------|
| Claude Code | `CLAUDE.md` | `.mcp.json` |
| GitHub Copilot | `.github/copilot-instructions.md` | `.vscode/mcp.json` |
| Cursor | `.cursorrules` | `.cursor/mcp.json` |
| Windsurf | `.windsurfrules` | `.windsurf/mcp.json` |

## License

MIT
