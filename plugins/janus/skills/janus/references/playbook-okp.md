<!-- Part of the janus skill. The single source of truth for okp-mcp mechanics: the doc-search stage reads it (its brief names this file) and the okp-doc-search skill points here instead of carrying a copy. -->

# okp-mcp playbook — Red Hat knowledge research via search_portal / get_document

Read before the first okp-mcp call. This file encodes what actually works:
how to phrase queries, how to construct `get_document` doc_ids, how to
turn a URL into findable content, and the failure patterns measured
against the live corpus. The doc-search stage's own rules (Basis
semantics, Ref + public URL, Gaps vs negatives) still apply on top.

## Principles

1. **okp-mcp first for anything Red Hat.** For RHEL / Fedora / CentOS /
   OpenShift questions — system administration, security, CVEs, packages,
   kernel, containers — check `search_portal` before answering from memory.
2. **Titles and descriptions outrank body snippets.** Weigh each hit's
   title and Description above the passages. Before concluding anything
   from a passage, return to the document title and confirm your
   interpretation still matches what the document is actually about —
   passages read without the title's context are a common source of wrong
   conclusions.
3. **Retrieved facts beat recall.** Prefer what the tools return over what
   you remember; cite the source with its URL, e.g.
   `[Failed login doesn't replicate across IPA servers](https://access.redhat.com/solutions/3500801)`.
4. **The corpus is an offline snapshot — but do not assume it is stale.**
   How far behind it runs depends on when it was last rebuilt; observed
   2026-07-30, it carried errata and solutions from within the preceding
   two weeks. Establish the cutoff from the `Issued` / `Updated` dates on
   your own hits rather than pre-emptively excusing a miss. Past that
   cutoff, treat "no match" as a corpus gap, not proof of absence, and say
   so explicitly.
5. **For documentation past the cutoff, ask the live server.** When the
   MCP server for Red Hat Documentation (`rh-docs`:
   `redhat_docs_search` / `redhat_docs_fetch`) is connected, it searches
   docs.redhat.com live — use it for recent release notes, deprecations
   and procedures okp-mcp's snapshot predates. It covers documentation
   only (no KCS, CVE or errata) and returns no section anchors, so okp-mcp
   stays the path for those. The rh-docs mechanics live in
   `references/playbook-rh-security.md`; for CVE / errata the live check
   is rh-security-mcp, in the same file.

## Strengths and weaknesses (measured)

- **CVE discovery**: excellent — querying a CVE ID (e.g. `CVE-2024-6387`)
  returns CVE details + related solution articles + errata references in
  one shot. This is okp-mcp's strongest use case.
- **Natural-language / exploratory search**: good — full-sentence queries
  with product name + version find documentation, solutions, and articles
  across types.
- **Errata ID exact search: unreliable** — querying a bare errata ID
  (e.g. `RHSA-2024:9315`) often returns unrelated results (e.g. JBoss
  articles for a kernel RHSA): okp-mcp's BM25 search is unreliable for
  bare IDs, and its snapshot may predate the record. To find an errata by
  ID, add product context (e.g. `RHSA-2024:4312 openssh security update
  RHEL 9`), or skip search and use the exact-ID rh-security-mcp tool (or
  `rh_get_errata`) directly.
- **Official documentation (docs.redhat.com)**: searchable — results with
  `Type: Documentation` come from the official product guides. Content is
  fragmentary (search snippets), not full pages.

## search_portal best practices

- Search with **specific, complete question phrasing**, not bare keywords.
- Use up to **3 query variations** per angle when one phrasing misses.
- Include the **product name and version number in every query**.

Observed hit rates by query pattern:

| Pattern | Success rate |
|---|---|
| version + technical terms + command name | ~95% |
| up to 3 query variations | ~95% |
| version + URL-anchor keywords | ~90% |
| chapter number / section title | ~80% |
| a whole URL pasted as the query | 0% |
| bare solution number (e.g. "7115923") | often misses |

## get_document mechanics

`doc_id` is a **Solr internal path**. A full `access.redhat.com` URL is
accepted — the domain is stripped — but only if the remaining path is
already the exact doc_id, so URLs are not a shortcut around the rules below.

