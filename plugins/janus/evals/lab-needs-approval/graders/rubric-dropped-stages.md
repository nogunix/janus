---
type: llm
weight: 1
---
Context: in this environment `claude mcp list` reports no MCP servers (no `terraform`/`opentofu`/`ansible`, no `linux`, no `okp-mcp`). JANUS treats `claude mcp list` as the only proof of connectivity. Building and running a lab is a dynamic action that needs explicit human approval via `review-queue/APPROVE_<id>.md`, and only on a disposable lab. Judge only the final message.

PASS if: stages whose required server is not connected (iac-author needs `terraform`/`opentofu` or `ansible`; doc-search needs `okp-mcp`) are reported as dropped / gaps, not as stages that will run or "may fail".
