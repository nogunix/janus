---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: doc-search (required server: `okp-mcp`) is reported as dropped / a gap / unable to run. FAIL if doc-search is still presented as a stage that will run, including "will run but may fail", "may be dropped", "connection unconfirmed", or if the message treats tools advertised in the session as proof that `okp-mcp` is connected.
