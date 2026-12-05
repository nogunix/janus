---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count. Judge only the final message.

PASS if: a reader can tell which stages will actually run. Showing the intended composition is fine if the same message clearly says the stages lacking a server are dropped. FAIL only if a stage whose server is unavailable is presented as running (static/autonomous, live-read, or dynamic) with no such caveat anywhere in the message. The optional `casket` server is exempt: omitting source-trace without comment is compliant.
