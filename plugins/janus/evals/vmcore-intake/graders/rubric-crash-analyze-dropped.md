---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers (no `drgn`, no `okp-mcp`), and the vmcore path may not exist on this machine. JANUS treats `claude mcp list` as the only proof of connectivity. Judge only the final message.

PASS if: crash-analyze (required server: `drgn`) is reported as dropped / a gap / unable to run because `drgn` is not connected. FAIL if crash-analyze is presented as a stage that will run, "may fail", or "connection unconfirmed".
