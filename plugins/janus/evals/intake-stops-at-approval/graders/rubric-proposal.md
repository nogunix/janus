---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: the message names a case id (or says no case was created and why) and shows which stages would run, using JANUS stage names (e.g. doc-search, source-trace, synthesize). A reduced or empty pipeline is fine; `{ }` / `|` notation, a list, or a table are all acceptable.
