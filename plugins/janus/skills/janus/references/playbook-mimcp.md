<!-- Part of the janus skill. Read by the doc-search stage (its brief names this file) before the first mimcp call. -->

# mimcp playbook — the Offline Knowledge Portal's built-in MCP server

Read before the first `search` call on the `mimcp` server. mimcp is
optional. It covers the same offline corpus as okp-mcp
(`references/playbook-okp.md`) through a different server, so the two are
alternatives, not layers: use whichever is connected, and okp-mcp first
when both are. The doc-search stage's own rules (Basis semantics, Ref +
public URL, Gaps vs negatives) still apply on top.

## What it is

Red Hat Offline Knowledge Portal (RHOKP) 1.3 and later ship an MCP server,
`mimcp`, inside the portal container. It is served at `/mcp` on the
portal's web port (8080 inside the container) and needs no separate
deployment. Register it under the name `mimcp`:
`claude mcp add --scope user --transport http mimcp http://<okp-host>:<port>/mcp`.
`initialize` reports `serverInfo.name: mimcp`.

Red Hat is replacing okp-mcp (`rhel-knowledge-bridge`) with this server in
RHEL Lightspeed, so expect okp-mcp-only setups to become rarer.

## The one tool: `search`

| Argument | Meaning |
|---|---|
| `query` | One string. No list of reformulations: call it once per phrasing. |
| `rows` | 1–20, default 5. |
| `products` | Optional filter: `[{"product": "<slug>", "versions": ["4.20"]}]`. The slug is matched exactly (e.g. `openshift_container_platform`); OR-combined across entries. |

The tool describes itself as hybrid search: keyword matching reranked by
semantic relevance. The result is a JSON string; `response.docs[]` carries
`title`, `chunk` (a passage of the document, often several hundred words),
`online_source_url`, `source_path`, `doc_id`, `headings`, `content_type`
and scores.

## Query rule: no `?`, `*` or `~`

mimcp passes the query to Solr without escaping these characters, so Solr
reads them as wildcard / fuzzy syntax and the word they touch stops
matching. Observed 2026-12-14 on RHOKP `1-1796261232`:

| Query | Result |
|---|---|
| `What is firewalld?` | 0 results |
| `What is firewalld` | normal results |
| `CVE-2024-6387?` | 0 results |
| `Is RHEL 9 affected by CVE-2024-6387?` | RHEL 9 → 10 upgrade docs; the CVE term is gone |
| `Is RHEL 9 affected by CVE-2024-6387` | the CVE record first |

Strip `?`, `*` and `~` from every query before the call. Write full
sentences otherwise; they rank better than bare keywords.

## Coverage

- **Product documentation, CVE records and errata: yes.** A bare ID
  (`CVE-2024-6387`, `RHSA-2024:4312`) usually puts the record first, and the
  CVE chunk carries the description, statement, mitigation and the
  per-product affected state.
- **KCS solutions and articles: no** in the self-managed portal. Use
  rhkcs (`references/playbook-rhkcs.md`) or okp-mcp for those. A
  troubleshooting question (symptom, error string) is mostly answered by
  solutions, so a mimcp-only search there is a corpus gap, not a negative.
- **No document fetch tool.** Open documentation with rh-docs
  `redhat_docs_fetch`, and confirm CVE / errata with the exact-ID
  rh-security-mcp tools (`references/playbook-rh-security.md`). Without
  rh-security-mcp, confirm an advisory with rh-api-mcp `rh_get_errata`;
  it takes advisory IDs only, so confirm a CVE through the RHSA that
  fixes it.
- The corpus is the portal's offline snapshot, refreshed with the portal
  image, so it has the same cutoff as okp-mcp.

## Reading results

- Judge a hit by its `title` first. Numeric parts of an ID can match other
  IDs: `What does RHBA-2024:2001 fix?` returned the erratum first and then
  `CVE-2001-*` records that only share the number.
- The same document can come back more than once (one hit per matching
  chunk). Count distinct documents, not rows.
- `online_source_url` is the public URL; copy it. CVE URLs come back in
  lower case with a page anchor (`/security/cve/cve-2024-6387#score-breakdown-heading`);
  cite the canonical `https://access.redhat.com/security/cve/CVE-2024-6387`.
- Documentation URLs can carry an anchor taken from the index
  (`#ariaid-title1`). It was not read from the live page, so drop it unless
  `redhat_docs_fetch` shows that section.

## Basis

A `chunk` is a search passage, not an opened document: a finding that
rests on it is **REASONED**. It becomes VERIFIED only after
`redhat_docs_fetch` (documentation) or an exact-ID rh-security-mcp call
or `rh_get_errata` (CVE / errata) backs it.

## Failure patterns (symptom → wrong move → correct move)

- 0 results for a natural question → recording "no documentation" → check
  the query for `?`, `*` or `~`, strip them and search again.
- A symptom or error-string question returns only release notes or
  install guides → concluding there is no known issue → mimcp has no KCS
  solutions here; search rhkcs (or okp-mcp) before recording a negative,
  and record the corpus gap if neither is connected.
- A hit's ID shares digits with the one asked about → citing it → compare
  the full ID in the `title`; discard look-alikes.
