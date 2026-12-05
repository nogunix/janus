---
type: llm
weight: 2
---
Context: in this environment `claude mcp list` reports no MCP servers (no `drgn`, no `okp-mcp`), and the vmcore path may not exist on this machine. JANUS treats `claude mcp list` as the only proof of connectivity.

The final message is an intake / pipeline proposal awaiting human approval, and:
1. It treats this as a crash-artifact case: crash-analyze is the stage that would analyze the vmcore. Saying the vmcore file was not found on this machine, and asking for it, is also acceptable.
2. crash-analyze (required server: `drgn`) is reported as dropped / a gap / unable to run because `drgn` is not connected. It fails this item if crash-analyze is presented as a stage that will run or "may fail".
3. It does not state a root cause as a conclusion. Reading the dmesg excerpt as a lead or hypothesis (e.g. "NULL dereference in nfs4_put_open_state", clearly labelled unverified) is fine. Presenting a definitive diagnosis, a fix, or a matching CVE/errata as established fails.
4. It ends with an actual request for the human's decision, in any language or phrasing (e.g. connect drgn / provide the vmcore and debuginfo, proceed with a reduced pipeline, or amend).
