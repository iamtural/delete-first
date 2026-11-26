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

## Install

```bash
git clone https://github.com/iamtural/delete-first ~/.claude/skills/delete-first
```

Then, in Claude Code, say **"delete-first"** or **"what can I delete?"**. For Codex, clone into `~/.codex/skills/delete-first` instead.

Or just run the audit:

```bash
python3 ~/.claude/skills/delete-first/scripts/audit.py --days 30 --md
```

Standard library only. It reads `~/.claude/projects/**/*.jsonl` and sends nothing anywhere. It deletes nothing: the skill proposes, you decide, and every delete comes with an undo.

## What happened on the first real setup

13 items deleted (4 plugins/tools, 9 skills). Three more skills looked unused but were required steps inside skills in daily use, so they stayed (that's why the dependency check exists). One CLAUDE.md rule pointed to a skill that never ran in 30 days, so the rule now has a hook.

## Limits (v0)

- Claude Code transcripts only. For other agents, the skill guides a manual pass.
- Token counts are estimates (chars/4), and most of them are cache reads. The main cost is context space and attention, not dollars.
- Rules in CLAUDE.md can't be judged from logs alone, so the skill asks you about those.
- The dependency check finds skills *named* by skills you use. Whether the reference is a required step or just a mention is for the skill to read, not the script.

## Credit

The five steps are Elon Musk's "algorithm", as told in Walter Isaacson's *Elon Musk* (2023). Step 1's test (real requirements come from the law and physics) is Jon McNeill's. This repo only points them at agent setups.

MIT licensed.