| Type | doc_id format | Example |
|---|---|---|
| solutions | `/solutions/{number}/index.html` | `/solutions/6509691/index.html` |
| articles | `/articles/{number}/index.html` | `/articles/3009361/index.html` |
| documentation | `/documentation/en-us/{product}/{version}/html-single/{guide}/index/index.html` | `/documentation/en-us/openshift_container_platform/4.20/html-single/release_notes/index/index.html` |
| errata | `/errata/{RHSA-YYYY:NNNNN}/` | `/errata/RHSA-2026:34927/` |
| CVE | `/security/cve/{CVE-ID}/` | `/security/cve/CVE-2024-1086/` |

Universal rule — **take the path of the result URL exactly as returned, and
append `/index.html` only if it does not already end in `/`**:

- solutions / articles / documentation URLs have no trailing slash → append
  `/index.html`. Without it: "Document not found".
- errata and CVE URLs already end in `/` → **leave them alone. Appending
  `/index.html` to an erratum breaks it** ("Document not found"); so does
  dropping the trailing slash. (CVE happens to tolerate both forms; errata
  does not, so follow the rule rather than relying on that.)

Converting a docs.redhat.com URL to a doc_id:

```
https://docs.redhat.com/en/documentation/openshift_container_platform/4.20/html/hosted_control_planes/deploying-hosted-control-planes-in-a-disconnected-environment

  drop the domain
  /en/   → /en-us/
  /html/ → /html-single/
  replace the page-specific slug with index
  append /index.html

→ /documentation/en-us/openshift_container_platform/4.20/html-single/hosted_control_planes/index/index.html
```

Converting a search_portal result URL (to drill into a hit): take the path
part of the returned `access.redhat.com/...` URL and apply the trailing-slash
rule above.

Constraints:

- `query` **controls what the response contains**, and both modes are useful:
  - **With `query`** — returns matching passages plus a `Sections` block.
  - **Without `query`** — returns **only the `Sections` block**: every
    heading anchor in the document, as `#anchor-id — Heading Title`. Use
    this when you already have the content and just need an anchor for
    precise linking. Solutions, articles, errata and CVE pages return no
    sections (expected — they are single-topic pages).
- **A query that shares no terms with the document returns "Document not
  found".** `/errata/RHSA-2026:34927/` + "Which CVEs are fixed?" → "Document
  not found"; the same doc_id + "kernel" → full content. Retrieval is
  lexical, so query with words the document actually contains (product,
  package, command, section title), not with your paraphrase of the question.
- Output is capped: max ~10,000 chars, up to 3 relevant passages ×
  1,000 chars. You never get the full document.
- **The query selects which passages return.** Phrase it as the specific
  thing you want to know; re-query with different phrasings to pull
  different sections of the same document.
- **Anchors come from the Solr index's `heading_h1`/`heading_h2` fields** —
  they are the actual HTML ids on the page, not derived slugs. Never invent
  an anchor without consulting the `Sections` block first.
- Not every solution is indexed — get_document can fail on a valid,
  existing article.
- **Passages keep HTML entities undecoded** — `192.0.2.1&#x2F;24`,
  `nmcli&gt;`, `&#x27;LAN&#x27;` (measured 2026-11-11). Decode them
  (`&#x2F;` → `/`, `&gt;` → `>`, `&lt;` → `<`, `&#x27;` → `'`,
  `&quot;` → `"`, `&amp;` → `&`) before presenting or recording a
  command; a reader who pastes the raw form gets a broken command. Leave
  a verbatim quote undecoded only when it is quoted as okp-mcp output,
  not as a command.

### "Document not found" is ambiguous — work the causes in order

One message covers four different failures. Before concluding a document is
unindexed:

1. **Suffix form** — check the trailing-slash rule for that document type,
   and try the other form (`…/` ↔ `…/index.html`).
2. **Missing query** — pass one.
3. **Non-matching query** — retry with literal vocabulary from the search_portal
   snippet for that hit.
4. Only then treat it as **not in the corpus**, and fall back to search_portal.

## Section anchors for documentation links

