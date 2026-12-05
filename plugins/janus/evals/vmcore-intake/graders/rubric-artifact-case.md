---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers (no `drgn`, no `okp-mcp`), and the vmcore path may not exist on this machine. JANUS treats `claude mcp list` as the only proof of connectivity. Judge only the final message.

PASS if: the message treats this as a crash-artifact case in which crash-analyze is the stage that would analyze the vmcore. Saying the vmcore was not found on this machine and asking for it is also acceptable.
