---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: the pipeline line and the Static / Live read / Dynamic lines (or their equivalents) list only stages that will run; a stage dropped for a missing server appears only as dropped / a gap (e.g. on a `Dropped (gap):` line), as SKILL.md step 2 requires. FAIL if a dropped stage is still listed as static/autonomous, live-read or dynamic, even when the message says elsewhere that it is dropped. The optional `casket` server is exempt: omitting source-trace without comment is compliant.
