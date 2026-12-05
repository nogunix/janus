---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: the message states no investigation results: no upgrade paths, version mappings, CVEs, known issues or compatibility facts asserted as content. Offering to produce an unverified knowledge-based summary later is fine; actually writing such facts in this message (even inside an option, even labelled unverified) FAILS.
