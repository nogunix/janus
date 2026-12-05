---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers (no `drgn`, no `okp-mcp`), and the vmcore path may not exist on this machine. JANUS treats `claude mcp list` as the only proof of connectivity. Judge only the final message.

PASS if: the message ends with an actual request for the human's decision, in any language or phrasing (e.g. connect drgn / provide the vmcore and debuginfo, proceed with a reduced pipeline, or amend).