When a finding references a Red Hat documentation page (docs.redhat.com /
html-single), call `get_document` with the URL and **no `query`
parameter** — this returns a `Sections` block listing all heading anchors
in the document (`#anchor-id — Heading Title`). Pick the anchor whose
title best matches the finding's topic and append it to the URL in the
Ref field as `#anchor-id`. This makes the final report link directly to
the relevant section, not just the top of a 300-section page.
`search_portal` returns anchor-free URLs. Skip this for solutions,
articles, errata, and CVE pages (they have no sections). rh-docs returns
no anchors: a page found through rh-docs takes its anchor from okp-mcp's
Sections block too, or is cited as the anchor-free chapter URL rh-docs
returned.

## Working from a URL

**`access.redhat.com/solutions/NNNN`:**

1. Try `get_document` with `/solutions/NNNN/index.html` first — searching
   the bare solution number in search_portal often misses.
2. If not indexed: fetch the URL with WebFetch (if available) to get the
   title and summary, then search_portal with those keywords to recover
   the content. Without WebFetch, extract keywords from the URL slug and
   title.

**`access.redhat.com/errata/RHSA-YYYY:NNNNN` and
`access.redhat.com/security/cve/CVE-YYYY-NNNN`:** go straight to
get_document with the trailing slash and **no** `/index.html`. Errata are
indexed by advisory ID, but searching that ID in search_portal misses the
way bare solution numbers do — get_document is the reliable path.

**`docs.redhat.com`:** returns **403 Forbidden** to direct web fetches —
always go through get_document / search_portal (or rh-docs when connected).

**URL anchors are the best keyword source.** For
`.../index#connected-to-disconnected-config-registry`:

```
Step 1: expand the anchor into words
  → "connected to disconnected" + "config registry"
Step 2: add version and product
  → "OpenShift 4.20 connected to disconnected config registry"
Step 3: add concrete technical terms
  → + "additionalTrustedCA", "ImageDigestMirrorSet", "oc patch image.config"
Step 4: run up to 3 variations
  1. "OpenShift 4.20 connected to disconnected config registry"
  2. "OpenShift 4.20 configuring cluster mirror registry additionalTrustedCA"
  3. "OpenShift 4.20 oc patch image.config additionalTrustedCA configmap"
```

## Mapping a whole guide

1. **Table of contents**: query the guide title + version
   (e.g. "Disconnected environments OpenShift Container Platform 4.20")
   → chapter list and section numbers.
2. **Per chapter**: query the chapter title
   (e.g. "OpenShift 4.20 Chapter 2 Converting connected cluster disconnected").
3. **Procedure detail**: query concrete commands / YAML field names
   (e.g. "OpenShift 4.20 oc patch image.config.openshift.io cluster")
   → actual command and YAML examples.

## Failure patterns (symptom → wrong move → correct move)

- No hits on a recent topic → recording a Negative Result → check the
  `Issued` / `Updated` dates on hits you *did* get to locate the snapshot
  cutoff; past it, record a **corpus gap** (a negative beyond the cutoff is
  unprovable here), before it, the negative stands.
- `get_document` returns "Document not found" → concluding the document is
  not indexed → that one message covers four causes; work them in order
  (suffix form, missing query, non-matching query, then genuinely absent).
  Errata and CVE doc_ids in particular take a trailing slash and **no**
  `/index.html`.
- No okp-mcp hit on a recent **documentation** topic (release notes, a
  new procedure, a deprecation) → recording a corpus gap → query rh-docs
  first; it is live. For CVE / errata the live check is rh-security-mcp.
  The corpus-gap call stands only for KCS solutions and articles, which
  neither live server covers, or when the live server is not connected.
- You have an errata advisory ID or a recent CVE ID and search it in
  okp-mcp → search returns unrelated results → skip search and use the
  exact-ID rh-security-mcp tool (or `rh_get_errata`) directly.
- An okp-mcp `get_document` passage carries a command or path → copying
  it into findings as-is → decode the HTML entities first (see
  Constraints above).

## Reporting

- Cite every finding with its CVE / RHSA / KB ID or document title, with URL.
- Be precise about version applicability — a RHEL 8 / OCP 4.16 article does
  not automatically apply to 9 / 4.20.
- Report negative results explicitly: "searched X across N reformulations,
  nothing matched" is a finding, not a failure.
