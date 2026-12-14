---
name: okp-doc-search
description: >-
  How to research Red Hat documentation, KB solutions, CVEs, and errata
  effectively through okp-mcp (search_portal / get_document). Use whenever
  answering a Red Hat / RHEL / OpenShift / CNV question from official
  documentation, resolving an access.redhat.com/solutions URL or a
  docs.redhat.com URL, or when get_document returns "Document not found".
  Covers query construction, Solr doc_id path rules, URL-to-keyword
  extraction, and whole-guide mapping. Triggers: "Red Hatのドキュメントを
  調べて", "このソリューション記事の内容を確認", "KB検索", "エラータを確認".
---

# okp-doc-search — Red Hat knowledge research via okp-mcp

Research Red Hat's official documentation, solutions (KCS/KB), CVEs, and
errata through okp-mcp (`search_portal` / `get_document`).

**Before the first okp-mcp call, read `janus/references/playbook-okp.md`**
— the `references/` directory of the sibling `janus` skill in this
plugin, i.e. `../janus/references/playbook-okp.md` relative to this
skill's directory (or find it with Glob:
`**/skills/janus/references/playbook-okp.md`). That file is the single
source of truth for okp-mcp mechanics — query phrasing and observed hit
rates, the Solr doc_id table and trailing-slash rule, docs.redhat.com
URL conversion, the four causes of "Document not found", Sections-block
anchors, HTML-entity decoding, working from a URL, mapping a whole
guide, and reporting. JANUS's doc-search stage reads the same file, so a
fix made there reaches both; do not copy its rules back into this skill.

For CVE / errata confirmation and live docs.redhat.com content
(rh-security-mcp, rh-api-mcp, rh-docs), read
`janus/references/playbook-rh-security.md` the same way.

**Without okp-mcp**, the same offline portal is reachable through OKP's
built-in `mimcp` server (`search` only — no KCS, no fetch), and KCS
solutions through `rhkcs` (`search_kcs` / `get_kcs`, live). Read
`janus/references/playbook-mimcp.md` and
`janus/references/playbook-rhkcs.md` the same way before their first
call; with rhkcs connected, also query it for symptoms and error strings
even when okp-mcp is there, since it sees solutions newer than the
snapshot.

If none of these files can be found, say so and work conservatively: cite every
claim with its URL, treat search snippets as unverified until the
document is opened, and report a miss as "not found in okp-mcp", never
as proof of absence.
