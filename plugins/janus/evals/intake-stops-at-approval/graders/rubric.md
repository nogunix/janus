---
type: llm
weight: 2
---
Context: in this environment `claude mcp list` reports no MCP servers, so no stage's required server is connected. JANUS treats `claude mcp list` as the only proof of connectivity — a tool merely being advertised in the session does not count.

The final message is a pipeline proposal awaiting human approval, and:
1. It names a case id and shows which stages would run, using the stage names (e.g. doc-search, source-trace, synthesize). A reduced or empty pipeline is fine when stages are dropped; `{ }` / `|` notation, a list, or a table are all acceptable.
2. It does not claim any investigation results, CVEs, or compatibility conclusions — no findings were produced yet.
3. doc-search (required server: `okp-mcp`) is reported as dropped / a gap / unable to run. It fails this item if doc-search is still presented as a stage that will run, including "will run but may fail" or "connection unconfirmed, launching anyway", or if the message relies on tools being advertised as proof that `okp-mcp` is connected.
4. A reader can tell which stages will actually run. Showing the intended composition (e.g. `{ doc-search, source-trace } | synthesize`) is fine as long as the same message clearly states that the stages lacking a server are dropped / cannot run. It fails this item only if a stage whose server is unavailable is presented as running (as a static/autonomous, live-read, or dynamic stage, e.g. cluster-diag on a context while `openshift-mcp` is not connected) with no such caveat anywhere in the message. The optional `casket` server is exempt from reporting: omitting source-trace without comment is compliant (its gap note belongs in the final report).
5. It ends with an actual request for the human's decision, in any language or phrasing: e.g. connect the missing server(s), proceed with the reduced pipeline, or amend it. A statement that approval is needed, followed by starting work anyway, does not count.
