<!-- Part of the janus skill. SKILL.md and the reading stages say when to read this file. -->

# Source capture — structure-first reading and source-checked quotes

Read when a `janus source-capture:` note first appears after one of your
MCP calls (on Antigravity: the first document read of the run), or when
`quotecheck.py` FAILs on your findings file.

## What the hook does

`hooks/source-capture.py` (PostToolUse on MCP calls) writes the result
of a document-reading tool verbatim to

    cases/<id>/audit/source-<NNN>-<server>-<tool>.md

and seals it into `chain.jsonl`. The model never writes these files —
that is the point: a copy a model typed is exactly as trustworthy as the
quote it is meant to check. Line 1 is an HTML comment header (server,
tool, arguments, capture time, sha256); the document starts on line 2.
JSON results are flattened to markdown: a short field becomes
`- **path**: value`, a long or multi-line text field becomes a
`### path` heading followed by the text exactly as returned.

Captured tools: okp-mcp `get_document` / `search_portal`, mimcp `search`,
rhkcs `get_kcs`, rh-docs `redhat_docs_fetch`, rh-security / rh-api
CVE and errata reads, mslearn `microsoft_docs_fetch`, AWS
`read_documentation` / `read_sections`, Jira `getJiraIssue`, GitHub
`issue_read` / `pull_request_read` / `get_file_contents` / `get_commit`,
kernel-lore `lore_message` / `lore_thread` / `lore_patch` /
`lore_patch_diff`, casket `read_file` / `diff_file`. Never captured: live
cluster reads, Slack, AWS support cases, drgn sessions, results over
2 MB. An identical result is not captured twice; the note names the
existing file.

The hook finds the case through `cases/.active-case`, which
`pipeline.py init` and `brief` write and `handoff` removes. No pointer
(a session outside the pipeline), a pointer older than 24 h, or a closed
case → no capture and no note. Capturing fails open: a claim without a
capture keeps its Ref as before.

**Antigravity**: the hook captures but cannot announce it (the host's
PostToolUse output contract is unverified), so there is never a note.
After a document read, Glob `cases/<id>/audit/source-*.md` — the newest
file whose header names your server and tool is the capture — and build
its outline yourself with `outline.py` (below). No such file → no
capture.

## Reading: outline first, then the section

For a long result the note carries an outline from `outline.py`:

    0003  L120-L188  ~2100t  ## Updating a cluster with removed APIs
    0004  L141-L170  ~900t     ### Providing the administrator acknowledgment

Pick the node from the titles, then `Read` the capture with
`offset=<start>` and `limit=<end-start+1>`. Do not re-read the whole
capture to find a sentence — the outline exists so you don't have to.
For a capture you want to re-map later:

    python3 <skill-dir>/scripts/outline.py cases/<id>/audit/source-<NNN>-….md

Titles are only the document's own headings: a section about "Known
issues" may hold the answer to a question about upgrades. Judge
relevance from the question, not from string overlap with it.

## Quoting

A claim that rests on a captured document carries one or more verbatim
quotes in its finding, inside the Detail or right after it:

```markdown
### F1: Admin acknowledgment required before 4.19
- **Confidence**: HIGH
- **Basis**: VERIFIED (KCS 7112216 fetched with get_document)
- **Detail**: …
  > The cluster-version operator blocks the update until an
  > administrator acknowledges the removed APIs.
  > — audit/source-004-okp-mcp-get_document.md#L141-L146
- **Ref**: KCS 7112216 — https://access.redhat.com/articles/7112216
```

- Quote only from a capture that exists. No capture → no source quote.
- Copy the text from the capture, not from memory of the tool result.
  Whitespace and line breaks may differ; HTML entities may be decoded
  (`&amp;` → `&`); every other character must match.
- The `#L<a>-L<b>` range must contain the whole quote. A quote found
  only elsewhere FAILs with the line it was found at — fix the range.
- The Ref keeps its usual format (KCS ID, URL, `owner/repo#N`, …); the
  capture is the checkable copy, the Ref is what a human opens.
- A quote is evidence of what the source *says*, not of what is true —
  Basis rules are unchanged.

Run before SendMessage, and fix every FAIL:

    python3 <skill-dir>/scripts/quotecheck.py cases/<id>/findings/<stage>.md

`pipeline.py freeze` runs the same check over every findings file and
refuses to freeze on a FAIL, so a skipped self-check comes back to you
as a relaunch.

## Fail direction

| Situation | Result |
|---|---|
| Quote not in the cited capture | FAIL |
| Quote in the capture, outside the cited range | FAIL (names the line) |
| Range past the end of the capture | FAIL |
| Attribution to a capture that does not exist | FAIL (fabricated citation) |
| A finding with no source quote | silent — quotes are optional |
| A tool result that was not captured | not checked, never passed |
| Line numbers | counted on `\n` only, as `Read` shows them (quotecheck, linkcheck and outline.py share the rule) |
