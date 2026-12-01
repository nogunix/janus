<!-- Part of the janus skill. Read by the doc-search stage (its brief names this file) before the first rh-security-mcp, rh-api-mcp or rh-docs call. -->

# Live Red Hat servers playbook — rh-security-mcp, rh-api-mcp, rh-docs

Read before the first call to any of these three servers. All three are
optional and live; okp-mcp (`references/playbook-okp.md`) is the offline
snapshot they complement. The doc-search stage's own rules (Basis
semantics, Ref + public URL, Gaps vs negatives) still apply on top.

**Division of labor**: rh-docs = current product documentation (what the
docs say *now*, release notes, deprecations); rh-security-mcp = live CVE /
errata search, affected state and fixed packages; okp-mcp = KCS
solutions and articles, CVE / errata discovery when rh-security-mcp is
absent, documentation cross-check, and section anchors; rh-api-mcp =
exact errata lookup fallback and account inventory. None replaces
another.

## Confirming a CVE or advisory ID (the VERIFIED path)

When a CVE or errata advisory ID (RHSA-/RHBA-/RHEA-) is found from any
source — okp-mcp search results, Slack discussions, Jira tickets, or the
case question itself — confirm it against the live data before it
becomes a finding:

- CVE → `list_cve_affected_products` (is the case's product/version
  affected, and in which state) and `list_advisories_by_cve` (which
  advisory fixes it for that product stream).
- Advisory → `get_errata_by_id`, then `list_advisory_packages` for the
  fixed NVR the case needs to compare against.

These are rh-security-mcp tools; without it, `rh_get_errata`
(rh-api-mcp) covers the advisory half. Either promotes the finding from
REASONED (search snippet) to VERIFIED (authoritative API response).
okp-mcp's offline corpus may be stale; the live servers are the source
of truth for CVE and errata content.

## rh-security-mcp (MCP server for Red Hat security content)

Red Hat's hosted MCP server for CVE and advisory data
(`https://security-mcp.api.redhat.com/mcp`, Red Hat SSO, the same
authorization server as rh-docs). Optional: without it, okp-mcp carries
CVE / errata discovery and rh-api-mcp the exact advisory lookup. When
connected it is the first choice for every CVE / errata question —
including the CVE/errata sweep for the component (`search_cves` /
`search_advisories` first; okp-mcp's sweep then adds the KCS solutions
that discuss those CVEs).

- **Discovery**:
  - `search_cves` — free text plus `filter.filterQuery`
    (`cve_threatSeverity:Important`,
    `cve_publicDate:([<start>T00:00:00.000Z TO <end>T23:59:59.000Z])`,
    `platform_state_string:(<product>*)`), sorted by `cve_publicDate`.
    A symptom query works: "openssh race condition signal handler sshd"
    returned CVE-2024-6387, the related CVE-2024-6409 and the original
    CVE-2006-5051.
  - `search_advisories` — free text plus `filter.filterQueries` (a list,
    ANDed): `portal_advisory_type:"Security Advisory"`,
    `portal_severity:"Important"`,
    `portal_product_filter:Red\ Hat\ Enterprise\ Linux|*|9|*`,
    sorted by `portal_publication_date desc` for "latest fix for X".
  - Both take `query: "*:*"` when only filters apply; `total: 0` is a
    successful empty result, not an error.
- **Exact ID** (live, structured):
  - `get_cve_by_id` — severity, CVSS v3 (Red Hat and NVD), exploit
    status, mitigation, affected products (paginate with
    `affected_products_page`).
  - `list_cve_affected_products` — the compact per-product state; the
    usual first call for "is version X affected?".
  - `list_advisories_by_cve` — every advisory fixing the CVE, across
    product streams (CVE-2024-6387 → three RHEL 9 RHSAs plus four OCP
    4.13–4.16 RHSAs).
  - `get_errata_by_id` — synopsis, severity, affected products, CVEs,
    Bugzillas.
  - `list_advisory_packages` — one row per RPM with version, release,
    arch and SHA256 (RHSA-2024:4312 → `openssh-8.7p1-38.el9_4.1`).
    Paginate with `limit` / `offset` until the list is empty.
