<!-- Part of the janus skill. Read by the doc-search stage (its brief names this file) before the first rhkcs call. -->

# rhkcs playbook — live KCS solutions and articles

Read before the first `search_kcs` or `get_kcs` call. rhkcs is optional.
It searches the Red Hat Customer Portal's knowledge base (KCS) **live**,
so it sees solutions published after the offline snapshot that okp-mcp
(`references/playbook-okp.md`) and mimcp (`references/playbook-mimcp.md`)
search. The doc-search stage's own rules (Basis semantics, Ref + public
URL, Gaps vs negatives) still apply on top.

## What it is

`rhkcs-mcp` from [cldmnky/mcp-servers](https://github.com/cldmnky/mcp-servers)
— a community Go server, not a Red Hat product. It calls the Customer
Portal's KCS search API with the user's Red Hat API offline token
(`RH_API_OFFLINE_TOKEN`, exchanged for short-lived access tokens through
Red Hat SSO). It needs network access to `access.redhat.com` and
`sso.redhat.com`. Run it as `rhkcs-mcp` (stdio) or `rhkcs-mcp -http <addr>`
(Streamable HTTP, no client authentication — bind it to localhost or a
trusted network).

Registered names: `rhkcs` (JANUS's short name, also the upstream README's
OpenCode / pi snippets) or `redhat-kcs` (the upstream README's
`mcpServers` snippet). Both are granted.

## Tools

| Tool | Arguments | Returns |
|---|---|---|
| `search_kcs` | `query`, `rows` (default 10), `start` | Solutions and Articles only: title, numeric ID, relevance score, `https://access.redhat.com/kb/<id>` link |
| `get_kcs` | `solution_id` (numeric, as a string) | Solutions: environment, issue, resolution, root cause. Articles: the abstract only |

Product documentation, CVE records, errata and catalog entries are
filtered out of `search_kcs`; use mimcp / okp-mcp / rh-docs /
rh-security-mcp for those.

## Reading results

- **Translations come back as separate hits with the same ID** (an English
  solution plus its Chinese and Japanese copies). Count distinct IDs; one
  solution can fill most of a five-row page.
- The list is not always in score order. Read every row before deciding
  which hit is best.
- `get_kcs` can return environment and issue with no resolution or root
  cause. Record that as a Gap; do not infer the fix from the title.
- Cite the canonical public URL: `https://access.redhat.com/solutions/<id>`
  for a solution, `https://access.redhat.com/articles/<id>` for an article.
  The `kb/<id>` link redirects to it.
- An expired or missing token makes every call fail at startup or with an
  error. That is a missing server (Gap), not a negative result.

## Basis

`get_kcs` opens the solution: what it returns is **VERIFIED** for the
environment it states. A claim from a `search_kcs` title alone is
REASONED. Check the solution's environment against the case's product and
version before citing it.

## Negatives

rhkcs is the live server for KCS content. A "no known solution" negative
stands only after rhkcs (or, without it, okp-mcp) was searched with at
least the symptom and the exact error string and returned nothing
relevant. With neither connected, record a KCS corpus gap.
