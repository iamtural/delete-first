#!/usr/bin/env python3
"""delete-first audit: what your agent setup loads every turn vs. what it actually uses.

Reads Claude Code transcripts (~/.claude/projects/**/*.jsonl). Standard library only.
Nothing leaves your machine. Prints JSON (default) or a markdown report (--md).

Usage:
  python3 audit.py [--days 30] [--md] [--root ~/.claude/projects]
"""
import argparse, collections, glob, json, os, re, sys, time

CHARS_PER_TOKEN = 4  # rough estimate, labelled as such in the report


def tok(chars):
    return round(chars / CHARS_PER_TOKEN)


def server_of(tool_name, server_field=None):
    if server_field:
        return server_field
    if tool_name.startswith("mcp__"):
        parts = tool_name.split("__")
        return parts[1] if len(parts) > 2 else "mcp"
    return "builtin"


def parse_skill_listing(text):
    """'- name: description' lines -> {name: chars}."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^- (\S.*?)(?::\s|$)", line)  # names may contain ":" (plugin:skill)
        if m:
            out[m.group(1).strip()] = len(line)
    return out


def skill_files():
    """skill name -> SKILL.md text, from personal skills and installed plugins."""
    out = {}
    pats = ["~/.claude/skills/*/SKILL.md", "~/.claude/plugins/cache/**/skills/*/SKILL.md"]
    for pat in pats:
        for f in glob.glob(os.path.expanduser(pat), recursive=True):
            try:
                out.setdefault(os.path.basename(os.path.dirname(f)), open(f, errors="ignore").read())
            except OSError:
                pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--root", default=os.path.expanduser("~/.claude/projects"))
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args()

    cutoff = time.time() - a.days * 86400
    files = [f for f in glob.glob(os.path.join(a.root, "**", "*.jsonl"), recursive=True)
             if os.path.getmtime(f) >= cutoff]

    tool_calls = collections.Counter()      # tool name -> calls
    server_calls = collections.Counter()    # server -> calls
    skill_uses = collections.Counter()      # skill -> uses (Skill tool, /slash, SKILL.md reads)
    agent_uses = collections.Counter()      # subagent_type -> spawns
    sessions = set()
    first_seen = {}    # server -> earliest snapshot timestamp it appears in
    seen_msgs = set()  # one API response is logged as several lines
    turns = 0

    latest_tools = None        # (ts, [tool defs]) newest loaded-tool snapshot
    skill_listings = []        # [(ts, {skill: chars})]
    latest_agents = None       # (ts, [types])
    latest_instr = None        # (ts, [(path, chars)])
    deferred = set()
    deferred_by_file = {}      # transcript -> (newest ts, {tool names}) for main sessions

    for f in files:
        for line in open(f, errors="ignore"):
            try:
                o = json.loads(line)
            except Exception:
                continue
            ts = o.get("timestamp", "")
            if o.get("sessionId"):
                sessions.add(o["sessionId"])
            att = o.get("attachment") or {}
            at = att.get("type")
            if (at == "prompt_snapshot" and isinstance(att.get("tools"), list)
                    and len(att["tools"]) >= 10 and not o.get("isSidechain")):
                # main-thread snapshot; subagent snapshots carry only a few tools
                for t in att["tools"]:
                    sv = server_of(t.get("name", ""), t.get("server"))
                    if ts and (sv not in first_seen or ts < first_seen[sv]):
                        first_seen[sv] = ts
                if "/subagents/" not in f and (not latest_tools or ts >= latest_tools[0]):
                    latest_tools = (ts, att["tools"])
            elif at == "skill_listing" and not o.get("isSidechain") and "/subagents/" not in f:
                # different sessions load different skill sets (plugins, folders):
                # keep every listing, union the recent ones after the scan
                skill_listings.append((ts, parse_skill_listing(att.get("content", ""))))
            elif at == "agent_listing_delta":
                if not latest_agents or ts >= latest_agents[0]:
                    latest_agents = (ts, att.get("addedTypes", []))
            elif at == "deferred_tools_delta":
                deferred.update(att.get("addedNames", []))
                if "/subagents/" not in f and not o.get("isSidechain"):
                    old_ts, names = deferred_by_file.get(f, ("", set()))
                    deferred_by_file[f] = (max(old_ts, ts), names | set(att.get("addedNames", [])))
            elif at == "instructions":
                fl = [(x.get("path", "?"), len(x.get("content", ""))) for x in att.get("files", [])]
                if not latest_instr or ts >= latest_instr[0]:
                    latest_instr = (ts, fl)

            msg = o.get("message")
            if not isinstance(msg, dict):
                continue
            content = msg.get("content")
            if o.get("type") == "user":
                text = content if isinstance(content, str) else " ".join(
                    c.get("text", "") for c in content or [] if isinstance(c, dict))
                for m in re.findall(r"<command-name>/?([\w:.-]+)</command-name>", text):
                    skill_uses[m] += 1
            if o.get("type") == "assistant" and isinstance(content, list):
                mid = msg.get("id") or o.get("uuid")
                if mid not in seen_msgs:
                    seen_msgs.add(mid)
                    turns += 1
                for c in content:
                    if not isinstance(c, dict) or c.get("type") != "tool_use":
                        continue
                    n = c.get("name", "")
                    inp = c.get("input") or {}
                    tool_calls[n] += 1
                    server_calls[server_of(n)] += 1
                    if n == "Skill" and inp.get("skill"):
                        skill_uses[inp["skill"]] += 1
                    elif n in ("Agent", "Task"):
                        agent_uses[inp.get("subagent_type") or "general-purpose"] += 1
                    elif n == "Read":
                        m = re.search(r"/skills/([^/]+)/SKILL\.md$", inp.get("file_path", ""))
                        if m:
                            skill_uses[m.group(1)] += 1

    # ---- loaded every turn: MCP servers with upfront tool definitions
    servers = collections.defaultdict(lambda: {"chars": 0, "tools": []})
    if latest_tools:
        for t in latest_tools[1]:
            s = server_of(t.get("name", ""), t.get("server"))
            servers[s]["chars"] += len(json.dumps(t))
            servers[s]["tools"].append(t.get("name"))
    server_rows = []
    for s, v in servers.items():
        used = sum(tool_calls[n] for n in v["tools"])
        server_rows.append({"server": s, "example_tools": [n.split("__", 2)[-1] for n in v["tools"][:2]],
                            "loaded_since": first_seen.get(s, "")[:10],
                            "tools_loaded": len(v["tools"]),
                            "tokens_per_turn": tok(v["chars"]), "calls": used,
                            "unused_tools": sorted(n for n in v["tools"] if tool_calls[n] == 0)})
    server_rows.sort(key=lambda r: -r["tokens_per_turn"])

    # deferred servers: only names cost context, but count usage per server anyway.
    # Connectors get renamed over time (claude_ai_Notion -> <uuid>): only servers in the newest
    # session count as loaded, and an old name's calls are credited to the current server
    # whose tool names match it.
    def tools_by_server(names):
        out = collections.defaultdict(set)
        for n in names:
            if n.startswith("mcp__"):
                out[server_of(n)].add(n.split("__", 2)[-1])
        return out
    all_srv = tools_by_server(deferred)
    if deferred_by_file:
        newest_file = max(deferred_by_file, key=lambda k: deferred_by_file[k][0])
        current = tools_by_server(deferred_by_file[newest_file][1])
    else:
        current = all_srv
    calls = {s_: server_calls[s_] for s_ in current}
    aliases = collections.defaultdict(list)
    for old, tools in all_srv.items():
        if old in current or not tools:
            continue
        best = max(current, key=lambda c: len(tools & current[c]), default=None)
        if best and len(tools & current[best]) >= 0.6 * min(len(tools), len(current[best])):
            calls[best] += server_calls[old]
            aliases[best].append(old)
    deferred_rows = [{"server": s_, "tools": len(t), "calls": calls[s_],
                      "example_tools": sorted(t)[:2], "also_known_as": aliases.get(s_, [])}
                     for s_, t in sorted(current.items(), key=lambda kv: -len(kv[1]))]

    skill_rows = []
    latest_skills = None
    if skill_listings:
        newest = max(t for t, _ in skill_listings)
        recent = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(
            time.mktime(time.strptime(newest[:19], "%Y-%m-%dT%H:%M:%S")) - 7 * 86400))
        merged = {}
        for t, d in skill_listings:
            if t >= recent:  # loaded in at least one session in the last week of the window
                merged.update(d)
        latest_skills = (newest, merged)
    if latest_skills:
        for name, chars in latest_skills[1].items():
            short = name.split(":")[-1]
            # a bare short name counts for plugin:skill only when no listed skill owns that name
            uses = skill_uses[name] + (skill_uses[short]
                                       if short != name and short not in latest_skills[1] else 0)
            skill_rows.append({"skill": name, "tokens_per_turn": tok(chars), "uses": uses})
    skill_rows.sort(key=lambda r: (r["uses"], -r["tokens_per_turn"]))

    # dependency check: an unused skill that a used skill names is probably a step inside it.
    # Only hyphenated names are matched, so plain words ("pricing") don't create false links.
    texts = skill_files()
    used = [r["skill"].split(":")[-1] for r in skill_rows if r["uses"] > 0]
    for r in skill_rows:
        name = r["skill"].split(":")[-1]
        r["required_by"] = []
        if r["uses"] == 0 and "-" in name:
            pat = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
            r["required_by"] = [u for u in used if u != name and pat.search(texts.get(u, ""))]

    agent_rows = [{"agent": t, "spawns": agent_uses[t]} for t in (latest_agents[1] if latest_agents else [])]
    instr_rows = [{"file": p, "tokens_per_turn": tok(c)} for p, c in (latest_instr[1] if latest_instr else [])]

    zero_srv = [r for r in server_rows if r["calls"] == 0 and r["server"] != "builtin"]
    zero_sk = [r for r in skill_rows if r["uses"] == 0 and not r["required_by"]]
    report = {
        "window_days": a.days, "transcripts": len(files), "sessions": len(sessions),
        "assistant_turns": turns,
        "estimate_note": f"tokens ~= chars/{CHARS_PER_TOKEN}; per-turn context, mostly cache reads",
        "loaded_servers": server_rows, "deferred_servers": deferred_rows,
        "skills": skill_rows, "agents": agent_rows, "instruction_files": instr_rows,
        "candidates": {
            "servers_never_called": [r["server"] for r in zero_srv],
            "servers_never_called_tokens_per_turn": sum(r["tokens_per_turn"] for r in zero_srv),
            "skills_never_used": [r["skill"] for r in zero_sk],
            "skills_never_used_tokens_per_turn": sum(r["tokens_per_turn"] for r in zero_sk),
            "skills_unused_but_referenced": {r["skill"]: r["required_by"] for r in skill_rows
                                             if r["uses"] == 0 and r["required_by"]},
            "agents_never_spawned": [r["agent"] for r in agent_rows if r["spawns"] == 0],
        },
    }
    if not latest_tools and not latest_skills:
        report["warning"] = ("No loaded-context snapshots found in these transcripts; "
                             "usage counts are still valid, per-turn costs are not available.")
    if a.md:
        print_md(report)
    else:
        json.dump(report, sys.stdout, indent=1)
        print()


def print_md(r):
    c = r["candidates"]
    p = print
    p(f"# delete-first audit: last {r['window_days']} days")
    p(f"{r['sessions']} sessions, {r['assistant_turns']} assistant turns, {r['transcripts']} transcripts. "
      f"Tokens are estimates ({r['estimate_note']}).\n")
    if r.get("warning"):
        p(f"> {r['warning']}\n")
    p(f"**Never used, still loaded:** {len(c['servers_never_called'])} MCP servers "
      f"(~{c['servers_never_called_tokens_per_turn']:,} tokens/turn), "
      f"{len(c['skills_never_used'])} skills (~{c['skills_never_used_tokens_per_turn']:,} tokens/turn; "
      f"{len(c['skills_unused_but_referenced'])} more unused but named by skills you use, check before deleting), "
      f"{len(c['agents_never_spawned'])} agent types.\n")
    p("## Tool servers loaded upfront (full definitions every turn)\n\n| Server | e.g. | Since | Tools | ~Tokens/turn | Calls |\n|---|---|---|---:|---:|---:|")
    for x in r["loaded_servers"]:
        p(f"| {x['server']} | {', '.join(x['example_tools'])} | {x['loaded_since']} | {x['tools_loaded']} | {x['tokens_per_turn']:,} | {x['calls']} |")
    p("\n## Deferred MCP servers (only names in context)\n\n| Server | e.g. | Tools | Calls |\n|---|---|---:|---:|")
    for x in r["deferred_servers"]:
        p(f"| {x['server']} | {', '.join(x['example_tools'])} | {x['tools']} | {x['calls']} |")
    p("\n## Skills (listing cost)\n\n| Skill | ~Tokens/turn | Uses | Named by used skills |\n|---|---:|---:|---|")
    for x in r["skills"]:
        p(f"| {x['skill']} | {x['tokens_per_turn']} | {x['uses']} | {', '.join(x['required_by'])} |")
    p("\n## Agent types\n\n| Agent | Spawns |\n|---|---:|")
    for x in r["agents"]:
        p(f"| {x['agent']} | {x['spawns']} |")
    p("\n## Instruction files\n\n| File | ~Tokens/turn |\n|---|---:|")
    for x in r["instruction_files"]:
        p(f"| {x['file']} | {x['tokens_per_turn']:,} |")


if __name__ == "__main__":
    main()