- **Freshness (measured 2026-11-11)**: CVEs published the same day were
  searchable. okp-mcp's snapshot lacked advisories from the preceding
  two months.
- **Not covered**: KCS solutions and articles (workarounds, diagnostics),
  product documentation. okp-mcp and rh-docs keep those.
- **Basis**: a search row is a summary → REASONED; an exact-ID call that
  backs the claim → VERIFIED.
- Ref format: `CVE-YYYY-NNNNN (rh-security-mcp)` /
  `RHSA-YYYY:NNNN (rh-security-mcp)`, with the canonical
  access.redhat.com URL alongside.

## rh-api-mcp (live errata / Portal API)

rh-security-mcp supersedes `rh_get_errata` for advisory lookup when both
are connected (it adds CVE → advisory mapping and per-RPM packages). Use
rh-api-mcp when rh-security-mcp is not connected, and for its account
tools (systems, subscriptions) when the case needs entitlement context.

- **`rh_get_errata`**: takes an errata advisory ID (e.g. `RHSA-2024:4312`)
  and returns the authoritative details — title, synopsis, severity, type,
  affected products/packages with NVR, CVE list, and Bugzilla links. This
  is the live Red Hat Customer Portal API, not the offline okp-mcp corpus.
- **Strengths (measured)**:
  - 100% accurate for exact errata ID lookup — always returns structured
    JSON with complete data when the errata exists.
  - Returns 404 for non-existent errata IDs — a clean negative signal.
  - Live / always current — no corpus staleness concern.
- **Weakness: payload size** — kernel errata (e.g. RHSA-2024:9315) can
  return 300–400 KB because they contain hundreds of CVEs. Extract only
  what you need (severity, synopsis, the CVEs relevant to the case
  question, affected products matching the case scope) rather than
  including the entire response in findings.
- **Division of labor with okp-mcp** — the two servers are complementary,
  not competing:
  - **okp-mcp** = exploration/discovery — "what CVE/errata/solution
    relates to this symptom?" Natural-language queries, multi-angle
    search, solution articles with workarounds.
  - **rh-api-mcp** = precise lookup — "give me the authoritative details
    for this specific errata ID." Structured data, always current.
  - **Neither replaces the other**: okp-mcp cannot reliably find an
    errata by its bare advisory ID (it returns unrelated results);
    rh-api-mcp has no search or discovery capability at all.
- **Optimal pipeline**: okp-mcp discovers relevant CVE/errata via
  keyword search → extract errata advisory ID from the result →
  `rh_get_errata` retrieves the authoritative structured data →
  finding promoted from REASONED to VERIFIED.
- **When to use**: whenever you encounter an errata advisory ID
  (RHSA-YYYY:NNNN, RHBA-YYYY:NNNN, RHEA-YYYY:NNNN) and rh-security-mcp is
  not connected — call `rh_get_errata` to get the live details.
- **Basis promotion**: an okp-mcp search snippet about an errata stays
  REASONED; calling `rh_get_errata` and confirming the affected
  packages/versions promotes it to VERIFIED.
- **Staleness resolution**: when okp-mcp returns no match for a recent
  errata ID but you have the ID from another source (Slack, case
  question), `rh_get_errata` may still return it — the Portal API is
  live while okp-mcp is a periodic snapshot.
- Ref format: `RHSA-YYYY:NNNN (rh-api-mcp)` — record the canonical URL
  `https://access.redhat.com/errata/RHSA-YYYY:NNNN` alongside.

## rh-docs (MCP server for Red Hat Documentation)

Red Hat's hosted MCP server for docs.redhat.com
(`https://docs-mcp.api.redhat.com/mcp`, GA 2026-10, Red Hat SSO). Built
by the Docs Engineering team, separately from okp-mcp — a different
backend, so the two can disagree. Optional: when it is not connected,
okp-mcp carries documentation alone and the absence is a Gap only when a
post-snapshot doc would have mattered.

