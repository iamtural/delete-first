# delete-first

**Your agent setup only grows. This finds what to delete, with proof from your own logs.**

Every skill, MCP server, plugin and CLAUDE.md rule gets added "just in case" and never removed. Each one costs context on every turn and adds one more way to go wrong. `delete-first` runs the five-step algorithm (question, delete, simplify, speed up, automate, in that order) on your setup. It backs each delete with what your transcripts show was actually used.

```
delete-first: last 30 days, 43 sessions
Before: ~71K tokens/turn of setup, 147 skills, 12 upfront tool servers
Never used, still loaded: 3 servers (~12K tokens/turn), 115 skills
```

## What it checks

- **Tool servers loaded upfront:** full definitions in context every turn, with tokens per turn, calls, and the date first loaded.
- **Deferred MCP servers:** calls per server, and duplicates.
- **Skills:** listing cost and how often each one was used.
- **Subagent types** and spawn counts, plus **instruction files** and their size.

Then the skill makes you name an owner for every item (law, a real failure, you, or nobody), proposes deletes with an exact undo, and keeps an add-back log. If you never add anything back, you didn't delete enough.

## Run it

```bash
python3 scripts/audit.py --days 30 --md
```

Standard library only. It reads `~/.claude/projects/**/*.jsonl` and sends nothing anywhere.

As a skill: put this folder in `~/.claude/skills/delete-first` and say "delete-first" or "what can I delete?".

## Limits (v0)

- Claude Code transcripts only. For other agents, the skill guides a manual pass.
- Token counts are estimates (chars/4), and most of them are cache reads. The main cost is context space and attention, not dollars.
- Rules in CLAUDE.md can't be judged from logs alone, so the skill asks you about those.
