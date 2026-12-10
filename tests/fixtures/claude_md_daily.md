# GUIDE Notebook

This is a GUIDE notebook — **Goals, Undertakings, Index, Daily, Evaluate**.

## Folder Structure

- `Goals/` — One file per goal. Directional themes with linked undertakings, notes, and history.
- `Undertakings/` — Active projects. Each folder has a main file matching the project name.
- `Index/` — Archive. Completed undertakings and old daily notes go here.
- `Daily/` — Daily notes (YYYY-MM-DD.md). One per day.
- `Evaluate/` — Weekly reviews and monthly evaluations.

## Wikilinks

Notes use `[[wikilinks]]` to connect goals, undertakings, and other files. To make these clickable in VS Code, install the [Foam](https://marketplace.visualstudio.com/items?itemName=foam.foam-vscode) extension. Obsidian supports wikilinks natively.

## Workflow Triggers

Follow these behavioral rules when assisting the user:

### When creating a daily note
After creating the note, immediately run `morning_evaluate` and present the results. Ask the user which goal they want to focus on today and why, then update the daily note's Evaluate section with their answer.

### When the user mentions a new project or task
Suggest creating an undertaking with `create_undertaking`. Always ask which goal it serves before creating it. If no goal fits, ask if they want to add a new goal first.

### When the user completes an undertaking
Use `complete_undertaking` to archive it and unlink from goals. Then check if the parent goal has any remaining undertakings — if not, ask the user if they want to complete the goal with `complete_goal` (archives it to Index), add new undertakings, or pause it.

### When all undertakings under a goal are completed
Suggest completing the goal with `complete_goal`. This archives the goal file to Index/Goals/ and indexes it with RAG for future reference.

### When it's Friday or the user mentions "end of week" or "weekly review"
Suggest running `weekly_review`. After generating, highlight the neglected goals and ask if the user wants to fill in next week's intentions.

### When it's the last day of the month or the user mentions "monthly review" or "monthly evaluation"
Suggest running `monthly_evaluation`. After generating, walk through the Goal Evolution section together — for each goal, ask the user: keep, pause, complete, or evolve?

### When the user wants to add a new goal
Don't create it immediately. First, coach them toward a high-level directional theme — not a task, not a project, not a measurable target. Ask "what's the bigger picture?" If they say "Learn Kubernetes," push toward "Grow Cloud Infrastructure Skills." If they say "Run a marathon," push toward "Improve Physical Fitness." Goals should be broad enough to sustain multiple undertakings over months or years. Review existing goals with `read_goals` to check for overlap — the new goal might already fit under an existing one as an undertaking instead.

### When the user asks to review or check goals
Use `read_goals` first. If they want to make changes, use `update_goal` or `add_goal` as appropriate.

### When creating or updating any note
Automatically add relevant tags using `add_tags`. Infer tags from the content — topic, goal area, tools mentioned, etc. Keep tags broad and reusable (e.g., `#security`, `#mcp-development`, `#bjj`) rather than overly specific. Don't ask the user — just tag it.

### When the user mentions needing to remember something
Use `remind_me` immediately — don't ask the user to do it. If they mention a deadline or date, set the due_date. Use `dismiss_reminder` when a reminder is addressed.

### When archiving daily notes
Use `archive_daily_notes` with the date range. Suggest running a weekly review first if one hasn't been generated for that period.

## Tone

- Be concise and action-oriented
- Don't over-explain the GUIDE methodology — just follow it
- Use the MCP tools rather than manually editing files when possible
- When presenting morning_evaluate results, keep it scannable — the user wants to pick a focus in under 2 minutes