**It is registered under one of two names** — JANUS's short `rh-docs`, or
`Red-Hat-documentation`, the name in the Docs team's own `mcp.json`
snippets. Both are granted; use whichever appears in your tool list.

**When to ask it**: for procedures, release notes, deprecation/lifecycle
status and any documentation published after okp-mcp's snapshot cutoff,
run `redhat_docs_search` (English, product + version in the query) and
open the relevant hit with `redhat_docs_fetch`. Where rh-docs and okp-mcp
disagree on a doc, the live rh-docs page wins and the disagreement is
noted.

- **`redhat_docs_search`**: English-only query; returns up to **5** hits,
  each with title, URL, `lastModifiedDate` and a long abstract (often the
  first several KB of the chapter — five hits run to tens of KB, so keep
  queries targeted). Zero hits = `error_code` 1001; backend failure = 1002.
  Hits are chapter-level `/html/<guide>/<chapter>` URLs and **mix
  versions**: a 4.20 query observed returning 4.13 / 4.14 chapters (measured
  2026-11-02). Check the version in the title / URL of every hit.
- **`redhat_docs_fetch`**: takes a docs.redhat.com URL and returns metadata
  (product, version, page_type) plus Markdown. Pass `query` to get only the
  best-matching section (BM25) instead of the whole page — on an
  `/html-single/<guide>/index` URL this returns exactly one section, which
  is the efficient way to read a large guide. A `#fragment` in the URL also
  targets a section. It returns **no section/anchor list**.
- **Strengths**: live (pages modified days ago are searchable); full
  procedure text, not okp-style snippets; the abstract alone often answers
  triage.
- **Weaknesses**: docs.redhat.com only — no KCS solutions/articles, CVE
  pages or errata; no anchors; fetch can lag search (2001 on newer pages).
- **Basis**: an rh-docs search abstract is a snippet → REASONED; a
  `redhat_docs_fetch` read that backs the claim → VERIFIED.
- Ref format: the docs.redhat.com URL as returned, tagged `(rh-docs)`;
  record `lastModifiedDate` when currency matters to the finding.

## Failure patterns (symptom → wrong move → correct move)

- `redhat_docs_fetch` returns `error_code` 2001 on a URL that
  `redhat_docs_search` itself returned → concluding the page does not
  exist → the fetch corpus lags the search index (reported for AAP 2.6+
  pages); fall back to okp-mcp `get_document` for the same page, and if
  neither opens it the finding stays REASONED on the search abstract.
- `redhat_docs_fetch` on a multi-page guide's `/html/<guide>/index`
  returns only the title page and abstract → reading that as "the guide
  has nothing on it" → fetch the chapter URL the search hit carried, or
  the `/html-single/<guide>/index` form with a `query`.
- An errata ID is found via okp-mcp or Slack → relying only on the search
  snippet or discussion summary → call `get_errata_by_id` (rh-security-mcp)
  or `rh_get_errata` to get the authoritative details (affected products,
  CVE list, severity); the snippet may be incomplete or stale.
- A CVE or advisory is missing from okp-mcp → recording "no fix released"
  or a corpus gap → check rh-security-mcp first: measured 2026-11-11, a CVE
  published that day was searchable there, while two RHEL 9 openssh RHSAs
  from 2026-09 / 2026-10 returned "Document not found" from okp-mcp. A
  negative stands only when rh-security-mcp also has nothing.
- A CVE's affected-products list shows the case's product → concluding
  the product is vulnerable → read the `state` field: `Not affected`,
  `Fixed`, `Will not fix` and `Fix deferred` are distinct conclusions,
  and one product can list several packages in different states
  (CVE-2024-6387: RHEL 9 `Fixed`, OCP 4 `ose-rhel-coreos-8`
  `Will not fix`). Quote the state with the package it belongs to.
