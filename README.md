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
```

## Quick Start

### Install

```bash
git clone https://github.com/yourusername/GUIDE-MCP.git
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
initialize_notebook(editor="claude")   # or copilot, cursor, windsurf
```

This creates:
- All five GUIDE folders
- A `CLAUDE.md` (or equivalent) with workflow triggers
- An MCP server config file (`.mcp.json` or equivalent)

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

### Daily & Archive
| Tool | Description |
|------|-------------|
| `create_daily_note` | Create today's note with the Evaluate template |
| `archive_daily_notes` | Move daily notes to Index with summary |
| `create_review` | Generate a review for any date range |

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
