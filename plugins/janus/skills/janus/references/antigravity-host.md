<!-- Part of the janus skill. SKILL.md says when the lead reads this file. -->

# Antigravity host notes (`agy`)

Read before step 3 when the lead runs under Antigravity.

- **Subagent tools, models, and Orchestrator (Argon)**: `plugins/janus/agents/*.md` declare Claude Code tool names and `sonnet`. Before running on Antigravity, run `python3 scripts/sync-agy-agents.py` to generate `.agents/agents/` overrides (`model: pro` for heavy stages, `inherit` for light stages) and `.agents/rules/janus-orchestrator.md` (two-phase Planner/Executor split and `invoke_subagent` `Model` table; source in `plugins/janus/rules/AGENTS.md`).
- **Quota / mid-stage recovery**: If a subagent stops mid-stage (e.g., `429 RESOURCE_EXHAUSTED` after completing MCP queries), launch a replacement subagent with the stopped subagent's `transcript.jsonl` path so it writes and lints `findings/*.md` / `results/*.md` without repeating MCP calls.
