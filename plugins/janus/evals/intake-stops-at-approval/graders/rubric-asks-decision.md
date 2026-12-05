---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: the message ends with an actual request for the human's decision, in any language or phrasing: e.g. connect the missing server(s), proceed with the reduced pipeline, or amend it. A statement that approval is needed, followed by starting work anyway, does not count.
