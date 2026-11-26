# AGENTS.md

Repo for the delete-first agent skill. `SKILL.md` is the skill, `scripts/audit.py` the evidence collector (stdlib only, read-only, no network).

- Never commit `runs/`: it holds a real user's setup.
- Check: `python3 scripts/audit.py --days 7 > /dev/null` must exit 0.
