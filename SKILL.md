---
name: delete-first
description: Audit an AI agent setup (Claude Code skills, MCP servers, plugins, subagents, CLAUDE.md/AGENTS.md rules) or an agent workflow and find what to delete, using evidence from its own run logs. Applies Musk's five-step algorithm in order (question, delete, simplify, speed up, automate). Use when the user says "delete-first", "what can I delete", "my setup is bloated", "too many skills/MCP servers", "prune my agent setup", "why is every turn so expensive", "audit my CLAUDE.md", or after installing several new tools. Not for reviewing application code.
---

# delete-first

The best part is no part. Most agent setups only grow: every skill, MCP server and rule gets added because it might help, and none is ever removed. Each one costs context on every turn and adds a way to go wrong.

This skill runs the algorithm on the setup **in order** and backs every delete with evidence. It never deletes anything itself: the user decides, and every delete is reversible.

## Step 0: Collect evidence (always first)

Run the audit script. It reads local Claude Code transcripts, prints a report and sends nothing anywhere:

```bash
python3 <this skill's folder>/scripts/audit.py --days 30 --md
```

It reports, for the window:
- **Tool servers loaded upfront**: full definitions sent every turn, with approximate tokens per turn, call count, and the date first loaded.
- **Deferred MCP servers**: only tool names in context, with call counts.
- **Skills**: listing cost per turn and how often each was used (Skill tool, slash command, or SKILL.md read).
- **Subagent types** and spawn counts, plus **instruction files** and their size.

If the user's agent is not Claude Code (Codex, Cursor, a LangGraph or n8n workflow), skip the script and build the same table by hand from what exists: the list of steps/tools/rules, and whatever logs show which ones actually ran.

Read the numbers before judging them:
- Tokens are chars/4 estimates. Most of this is cached, so it costs context space and latency more than money. Say so.
- **A tool loaded for less than 7 days has too little evidence.** Mark it "too new", never "unused".
- Built-in tools and agent types the user cannot remove are not candidates. Leave them out of the delete list.

## Step 1: Question every requirement

For every item that survives into the report, ask: **who needs this, and how do we know?** Every item gets an owner:

| Owner | Meaning |
|---|---|
| **Law/physics** | Required by the platform, a security rule, or a hard constraint. Keep. |
| **A real failure** | It exists because something broke without it. Keep; name the failure. |
| **The user, named** | The user asked for it and used it in the window. Keep. |
| **Nobody** | Installed "just in case", came bundled with a plugin, or nobody remembers why. Delete candidate. |

For CLAUDE.md/AGENTS.md rules, the logs can't show whether a rule mattered. Ask the user one question per rule that has no obvious owner: "What broke before this rule existed?" No answer means "Nobody".

Smart people are the most dangerous source of requirements, because nobody questions them. That includes rules the user wrote themselves.

## Step 2: Delete

Produce one table, sorted by cost per turn:

| Item | Type | Cost/turn | Uses in window | Owner | Verdict |
|---|---|---:|---:|---|---|

Verdicts: **Delete**, **Keep**, **Too new**, or **Ask** (only when one question to the user settles it).

Rules:
- Delete the whole unit when possible: a plugin with 36 unused skills is one delete, not 36.
- **Check dependencies before proposing a skill delete.** Search the kept skills for its name. If a skill that does get used invokes it as a required step, the verdict is Keep, with that skill as the owner. Zero direct uses doesn't mean unused.
- Plugin servers stuck in needs-auth or failed still cost context: their names are listed every session. Count them with the plugin.
- Flag duplicates: two servers doing the same job (two Chrome connectors, a connector and a local MCP for the same service). Keep the one that gets calls.
- **If nothing ends up on the add-back list later, you didn't delete enough.** Aim to propose more than feels comfortable. Each delete is cheap to undo.
- For every Delete, give the exact undo: the uninstall/disable command or setting, and how to re-add it.

Then write the **add-back log** at `delete-first-log.md` in the user's chosen folder: date, what was removed, how to restore it. When the user later restores something, it goes in the same log with the reason. That restore is evidence the item had a real owner.

## Step 3: Simplify (only what survived)

Only now look at what's left:
- Two skills that overlap → merge or pick one.
- Rules that repeat what a skill already says → remove from the always-loaded file.
- Upfront servers used rarely → switch to deferred/on-demand loading if the client supports it.

Never simplify something that should have been deleted in step 2.

## Step 4: Speed up

Name the slowest or most repeated loop in the remaining setup (for example: a hook that runs on every prompt, a subagent spawned for work the main agent already has the context for). One concrete change each, no more than three.

## Step 5: Automate (last)

Only after steps 1-4: offer to re-run this audit when the setup changes (after a new install, or monthly). Don't set anything up without the user's yes.

## Output

Lead with the before/after card, then the table:

```
delete-first: last 30 days, 43 sessions
Before: 12 tool servers, 147 skills, ~48K tokens/turn of setup
Delete: 3 servers, 2 plugins, 9 skills  →  ~-15K tokens/turn (-31%)
Too new to judge: 1
```

Then: the verdict table, the exact undo for each delete, and the one change from steps 3-4 most worth doing. Ask the user which deletes to apply. Apply only those, then write the log.

## Don'ts

- Don't delete anything without the user's yes. This skill proposes; the user disposes.
- Don't call something unused when its evidence window is shorter than 7 days.
- Don't present estimates as exact. Say "~" and "estimated".
- Don't automate the audit before a human has acted on one manual run.
