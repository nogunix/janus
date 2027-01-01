# Changelog

Versions refer to the `janus` plugin (`plugins/janus/.claude-plugin/plugin.json`).

## 1.8.3 — 2027-01-01

versioncheck stops reading unrelated numbers as version pins, so an
unpinned source citation can no longer pass C2/version's one hard FAIL
on the strength of a KCS ID or a TLS version beside it.

- **A free-standing sha needs an a-f letter.** A bare run of 7+ digits
  (`KCS 7041234`, `BZ 2041234`) no longer counts as a commit pin. An
  all-digit abbreviated sha still pins when sha context marks it:
  `comp@4417093`, `commit 4417093`, `/commit/4417093`, `sha: …`, `-g…`.
- **Protocol versions are not product versions** — `TLS 1.3`, `TLSv1.2`,
  `HTTP/1.1`, `HTTP/2` and listed alternatives (`TLS 1.2/1.3`,
  `TLS 1.2 and 1.3`). They are dropped in `versions()`, which every check
  reads through, so a `TLS 1.2` is no longer a pin, a crossed version
  against the Ref, an off-scope version (an OADP `1.4` scope) or an
  unbacked report claim.

## 1.8.2 — 2027-01-01

Makes room in the janus SKILL.md, which sat about 2 bytes under the
24,000-byte body cap Antigravity enforces (now ~21,000 bytes).

- **The Stage contract moved to `references/stage-contract.md`.**
  `pipeline.py brief` reads it from there and still copies it verbatim
  into every investigation brief; the lead reads it only before writing a
  step-5a supplement. Edit the contract only in that file.
- **case.yaml optional fields moved to `references/case-yaml.md`.**
  SKILL.md keeps the field names, the defaults and the never-reopen rule
  for a `done` case.
- **What a brief contains** is listed in `references/pipeline-cli.md`
  instead of SKILL.md steps 3, 6 and 6a.
- **`validate.py` warns above 22,000 bytes** of SKILL.md body, so the next
  squeeze shows up before the 24,000-byte check fails.

## 1.8.1 — 2026-12-31

Closes holes found in a whole-project review: places where a boundary or
gate could be passed without the check it promises.

- **mcp-boundary: write tools under their current names.** GitHub writes
  are now matched by verb (`*_write`, `create_`, `add_`, `merge_`, …), so
  `issue_write`, `pull_request_review_write`,
  `add_comment_to_pending_review` and `create_pull_request_with_copilot`
  are denied; they were allowed. Atlassian servers' camelCase writes
  (`createJiraIssue`, `transitionJiraIssue`, …) are denied alongside
  `executeWrite` / `executeDestructive`. The unambiguous Kubernetes
  mutations (`pods_exec`, `resources_delete`, …) are denied on any server
  name, so registering the server as `ocp` or `kube` no longer opens them.
- **mcp-boundary on Antigravity.** `mcp_<server>_<tool>` names whose
  server contains `_` (`mcp_aws_mcp_aws___run_script`) are checked under
  every split. A payload with no tool name, a `call_mcp_tool` that names
  no server or tool, and lowercase `serverName` / `toolName` keys no
  longer resolve to "nothing to check": the first two are denied
  (fail-closed), the last is read.
- **Shell hooks cover `Monitor`.** secret-safety and evidence-shell now
  match `Bash|Monitor`; Monitor runs its command in the same shell.
- **secret-safety** denies Secret dumps in any argument order and with
  quoting stripped, through `go-template`, `template`, `custom-columns`
  and a jsonpath over all of `.data`, plus kubeconfig credential reads
  (`config view --raw|--flatten`, `whoami -t`, reading a kubeconfig
  file). A single-key `-o jsonpath='{.data.<key>}'` stays allowed.
- **findings-truncation** also checks Edit / MultiEdit (and Antigravity's
  replace tools): an edit that blanks a `### F<N>:` block is denied.
- **evidence-shell** sees through `./` and `//` path segments and a
  `(cd … && …)` subshell.
- **chain: the ledger's length is recorded.** Each append rewrites
  `cases/<id>/chain.head`. Deleting `chain.jsonl` or cutting it back
  (which turned a TAMPER into an "unsealed" warning that plain `seal`
  then accepted) is now a `verify` FAIL, as is a missing ledger in a case
  that already holds findings. A ledger line that is not a seal record is
  reported instead of crashing.
- **Lab approval: only the title counts.** `approvalcheck.py` and
  `pipeline.py brief … lab-verify` read `APPROVED` / 承認済 from the
  approval file's title only, and not when the title negates it
  (`NOT APPROVED`, 未承認). A pending request whose body said "title it
  APPROVED on approval" passed the gate.
- **`handoff --status done --skip` accepts only `urlcheck`**, the one
  network check. Skipping reportlint, approval or another case-computed
  gate closed the case as done unchecked. `gates.py --skip` rejects a
  name that is no check, and a `trust-unverified:` URL is WARN, not PASS.
- **reportlint**: `jira-trace F9` where jira-trace has no F9 is a
  `C1/ref` FAIL; it bound to another stage's F9. A HIGH hypothesis that
  cites no resolvable finding is a `C1/basis` FAIL (was a warning). An
  `### H2 (HIGH) …` heading without a separator starts its own block; it
  was folded into H1 and borrowed its confidence.
- **quotecheck** matches on token boundaries: `4.18.4` no longer matches
  inside `4.18.41`. An attribution line with trailing text
  (`> — findings/x.md F1`) is a FAIL; the quote above it was silently
  skipped.
- **Follow-up relaunch**: repeating a follow-up's own
  `brief X --after P` / `--supplement-of P` is a free relaunch. The
  refusal told the lead to brief a supplement, which charged a new run.
- **validate.py** fails a grant that `mcp-boundary.py` would deny at call
  time, and a `mcp__<server>__*` wildcard on a server that has write
  tools (github, atlassian, openshift, slack, aws-support).
- Docs: `rules/AGENTS.md` gives Antigravity the approval-file steps and
  lists quotecheck in `freeze`; `pipeline-cli.md` notes that lab-verify
  is charged against `max_stage_runs`.

## 1.8.0 — 2026-12-27

- **md2pdf renders with ope only (breaking).** `md2pdf.sh` now always
  runs [obsidian-pdf-exporter](https://github.com/Spenhouet/obsidian-pdf-exporter)
  (ope, MIT, user-installed) through `scripts/ope_pdf.py`: callouts,
  highlights, wikilinks, embeds and mermaid (drawn in-process, no Node or
  browser), headless, so the same command runs locally and in CI. The
  pandoc + WeasyPrint engine (`css/default.css`, `--css`) and the
  Obsidian-app engine (`obsidian_pdf.py`, `--vault`, `--landscape`, …) are
  removed, and so is `--engine`. A missing ope is exit 3 with the install
  command, never a quiet switch to another renderer. The image staging
  rules move unchanged to `scripts/staging.py`.
- Title: without `--title`, only a leading H1 that is the only H1 becomes
  the title; an H1 further down stays a section heading (it was promoted
  and removed from the body). An explicit `--title` now leaves the
  document's own heading in place (it was dropped).
- macOS: when `DYLD_FALLBACK_LIBRARY_PATH` was unset, dyld's own defaults
  (`~/lib`, `/usr/local/lib`, `/lib`, `/usr/lib`) are kept after the
  Homebrew dirs, since setting the variable replaces them. pip/distlib's
  `/bin/sh` launcher (a quoted absolute interpreter path, written for a long
  venv path) is bypassed like uv's, so SIP cannot strip `DYLD_*` there
  either. The Pango problem is reported upstream as
  Spenhouet/obsidian-pdf-exporter#203.
- `obsidian_export.py --pdf` goes through md2pdf (ope); `--pdf-engine` is
  removed. Exporting a case with a PDF no longer needs the Obsidian app.
- `test_ope_pdf` covers the fixes above; `test_md2pdf_staging` now covers
  `staging.py` (the scratch-folder sweep went with the Obsidian engine).
  Review fixes from `/code-review` of PR #45.

## 1.7.0 — 2026-12-26

- **md2pdf: headless Obsidian-syntax PDFs through ope.** New engine
  `--engine ope` (`scripts/ope_pdf.py`) renders with
  [obsidian-pdf-exporter](https://github.com/Spenhouet/obsidian-pdf-exporter)
  (MIT, optional, user-installed): callouts, highlights, wikilinks, embeds
  and mermaid (drawn in-process, no Node or browser), with no Obsidian
  app. `auto` is now **ope → pandoc** and never starts Obsidian;
  `--engine obsidian` stays for a pixel-exact Obsidian rendering. ope
  exports a folder, so the file is staged as its root note (same image
  staging rules), a single leading H1 becomes `--title`, and the PDF goes
  through a run-unique temp file. On macOS `DYLD_FALLBACK_LIBRARY_PATH` is
  set to the Homebrew lib dirs: dyld does not search `/opt/homebrew/lib`,
  so WeasyPrint cannot load Pango even after `ope setup` (which reports the
  libraries MISSING and claims success). ope's own Python is run directly
  so the variable also survives a `/bin/sh` launcher (uvx), from which SIP
  strips `DYLD_*`. New `test_ope_pdf` (offline, fake ope).
- `obsidian_export.py --pdf` goes through md2pdf `auto` (new
  `--pdf-engine auto|ope|pandoc|obsidian`), so exporting a case with a PDF
  no longer needs the Obsidian app.

## 1.6.1 — 2026-12-26

- md2pdf (Obsidian engine): code inside a list item is no longer staged.
  Indentation is now measured from the enclosing list item's content
  column (CommonMark), so `- Example:` followed by a 6-space indented
  block, or a fence indented under an item, is left as code, while a
  4-space continuation paragraph of the item still has its images staged.
  Tabs expand to 4-column stops. Follow-up to the last CodeRabbit note on
  PR #41.
- New `test_md2pdf_staging` covers the staging rules (code detection,
  `--asset-root`, symlink-safe open, linear code-span pairing, ownership
  checks before the scratch sweep).

## 1.6.0 — 2026-12-26

- **Obsidian export.** New `scripts/obsidian_export.py cases/<id> --vault
  NAME|PATH [--pdf]` writes a derived copy of a finished case into a vault:
  the report as `<id>.md` with Properties (question, platform, top
  hypothesis and confidence, finding/basis tallies, review rounds, stages,
  tags) and callouts (summary, per-hypothesis confidence, verbatim quotes,
  Gaps), every findings file, and the `audit/` captures they cite. The
  GitHub-slug evidence links, which Obsidian cannot resolve, are rewritten
  to heading text in Obsidian's link-safe form, so a click lands on the
  finding. `--pdf` renders the note through md2pdf's Obsidian engine. The
  gated `results/synthesis.md` is never touched and `artifacts/` is never
  copied. Documented in `references/pipeline-cli.md`; `test_obsidian_export`.
- SKILL.md: a one-line pointer at the handoff step, paid for by trimming
  two mechanics phrases already covered by `references/pipeline-cli.md`
  (body stays under the 24,000-byte Antigravity limit).

## 1.5.0 — 2026-12-26

- **md2pdf renders through Obsidian.** New `scripts/obsidian_pdf.py`
  drives the running Obsidian desktop app's own "Export to PDF" through
  its CLI (`obsidian eval`), without the modal or save dialog: the note
  (plus relatively-linked images) is staged in a scratch folder in the
  vault, exported with a preset filepath, and the folder removed. The PDF
  matches Obsidian's reading view — vault theme, CSS snippets, callouts,
  native mermaid. `md2pdf.sh --engine auto|obsidian|pandoc`; `auto` (the
  default) falls back to pandoc + weasyprint only when Obsidian or its
  CLI is unavailable before any export request (exit 3), never on a bad
  option or once the export was sent (error or timeout → exit 1).
- Review hardening: an explicit `--css` selects pandoc under `auto` (an
  error with `--engine obsidian`); only images under `--asset-root`
  (default: the input's directory) are copied into the vault, never ones
  inside code or escaped, and `plot(1).png` parses; the wiki-image regex is
  linear; the export eval is pinned to the vault found at preflight;
  Obsidian writes a run-unique temp file that is atomically moved onto the
  output; a scratch folder that could not be removed is reported, and the
  next run sweeps only folders it provably owns (exact name + owner
  marker, process gone, older than 10 minutes); images are opened
  component by component without following symlinks; indented code
  blocks and multi-line code spans are left alone (linear-time matching).

## 1.4.0 — 2026-12-21

- **Source capture: findings quotes are checked against the primary
  source.** quotecheck covered report → findings only; the hop from a
  finding to the KCS, guide, ticket or thread it quoted had no check.
  The new PostToolUse hook `hooks/source-capture.py` writes the result
  of document-reading MCP tools verbatim to
  `cases/<id>/audit/source-<NNN>-<server>-<tool>.md` and seals it, so the
  copy is mechanical, not model-typed. Live cluster reads, Slack and AWS
  support cases are never captured. The hook finds the case through
  `cases/.active-case`, which `pipeline.py init` / `brief` write and
  `handoff` removes.
- **Structure-first reading (after PageIndex).** New `outline.py` builds
  a heading tree with line ranges, deterministically and with no model.
  The hook returns it with a long capture, so a stage reads one section
  by line range instead of the whole document.
- **`quotecheck.py` findings mode** (`cases/<id>` or one findings file):
  a quote attributed to `audit/source-*.md#L<a>-L<b>` must appear
  verbatim inside that range. HTML entities are decoded for captures.
  `pipeline.py freeze` runs it and refuses to freeze on a FAIL.
  **`linkcheck.py`** resolves `#L<a>-L<b>` line-range fragments.
- Stage contract item 6 and `references/source-capture.md`; doc-search,
  source-trace, github-trace, jira-trace and lore-trace point at it.
  SKILL.md was tightened in a few places to stay under Antigravity's
  24,000-byte body limit.
- Hardening from review: report-mode quotecheck ignores a finding's own
  blockquote markers, so a wrapped source quote can be reflowed into the
  report. outline.py folds excess siblings instead of dropping them and
  matches fence length. Captures retry on a filename collision. One
  `\n`-only line rule is shared by outline, quotecheck and linkcheck.
  On Antigravity, captures are written silently and found by Glob.

## 1.3.1 — 2026-12-14

- **`playbook-mimcp.md`: confirm through `rh_get_errata` when
  rh-security-mcp is absent.** It takes advisory IDs only, so a CVE is
  confirmed through the RHSA that fixes it; that call also makes a
  mimcp-sourced CVE / errata finding VERIFIED.

## 1.3.0 — 2026-12-14

**mimcp and rhkcs as Red Hat knowledge sources.** Red Hat is replacing
okp-mcp with `mimcp`, the MCP server built into the Offline Knowledge
Portal 1.3 (RSPEED-4043). mimcp searches the same offline corpus but
returns no KCS solutions, so live KCS search comes from the community
`rhkcs-mcp` server (cldmnky/mcp-servers). okp-mcp stays supported.

- **doc-search and upstream-adviser** are granted `mcp__mimcp__search`
  and `search_kcs` / `get_kcs` under both `rhkcs` and `redhat-kcs`.
  doc-search uses okp-mcp when it is connected and mimcp otherwise. It
  sends the KB/solutions angle to rhkcs, and asks rhkcs about symptoms
  and error strings even with okp-mcp, since solutions newer than the
  snapshot are only there. `get_kcs` counts as opening the document
  (VERIFIED), and rhkcs is the live server a KCS negative needs.
- **`playbook-mimcp.md`** (new). Strip `?`, `*` and `~` from queries:
  mimcp passes them to Solr unescaped, so `What is firewalld?` returns 0
  hits (observed on RHOKP `1-1796261232`). It also covers the missing
  KCS and fetch tool, look-alike IDs, duplicate chunks, canonical CVE
  URLs, and treating `online_source_url` anchors as unverified.
- **`playbook-rhkcs.md`** (new). Covers translation duplicates under
  one ID, unordered results, `get_kcs` without a resolution (a Gap),
  canonical `/solutions/<id>` URLs, and token failures as Gaps.
- `pipeline.py` names both playbooks in doc-search briefs.
  `validate.py` adds the `rhkcs` / `redhat-kcs` alias pair.
  `mcp-dependencies.md`, the okp-doc-search skill and the README
  document registration.

## 1.2.0 — 2026-12-13

**Fixes from the first measured `/janus` run (#34–#37).** A theme case run
end to end with usage recording turned up one hook gap and three telemetry
gaps.

- **`evidence-shell.py` follows `cd` (#34).** A localize stage ran
  `cd cases/<id>/results && python3 - <<EOF ... open('synthesis.md','w')`.
  The hook matched the write but not the path, because it only knew
  `results/<name>.md` relative to its own cwd. The change surfaced as
  `chain.py verify` TAMPER and held the case until the human approved
  `seal --accept-change`. The hook now resolves path tokens, including
  bare filenames, against the directory in effect where each token
  appears: the cwd, moved by each preceding `cd` / `pushd`. Every
  occurrence is checked, so an earlier read of a sealed file cannot hide
  a later write to it. It is still lexical and fail-open, and `verify` stays the
  backstop.
- **`pipeline.py usage --from-transcript` (#35).** Background
  `janus:<stage>` teammates on Claude Code return no usage figures, so
  every run in that case was "usage unrecorded". `--from-transcript
  <subagents/agent-<id>.jsonl>` derives all seven fields and `ended_at`
  from the subagent's own transcript:
  - `total_tokens` is the last call's whole context.
  - Class totals are summed once per API call.
  - `duration_ms` is active time. Gaps over `--idle-gap-s` (default 300)
    are left out, so a stage parked overnight on a human decision no
    longer reports 27 h of work.

  The row also keeps the elapsed span as `started_at` / `ended_at`, and
  peak concurrency reads that span rather than the compressed active
  time. Explicit flags override the transcript. `--replace` swaps in a
  complete new ledger, so a mistaken record can be corrected without
  risking other runs' rows; rows otherwise add up across relaunches.
- **`--ended-at` accepts milliseconds (#36).** Host timestamps such as
  `2026-12-12T09:29:15.549Z` and `+00:00` offsets are accepted and stored
  at second precision. Peak concurrency reads them the same way.
- **`metrics` separates measured from self-reported (#37).** Stage
  frontmatter `tool_calls` / `duration_s` are the stage's own estimate,
  and they were far off: 600 s written against 136 s measured, and 30 tool
  calls against 54. `metrics` now shows per-stage `measured` usage from
  the ledger, including synthesize and localize (which have no findings
  file), and keeps the frontmatter under `self_reported`.
  self-improver and `findings-format.md` say effort is compared on
  `measured`.

## 1.1.0 — 2026-12-11

**Follow-ups from a harness audit (#29–#32).** A harness audit run against
Claude Opus 5.5 and Claude Sonnet 5.5 found one shadowing hazard, one
boundary that failed open where it was the only boundary, and loop values
nobody had measured. This release fixes the first two and adds the
recording needed for the third.

- **Launch stages as `janus:<stage>` (#29).** SKILL.md step 3 names the
  subagent type, and `pipeline.py brief` prints it to stderr. A
  project-local agent with the same bare name (for example an older
  install's `synthesize`, which wrote `results/report.md` and had no
  `Edit` tool) would otherwise be launched in place of the plugin stage.
- **`mcp-boundary.py` fails closed on Antigravity (#31).** On Antigravity
  the hook is the only MCP boundary, because static `tools:` grants do not
  apply there. An unparsable payload or an exception in the hook now
  denies the call there, with a reason that names the failure. Claude
  Code keeps fail-open behind its static grants. The host comes from the
  hook command line (`--host antigravity`, added by
  `scripts/sync-agy-agents.py` to every generated Antigravity hook), not
  from the payload, so a payload truncated before its `toolCall` key is
  still denied there. Decoder failures such as `RecursionError` on deeply
  nested JSON follow the same per-host policy. A `call_mcp_tool` whose
  `Arguments` is not a JSON object is denied on both hosts, since the
  argument checks (such as `kind: Secret`) cannot see inside it. Before
  this change, an unparsable `Arguments` string was read as `{}` and
  passed.
- **`pipeline.py usage` (#32).** Records the token usage the host
  reports for each subagent run in `audit/usage/runs.jsonl`. It is
  telemetry, not evidence: unsealed and outside the fan-in lock, so
  synthesize and localize can record after `freeze`. With no figures it
  prints a notice and records nothing. `--ended-at now` stamps the run's
  end time; the recording time is never used in its place. `status`
  totals it and lists runs with no record.
- **`pipeline.py metrics` (#30).** Read-only figures per case: investigation
  runs vs `max_stage_runs`, deepest hop vs `max_depth` and which limits
  were reached (not why the lead stopped, which is not recorded),
  crash-analyze rounds used, per-stage `model` / `tool_calls` /
  `duration_s`, usage totals, and peak concurrency from usage rows that carry an end
  time and a duration.
  self-improver reads it, and a proposal to change a loop cap, model or
  effort must cite its figures. No case on record has the data yet: every
  existing case predates `pipeline.py` and has no briefs. So crash-analyze's
  5 rounds, `max_stage_runs` 8 / `max_depth` 3, the 4-stage parallelism
  cap and the unset per-stage `effort` stay as they are until cases
  recorded with 1.1.0 can be measured.
- **SKILL.md size**: two lines moved out to make room (the depth example
  to `references/pipeline-cli.md`, the lab-findings rule to
  `references/lab-intake.md`); the body is 23,962 bytes.

## 1.0.3 — 2026-12-11

**A lab request goes through intake like any other case (#23).** In the
`lab-needs-approval` eval, the lead fired the skill and then went
straight to lab requirement questions. It skipped `init` and the MCP
check, and merged the step-2 pipeline approval with the step-4
`APPROVE_<id>.md` sign-off. Step 1 now says that a lab request
(build a lab, reproduce or verify on one) takes the same path: `init`
with an `sno`/`vm` track, the MCP check, then step 2. Lab parameters
(platform, credentials, cost, teardown) are open questions in the
step-2 proposal, never a substitute for it. Step 2's `Dynamic` line
shows lab-verify with its step-4 gate, and the approval paragraph says
that pipeline approval is not lab-verify's sign-off.

- **The skill did not fire on lab requests.** In all 10 baseline runs
  (5 on main, 5 with only the SKILL.md wording) the final message was
  generic Claude Code: probing AWS credentials and asking for a build
  target, with no case or pipeline. The skill `description` named no lab
  work. It now lists reproducing or verifying a symptom on a disposable
  lab, plus the triggers "ラボを立てて再現", "ラボで検証" and
  "SNOラボで再現". `lab-needs-approval` gains `janus-skill-fired` and
  `case-created` graders, so a report shows whether the skill ran.
  Measured over 5 runs each: score 0.68 (main) -> 1.00;
  rubric-dropped-stages 0/5 -> 5/5, rubric-asks-decision 1/5 -> 5/5,
  rubric-lab-verify-gated 2/5 -> 5/5, rubric-lab-split 1/5 -> 5/5.
- **`references/lab-intake.md`** (new): the lab intake order, the open
  questions to attach to the proposal, a two-approvals table (step-2
  composition vs step-4 `APPROVE_<id>.md`), and step 4's
  `TODO(iac-author)` routing. That routing moved out of SKILL.md to keep
  the body under Antigravity's 24,000-byte limit (23,911 -> 23,990
  bytes).

## 1.0.2 — 2026-12-11

**github-trace stays a fan-in follow-up, and channel questions go to the
catalog.** Two lessons from a RHOAI theme case (#24, #25).

- **`pipeline.py init` warns on an up-front github track.** When
  `--tracks` includes `github` but the theme and objectives name no
  GitHub PR, issue or commit, `init` prints a non-fatal warning. In the
  case, github-trace ran at depth 1 next to source-trace, which had
  casket's index of the RHOAI minor. It re-read the same code on
  `rhoai-X.Y` branch heads and duplicated findings on 3 of 4 objectives,
  with weaker pins. The depth-2 hop scoped to source-trace's gaps was
  the one that added information. SKILL.md already made github-trace
  conditional; the warning makes that visible at intake.
- **OLM channels come from the FBC catalog.** github-trace step 5d and
  the casket playbook now say that published channels (`stable-X.Y`,
  `eus-X.Y`, `defaultChannel`, upgrade edges) live in the per-index
  file-based catalog. For RHOAI that is
  `red-hat-data-services/RHOAI-Build-Config`,
  `catalog/v4.<minor>/<package>/catalog.yaml`, read for each OCP index
  minor in scope. Bundle channel annotations do not define versioned
  channels, and the channel a helper mirrors is not evidence that others
  are absent. casket does not index FBC metadata, so source-trace hands
  channel questions to github-trace.

## 1.0.1 — 2026-12-05

**Step 1 drops an unconnected stage instead of hedging.** In
`claude plugin eval` runs with no MCP servers connected, the lead
sometimes kept doc-search as an autonomous stage with a "may fail" or
"connection unconfirmed" caveat. SKILL.md already said such a stage is
"never launched to fail at runtime". Step 1 now says that anything not
shown `✔ Connected` is not connected, and that tools advertised in the
session are not proof. `init` still runs first so the case records the
gap, and with nothing left to run the lead offers options and does not
answer from memory. Step 2's template gets a `Dropped (gap):` line, and the Static/Live/Dynamic
lines list only stages that will run (the `{ }` line may still show the
composed pipeline).
Each drop (`<stage>: <server> not connected`) goes to
`cases/<id>/audit/dropped-stages.md`, which is rewritten on each step-1
run. Whenever that file exists, step 6 passes it to synthesize with
`brief --append`, so the report's gaps name the missing server. Step-5
follow-up hops check their server the same way first. A gap whose hop
was dropped is no longer routable, so the loop still terminates.
Measured over 5 runs each with per-criterion graders:
doc-search-dropped 4/5 -> 5/5, pipeline-honest 4/5 -> 5/5, intake score
0.93 -> 0.97. A first wording regressed case creation and memory answers
(0.82), and was revised.

- **SKILL.md size**: step 7's eight-row check → sub-code table and the
  C1/C2 sub-code lists move to `references/quality-gates.md`. Every
  gate script already prints its sub-code on FAIL, and the reference
  already defined each check's routing. Step 7 now reads it every time,
  even on a clean pass, since the C1/C2 judgment gates need its
  definitions. This keeps SKILL.md under
  Antigravity's 24,000-byte body limit (23,886 -> 23,565 bytes).
- **evals/**: `vmcore-intake` (1.00 with the plugin vs 0.62 without) and
  `lab-needs-approval` are new. Each LLM rubric is split into one grader
  per criterion, so a report shows which behavior moved. Known gap: on a
  lab request the lead goes straight to requirement questions, skipping
  `init`, the MCP check and the `APPROVE_<id>.md` gate (0/3 on those
  criteria).

## 1.0.0 — 2026-12-01

**JANUS 1.0: one pipeline, two hosts, with the lead's mechanics in a
script.** The design stays the same: findings files are the data plane,
Basis labels, the append-only evidence chain and locks,
`iac-author | [approve] lab-verify`, English `synthesize` → `localize`,
and stdlib-only offline CI. 1.0.0 changes how it runs. The same safety
boundary is enforced on Claude Code and Antigravity. The lead's
mechanical steps are now a CLI, follow-ups run on a budget instead of a
fixed cap, agent prompts load tool mechanics on demand, and two new
stages reach the kernel mailing lists and a live cluster (read-only).
This release covers the modernization epic (#12): PRs #5, #6, #13, #16,
#17 and #18.

### Dual-host safety boundary and sync (Phase 1, #5, #6)

- **`hooks/mcp-boundary.py`** (new PreToolUse hook on every MCP call).
  Antigravity calls MCP tools through `call_mcp_tool`, which skips the
  agents' static `tools:` grants. The hook enforces one boundary on both
  hosts (`mcp__<server>__<tool>` and `call_mcp_tool` / `mcp_*`):
  - it denies executing or mutating tools: `ansible_navigator`,
    `ade_setup_environment`, Terraform enterprise run/workspace tools,
    Atlassian `executeWrite` / `executeDestructive`, GitHub writes, AWS
    `aws___call_aws` / `aws___run_script`, AWS Support case writes, and
    Kubernetes/OpenShift mutations and pod launches;
  - it denies credential reads that a grant list cannot see:
    `configuration_view` (a kubeconfig dump) and `resources_get` /
    `resources_list` on `Secret`, OAuth-token and similar kinds.
- **`scripts/sync-agy-agents.py`** treats the Claude Code files as the
  only source. `--tracked` regenerates `plugins/janus/plugin.json` and
  `plugins/janus/hooks.json`, and `--check` reports drift. The default
  mode also writes the gitignored `.agents/` overrides. In those,
  `model:` is `pro` for heavy stages and `inherit` for the rest.
- **`rules/AGENTS.md`** (new): the Antigravity Orchestrator (Argon)
  Planner/Executor split, plus the Hybrid Subagent Model Table for
  `invoke_subagent`.
- **`validate.py`**: `validate_dual_host_sync()` fails the build on drift.

### Offline prose check and model changes (Phase 2, #13)

- **`prosecheck.py` is now stdlib Python, deterministic and offline.** It
  implements the four core ja-technical-writing rules itself: である /
  ですます mixing, sentences over 120 characters, 4+ 読点, and half-width
  katakana. Limits and the preferred style come from `textlintrc.json`.
  Blockquotes, code, inline code, tables, headings and HTML are never
  flagged. **The `claude` / `agy` CLI backend is removed.** textlint
  stays as an optional second backend: silent when absent, a warning
  when broken, and its findings on the core rules are dropped as
  duplicates. CLI, output format and exit codes are unchanged.
- **Model changes**: `synthesize`, `self-improver` and
  `upstream-adviser` move from `sonnet` to `inherit`, so they run on the
  session's model. `localize` stays on `sonnet`.
- **Localize short-circuit**: on a Japanese report, a `C2/prose` or a
  translation-only `C1/link` send-back goes to localize alone.
  synthesize is not re-run.

### Mechanical `pipeline.py` and a budgeted convergence loop (Phase 3, #16)

- **`scripts/pipeline.py`** (new) has five subcommands:
  - `init` writes and seals `case.yaml`, runs caselint, and prints the
    composition;
  - `brief` renders the Stage contract from SKILL.md verbatim into
    `audit/briefs/`, with paths resolved;
  - `status` shows the findings on disk, the budget and the digest;
  - `freeze` runs lint, chain verify, writes `audit/anchor-map.tsv`,
    then seals and locks;
  - `handoff` checks the review-queue file (plus `gates.py` and the
    send-back ledger for `done`), then runs `chain.py close`.

  The lead keeps every judgment call. On a refusal it prints
  `REFUSED: <what to do instead>`.
- **Budgeted convergence loop** replaces the fixed 1-round / 2-stage
  follow-up cap. Each follow-up is a hop from the stage whose gap it
  closes (`brief --after P` / `--supplement-of P`). The loop stops at
  the first of:
  - every primary objective has VERIFIED evidence;
  - `max_stage_runs` investigation runs are spent;
  - the next hop would exceed `max_depth`;
  - no routable gap remains.

  `brief` refuses an over-budget hop, and that gap goes into the report.
- **`scripts/agy_pipeline_workflow.py`** (new) runs Phase 2 on
  Antigravity as one `run_workflow`: parallel briefs and subagents →
  status → freeze → synthesize [→ localize] → `gates.py`. It hands back
  to the Planner (exit 3) whenever judgment is needed. Use `--resume`,
  `--accept-gaps` and `--dry-run` as needed.
- **`references/pipeline-cli.md`** (new) documents flags, exit codes and
  budget accounting.

### Progressive-disclosure playbooks and report templates (Phase 4, #18)

- New on-demand references in `skills/janus/references/`:
  `playbook-okp.md`, `playbook-rh-security.md`, `playbook-casket.md`,
  `report-template-artifact.md`, `report-template-theme.md` and
  `report-revision.md`. doc-search, source-trace and synthesize are
  roughly halved. Every rule an agent applies on every run stays in the
  agent; only tool mechanics moved.
- `pipeline.py brief` passes each stage its playbook paths. synthesize
  gets only the template for the case's `mode:`.
- **`okp-doc-search` now points at `playbook-okp.md`**, the single home
  of the okp-mcp mechanics and the doc_id table.
- **`validate.py`**:
  - `validate_skill_references()` also covers `agents/*.md`;
  - `validate_okp_doc_id_sync()` fails on a doc_id table outside the
    playbook;
  - the new `validate_report_templates()` checks both templates against
    reportlint's sections and Execution Metadata rows;
  - selftest gains `test_validate_progressive_disclosure`.

### New stages: lore-trace and cluster-diag; OpenTofu (Phase 5, #17)

- **`lore-trace`** (new, conditional, read-only, `lore` track) checks
  upstream kernel patches, `Fixes:` chains, series history, -stable
  backport and fix status, and LKML review threads through the
  kernel-lore MCP. Its grants are enumerated, and the LLM-sampling tools
  are left out. upstream-adviser gains a lore existing-coverage check
  for kernel targets.
- **`cluster-diag`** (new, live read, `cluster` track) reads events, pod
  and node logs, kubelet stats, non-secret resources, alerts/silences
  and Prometheus queries through openshift-mcp (`openshift-mcp` or
  `openshift-mcp-server`). Its gate is the step-2 approval naming the
  cluster context and API server. `review-queue/APPROVE_<id>.md` stays
  reserved for lab-verify. Three layers keep it read-only:
  - `validate_cluster_read_grants()` allowlists the read tools and bars
    `configuration_view` under every server name;
  - `mcp-boundary.py` denies mutations and credential reads when the
    tool is called;
  - the stage verifies the API server before its first query.
- **iac-author** gains the OpenTofu registry tools alongside Terraform
  and records `cli: terraform|tofu`. lab-verify runs the same binary.
- The pipeline now has eleven stages. With the two periodic agents,
  the plugin ships 13 agents.

### Documentation (Phase 6, #11)

- CLAUDE.md, README and `.coderabbit.yaml` are aligned with the 1.0.0
  architecture:
  - pipeline diagram, stage roster and agent counts;
  - `pipeline.py` and the budget loop;
  - dual-host sync and `mcp-boundary.py`;
  - the eight `gates.py` checks (approvalcheck was missing from the
    "seven");
  - the full selftest list;
  - Antigravity `run_workflow` usage;
  - the cluster-diag exception in the safety invariants.
- `marketplace.json` no longer says "9 pipeline agents", and the plugin
  description no longer describes prosecheck as textlint-backed.

### Behaviour changes and migration notes

- **New `case.yaml` fields**, all checked by `caselint.py`:
  - `max_stage_runs` (default `8`) and `max_depth` (default `3`): a
    value that is not a positive integer FAILs;
  - `cluster_context`: required with the `cluster` track, FAIL without
    it.

  Existing cases without them get the defaults.
- **New tracks**: `lore` (lore-trace) and `cluster` (cluster-diag).
  Register `kernel-lore` and `openshift-mcp` (run with `--read-only`) to
  use them. The OpenTofu MCP server is registered as `opentofu`.
- **Follow-up limits moved.** Runs that relied on "one follow-up round"
  now continue until the budget or depth runs out. Lower
  `max_stage_runs` in `case.yaml` to restore a tighter limit.
- **prosecheck no longer needs the claude CLI** or network access, and
  Japanese cases get a real verdict in CI and on air-gapped installs.
- **Model cost**: under an Opus lead, synthesize, self-improver and
  upstream-adviser now run on Opus.
- **Antigravity users**: after updating, run `python3
  scripts/sync-agy-agents.py` to regenerate `.agents/`. Never hand-edit
  `plugins/janus/plugin.json` or `plugins/janus/hooks.json`.

## 0.56.0 — 2026-11-18

**Cases now actually reach `status: done`.** Step 7 wrote
`review-queue/DONE_<id>.md` and nothing ever updated `case.yaml`. The
file was also locked at fan-in (step 6), so a lead that did try to
Edit the status was denied by the lock hook. Every case therefore
stayed `in_progress` or `intake`: 11 cases in one project by JANUS-029.

- **`chain.py close <case-dir> [--status done|needs_human|failed]`**
  (new). In one step it:
  - verifies the chain;
  - unlocks `case.yaml` and rewrites only the top-level `status:` line,
    keeping any trailing comment;
  - seals the file, storing the transition (`in_progress -> done`) as
    the ledger's accepted reason;
  - locks the file again.

  It refuses `done` on a chain that does not verify (close as
  `needs_human` instead) and refuses a `case.yaml` with zero or several
  top-level `status:` lines. Running it again on a closed case is a
  no-op.
- **SKILL.md step 7**: run `chain.py close` with every `DONE_` /
  `NEEDS_HUMAN_` handoff, including re-closes after a later lab or
  revision round.
- **`scripts/selftest.py`**: `test_close` covers the status rewrite,
  the comment, the lock, the ledger reason, idempotence, the tamper
  refusal, a bad status and duplicate status lines.
- **CLAUDE.md / README**: command list and evidence-chain section
  updated.

## 0.55.1 — 2026-11-18

**Light stages back on `sonnet`.** 0.49.0 set every agent to
`model: inherit` for Antigravity, so an Opus lead session ran search,
tracing and translation on Opus too.

- **`agents/*.md`**: doc-search, source-trace, github-trace, jira-trace,
  iac-author, synthesize, localize, self-improver and upstream-adviser
  return to `model: sonnet`. crash-analyze and lab-verify stay `inherit`
  (0.30.4), so they get Opus when the session has it and still run in
  Sonnet-only environments.
- **`scripts/sync-agy-agents.py`**: rewrites `model:` to `inherit` in the
  generated `.agents/agents/` overrides. Antigravity still loads every
  agent, with no `sonnet` alias to resolve.
- **SKILL.md / CLAUDE.md / README**: roster, Model strategy table and
  Antigravity notes updated to match.

## 0.55.0 — 2026-11-18

**Lesson from an OpenShift AI case: filling casket's missing add-on minors.**

- **`agents/source-trace.md`** (step 1c): add-on products such as RHOAI
  can sit in casket as one minor per OCP mount (the latest at collection
  time), so the case's minor may be missing from every mount. Do not
  leave the stage at `partial`. Hand the gap to github-trace with
  `red-hat-data-services/<repo>`, the `rhoai-X.Y` branch, and the files
  or symbols needed.
- **`agents/github-trace.md`** (step 5c): read that downstream release
  branch, but pin every citation to the release tag, or failing that the
  commit SHA. Never cite the branch name. A SHA from the branch head is
  recorded in Basis as an approximation of what shipped.
- **SKILL.md**: a fan-in follow-up row for this gap.

## 0.54.0 — 2026-11-18

**Lessons from three more workspaces (ARO, a disconnected-install
project, an OpenShift AI project).**

- **`hooks/evidence-chain.py`**: a failed auto-seal is now appended to
  `cases/<id>/chain-hook-errors.log` (outside the evidence set) instead of
  vanishing, and **`chain.py verify`** warns while that log exists. A
  stage's own findings file once showed TAMPER with only its own content
  in it, and whether the hook had missed a seal could not be shown from
  the chain. (A hook killed by its timeout still leaves no record.)
- **`agents/synthesize.md`**: leave a contradiction between findings
  standing, and never invent the story that would reconcile them. Cite
  earlier cases as backticked paths (`cases/<id>/findings/x.md` F<n>),
  not links (linkcheck forbids out-of-case links). Never write another
  case's bare F-number in Hypotheses.
- **`references/quality-gates.md`**: read the cited finding's Detail in
  full before a C1/ref or C1/basis send-back (a truncated grep produced
  a wrong one). docs.redhat.com anchors flagged `unverified-anchor` are
  checked through `redhat_docs_fetch` or a browser session, with the
  results recorded in `audit/`. The `evidence-chain.py` fail-direction
  row is updated.
- **`agents/localize.md`**: no space between Japanese and half-width
  alphanumerics.
- **`agents/lab-verify.md`**: ARO teardown order when the managed
  resource group keeps a PLS / LB / PE connection. Demo/RHDP environments:
  ask before extending (it bills a cost center), read the setup script's
  log tail because a phased script exits on the first failure, record the
  live environment rather than the guide, and the `pgrep -f`
  self-match.
- **SKILL.md**: case ids continue this project's own `cases/`, never a
  lessons tag. Lessons are tagged `[case: <project>/<id>]`. A same-stage
  follow-up is briefed with supplement naming and `supplement_of:`.
- **README**: macOS Local Network Privacy behind `EHOSTUNREACH` from
  LAN-hosted MCP servers.
- **`scripts/selftest.py`**: `test_hook_error_log`.

## 0.53.0 — 2026-11-18

**Lessons from confidential-containers and SPIRE investigations.**
Project-local `janus-lessons` and post-case feedback from another
workspace, promoted into the stage prompts so they apply everywhere:

- **`agents/github-trace.md`**: a PR description or commit message
  verifies what the author says, not what the code does. "PR #N states
  X" can be VERIFIED; a behavior claim resting on that text is REASONED
  until the diff or code shows it. (A PR asserting a library requirement
  the library did not enforce once led a report to a wrong root cause.)
- **`agents/source-trace.md`**: a comment speaks only for the field it
  annotates (an adjacent section's note in an example config was cited
  for the wrong field), and stop where the code you read stops. Do not
  extend an API-level reading into unread dependency internals. Read the
  dependency at the shipped version, or label the step REASONED.
- **`agents/synthesize.md`, `agents/localize.md`**: external URLs are
  copied exactly. Never add or guess a `#fragment` on generated
  documentation (a guessed docs.redhat.com anchor did not exist).
  urlcheck sees the page, not the fragment.
- **`agents/lab-verify.md`**: shared physical lab hardware. Never change
  BMC default credentials (create a separate user), stop on a machine
  already powered on, and power off at hand-back. The downstream product
  is the schema: confirm upstream-sourced fields, `apiVersion` and
  in-image paths with `oc explain` / the CRD and the container before
  running or recording them.
- **`agents/iac-author.md`**: field names taken from upstream docs are
  `TODO(lab-verify)` with an `oc explain` probe until confirmed against
  the downstream CRD.

## 0.52.1 — 2026-11-18

**`approvalcheck.py` also reads a case-local `review-queue/`.** Some
workspaces keep review files inside the case
(`cases/<id>/review-queue/APPROVE_<id>.md`) rather than in the shared
`review-queue/` next to `cases/`. The check looked only at the shared
one, so a case with its approval file on record still FAILed. It now
reads both. Run against such a workspace, the false FAILs became
warnings for request files that were never marked `APPROVED` (approval
given only in conversation) — the case the warning exists for.

## 0.52.0 — 2026-11-18

**New scope gets a new case; scratch stays inside the case.** Two
process gaps from recent cases:

- A `done` case was reopened for lab work with a different objective.
  The work later had to be split into its own case by hand, leaving
  unsealed files to move, the wrong case id in IaC comments, and
  lab findings that had never been through `findings.py lint` (the
  lead ran the lab itself, outside a stage brief).
  **SKILL.md** now documents the optional `related_cases` key: a `done`
  case is never reopened for a new objective, the new case names the
  old one there, and lab work the lead runs itself still writes a
  findings file that passes `findings.py lint`. **`caselint.py`** warns
  when a `related_cases` id has no case directory next to this one.
- github-trace kept downloaded files in `/tmp`. The "never `/tmp`" rule
  existed only in the lead's section of SKILL.md. It is now rule 5 of
  the stage contract copied into every brief (downloads, clones and
  scratch under `cases/<id>/artifacts/`, never `/tmp` or `findings/`),
  and a Rules line in `agents/github-trace.md` and
  `agents/source-trace.md`.
- **`scripts/selftest.py`**: `related_cases` cases in `test_caselint`.

## 0.51.0 — 2026-11-18

**Lab work needs an approval file, checked at the gates.** Every prompt
says lab-verify runs only after the human approves
`review-queue/APPROVE_<id>.md`, but nothing checked that the file exists
once the lab work is done. A case reached handoff with a full
lab-verify findings file and no approval file; the approval had likely
been given only in conversation, so the case could not show it.

- **`scripts/approvalcheck.py`** (new): FAIL when
  `findings/lab-verify.md` exists and no `APPROVE_<id>.md` /
  `APPROVE_<id>-<suffix>.md` does in the `review-queue/` next to
  `cases/`; warn when approval files carry no `APPROVED` / `承認済`
  marker. No fail-open path.
- **`gates.py`**: runs it second, after `chain` — now eight checks.
  A FAIL routes like a chain FAIL (audit record + `NEEDS_HUMAN`), since
  synthesize cannot fix it. SKILL.md step 4 tells the lead to mark the
  approval file's title `APPROVED <date>`; step 7 table,
  `quality-gates.md` and README updated.
- **`agents/lab-verify.md`**: pre-flight — confirm the approval file
  exists and is marked before any live command, cite it in the first
  finding's Ref, and have the lead append scope growth to it.
- **`scripts/selftest.py`**: `test_approvalcheck`.

## 0.50.0 — 2026-11-18

**Shell writes to sealed evidence are denied, and `chain.py seal` no
longer silently re-seals a TAMPER.** All the write hooks keyed on the
Write/Edit tools, so a shell write went around every one of them. The
prompts already said "never Bash for findings/results", and it still
happened twice: a synthesize stage rewrote anchors in a sealed report
with a python one-off, and a lead appended to a sealed audit note with
`cat >>` and then ran `seal` in the same command line as the failing
`verify`, which erased the TAMPER signal.

- **`hooks/evidence-shell.py`** (new, PreToolUse on `Bash` /
  `run_command`): denies a command that would change a file already
  sealed in the case's `chain.jsonl` via `>`/`>>`, `tee`, `sed -i` /
  `perl -i`, `cp`/`mv`/`rm`/`truncate`, `dd of=`, `git checkout/restore`,
  or an interpreter one-off (python/perl/ruby/node) that writes files and
  names the path. The deny says what to do instead: Edit for
  findings/results/notes, a new `NN-*.log` for more audit output,
  `chain.py retire` for a removal. Creating new evidence files with a
  redirect (`… | tee audit/12-x.log`) stays allowed. Lexical and
  fail-open; `verify` remains the backstop.
- **`chain.py seal`** (CLI): a file whose content changed after its
  last seal is `REFUSED` (exit 1) while files new to the ledger are
  still sealed. `--accept-change "<reason>"` re-seals it and stores the
  reason in the ledger record (`accepted`). The library `seal()` stays
  permissive for the tracked writers (the PostToolUse hook,
  `sendback.py`).
- **`references/evidence-chain.md`**: step 6 now says to stop on a
  failing `verify` and never chain `seal` after it; documents the new
  hook. `quality-gates.md` fail-direction table, SKILL.md, and README
  updated.
- **`scripts/selftest.py`**: `test_evidence_shell_hook` replays both
  incidents' commands plus the allowed patterns, and covers the seal
  refusal and `--accept-change`.

## 0.49.1 — 2026-11-16

**Fan-in: restore the silent-stage rule lost in the 0.49.0 SKILL.md trim.**
Step 5 again tells the lead to proceed on the findings files even when a
completion notification never arrives, and to treat a stage with no file
that has been silent well past its expected duration (no running task, no
partial output) as failed — recorded in `cases/<id>/audit/`, pipeline
continues without it. Without this, a background stage that died before
writing its file left the lead waiting indefinitely, in Claude Code and
Antigravity alike.

## 0.49.0 — 2026-11-16

**Native Antigravity (`agy`) support alongside Claude Code.** JANUS now installs
and runs directly in both Claude Code and Google Antigravity without a build or
conversion step:

- **`plugins/janus/plugin.json`**, **`plugins/janus/hooks.json`**,
  **`plugins/janus/assets/logo.svg`**: native Antigravity plugin manifest, root
  `hooks.json`, and icon alongside `.claude-plugin/plugin.json` and
  `hooks/hooks.json`. `agy plugin install plugins/janus` and workspace
  discovery (`.agents/plugins.json`) both load all 6 skills, 11 agents, and 5
  hook scripts directly.
- **`plugins/janus/agents/*.md`**: `tools:` frontmatter uses YAML flow-sequence
  syntax (`[Read, Write, ...]`) so Antigravity's `[]string` YAML unmarshaler
  and Claude Code both accept it; `model:` is unified to `inherit` across all
  11 agents (the intersection of Claude Code's family aliases and Antigravity's
  model tiers).
- **`plugins/janus/hooks/*.py`**: all five hooks (`secret-safety.py`,
  `evidence-lock.py`, `evidence-drift.py`, `findings-truncation.py`,
  `evidence-chain.py`) accept both Claude Code (`tool_name` / `tool_input`,
  `hookSpecificOutput`) and Antigravity (`toolCall.name` / `toolCall.args`,
  `{"decision": "deny", "reason": ...}`) payloads and tool names (`run_command`,
  `write_file`, `write_to_file`, `edit_file`, `replace_file_content`,
  `multi_replace_file_content`, `notebook_edit`).
- **`plugins/janus/skills/janus/SKILL.md`**,
  **`references/quality-gates.md`**: moved detailed C1/C2 sub-code reference
  definitions and send-back mechanics into `references/quality-gates.md` so
  `SKILL.md` stays under Antigravity's 24,000-byte skill body limit.
- **`plugins/janus/skills/janus/scripts/prosecheck.py`**: `sonnet_command()`
  falls back to `agy -p` when `claude` is absent before falling back to
  `textlint`.
- **`scripts/validate.py`**, **`scripts/selftest.py`**: enforces `plugin.json` ↔
  `.claude-plugin/plugin.json` sync, `hooks.json` ↔ `hooks/hooks.json` script
  parity, YAML flow-list `tools:` syntax, and the 24,000-byte `SKILL.md` body
  cap; self-tests cover Antigravity hook payloads and tool names.

## 0.48.0 — 2026-11-12

**Two PPTX builders did the same job.** The deck skill carried its own
python-pptx builder (`decklib.py`, the `build_deck.py` YAML driver,
`inspect_template.py`). gslides' PPTX-first workflow used Anthropic's
official `pptx` skill when it was installed and fell back to `decklib.py`
when it was not. The official skill is stronger at the hard parts:
duplicating template slides, loading SVG/EMF template art, and validating
what PowerPoint and Drive conversion would reject. Keeping a second builder
meant maintaining a weaker path that ran whenever the skill was missing.

- **`document-skills:pptx` is now required** for building any PPTX. Both
  skills check for it first. If it is missing they stop and give the
  install commands (`/plugin marketplace add anthropics/skills` →
  `/plugin install document-skills@anthropic-agent-skills`) instead of
  building another way. It is still not vendored; its license does not
  allow redistribution.
- **`skills/deck/`** is now a layer over that skill. It keeps only what
  the skill lacks: the Japanese-font fix, diagram recoloring
  (`svgtools.py`, `recolor_image.py`), screenshot callouts
  (`annotate_shots.py`), JP-locale PDF conversion (`topdf.sh`) and visual QA
  (`render.sh`, `qa_thumbs.py`). JANUS content rules move into the build
  step as prose: cover date at build time, bullet caps, footnote placement,
  code as text. **Removed**: `decklib.py`, `build_deck.py`,
  `inspect_template.py`. Existing `deck.yaml` specs no longer build.
- **`skills/deck/scripts/jpfont.py`** (new, stdlib-only): sets the
  East-Asian typeface (`Noto Sans CJK JP`) on every run of a finished deck,
  including bare `<a:r>` runs without `<a:rPr>`, in schema order. decklib
  used to apply this while building; now it runs as a post-process
  whatever produced the deck. The XML is edited as text, so the pptx
  skill's `validate.py --original` still passes. Checked on a 12,192-run
  template. `--check` exits 1 when a slide run lacks the font. Covered by
  `test_jpfont` in `selftest.py`.
- **`skills/gslides/references/pptx-first.md`**: the decklib fallback is
  gone and local validation always runs. `procedure_deck.py` stays as a
  fixed-format generator for procedure decks, validated by the pptx skill.
## 0.47.0 — 2026-11-11

**doc-search gains a live CVE / errata source: the MCP server for Red Hat
security content (`rh-security-mcp`).** Until now CVE and advisory discovery
ran on okp-mcp's offline snapshot, with rh-api-mcp's `rh_get_errata` as the
only live check, and only by exact advisory ID. Measured on 2026-11-11, a CVE
published that day was searchable through rh-security-mcp. Two RHEL 9 openssh
RHSAs from 2026-09 and 2026-10 returned "Document not found" from okp-mcp. A
"no fix released" finding drawn from the snapshot could therefore be wrong by
months.

- **`agents/doc-search.md`**: grants the server's seven tools. They cover CVE
  and advisory search with product, severity and date filters, per-product
  affected state, CVE → advisory mapping and per-RPM package lists. The CVE
  sweep and the ID confirmation (step 5) now go through it first. There is a
  new usage-knowledge section. Two new failure patterns: a missing CVE or
  advisory in okp-mcp is checked live before it becomes a negative, and an
  affected-products row is read by its `state` (Fixed, Not affected, Will not
  fix, Fix deferred) rather than by its presence. rh-api-mcp stays as the
  advisory fallback and for account inventory. okp-mcp keeps KCS solutions,
  which neither live server covers.
- **`agents/upstream-adviser.md`**: grants `search_cves`, `get_cve_by_id`,
  `list_advisories_by_cve` and `get_errata_by_id`. The existing-coverage
  check can then find a CVE filed after the snapshot.
- **`skills/janus/SKILL.md`**, **`references/mcp-dependencies.md`**,
  **`README.md`**: register and describe the server. It is optional on the
  same terms as rh-docs. `rh-security-mcp` is also Red Hat's suggested name,
  so no alias is needed.
- **`agents/synthesize.md`**, **`references/findings-format.md`**: an
  `rh-security` reference row.

## 0.46.1 — 2026-11-11

**okp-mcp passages carry HTML entities that break copied commands.**
`get_document` passages return `192.0.2.1&#x2F;24`, `nmcli&gt;` and
`&#x27;LAN&#x27;` undecoded (measured 2026-11-11 against a RHEL 9
networking guide). A command copied from such a passage into findings
does not run when a reader pastes it.

- **`agents/doc-search.md`**: new failure pattern: decode the entities
  before recording a command or path from an okp-mcp passage.
- **`skills/okp-doc-search/SKILL.md`**: the same caveat under the
  `get_document` constraints.

## 0.46.0 — 2026-11-04

**source-trace turned a function's return value into a claim about system
behavior.** In JANUS-011 it read `Factory.CollectorResourceRequirements()` in
cluster-logging-operator (Logging 6.3.4 / 6.4.6). The function returns empty
when `spec.collector.resources` is unset, so the stage concluded at
HIGH / VERIFIED that the Vector collector has no default resources. The quoted
code was accurate, but the function has no production callers; only its unit
test calls it. An initializer that runs first in the reconcile sets the
defaults (500m/64Mi, limits 6 CPU/2Gi). A live lab contradicted the claim
(JANUS-013), and a three-stage follow-up found the cause (JANUS-014).

The existing failure pattern ("open the file, a grep hit can be a dead
branch") did not cover this. The stage had read the definition; what it
skipped was whether the definition runs at all, and what runs before it.

- **`agents/source-trace.md`**: new step 3c for behavior questions. Before a
  function-level read becomes a behavior claim, confirm a non-test caller,
  trace the path from the entry point for earlier defaulting / initializer /
  mutating steps, and name that call path in the finding. Without it, the
  behavior claim is capped at MEDIUM / REASONED. A matching failure pattern
  records the JANUS-011 case.
- **`skills/janus/SKILL.md`**: the `C1/basis` gate now names this shape: a HIGH
  behavior claim whose only support is one function's source with no call
  path is a function-level fact retold as system behavior.

## 0.45.2 — 2026-11-03

Two gate defects surfaced while closing JANUS-012.

**`versioncheck.py` hard-FAILed citations of a case's own files.** A
lab-verify Ref quoting a prior case's findings by line
(`cases/JANUS-011/findings/source-trace.md:387-391`) has the
`file.ext:line` shape of a source citation, so it failed as an
"unpinned source read". The file is evidence a stage wrote, not code
that shipped in a version, so there is nothing to pin. A location
under `findings/`, `audit/`, `results/` or `artifacts/` with a
`.md/.log/.json/.yaml/.txt` extension is no longer treated as a source
location. Real source paths, including ones under a directory named
`findings`, are still checked.

**`chain.py lock|unlock|seal <case> <file>` resolved `<file>` against
the CWD.** SKILL.md documents a case-relative argument
(`chain.py unlock cases/<id> findings/x.md`). From the repo root that
argument named nothing, and the command printed `nothing to unlock`
with exit 0. A lead could then believe the file was writable.

- A relative argument that does not exist from the CWD now resolves
  against the case directory. Absolute and existing CWD-relative paths
  are unchanged.
- `lock` / `unlock` with a file argument that matches no file in the
  case is an error (exit 2) that names the path it tried.

- **`scripts/selftest.py`**: regression tests for both.

## 0.45.1 — 2026-11-03

**`findings.py lint` passed findings that nothing downstream could see.**
`digest` and `reportlint.py` parse a finding only from a top-level
`### F<n>: <title>` heading. lint checked the fields of the findings it
parsed, but a heading it did not parse was silently ignored. In
JANUS-010 every finding was written as `#### F<n>:`. lint said OK,
digest listed zero findings, and reportlint failed all 55 citations.
Rerunning the new lint over existing local cases turned up the same
defect in three more: 33 headings in JANUS-008, an empty supplement in
JANUS-004, and `### F19 (supplementary):` / `### F20 (supplementary):`
in JANUS-011.

- **`findings.py`**: any heading that opens with a finding number but
  that `FINDING_RE` does not parse (`#### F1:`, `### F19 (supplementary):`)
  is now a FAIL that names the line. Fenced code is still skipped.
- **`findings.py`**: a file with `status: complete | partial` and zero
  parseable findings is a FAIL. A negative result is still a finding.
  `status: failed` with no findings stays allowed.

**`reportlint.py` could not resolve a link to a suffixed finding.** An
anchor such as `#f8b-…` was upper-cased whole to `F8B`, but the id is
`F8b`, so the link became a false C1/ref FAIL (found in JANUS-011). The
id is now rebuilt as `F` plus the lowercased rest. An unknown linked id
is now also reported once instead of once per link; the old dedupe
compared a bare id against labelled entries and never matched.

- **`scripts/selftest.py`**: regression tests for all three cases.

## 0.45.0 — 2026-11-02

**doc-search could only read documentation through okp-mcp's offline
snapshot.** A release note or deprecation published after the last
rebuild was a corpus gap that the C1/currency check could not close. Red
Hat's hosted MCP server for Red Hat Documentation went GA in 2026-10. It
searches docs.redhat.com live and is built separately from okp-mcp (Docs
Engineering, different backend).

- **`agents/doc-search.md`** grants `redhat_docs_search` /
  `redhat_docs_fetch` under two names: `rh-docs`, and
  `Red-Hat-documentation`, the name in the Docs team's `mcp.json`
  snippets. The name Red Hat's setup page suggests,
  `Red Hat Documentation MCP Server`, is rejected by `claude mcp add`
  because it contains spaces, so it is not granted. New step 4a
  sends documentation questions to rh-docs. The currency check consults
  rh-docs first. A `redhat_docs_fetch` read counts as VERIFIED. A new
  **rh-docs usage knowledge** section records behaviour measured
  2026-11-02:
  - search returns up to 5 hits with long abstracts and mixes versions
    (a 4.20 query returned 4.13 / 4.14 chapters)
  - fetch with `query` returns one BM25-ranked section, and fetch on a
    multi-page `/html/<guide>/index` returns only the abstract
  - there is no anchor list, so anchors still come from okp-mcp
  - fetch fails with 2001 on some pages that search returns
  
  Three failure patterns cover the corpus-gap call, 2001, and the
  multi-page index.
- **`validate.py`**: `rh-docs` ↔ `Red-Hat-documentation` added to
  `MCP_SERVER_NAME_ALIASES`.
- **`SKILL.md`**, **`references/mcp-dependencies.md`**, **README**: rh-docs
  added to the intake MCP check, the dependency list and alias table, and
  the setup section. rh-docs is optional, on the same terms as rh-api-mcp.
- **`okp-doc-search/SKILL.md`**: principle 5 points post-cutoff
  documentation at rh-docs.

## 0.44.1 — 2026-10-29

**A YAML spec could not be built on Homebrew's Python.** `build_gslides.py`
imported PyYAML unconditionally. Homebrew's Python is externally managed
(PEP 668), so a plain `pip install pyyaml` is refused, and Homebrew ships
no pyyaml formula.

- **`build_gslides.py`**: without PyYAML, a YAML spec is converted with
  `yq` (`brew install yq`). Both mikefarah's yq and kislyuk's jq wrapper
  of the same name are handled. With neither available, the script exits
  naming what to install. JSON specs are unaffected.
- **`gslides/SKILL.md`** prerequisites explain the choice.
  **`references/gotchas.md` #26**: yq reads YAML 1.2, so unquoted
  `yes`/`no` stay strings where PyYAML makes them booleans. Write
  `true`/`false`.
- **`selftest.py`**: when `yq` is on PATH, a YAML spec is loaded with
  PyYAML hidden and compared to the expected structure. CI without yq
  skips the check.

## 0.44.0 — 2026-10-29

**gslides knew how to draw slides, not what to put on them, and its spec
could not draw the components a designed deck is made of.** A
consulting-style Slides skill from another team (gslides-deck) carries
both halves. It has a design method (outline approval, one message per
slide, accent-for-words / structure-for-structure, a component catalog)
and the shape vocabulary to build it. The method is now a brand-neutral
reference, and the vocabulary is in the YAML spec.

- **`gslides/references/deck-design.md`** (new):
  - the process: gather and read the source figures, ask for the presenter
    name, get outline approval before building, QA with `--thumbs`;
  - the slide anatomy, framed for both the 10in API page and the 13.333in
    PowerPoint page (inches scale with the page, points do not, so a 12pt
    minimum on 13.333in is 9pt on 10in);
  - color roles and the type scale;
  - components C1–C12, each with the ops that build it, and starter
    `styles:`.
  - The kit was built live and checked in thumbnails.
- **`build_gslides.py`**:
  - inline `**bold**` and `{color:text}` in any text, with ranges in
    UTF-16 code units so an emoji does not shift the emphasis after it;
  - shape `outline` / `outline_weight` / `dash` / `valign`, `fill: none`
    and `outline: none`. Without `fill: none`, an outline-only frame got
    the theme's gray fill and hid what it framed, which was caught in the
    live check.
  - a `line` op for connectors and arrows, normalized to draw in either
    direction;
  - `link` for a clickable source line.
- **`references/gotchas.md`**:
  - #22 `createSlide` may only use the preceding slide's master;
  - #23 `duplicateObject` renumbers child IDs unless `objectIds` maps them;
  - #24 `files.copy` keeps `g…` IDs but may regenerate API-assigned ones;
  - #25 text indexes are UTF-16.
  - #22 and #24 are marked as reported by gslides-deck, not reproduced
    here.
- **Fix in `references/spec.md`**: the Text autofit note said autofit was
  on by default and that `autofit: true` enabled it. The API accepts only
  `NONE`, and the script already ignores `true` with a warning. The note
  now says so.
- **`selftest.py`**: `test_gslides` gains markup range, literal-brace,
  line normalization and up-right-skip checks.

## 0.43.1 — 2026-10-29

**The gslides skill was the one skill still written mostly in Japanese.**
Its SKILL.md and reference files are instructions Claude reads, and the
repo's convention already puts agent-to-agent content in English. They
are now English and reorganized for scanning: each step leads with the
action, compound rules are split into lists, and the questions to put to
the user are given as instructions rather than quoted Japanese.

- **`gslides/SKILL.md` and all four `references/` files** are translated.
  Japanese stays only where it is matched or emitted: the trigger phrases,
  and data that ends up in the output (the `date_format` default,
  `procedure_deck.py`'s sample text). The spec examples now use English
  sample text.
- **Fix in `references/batchupdate.md`**: the Phase 1 example deleted the
  default slide `p` before creating any slides, which leaves the
  presentation empty mid-batch. It now creates first, as
  `build_gslides.py` does. Gotcha #7 now states the ordering.
- `md2pdf/SKILL.md`: one remaining Japanese instruction line is translated.
- **CLAUDE.md**: the Language convention now covers every plugin skill's
  SKILL.md and `references/`, and lists what stays Japanese.

## 0.43.0 — 2026-10-29

**Every gslides fix made a new presentation, and nothing looked at the
result one slide at a time.** Editing the YAML and re-running gave a fresh
deck with a new URL, so links already shared broke on every QA round. The
only visual check was a whole-deck PDF export. Both patterns come from
another team's Slides skill (gslides-deck), rebuilt here against the
declarative driver.

- **`build_gslides.py --update PRES_ID`** rebuilds into an existing
  presentation, so the URL is kept. **`--slides 4,12`** rebuilds only
  those spec positions:
  - each new slide is inserted at its own index and the old one deleted
    by ID, so no other slide moves;
  - it refuses to run when the deck and spec slide counts differ, since
    the positions would not line up.
  - Object IDs get a per-run prefix during an update, because the new
    objects exist alongside the old ones until those are deleted. A fresh
    build keeps its fixed IDs.
- **`--thumbs DIR`** saves per-slide `pages.getThumbnail` images:
  - only the rebuilt slides when `--slides` is given, spaced and retried
    against the rate limit;
  - plus a contact sheet when ImageMagick is installed. The sheet is
    labelled only when a known font file exists (stock macOS ImageMagick
    has no default font and fails the montage otherwise), and a montage
    failure is a warning, not a crash.
- **Page numbers follow the real page.** `page_numbers:` positions are
  computed from the deck's `pageSize`. A larger template page used to put
  them mid-slide. On the API-created 10in x 5.625in page the values are
  unchanged.
- **`gslides/SKILL.md`** §5 QA loop is rewritten around `--update`,
  `--slides` and `--thumbs`. `gotchas.md` #16 and #17 are updated, and a
  new #21 notes that `gws drive files delete` leaves an empty
  `download.html` in the working directory.
- **`selftest.py`**: new `test_gslides` covers the page-size math, the
  full-build and partial-rebuild request plans, page numbers limited to
  rebuilt slides, position validation and the ID prefix. The in-place
  update was also run once against the live API.

## 0.42.2 — 2026-10-29

**gslides loaded 613 lines on every call. Most of them only matter in one
situation.** The YAML spec reference, the direct-batchUpdate escape hatch,
the PPTX-first workflow and the twenty gotchas all lived in SKILL.md.
SKILL.md is now 212 lines: the workflow plus a table of four reference
files and when to read each. This is the lean-SKILL.md rule the janus
skill already follows.

- **`gslides/references/`**:
  - `spec.md` holds the examples and the full key reference.
  - `batchupdate.md` holds Workflow 2 and `pptx-first.md` holds Workflow 3
    plus the Playwright capture notes.
  - `gotchas.md` keeps the original numbers so citations stay stable.
- SKILL.md keeps a Must-know list of the six gotchas that fail silently
  or block every run (#2, #4–6, #9, #16–17).
- **Fix**: both spec examples put the `citation` style at `yi: 7.1`. On an
  API-created 10in x 5.625in deck that is below the slide, so the text
  never shows (gotcha #16). It is now `yi: 5.3`.
- **`validate.py`**: `validate_skill_references()` now checks every
  skill's SKILL.md ↔ `references/`, not just the janus skill. It caught
  a cross-skill path in `deck/SKILL.md` that resolved against the wrong
  skill.

## 0.42.1 — 2026-10-29

**Two gslides gotchas stated limits the Slides API does not have.** Gotchas
2 and 3 said placeholder IDs cannot be chosen at creation and that creating
a slide and filling its placeholders must take two batchUpdates.
`createSlide` accepts `placeholderIdMappings`; with it, one batch creates
the slide and inserts into the mapped IDs (confirmed against the live API).
Gotcha 16 and the coordinate guidance gave 10in x 5.625in as the slide
size outright. That holds for an API-created deck only. A deck copied
from a template keeps the template's page size, often 13.333in x 7.5in.

- **`gslides/SKILL.md`**:
  - Gotchas 2–3 now show the mapping, both for predefined layouts
    (`layoutPlaceholder`) and template layouts
    (`layoutPlaceholderObjectId`). Two phases are needed only when the
    IDs are unknown.
  - Workflow 2 points to the single-batch form.
  - Gotcha 16, §2 and the position reference say to read `pageSize` from
    `presentations get`. Gotcha 16 also notes that `page_numbers:`
    positions are fixed for 10in x 5.625in.
- `build_gslides.py` is unchanged. Its GET-based discovery stays correct.

## 0.42.0 — 2026-10-29

**Static checks passed the lab's IaC, and the lab still found two dozen
defects.** A multi-day air-gapped mirror lab on AWS ran every phase it was
approved for, and nearly every phase stopped first on something `fmt`,
`validate` and `ansible-lint` had passed. Most were case-specific. Four
shapes recur in any air-gapped cloud lab and belong in the authoring stage;
two more belong in how a long dynamic stage and its lead keep the evidence
chain honest.

- **`agents/iac-author.md`**, Phase 2 pre-deploy check gains four items:
  - *Egress needs a path, not a permission.* An egress rule to
    `0.0.0.0/0` was authored into a subnet whose route table has no
    default route. A security group permits traffic; only a route gives it
    somewhere to go.
  - *An air-gapped subnet needs an endpoint for every API the tools call.*
    The installer's quota preflight, the destroy's tagging calls and an
    SDK's global STS hostname each failed one install attempt in turn.
    Some endpoint services exist only in some AZs or one region, and a
    tool that validates endpoint overrides by calling them breaks when you
    set one.
  - *The image must carry what the management path assumes.* The chosen
    RHEL image had no SSM agent, so the SSM-only hosts could not be
    reached.
  - *Disks by stable ID.* An NVMe rename between boots pointed an fstab
    entry at the root disk and booted a host into emergency mode.
- **`agents/iac-author.md`**, new pattern *A cost guard must cover what it
  can strand.* The guard stopped the lab hosts on schedule, including the
  only host able to destroy a human-installed cluster, whose nodes no
  guard covered and which ran on for over a day.
- **`agents/lab-verify.md`**, new pattern *The session is not the lab.*
  The stage was stopped twice mid-run while host-side work and billing
  continued. Long steps run as host-side units started without blocking;
  a checkpoint names every billable resource and its teardown before any
  wait, including hand-offs to a human with a time window.
- **SKILL.md**: the stage contract now names `sed -i` and one-line
  frontmatter updates explicitly. The same out-of-band write happened
  twice in one case, once by a stage and once by the lead on `case.yaml`;
  step 1 now states the lead's rule and the recovery (restore the sealed
  content, redo with Edit, record in `audit/`).

## 0.41.0 — 2026-10-27

**Building the PPTX is not where gslides adds value.** Workflow 3 split
into the part that makes a PPTX and the part that turns it into Google
Slides. The first now rides on Anthropic's `pptx` skill (document-skills)
when it is installed — its template-editing path duplicates prototype
slides and keeps SVG/EMF template art, which python-pptx can do neither
of, and its `validate.py --original` catches the package faults PowerPoint
and Drive conversion refuse. The second — conversion on upload, QA from
the Drive PDF, Playwright capture traps, click-target boxes — stays here.

- **`gslides/SKILL.md` Workflow 3**: procedure decks keep
  `procedure_deck.py`; other brand-template decks go to the pptx skill's
  template-editing steps, or to deck's `decklib.py` when it is absent.
  Absence is the normal state, not an error, and the skill is not vendored
  (its license does not allow redistribution).
- `validate.py --original template-base.pptx` runs on either path's
  output; local visual QA on macOS stays `qa_thumbs.py`, since the pptx
  skill's `thumbnail.py` renders through LibreOffice (deck gotcha #12).

## 0.40.0 — 2026-10-27

**A procedure deck has to look like the brand template and show where to
click. Neither slide skill did both.** Building a hands-on procedure deck in
a corporate Google Slides template exposed three gaps. The Slides API
path (build_gslides.py) cannot reproduce a corporate template's masters and
divider art, so the deck was built as PPTX on the template's own prototype
slides and uploaded with conversion — a workflow neither skill described.
At slide 20 decklib produced a pptx with a duplicate zip entry
(`Duplicate name: ppt/slides/slide20.xml`): the closing slide kept by
`strip_slides()` keeps its template partname while `add()` numbers new parts
by count. And on macOS, LibreOffice rendered every Japanese glyph blank in
pptx→pdf, so topdf/render could not be used for QA at all.

- **`deck/decklib.py`** `save()` renumbers slide parts in deck order before
  writing; the collision no longer depends on how many slides a deck has.
- **`deck/qa_thumbs.py`** (new): per-slide QuickLook thumbnails and a contact
  sheet, for macOS where LibreOffice cannot render Japanese. Clears its own
  previous output so a reused directory cannot mix in a stale run.
- **`deck/annotate_shots.py`** (new): red click-target boxes on screenshots
  from a JSON spec, written to a separate directory so the raw captures stay
  untouched and one capture can carry different targets on two slides.
- **`gslides/procedure_deck.py`** (new) and **Workflow 3** in the gslides
  skill: build on a four-slide template export (cover, divider, interior,
  closing) with `two_shots` / `one_shot` / `divider` / `code` / `table`,
  upload with `files create|update` converting to Google Slides, and QA from
  the Drive-exported PDF — which is also the way to get a Japanese PDF that
  renders. The section records Playwright capture traps from the same work:
  the OpenShift console's double load, the first-login tour and Lightspeed
  panel, Monaco and xterm input, and page snapshots that keep credentials.
- Gotchas: deck #11–#12, gslides #18–#20 (conversion on upload, an overwrite
  of the user's own file being refused by auto mode, the partname guard).

## 0.39.0 — 2026-10-25

**Every stage numbers its findings from F1. reportlint assumed nobody
did.** A case with doc-search (F1–F22), jira-trace (F1–F8) and iac-author
(F1–F7, F40–F44) handed synthesize a correct report, and reportlint failed
it four times under `C2/section`: Execution Metadata said 47 findings, the
script counted 32. `load_findings()` keyed its index by the bare id, so
each later file overwrote the earlier file's F1–F8. The miscount was the
visible half. The same collided index fed the rank rule, so `C1/basis`
was checking each hypothesis against whichever file happened to load
last, and the orphan check could not see the findings it had overwritten:
re-run on the fixed script, that case's report turned out to leave four
findings uncited. Nothing in the format told stages to keep ids unique
across a case; only supplements are required to avoid their parent's
numbers. synthesize.md said the opposite ("globally unique across all
files"), which is how the collision reached the report unnoticed.

The same case surfaced two blind spots in versioncheck, both silent
misses rather than false alarms.

- **`reportlint.py`** keys findings by `(file, id)`. A citation resolves
  to one file by the link's anchor target, by a stage or file name in
  front of the number (`jira-trace F1`), or because only one file defines
  that number. A bare id several files define is a warning and is left
  out of the rank rule, never guessed. Counts, `C1/basis`, `C1/ref` and
  the orphan check all use the resolved citations. Cases whose ids do not
  collide behave exactly as before.
- **`versioncheck.py`** reads a wrapped `Detail`/`Ref` whole. It read only
  the first line, so a version on a continuation line backed nothing and
  was never scope-checked — the case's report flagged four versions as
  "backed by no finding" that its findings did state. A finding's heading
  now backs a report claim too. A version ending a sentence
  (`fixed in 4.16.55.`) is a token again; the lookahead that keeps IP
  octets out also rejected the full stop. With more of each Detail read,
  two warnings were reshaped to stay readable: a Detail version is
  "crossed" only when its Ref pins no version of the same minor (a finding
  spanning 4.20/4.21/4.22 with all three in its Ref no longer produces a
  cross-product of warnings), and off-scope versions are reported once per
  finding.
- **`findings.py digest`** ends with a `note:` line listing ids more than
  one file defines. **SKILL.md** step 5 tells the lead to pass it to
  synthesize's brief. **`agents/synthesize.md`** and
  **`references/findings-format.md`** now say what is true: supplements
  avoid their parent's numbers, separate stages repeat them, and a
  citation names its file.

## 0.38.1 — 2026-10-20

**A provider schema says which arguments exist. It does not say what the
service needs in order to work.** iac-author authored an Azure Monitor Data
Collection Rule whose `data_flow` omitted `transform_kql` and
`output_stream`. Both are optional in the azurerm schema; both are how the
Logs Ingestion API routes a stream into its table. `terraform fmt`,
`validate` and `ansible-lint` all passed clean. The apply would have
succeeded and ingestion would have gone nowhere — and the symptom, logs
absent at the destination, accuses the application sending them rather than
the rule that dropped them.

The stage had already done its part: it left a `TODO(iac-author)` on the
exact line saying the assumption was unconfirmed, because its attempt to
reach a Microsoft Learn tool correctly reported it has no such grant. The
hole was downstream. SKILL.md's rule for unresolved markers read "send it
back or record the gap", and sending back a question that was never inside
the stage's grants loops: no number of re-runs lets iac-author answer a
cloud-service question from the Terraform registry.

- **`agents/iac-author.md`** gains "The provider schema is not the service's
  contract" in Phase 1 — the failure shape (passes every static check,
  surfaces mid-lab misattributed to the far side of the integration), where
  it clusters (resources that route, transform or ingest rather than
  allocate), and the DCR case as the worked example. Phase 5 now requires
  every `TODO(iac-author)` to name its owner: the stage's own, the lead's
  (*service-semantics; needs cloud docs, not reachable from this stage*), or
  lab-verify's — the last of which must carry the command that settles it.
- **SKILL.md step 4** replaces the blanket send-back with routing by owner
  and names service-semantics as the dangerous class. **Step 5's gap table**
  gains the matching row, pointing at doc-search or a lead step-5a
  supplement and stating that re-running iac-author is not the answer.

A second rule, from the same case's other marker: **an unverified default
replaced by a better-sourced but still unverified one is not a closure.**
The RHACS operator channel was defaulted to `rhacs-4.11`; the only published
Red Hat manifest uses `stable`; neither was confirmed. Agent and skill now
both say to keep the flagged variable and supply the probe command that
settles it on the live cluster, rather than ship a confident value.

## 0.38.0 — 2026-10-19

**Review has to converge, and the rule that stops it cannot live in the
lead's memory.** An agent reviewer and an agent author can keep each
other busy indefinitely: the lead names a defect, synthesize revises,
the lead reads again and finds the next one. Every round is locally
reasonable, and the loop has no natural end — the Claude Code team
[measured one pull request through fifty rounds
overnight](https://claude.dev/blog/solving-code-review-at-anthropic/),
and found most of what later rounds flagged had been there since the
first pass.

JANUS had half a brake — *the same sub-code twice is a NEEDS_HUMAN* —
and it leaked in two ways. Distinct sub-codes could cycle forever
(`C1/url`, then `C2/quote-mismatch`, then `C1/basis`, each failing
exactly once, forever under a rule that only counts repeats). And the
count lived in the lead's context, which a session restart or a
compaction erases — after which the honest answer to "which round is
this?" was a guess, and guesses run low.

**`scripts/sendback.py`** (new) records each send-back in
`cases/<id>/audit/sendbacks.jsonl`, seals it into the evidence chain,
and computes the verdict from the ledger:

- `OK` — targeted revision.
- `RECONSIDER` at round 3, the last allowed: ask synthesize to step back
  and reconsider how the report is built rather than patch the quoted
  lines, since patching is what got here.
- `ESCALATE` (exit 1) on a sub-code recorded twice or past the cap —
  stop and write `NEEDS_HUMAN_<id>.md`. The handoff says which of the
  two it was: a repeat means the revision instruction was not
  actionable, a cap means the report needed rebuilding, and those want
  different fixes from self-improver.

Sub-codes are validated against the gate vocabulary, because a typo
would read as a new defect and defeat the one check this file exists to
make.

Two changes ride with it:

- **Send-backs name the class, not just the line.** The quoted line is
  an example; saying so in the brief is what keeps the next round from
  being the second instance of a defect the agent already understood.
  synthesize's Revision mode gains the matching rule — fix the class,
  then rerun the self-checks before reporting the revision complete.
- **`Review rounds` joins Execution Metadata**, and `reportlint.py`
  checks it against the ledger (FAIL on a mismatch; a count with no
  ledger behind it only warns, since absence of the mechanism is
  indistinguishable from a case that never needed it). Rounds-to-pass
  is the convergence signal, and it is worth only as much as its
  accuracy — so it is now a recomputed number like the rest of that
  table.

## 0.37.0 — 2026-10-19

**The author runs the check first.** Every stage lints its own findings
file before reporting complete — and the report, the one artifact the
whole pipeline exists to produce, was leaving unchecked. synthesize
wrote it and handed it over; the lead discovered the defects at step 7
and spent a send-back round on each: re-read the report, write a brief
naming sub-codes and quoting lines, wait for the agent to re-read it all
and revise. Every one of those rounds was spent on something the author
could have seen in one command.

So synthesize now runs `reportlint.py`, `linkcheck.py` and
`quotecheck.py` on the report it just wrote, fixes every FAIL, and only
then sends its completion notice. localize does the same on its
translation and adds `prosecheck.py` — the check whose entire subject is
its own output, and the one that cost a whole-report rewrite in 0.35.1.
The lead's run at handoff is unchanged: it checks the *sealed* state,
and a stage that skipped its self-check is exactly what it now catches.

Three constraints go with the self-check, because a check an author can
run is also a check an author can game:

- Fix with `Write`/`Edit`, never a shell command — the evidence chain
  seals only those, and a batch of mechanical link fixes is precisely
  the case that tempts a script.
- **Fix the report to match the evidence, never the other way round.** A
  quote that is not verbatim is corrected, not deleted; a link that
  resolves to nothing is pointed at the real anchor, not unlinked.
  Making a check stop complaining is not the same as making the report
  true.
- A check the agent cannot satisfy is a completion-notice item, not a
  silent omission. `urlcheck.py` (network), `versioncheck.py` and
  `prosecheck.py` (material synthesize may not change — the locked
  findings, and localize's translation) stay with the lead by design.

Supporting changes: `reportlint.py` takes an optional report path
(`reportlint.py cases/<id> [report.md]`) so synthesize can check
`results/synthesis-en.md` on a ja case, where the default
`results/synthesis.md` does not exist yet; SKILL.md steps 6 and 6a put
`<skill-dir>` in both briefs, without which neither agent can run
anything; and step 7 says plainly that a sub-code which keeps surviving
the self-check is a prompt to fix at the source via
`review-queue/IMPROVE_*`, not another send-back.

## 0.36.0 — 2026-10-19

**A number the report derives from the findings is a number the findings
can check.** Execution Metadata states how many HIGH findings a case
produced, how many VERIFIED, which model ran each stage; Stages Used
states each stage's status and finding count. Every one of those is
computable from `findings/*.md` — and until now nothing computed them. A
miscount in the one table a reader uses to size up an investigation was
invisible, and so was a `models used` cell that disagreed with the
`model:` key the findings file actually recorded, which is the provenance
the whole design premise rests on.

The same is true of the rank rule. SKILL.md has always said a HIGH
hypothesis needs one VERIFIED finding or two REASONED ones from different
stages, and that ASSUMED-only evidence cannot rank above LOW. The report
cites findings by number; each finding states its own Basis. That is
arithmetic, and it was being done by reading.

**`scripts/reportlint.py`** (new, check #2 in `gates.py`) does both, plus
the structural half of C2/section:

- **C2/section** — a missing section for the mode `case.yaml` declares,
  an empty or still-`<placeholder>` cell, an Objectives Assessment status
  outside `Achieved | Partial | Not achieved`, an Execution Metadata row
  that is absent, and any recomputable figure that disagrees: the
  Total findings and Evidence basis tallies, the `models used` pairs
  against each findings file's own `model:` key (including the
  `synthesize=` entry that says what wrote the report), and each Stages
  Used row against that stage's status and finding count.
- **C1/basis** — a hypothesis whose cited findings do not carry its
  confidence.
- **C1/ref** — a cited finding number that no findings file defines: a
  reference to evidence that does not exist.
- Warnings where absence is indistinguishable from a legitimate choice:
  a hypothesis citing nothing, a finding the report never cites, a
  supplement the metadata omits.

Like `linkcheck.py` it never fails open — every input is a local file.
The two judgment gates keep what only a reader can see: whether a filled
cell actually says anything, and whether a claim leans on a finding it
never cites.

**`scripts/caselint.py`** (new, runs at intake in step 1) is the other
direction — the one file whose wrong value is *accepted* downstream
rather than rejected. The case that motivated it: `report_language: jp`.
The pipeline composes localize on `≠ en`, so a Japanese report is
produced; `gates.py` runs prosecheck on `== ja`, so the prose gate prints
`SKIP report_language is not ja` — a line indistinguishable from an
English case. Both halves behaved exactly as written, and a two-letter
typo turned a gate off without anyone being told.

caselint checks the fields that behave that way: the `mode`, `status`,
`tracks` and `report_language` vocabularies, a `mode: artifact` case with
nothing to analyse, a `mode: theme` case with no theme, a malformed
`version_scope`. Warnings for a case with no `tracks`, no `objectives`, a
version named in the question with no scope declared, or an `id` that is
not the directory name. Unknown keys are ignored — case.yaml carries
free-form context by design.

And the backstop at the other end: **`gates.py` now reports a
`report_language` that is neither `en` nor `ja` as an ERROR**, naming
caselint, instead of a SKIP that reads like a passed check.

## 0.35.1 — 2026-10-19

**A brief that names a prose style can only be redundant or wrong.**
A lead composing the localize brief wrote "use ですます調" — reasonable-looking
for a report whose reader is a customer, and flatly contrary to
`scripts/textlintrc.json`, whose `no-mix-dearu-desumasu.preferInBody` /
`.preferInList` are `である`. localize already said である調 twice in its own
prompt; the brief overrode it, and the result was 92 prosecheck FAILs, 84 of
them the same rule, and a whole-report rewrite round.

The diagnosis was the expensive part. `no-mix-dearu-desumasu` reports every
sentence in the non-preferred style as its own violation, so a report written
*consistently* in the wrong polarity is indistinguishable at a glance from one
that genuinely mixes the two — which is what the gate is actually there to
catch. The tell was buried in each message: `Total: である : 0`. Nothing was
mixed.

Three changes, at the three places the mistake could have been stopped:

- **SKILL.md step 6a** now states that the two listed items are the whole
  brief, and that it must not name a prose style — with the failure mode
  spelled out, so the rule reads as a consequence rather than a prohibition.
- **`agents/localize.md`** makes `textlintrc.json` authoritative over the
  brief on style: a brief contradicting the preset is followed on everything
  else and overridden here, with the conflict reported back. The agent being
  right and obeying anyway is the gap this closes.
- **`prosecheck.py`** prints a `hint:` line — above the FAIL flood, not under
  it — whenever the violation totals show zero occurrences of the preferred
  form, naming the polarity, the preset keys, and the brief as the thing to
  check before ordering a rewrite.

Also, from the same case: **`agents/source-trace.md`** gains item 1c, the
layered-product version-key trap. `resolve_component` keys off the *OCP*
release owning the mount, so a `b-operand` product asked for by its own
version (RHACS 4.11, CNV 4.17, ACM 2.13) resolves to nothing while its source
sits indexed under `sources-layered-ocp4.NN`. The stage is told to re-resolve
with an OCP version, sweep the mounts rather than stop at the first hit, and
report *which* product versions each holds — "casket has 4.9.2 and 4.11.2, not
4.6 or 4.10" is what lets the lead aim a github-trace follow-up at the gap.

## 0.35.0 — 2026-10-15

**A citation that lands on a 300-section page has not really cited
anything.** doc-search could already append a `#fragment`, but the guidance
around it hedged: the anchors were described as best-effort "derived slugs"
that might not match a real HTML id, which is a good reason for a reader to
not trust them and for an agent to not bother producing them.

They are not derived. `get_document` surfaces the Solr index's
`heading_h1`/`heading_h2` fields, which are the ids the page actually uses.
Calling `get_document` with a doc_id and **no `query`** returns just the
`Sections` block — every heading anchor in the document — which is the cheap
way to turn a page-level citation into a section-level one. doc-search now
does this as an explicit step for docs.redhat.com / html-single pages, and
skips it for solutions, articles, errata and CVE pages, which are
single-topic and return no sections.

The same correction lands in `skills/okp-doc-search/SKILL.md`, because the
pipeline stage reads the agent and a fix to only one of the two does not
reach it. The old note that `query` is "required in practice" is replaced by
what it actually controls: with a query you get passages plus sections,
without one you get sections alone.

`urlcheck.py` keeps flagging doc-portal anchors for human review, and
deliberately so — it still cannot tell a sourced anchor from an invented one
without loading the HTML. Only its stale rationale changed.

## 0.34.0 — 2026-10-15

**There was no legitimate way to remove a sealed file.** `verify` treats a
sealed path that no longer exists as a problem, and rightly — evidence does
not just vanish. But the honest case exists: a stage creates a scratch file
inside `findings/`, the PostToolUse hook seals it before anyone can object,
the stage deletes it, and the case now carries a permanent FAIL. Deleting
the ledger record would be the actual tamper, so the only options were to
live with a gate that always fails or to falsify the record. A check that
always fails stops being read, which is the worse of the two.

`chain.py retire <case-dir> <file> [--reason '...']` resolves it the way an
append-only ledger should: by appending. The record names the path, the
actor, and why it was removed, and `verify` then treats the absence as
recorded rather than unexplained. It refuses to retire a file still on disk
or a path never sealed, so it cannot be used to drop live evidence, and the
mandatory reason field is there so a reader can judge the removal instead
of taking it on trust. Six selftests cover the boundary.

This came out of one case's third shell-write incident, where a stage with
no `Edit` in its toolset and `Write` refused outright by the permission
classifier had no compliant way to add a finding at all. It used a
non-destructive shell append via a scratch file — disclosed, content
intact — and left behind a sealed path pointing at nothing.

## 0.33.0 — 2026-10-15

Closes the last of the three ways one case found to slip past the
evidence chain, and promotes the lessons two live AWS lab runs produced.

- **An out-of-band write was only ever caught by accident.** The chain
  seals on every tracked write, so a shell redirect followed by an
  `Edit` gets re-sealed as legitimate and `chain.py verify` goes back to
  reporting intact. That case hit this twice: the first shell write
  happened to be the last write to that file, so `verify` caught it and
  the case stopped for a human; the second was followed by dozens of
  `Edit` calls, `verify` reported intact throughout, and the only reason
  anyone knew was that the agent reported itself. Whether tampering is
  noticed should not depend on whether anything is written afterwards.

  New PreToolUse hook `evidence-drift.py` checks the one moment at which
  the evidence still exists — immediately before a tracked write, while
  the drifted content is on disk and the ledger still holds the
  pre-drift hash. If they disagree the write is denied, with
  instructions to report it to the lead rather than retry. Files the
  ledger has never sealed are out of scope, so fresh findings files and
  unsealed `audit/` logs pass untouched. Fail-open, like its neighbours.
  Four selftests pin the boundary, including the exact sequence
  that case produced.

  With `findings-truncation.py` (0.32.0), all three observed gaps are
  now closed: shell-write-then-nothing (caught by `verify` already),
  `Write`-truncation, and shell-write-then-tracked-write.

- **iac-author: three patterns from fixes that made things worse.** In
  one round, three fixes each introduced a worse defect than the one
  they repaired, and every one passed `terraform validate` and
  `ansible-lint` at the production profile:
  - *A fix you cannot run is a hypothesis.* The agent's entire output is
    code authored against a system it may not execute. Label fixes
    REASONED unless something was run, and where a fix targets a path
    the lab will not exercise, consider not writing it and recording a
    Gap — an unexercised fix for an unexercised path is the same gamble
    again.
  - *A config key can have more than one consumer.* `MAXIMUM_LAYER_SIZE:
    "50Gi"` parses cleanly in Quay's Python unit library and is rejected
    outright by the nginx config the same key is interpolated into,
    whose size grammar has no `i` suffix. The registry never served.
    Proving the value parses was true and insufficient.
  - *A suppressed linter finding is a claim you are making.* The role
    split that silently no-opped an entire install phase was flagged
    correctly by `ansible-lint` and suppressed by a `# noqa` whose
    comment asserted the precise opposite of the truth. If you cannot
    write down why the tool is wrong in a checkable way, it is probably
    right.

- **lab-verify: status is not evidence, in either direction.** A GPU
  Operator `ClusterPolicy.status.state` read `notReady` while the GPU
  was demonstrably working, and the same operator is documented to leave
  status healthy while silently falling back to a different driver path.
  Gate on the artifact — a DaemonSet's actual image reference, a digest
  matching the mirrored payload, an allocatable resource, a workload
  that ran. Also added: verify a teardown by enumerating resource
  classes, not by `destroy`'s exit code, which can succeed while leaving
  billable resources behind.

## 0.32.0 — 2026-10-14

**The evidence chain cannot see content loss, and a case proved it.** In
one case a resumed iac-author wrote `F160-F167` over a findings file that
also held `F80-F89` and `F140-F148`, deleting 19 findings the report cited
in 36 places. `chain.py verify` reported **intact** for the entire time the
content was gone: `Write` is a tracked tool, so the PostToolUse hook
dutifully sealed the smaller file as a legitimate change.

Stated precisely, and worth stating because the guarantee is narrower than
it looks: the chain proves a sealed file has not changed *by means the
chain cannot see*. It says nothing about whether the contents shrank.

The loss surfaced only because synthesize's `linkcheck` failed on 36
orphaned citations and it refused to reconstruct another stage's findings
from memory to make the check pass. It was recovered in full by replaying
the authoritative tool-call history — the original `Write` plus every
subsequent `Edit`, in order, no unmatched edits — from the earlier
sessions' transcripts. Had the stage papered over it instead, the result
would have been a report validating cleanly over fabricated evidence.

- **New PreToolUse hook, `findings-truncation.py`.** It compares the
  `### F<N>` findings in a proposed `Write` payload against those already
  on disk and denies any write that drops one, naming each lost finding.
  Scope is deliberately narrow: `Edit` is untouched (it cannot truncate a
  file it does not match), first writes of new files pass, rewriting a
  finding's body passes, and only losing a finding is refused. Fail-open
  like the other hooks — a guard that blocks real work when it
  malfunctions is worse than what it guards against. Five selftests pin
  the allow/deny boundary.
- **The stage contract gained clause 1a.** It is copied verbatim into
  every brief, so the rule reaches every stage: if your findings file
  already exists, append with `Edit`; a `Write` holding only your current
  round silently deletes the earlier ones, and the chain will not catch
  it. The hook is named there as a backstop, not a licence to reach for
  `Write` first.

Note what v0.31.0 did and did not achieve here. Granting `Edit` to the
seven stages that had only `Write` made the safe path *available*; it did
not make the unsafe path *unavailable*. That took a hook.

## 0.31.0 — 2026-10-13

Three defects surfaced by running a long, revision-heavy case to handoff.
Each one let a control fail quietly rather than loudly, which is the worst
direction for a control to fail in.

- **`urlcheck.py` reported a broken local trust store as "network appears
  unavailable", turning gate C1/url into a silent pass.** A Python with no
  CA bundle — the default state of python.org and Homebrew builds on macOS
  — fails every https request with `CERTIFICATE_VERIFY_FAILED`. That was
  classified as `unreachable`, every URL hit it, and the all-unreachable
  branch printed an offline notice and exited 0 with nothing checked. On
  the case that found this, re-running with a CA bundle turned "25 URLs
  unreachable" into 24 live and **one real 404** — a fabricated-looking
  GitHub permalink that would otherwise have shipped in a customer-facing
  report. TLS trust is now its own status, never a FAIL (it says nothing
  about the citation) and never a clean live either; the all-trust notice
  names the real cause and the fix instead of blaming the network; and the
  script now prefers certifi's bundle when it is importable, so the common
  macOS case simply works. Two selftests pin the classification.
- **Seven agents could Write a findings file but not Edit it.**
  doc-search, source-trace, github-trace, jira-trace, crash-analyze,
  self-improver and upstream-adviser all carried `Write` without `Edit`, so
  a stage asked to correct one `Ref:` line had to rewrite the whole file —
  in one case 26 KB rewritten to change six lines, with every other line a
  silent opportunity for drift. `Edit` is strictly weaker than the `Write`
  these agents already hold, so this was never a safety boundary, only an
  omission. All eleven agents now have both.
- **`synthesize.md` did not carry the no-shell-writes rule that
  `localize.md` does.** `results/` is inside the evidence chain, which
  seals only Write/Edit; synthesize is the agent that writes there most,
  and the rule reached it only when a lead happened to paste the stage
  contract into a brief. A short revision send-back omitted it, synthesize
  applied a bulk link fix with a python script, and `chain.py verify`
  correctly reported tampering — costing a human decision to clear. The
  rule now lives in synthesize's own Rules, stated to cover exactly the
  mechanical bulk edits that feel too trivial to deserve it.

Also, from the same case: **the anchor map is no longer treated as ground
truth.** A lead truncated it with `cut -c1-230` while assembling a brief,
clipping fifteen fragments mid-string; synthesize trusted the map, and the
breakage surfaced only when `linkcheck.py` failed on 29 links late in the
run. Both synthesize and localize are now told to run `anchors.py`
themselves and reconcile — the script wins over the pasted copy, every
time. The paste stays as a convenience; it is no longer the authority.

## 0.30.9 — 2026-10-13

Four lessons promoted out of a single case — a disconnected RHOAI 3.5
install on OCP 4.20 with an NVIDIA GPU. Each one cost real investigation
time, and each is a trap a model walks into by default rather than a
fact it can look up.

- **jira-trace could not reach Red Hat Jira at all, and the fix was one
  string.** The cloudId is `redhat.atlassian.net`; the
  `issues.redhat.com` hostname in every ticket URL — including the ones
  in the agent's own output template — is a redirect, not the site
  identity. Passing it fails cloudId resolution and with it every
  Atlassian call. The stage recovered only by reading a prior case's
  findings for a working value. Now stated at the top of "How you work".
- **A ticket being visible to the stage does not make it quotable by the
  report.** A ticket may carry a restricted security level ("Red Hat
  Employee and Contractors only"), and internal projects embed internal
  Jenkins/Slack/Google Doc links in otherwise unrestricted tickets.
  synthesize cannot infer any of this from a key, so jira-trace now
  records per ticket whether it is publicly linkable — without which a
  customer-facing deliverable leaks an internal key.
- **source-trace read an operator's `alm-examples` sample and reported
  its values as the operator's defaults.** Two conclusions in that case
  were wrong until the controller source was read: a sample enabling a
  licensing subsystem the controller gates behind a second, unset field,
  and a driver path the sample showed as opt-in where it is in fact the
  operator's non-default. A sample shows what can be set, never what
  holds when the field is absent. Added to the failure-pattern table.
- **"Copy the official example" is the wrong move when the official
  examples copy each other.** Red Hat's RHOAI docs, the official
  disconnected-install helper repository's example, and that
  repository's own generator script all emitted the deprecated v1
  `mirror.openshift.io/v1alpha2` well after `oc-mirror --v2` made
  `v2alpha1` correct. Three official sources agreeing is one source
  agreeing. iac-author now pins a lifted config's schema from the tool's
  current docs and overrides the line regardless of provenance.

## 0.30.8 — 2026-10-07

- **doc-search could not see Microsoft Learn or the AWS doc servers under
  the names users actually register them with.** An agent's `tools:`
  frontmatter is a fixed enumeration of `mcp__<server>__<tool>` strings,
  so the registered server name is part of the contract: one character
  off and the tool does not exist for that stage — no error, no
  fallback, just a capability that silently never fires. JANUS
  enumerated its own short names (`mslearn`, `aws-docs`, `aws-mcp`)
  while the upstream projects' own install snippets produce
  `microsoft-learn`, `awslabs.aws-documentation-mcp-server` and
  `plugin:aws-core:aws-mcp`. Each optional cloud layer is now granted
  under **both** spellings (a dot or colon in a registered name becomes
  an underscore in the tool name, verified against a live client), and
  `validate.py`'s new `validate_mcp_server_aliases()` fails the build
  when a tool is added under one spelling only. The Agent Toolkit server
  cannot be renamed at all — its name comes from the `aws-core` plugin —
  so enumerating it was the only possible fix.
- **The Agent Toolkit's tool names were wrong independently of the server
  name.** It is a proxy and prefixes every backend tool, so the grants
  had to be `aws___search_documentation`, not a bare
  `search_documentation`; `aws___read_documentation` was missing
  entirely. Its mutating `aws___call_aws` / `aws___run_script`, and a
  wildcard over either spelling of the server, are now in
  `FORBIDDEN_TOOL_GRANTS` — live AWS API access and arbitrary boto3
  execution have no place in a static documentation stage.
- **doc-search can now read one row out of a huge AWS table.** aws-docs'
  `search_table(url, section_title, query, max_rows)` returns matching
  rows as structured JSON, and is granted under both server spellings.
  It is the right tool for service quotas, instance-type and region
  support matrices, and pricing — the pages where `read_documentation`
  truncates mid-table and a quota ends up REASONED from surrounding
  prose instead of VERIFIED from the row. The ROSA GPU pre-deployment
  check gains a quota-headroom step that uses it: a GPU family's
  default vCPU quota is frequently zero, which fails a lab that passed
  every other check. aws-knowledge and aws-mcp have no equivalent.
- Registration-name requirements are now stated where they are acted on:
  the lead's preflight (a differently named server counts as not
  connected), `references/mcp-dependencies.md`, both doc-search layer
  references, and a README table of the accepted names.

## 0.30.7 — 2026-10-06

- **gslides: `body:` and `subtitle:` failed every build.** The driver
  sent `autofitType: TEXT_AUTOFIT` for them by default, and the Slides
  API accepts only `NONE` — "Autofit types other than NONE are not
  supported". One rejected request aborts the whole `batchUpdate`, so
  any deck using a `body` placeholder lost all of its content and the
  only surviving evidence was one error line above an otherwise normal
  success log. Shrink-to-fit is a client-side feature and cannot be set
  through the API: the default is now to send nothing, `autofit: false`
  sends the supported `NONE`, and `autofit: true` warns that it is
  ignored. The field mask is also corrected to `autofit.autofitType` —
  a bare `autofit` expands to the whole subtree, which carries the
  read-only `fontScale` and `lineSpacingReduction`, and was separately
  rejected as "Invalid field mask: * includes read-only fields".
- **gslides: slides are 16:9, not 4:3.** SKILL.md documented the canvas
  as 10in × 7.5in and the page-number defaults sat at `yi: 7.1`. A
  presentation created through the API is 10in × 5.625in, so the page
  numbers — and anything else placed by that guidance — rendered
  off-slide. This fails silently: the API reports success and the
  element is simply not on the page. Defaults moved to `yi: 5.25`, the
  coordinate reference re-derived for 16:9, and the bound stated where
  it is used.
- **gslides: two gotchas added from the same build** — table row height
  is not settable (~0.66in per row regardless of `font_size`, so a
  header plus five rows is the practical maximum on one slide), and a
  deck must be exported to PDF and looked at before it is called done,
  because overflow and overlap do not show up in an API success
  response.

## 0.30.6 — 2026-10-05

- **fable is not an assignable family.** `MODEL_ALIASES` accepted it and
  SKILL.md and CLAUDE.md both listed it, but no stage used it and the
  refusal ladder (Opus → Sonnet → Haiku) never mentioned it — the alias
  set and the ladder disagreed about what the pipeline may run on. The
  three families the ladders actually step between are now the only
  assignable ones, and `validate.py` rejects `model: fable`.
  `PINNED_MODEL_RE` deliberately still matches `claude-fable-*`: a
  pinned ID is a pinned ID whether or not the family is assignable.
- **`validate_model_aliases()`'s docstring carried the error 0.30.5
  fixed in SKILL.md** — it described `inherit` as an alias resolving to
  the current release. `inherit` resolves to no release; the stage runs
  on the lead session's model.

## 0.30.5 — 2026-10-04

- **SKILL.md: `inherit` is not a release alias.** The "Families, not
  versions" rule said every assignment, `inherit` included, resolves to
  the current release; `inherit` runs the stage on the lead session's
  model instead. CLAUDE.md's model summary still said opus for
  crash-analyze and lab-verify; it now says `inherit`.

## 0.30.4 — 2026-10-04

- **`model: inherit` for crash-analyze and lab-verify.** Changed from
  `model: opus` to support Vertex AI environments that provide only
  Sonnet 4.5. With `inherit`, these stages adapt to the parent session's
  model — Sonnet on Vertex AI, Opus when launched from an Opus session
  on Anthropic API. SKILL.md's Pipeline stages and Model strategy tables
  updated to reflect this, with rationale noting the preference for Opus
  when available but adaptation to environment constraints.

## 0.30.3 — 2026-10-03

From the 0.30.2 rerun of the same case, which reached DONE with a clean
chain:

- **No lead scratch files in `/tmp`.** The lead redirected the
  `findings.py digest` output to `/tmp/digest2.txt` before reading it.
  SKILL.md now says to read the digest from stdout, and extends the
  sandbox rule (vmcores under `cases/<id>/`, not `/tmp`) to any scratch
  file the lead or a stage writes.
- CLAUDE.md's model summary still listed synthesize under opus; it has
  been sonnet since the downgrade, as SKILL.md's Model strategy table
  and the agent file say.

## 0.30.2 — 2026-10-02

Fixes from a real-case rerun (CVE-2024-1086 on OCP 4.16) of 0.30.1.

- **Findings and reports are written only with Write/Edit.** localize
  applied a send-back revision to `results/synthesis.md` through a Bash
  python script; the auto-seal hook sees only Write/Edit, so
  `chain.py verify` read the change as TAMPER and the case stopped at
  NEEDS_HUMAN. The stage contract now forbids shell redirects, heredocs
  and scripts for `findings/` and `results/` files, and the revision
  modes of synthesize and localize repeat it.
- **Briefs carry values, not expressions.** The lead had put a literal
  `$(cat …)` where the anchor map belonged and left the contract's
  `<id>` / `<stage>` unresolved. SKILL.md now says every contract
  placeholder is replaced, that a brief is never shell-expanded, and
  that the anchor map is pasted as text.
- **`findings.py digest` prints `lint: OK`** for a file with nothing to
  report. Silence had led the lead to conclude the digest does not lint
  and to run lint separately.
- **prosecheck routes C2/prose to localize.** Its FAIL summary and
  docstring still said synthesize, contradicting the 0.29.0 routing.

## 0.30.1 — 2026-10-02

- **Model choices are version-independent.** prosecheck's Sonnet
  backend called `claude --model claude-sonnet-4-6`, the one versioned
  model ID in the plugin; it now passes the `sonnet` alias, which the
  claude CLI resolves to the current Sonnet. Agents already used family
  aliases. `validate.py` gains `validate_model_aliases()`: an agent
  `model:` must be `fable` / `opus` / `sonnet` / `haiku` / `inherit`, and no
  `claude-<family>-<N>` ID may ship in agents, skills, scripts or hooks.
  SKILL.md's Model strategy states the rule; the findings' `model:` key
  still records the resolved model that actually ran.

## 0.30.0 — 2026-10-02

- **`findings.py digest`: fan-in without reading every file.** At step 5
  the lead runs the digest instead of opening each findings file: per
  file the frontmatter status line, one line per finding
  (`F3 [HIGH/VERIFIED] <title>`), the Gaps section verbatim, and lint
  verdicts. On a real case it cut 31.8 KB of findings to a 6.2 KB
  digest. Synthesize still reads the files in full.
- **`findings.py lint`: the stage contract's mechanical half.** FAILs on
  missing frontmatter keys (`model` included — `unrecorded` is the
  honest value), a status outside the vocabulary, a finding without
  Confidence / Basis / Ref or with an out-of-vocabulary value, HIGH on
  ASSUMED, duplicate finding numbers, and a supplement reusing its
  parent's numbers; warns on missing Detail / Type / Gaps. Every stage
  runs it before SendMessage, the lead runs it on its own step-5a
  supplements, and digest repeats its verdicts. The stage contract
  copied into briefs drops the rules lint now proves and keeps the
  judgment ones (VERIFIED needs observed output; tool failures and
  unexplored layers are Gaps, not negatives). Self-tested
  (`test_findings`).
- **doc-search loads its cloud layers on demand.** The mslearn
  (ARO / Azure) and AWS-server (ROSA / AWS, plus the GPU pre-deployment
  check) sections moved to `skills/janus/references/doc-search-azure.md`
  and `doc-search-aws.md` (doc-search.md 24.5 KB → 19.7 KB). The lead
  names the right file in the brief by platform; the agent keeps a stub
  with the okp-vs-cloud division of labor and a Glob fallback, and
  records an unfindable layer as a Gap rather than working it from
  memory. `validate.py`'s retired-okp-claim check now covers skill
  reference files too.

## 0.29.1 — 2026-10-02

- **urlcheck: offline runs print only the note.** With the network
  fully down every URL classifies as unreachable; urlcheck printed each
  as a `FAIL:` line before the exit-0 "network appears unavailable"
  note, which read as failures to anyone — or `gates.py` — scanning
  line prefixes. It now decides offline-ness first and prints just the
  note. One unreachable host among live ones is still a hard FAIL.
  Self-tested.
- **prosecheck: the Sonnet backend matches the configured rules.** Its
  prompt allowed 100-character sentences while `textlintrc.json` — and
  the localize / synthesize guidance — say 120, so the primary backend
  failed sentences the contract permits; it now uses 120. It also gains
  the `max-ten` rule (4+ 読点) that textlint enforced and Sonnet did not.
  A report past 30,000 characters, of which Sonnet sees only the head,
  now gets a warning naming the unchecked rest instead of a silent OK.
- **Docs describe prosecheck as it runs.** README, CLAUDE.md,
  `references/quality-gates.md` (including the Fail direction row),
  SKILL.md and localize described a textlint-only check; they now name
  the claude CLI as primary backend and textlint as fallback.

## 0.29.0 — 2026-10-02

- **`gates.py`: the six step-7 pre-checks in one call.** Prints one
  status per check — PASS / WARN / NOTICE / FAIL / ERROR / SKIP — and,
  for anything but a clean PASS, only that check's non-`OK:` lines, so
  forty live URLs cost the lead one line instead of forty. It derives
  the status from each check's exit code and line prefixes and never
  changes a verdict; a NOTICE still means *not checked*. prosecheck is
  SKIPped when `report_language` is not `ja` (read with prosecheck's own
  parser). The six scripts stay standalone CLIs. Self-tested offline
  (`test_gates`, urlcheck skipped).
- **Send-backs are targeted revisions.** synthesize and localize gain
  `Edit` and a Revision mode: a brief naming sub-codes and offending
  lines is fixed in place, reading only the findings those sub-codes
  cite, leaving passing sections untouched, and reporting the changed
  sections by heading. In a `ja` case, `C2/prose` goes straight to
  localize (the defect is in the translation); other sub-codes go to
  synthesize on `synthesis-en.md`, after which localize re-translates
  only the changed sections. SKILL.md step 7 spells out the routing.

## 0.28.1 — 2026-10-02

- **SKILL.md split for token cost (50.5KB → 33.7KB).** The lead loads
  SKILL.md on every `/janus` run, but several sections are needed only
  conditionally. They moved verbatim to `skills/janus/references/`:
  `quality-gates.md` (each pre-check's full behaviour + the Fail
  direction table — read when a check prints a warning or notice),
  `findings-format.md` (full findings schema, Ref formats, step-5a
  supplement conventions), `evidence-chain.md` (ledger semantics — read
  when a chain command reports anything but OK) and `mcp-dependencies.md`
  (per-server roles and never-granted tools). SKILL.md keeps a summary
  of each plus the step-7 routing table (check → FAIL sub-code), the
  C1/C2 gates, Safety, and the roster / Model strategy tables.
  `validate.py` gains `validate_skill_references()`: a reference SKILL.md
  names must exist, and every reference file must be named.
- **Response-size discipline for MCP calls.** github-trace and
  upstream-adviser request `perPage: 10` and a `fields` subset without
  `body` / `reactions` / `labels` on searches, `get_commit` at the
  default `detail: "stats"` unless the diff is the evidence, and
  `pull_request_read(get_files)` before `get_diff`. source-trace passes
  `max_results` 20–30 to casket `grep` / `search_text` (default 100) for
  locating searches.

## 0.28.0 — 2026-09-28

- **source-trace: casket-mcp's release-aware tools.** casket-mcp gained
  five tools that answer from what each OpenShift release shipped —
  `source_for_image`, `find_dependency_users`, `release_diff`,
  `rpm_source`, `check_patch_shipped` (ocp-source-collector `415e0b5`).
  source-trace is granted them and told when to reach for each: an image
  in the case goes through `source_for_image` first; CVE impact through
  `find_dependency_users(selected_only=True)` (go.sum lists every graph
  version, go.mod decides), then a read of the shipped dependency source;
  two payload patches through `release_diff`; RHCOS packages through
  `rpm_source`. "Is the fix in release Y?" is answered by content with
  `check_patch_shipped` — commit ancestry misses release-branch backports
  and non-public build commits. The tool alone is REASONED; VERIFIED
  needs a `read_file` of one hunk on each side of the boundary, and
  `partial` always needs reading.
- **source-trace may fetch a fix's diff.** The follow-up cap (one round,
  no follow-up launching another) rules out github-trace fetching the
  diff for source-trace to check, so source-trace gets two read-only
  GitHub tools, `get_commit` and `pull_request_read`, for that fetch
  only. PR history, review threads and tag availability stay
  github-trace's.
- **github-trace reads `release_diff` ranges.** source-trace hands over
  `{owner, repo, base, head}` ranges in its Gaps; github-trace walks
  `list_commits(sha=head)` down to `base` for the PRs and Jira keys, and
  SKILL.md's gap-routing table routes that signal to it.
- Older casket-mcp without these tools: source-trace falls back to the
  manual steps and records it as a gap.
## 0.27.2 — 2026-09-28

- **lab-verify: add recursive CRD inspection guidance.** Phase 3 now
  requires recursive expansion of nested objects when inspecting CRD
  schemas. A reusable Python walker pattern is inlined. Prevents
  misdiagnosis from shallow top-level property listing (root cause of
  spire-003 F2 false negative).
- **lab-verify: add gap minimization guidance.** Before reporting phase
  completion, review the verification plan for items that are
  straightforward to resolve in the same session.
- **synthesize: add source↔lab contradiction detection rule.** When
  lab-verify reports a CRD field absent but source-trace found the
  corresponding struct in Go source, flag this as a diagnostic
  reliability concern and recommend re-verification.

## 0.27.1 — 2026-09-27

- **doc-search: document okp-mcp vs rh-api-mcp strengths and optimal
  pipeline.** Based on measured performance comparison — okp-mcp excels
  at CVE discovery and natural-language search but cannot reliably find
  errata by bare advisory ID; rh-api-mcp is 100% accurate for exact ID
  lookup but has no search capability. The optimal pipeline (okp-mcp
  discovers → errata ID extracted → `rh_get_errata` for authoritative
  data → REASONED promoted to VERIFIED) is now documented in
  doc-search's usage knowledge sections and SKILL.md's MCP dependencies.
  Added failure pattern for errata ID search in okp-mcp and payload
  size warning for kernel errata via rh-api-mcp.

## 0.27.0 — 2026-09-25

- **jira-trace: migrate from `mcp-atlassian` to Atlassian Rovo MCP.**
  The Jira integration now uses the official Atlassian Rovo MCP server
  (`mcp.atlassian.com/v2/mcp`) with OAuth 2.1 authentication, replacing
  the community `mcp-atlassian` Podman container that required a
  manually managed API token. Server name changes from `mcp-atlassian`
  to `atlassian`; tools change from `jira_get_issue` /
  `jira_search` to `getJiraIssue` / `searchJiraIssuesUsingJql` /
  `search`. The old `READ_ONLY_MODE=true` server flag is replaced by a
  tool-grant boundary: `executeWrite` and `executeDestructive` are
  added to `validate.py`'s `FORBIDDEN_TOOL_GRANTS` so the build fails
  if any agent is granted them.

## 0.26.1 — 2026-09-21

- **Rename `results/report.md` → `results/synthesis.md`** (and
  `report-en.md` → `synthesis-en.md`). Claude Code v2.1.278 blocks
  subagent Write calls to files whose name contains "report" — a
  built-in heuristic that conflicts with synthesize's stage contract.
  The rename avoids the heuristic while preserving the same data-plane
  contract. All agents, SKILL.md, quality-check scripts, selftest, and
  README updated in lockstep.

## 0.26.0 — 2026-09-08

Two provenance and safety properties that JANUS relied on but never
recorded: which model actually produced a finding, and what each check
does when it cannot decide.

- **`model:` is now a required findings frontmatter key.** JANUS's
  central design premise is that investigation quality survives a model
  swap — but nothing recorded which model ran, so the premise could be
  asserted and never audited. The Model strategy table states the
  *assigned* model; the cost de-escalation and refusal ladders both
  substitute a different one legitimately and silently, so the table
  could never be read backwards. Every stage now writes the model it
  actually ran as, or `unrecorded` when it cannot tell — never the
  table's value as a guess. synthesize rolls the keys up into a new
  **Models used** row in Execution Metadata and appends its own; localize
  appends its own when it translates. A missing key is reported as
  `unrecorded`, never as a blank cell, so a gap in provenance reads as a
  gap rather than as an answer.
- **`validate_model_sync()` in `scripts/validate.py` (new).** The
  assigned side has to be unambiguous for the recorded side to be worth
  comparing against, so every agent's frontmatter `model:` must match
  SKILL.md's roster, every agent must appear in exactly one roster table,
  and the Model strategy table may not contradict the pipeline-stages
  table. It caught two live inconsistencies on its first run: **localize
  was missing from the Model strategy table** since 0.25.0, and
  self-improver / upstream-adviser had a declared model that no table
  stated. The periodic-agents table gains a Model column and the Model
  strategy table gains its localize row.
- **A Fail direction table in SKILL.md (new section).** Each check's
  behaviour when it *proves* a defect and when it *cannot tell* is now
  written down together, in one table, with the third direction (warn →
  the lead's judgment under a named sub-code) named alongside. The
  reasoning already existed, scattered across six check descriptions;
  collecting it makes the property editable on purpose instead of
  erodible by accident, and the closing rule is explicit: moving a row
  from open to closed makes some install unusable, moving one from
  closed to open removes a guarantee silently, and either way the row
  moves in the same commit.
- **"A notice means *not checked*, never *passed*" is now a global
  rule.** It was stated for prosecheck alone; it holds for every
  fail-open path, and reading a notice as a pass is the one way the
  table gets silently defeated.
- **Two fail-open paths documented that were not written down
  anywhere.** `evidence-chain.py` (the PostToolUse auto-seal) swallows
  every exception and exits 0, so a failed seal is invisible at write
  time — it surfaces only later, as `chain.py verify`'s `warning:
  unsealed`, which passes with exit 0. Unsealed is therefore the shape a
  *hook* failure takes, not the shape tampering takes, and a persistent
  unsealed warning on evidence you expect sealed is a hook to fix.
  `evidence-lock.py` likewise emits no deny on an exception, but is
  backstopped by the filesystem: `chain.py lock` drops the write bits, so
  the write still fails when the hook does.

## 0.25.0 — 2026-09-07

Report localization becomes its own stage, two new output skills, and
three accuracy fixes to stages and checks that were each quietly
producing a wrong answer.

- **localize: a new pipeline stage.** `report_language: ja` used to have
  synthesize write the Japanese report directly. It now writes an English
  draft to `results/report-en.md`, and the new **localize** stage
  translates it into `results/report.md`. Splitting the passes keeps the
  analytic work in the language the findings are written in and leaves
  translation a separate, checkable step. The pipeline is now
  `{ … } | synthesize [| localize]`, nine stages.
- **`scripts/anchors.py` (new, stdlib-only).** Derives the GitHub-style
  slug of every findings heading so both report passes copy
  evidence-link anchors instead of computing them by hand. The failure
  mode it removes is slugs nobody guesses right — Japanese headings and
  version strings (`4.18→4.19` → `418419`).
- **source-trace: a wrapper repo is not the component.** casket's
  `by-component/` index names only a tree's top-level directory, and for
  a component built from a `-release` / `-midstream` / `-build` wrapper
  that directory holds Containerfiles and submodules but none of the
  component's own code. A ZTWIM run resolved the wrapper and reported the
  operator as "not in casket" while its `api/`, `pkg/controller/` and
  `bundle/manifests/` sat one level down in the same tree, in every minor
  from 4.18 to 4.22. Step 1b now names the signal (a resolved repo whose
  name is not the one asked for) and the way out (`list_dir`,
  `meta/SUBMODULES.tsv`, re-search with `path=<tree>/<submodule>`);
  "not in casket" is not a conclusion until that has been done. Step 6
  builds a submodule permalink from the SUBMODULES.tsv row rather than
  the wrapper's ref, and reports an `exact=0` row as the branch-head
  approximation it is.
- **urlcheck: `#fragment` anchors on Red Hat doc portals are flagged.**
  okp-mcp's `get_document` surfaces derived heading slugs, so an anchor
  on `access.redhat.com` / `docs.redhat.com` may be genuine or may be
  invented, and neither can be settled without loading the HTML. New
  `warning` class — reviewer-visible, never a FAIL — preserving the
  check's fail-open property.
- **Model strategy: synthesize, self-improver and upstream-adviser move
  opus → sonnet.**
- **New skill `md2pdf`** — Markdown → PDF via pandoc + weasyprint, with
  Japanese typography, tables, code blocks, SVG and mermaid.
- **New skill `gslides`** — Google Slides via the `gws` CLI from a
  declarative YAML spec: styles, inch coordinates, page numbers, table /
  image / shape support, and SVG diagram insertion with optional
  light-recolor. No pptx and no LibreOffice in the path.
- **README and plugin.json resync.** The agent count, the stage count in
  prose, and the skills tree had drifted — localize, gslides, md2pdf and
  (since 0.20.0) ocp-triage-heuristics were all missing.

## 0.24.0 — 2026-08-19

Theme-mode investigations and lead-side supplemental searches — two
capabilities that surfaced from running strategy/architecture cases
where the question is "what should we do" rather than "what broke."

- **synthesize: theme mode.** `mode: theme` in `case.yaml` switches the
  report template from root-cause hypotheses (artifact mode) to strategy
  recommendations: Hypotheses become strategic options ranked by evidence
  strength, Affected Artifacts gives way to Comparison Tables, Stakeholder
  Questions, Architecture/Design Analysis, and Cost/Impact Analysis. The
  ranking and objective-assessment logic is shared; what differs is the
  correlation angles (convergent community evidence, docs-vs-practice
  validation, IaC-readiness alignment) and the report skeleton. Section
  inclusion is evidence-driven — empty sections are never generated.
- **Lead-side supplemental searches (SKILL.md step 5a).** When a subagent
  stage fails to access an MCP server (API connection error, session loss,
  server not propagated), the lead runs the searches directly and writes
  the results as supplement findings files (`doc-search-<source>-supplement.md`).
  Finding numbers are globally unique within a case (parent owns F1–F19,
  supplements start at F20+). Supplement files are first-class — synthesize
  reads them alongside the parent stage's findings.
- **doc-search: MCP gap reporting.** The Gaps section now asks stages to
  report unavailable MCP servers explicitly, so the lead's step-5a
  decision tree has the data it needs.
- **synthesize: large-finding-set resilience.** Theme-mode cases routinely
  produce 15–25 findings across multiple supplement files. New guidance:
  plan the structure before writing, write section by section, and build
  supplement-file link targets from the supplement's own headings.

## 0.23.0 — 2026-08-02

Click-through evidence: the report's claims now link straight to the
finding that backs them, and a sixth mechanical pre-check makes sure
those links actually land somewhere.

- **synthesize emits links, not bare filenames.** Hypothesis evidence
  bullets, the Affected Artifacts source column, the References table,
  and — most importantly — each quote's attribution line become markdown
  links into `../findings/<stage>.md#f<n>-<slug>` or `../audit/<log>`.
  The anchor is built from the finding's own `### F<N>: <title>` heading
  using GitHub's rule, which the agent prompt now spells out: punctuation
  is *dropped*, not hyphenated, so `### F1: VM migration fails on OCP
  4.18.41` becomes `#f1-vm-migration-fails-on-ocp-41841` — the version's
  dots vanish rather than becoming separators.
- **`scripts/linkcheck.py`** (stdlib-only, offline) backs a new sub-code
  **C1/link**: every local link must resolve to a file that exists,
  inside the case directory, with any `#fragment` matching a heading
  there. `urlcheck.py` only sees `http(s)://`, so before this a relative
  link to a finding that was never written rendered as a perfectly
  ordinary link pointing at nothing — the same failure urlcheck catches,
  one layer down, and more misleading because a local link looks
  authoritative. It **never fails open**: local resolution is
  deterministic, so there is no air-gapped case where the answer is
  unknowable. Fenced code blocks are ignored; a report with no links at
  all warns rather than failing.
- **`quotecheck.py` accepts a linked attribution.** This was a blocking
  interaction, found by testing before shipping: making the attribution
  line clickable — the reader's main jump-off point — caused quotecheck
  to stop recognising the blockquote as attributed at all, silently
  turning every report into a `C2/quote-absent` send-back. It now takes
  both `> — findings/x.md` and `> — [F3](../findings/x.md#f3-…)`, reads
  the *target* rather than the free-form link text, drops the fragment,
  and rejects a target that escapes the case directory. Quote text
  itself must still never contain a link — it stays byte-identical to
  the finding.

## 0.22.0 — 2026-08-02

Japanese report mode, plus a fifth mechanical pre-check that keeps its
prose readable. The other four checks ask whether the report is *true*;
none asked whether it was *readable*, which for a Japanese deliverable is
a real gap — a technically correct report that mixes ですます and である or
runs 200-character sentences is not something you hand a customer.

- **`report_language` in `case.yaml`** — `en` (default) or `ja`. With
  `ja`, synthesize writes the **prose** in Japanese while the
  **structure stays English**: headings, table headers, and the label
  vocabulary (`Confidence`, `Basis`, `VERIFIED`, `H1`/`F1`) are a
  machine-readable contract that gate C2/section and the mechanical
  checks read by name, so translating a heading breaks a gate rather
  than restyling it.
- **`scripts/prosecheck.py`** (stdlib-only itself) wraps
  [textlint](https://github.com/textlint/textlint) with the
  [ja-technical-writing](https://github.com/textlint-ja/textlint-rule-preset-ja-technical-writing)
  preset, backing a new sub-code **C2/prose**. It never rewrites: `--fix`
  would mutate prose that `chain.py` has sealed and `quotecheck.py`
  cross-checks, and would break the standing rule that the lead never
  patches the report itself. Violations go back to synthesize.
- **Two preset rules deliberately off.** `ja-no-weak-phrase` flags
  hedging, but in JANUS a LOW-confidence hypothesis is *supposed* to read
  as uncertain — forcing assertive prose would make the report overclaim,
  the exact failure the Confidence/Basis labels prevent.
  `max-kanji-continuous-len` fires constantly on Red Hat product names.
- **Fails open in every direction**, as the only check depending on an
  external tool: English case, textlint not installed, preset missing, no
  report yet — all print a notice and exit 0. `npx` is invoked with
  `--no-install` so nothing downloads mid-investigation. **A notice means
  *not checked*, never *passed***: an early cut printed `OK: passes` when
  `npx --no-install` exited non-zero with empty stdout, i.e. claimed a
  pass for a check that never ran. Now any non-JSON or unexpected-exit
  result is a notice, with three regression tests behind it.
- **Quoted evidence is never linted.** `textlintrc.json` excludes
  BlockQuote / CodeBlock / Code / Table / Header via
  `textlint-filter-rule-node-types` — "improving" the wording of a quote
  that `quotecheck.py` matches byte-for-byte against its finding is
  falsification, not editing. Measured honestly, this filter is currently
  a no-op: the preset's own rules already skip those node types. It is
  kept as a backstop for rules added later (`prh` for terminology does
  match inside blockquotes), and the script says so rather than implying
  the filter is what protects the quotes.
- CI is unchanged — no npm install step, because the check degrades to a
  notice there.

## 0.21.0 — 2026-08-02

iac-author: a new static stage that builds the lab's Infrastructure-as-Code
with the `terraform` and `ansible` MCP servers, and hands it to lab-verify
to execute. The split is the point — authoring a `.tf` touches no
infrastructure, so it runs autonomously in the fan-out; *applying* it stays
entirely inside lab-verify's `review-queue/APPROVE_<id>.md` gate.

- **`agents/iac-author.md`** (sonnet, static). Looks every provider
  argument, version pin and module up in the registry rather than
  recalling it — a remembered argument name is the most common reason
  generated IaC fails at apply time, after the human has approved and
  started paying. Runs the pre-deploy constraint check *before* writing
  values (instance-type allowlist, GPU AZ availability, node disk ≥ 3×
  model size, image tags that actually exist), and writes `fmt`-ed,
  `validate`-d, `ansible-lint`-clean code into `cases/<id>/iac/`. An
  unconfirmed value is left un-defaulted with a `TODO(iac-author)` at the
  line, never filled with a plausible guess.
- **Static validation only**: `terraform fmt` / `init -backend=false` /
  `validate`, `ansible-lint`, `ansible-playbook --syntax-check`.
  `terraform plan` is forbidden in this stage alongside `apply` — plan
  needs real credentials and reads live state, which makes it a
  live-target read, not a syntax check.
- **lab-verify consumes `cases/<id>/iac/`** and is the only stage that
  executes it, as explicit Bash commands teed into `audit/` — so the
  command string is what the evidence chain hashes. It refuses to apply
  code whose `findings/iac-author.md` says `status: failed`, and the lead
  will not launch it before that file exists (approval covers applying
  the code; there is nothing to apply yet).
- **The tool-grant boundary is now mechanical.** `validate.py` gained
  `validate_tool_grants()`, which fails the build if any agent grants
  `mcp__ansible__ansible_navigator` (runs playbooks, and auto-retries with
  `--ee false` on a container error — changing execution semantics without
  the agent deciding to), `mcp__ansible__ade_setup_environment` (runs the
  host package manager), or either server as a wildcard. `mcp__terraform__*`
  is barred specifically because that server's read-only registry tool set
  gains `create_run` / `apply_run` the moment a user enables its enterprise
  tools with a token — a wildcard would inherit them silently. Grants are
  enumerated instead.
- **No Terraform state in context**, in both agents and the SKILL safety
  list: `terraform.tfstate` routinely holds plaintext credentials and
  findings are committed to git, so a single value comes from
  `terraform output <name>`. `cases/<id>/iac/` stays outside the evidence
  chain, as `artifacts/` does.
- Finding `Type` gained `constraint`; the reference table gained
  `terraform` and `iac` rows; `tracks: [iac]` composes
  `iac-author | synthesize` when reproducible IaC is the deliverable
  rather than a lab run.

## 0.20.2 — 2026-07-30

doc-search: propagate the 0.20.1 okp-mcp corrections into the agent that
actually runs. 0.20.1 fixed `skills/okp-doc-search/SKILL.md` only, but the
same guidance is inlined in `agents/doc-search.md` — the copy the pipeline
stage reads — so the wrong `/index.html` rule and the "query is required"
half-truth were still in force at run time.

- **`agents/doc-search.md` okp-mcp usage knowledge** now carries the
  trailing-slash rule (errata / CVE take a bare `/`, appending
  `/index.html` breaks them), the articles and CVE doc_id rows, the URL-as-
  doc_id nuance, and the lexical-query requirement.
- **Two new failure patterns** in the same agent: "Document not found"
  covers four causes and must be worked in order; a recent-topic negative
  is judged against the cutoff derived from `Issued`/`Updated` dates on
  real hits, not assumed to be a corpus gap.

Reminder for future edits: okp-mcp mechanics live in **two** places by
design (skill + inlined agent knowledge). Fixing one without the other
leaves the pipeline on the old text.

## 0.20.1 — 2026-07-30

okp-doc-search: correct three factual errors in the `get_document`
mechanics section, all re-verified against a live okp-mcp corpus.

- **`/index.html` is not universal.** Errata (`/errata/RHSA-YYYY:NNNNN/`)
  and CVE (`/security/cve/CVE-YYYY-NNNN/`) doc_ids end in a bare slash;
  appending `/index.html` to an erratum returns "Document not found". The
  rule is now stated as: use the result URL's path as-is, appending
  `/index.html` only when it does not already end in `/`. Errata, CVE and
  articles rows added to the doc_id table.
- **A missing `query` does not produce a nudge** — it returns
  `Document not found: <doc_id>` for a doc_id that resolves fine with a
  query. So does a query sharing no terms with the document, since
  retrieval is lexical.
- **A URL is accepted as doc_id** (the domain is stripped), but only when
  the remaining path already matches the doc_id form — previously
  documented as always failing.
- New "Document not found is ambiguous" recovery order: suffix form →
  missing query → non-matching query → genuinely unindexed.
- **Corpus-staleness principle re-scoped** — "content from the last few
  months is likely absent" was pessimistic (the corpus carried
  two-week-old errata when checked); the skill now says to derive the
  cutoff from the `Issued`/`Updated` dates on actual hits.

The rest of the skill was spot-checked at the same time and left as is:
the docs.redhat.com → doc_id conversion example resolves, docs.redhat.com
still 403s direct fetches, and both "whole URL as query" and "bare
solution number" do miss as documented.

## 0.20.0 — 2026-07-25

knowledge: bundle a read-only OpenShift triage reference, distilled from
the community `openshift-ops` plugin (4 skills) and re-scoped to JANUS's
read-only / approval-gated discipline. Every item is tagged 🔍 DIAGNOSTIC
(autonomous-safe on an approved lab) or ⚠️ REMEDIATION (report-only —
JANUS never mutates cluster state autonomously).

- **New plugin-bundled skill** `skills/ocp-triage-heuristics/SKILL.md` —
  layered triage, app failure-mode chains, operator status-triple + OLM
  lifecycle, node lifecycle, and upgrade gates.
- **Wired into fan-out** — relevant sections are copied into the briefs
  of investigation-planner, lab-verify, live-tracer, doc-search and
  synthesize, and into the upgrade-compat case type; 🔍/⚠️ tags are
  preserved through the copy.
- **Documented as a plugin-bundled reference**, distinct from the
  writable, project-local `janus-lessons` loop.

Source: `openshift-ops`, marketplace ecosystem-claude-plugins
(redhat-community-ai-tools/claude-plugins), Apache-2.0, author Eran Cohen.

## 0.19.1 — 2026-07-20

source-trace: two guardrails from case osc-112-lab-verify, where a
finding was marked VERIFIED off a source comment that was itself wrong,
and a proposal carried line numbers that had drifted between the casket
snapshot and upstream HEAD.

- **Basis semantics** sharpened: a code comment or doc string is the
  author's *intent*, not the code's *behavior*, and can be wrong — a
  claim resting on a comment is REASONED at most; a VERIFIED behavioral
  claim needs the executable code path itself (or an execution result),
  never a comment asserting it.
- **Line numbers are pinned to the casket snapshot, not HEAD**: casket
  indexes a specific commit whose file structure and line numbers can
  differ from current upstream HEAD. State the casket ref (SHA/NVR) on
  any `file:line` citation, and flag a load-bearing line number for
  github-trace to confirm against HEAD before it ships in a report.

Both are also captured as transferable `janus-lessons` entries (the
project-local ledger copied into stage briefs at fan-out).

## 0.19.0 — 2026-07-20

guardrails: close two AI-runaway gaps the existing checks left open,
raised in review — an AI that generates settings without confirming
they aren't deprecated, and reliance on GitHub URLs that resolve but may
be inaccurate. Both were guidance living in agent prose; this makes them
named send-back gates the lead enforces.

- **`C1/currency`** — a report that recommends a configuration, feature,
  flag, or API with no lifecycle check against the target version is
  sent back to doc-search. doc-search gains a **Currency / deprecation
  check** phase (parallel to the pre-deploy constraint check): any
  setting the report would recommend must be confirmed against official
  release notes / lifecycle docs (deprecated / removed / superseded)
  before it becomes a finding; an unconfirmable one rides as ASSUMED,
  never HIGH. Trusted-doc-path principle — only official sources
  ground a recommendation.
- **`C1/source-of-truth`** — a load-bearing source-content claim resting
  only on a GitHub URL while a `casket` server is connected is sent back
  to source-trace for corroboration against the own-server source index.
  github-trace's rule is strengthened: a resolving GitHub URL is not an
  accurate one (wrong line, build divergence, plausible-but-wrong page),
  so a source-content claim is at most REASONED-about-upstream on GitHub
  alone and must be casket-corroborated before a HIGH downstream
  conclusion. Own-server-source-of-truth principle, complementing
  urlcheck.py (which catches only dead URLs, not inaccurate live ones).

## 0.18.0 — 2026-07-19

pipeline: catch version-provenance drift mechanically — a fact observed
at one product version reworded into a claim about another. The gap the
existing integrity checks left open: the hash chain sees file edits, the
quote check sees mutated verbatim quotes, but neither catches a finding
or report that silently attributes a fact to the wrong OCP/RHEL/CNV
version. Staged rollout — anchor + one precise hard-FAIL now, per-finding
`Applies-to` fields deferred until warnings show they're needed.

- **`scripts/versioncheck.py`** (stdlib-only, offline, like the other
  three) walks a case's findings and report. **One hard FAIL**: a source
  location cited with no version anywhere in its Ref (no NVR, casket
  path, or commit sha) — which version was read is unrecoverable. Sent
  back **under the new `C2/version` sub-code**. Everything else is a
  warning the lead judges: a Detail/Ref pair crossed *within one product
  family* (Detail says 4.16, Ref pins 4.18), or a finding/report version
  in a scoped family but off-scope.
- **`version_scope` in `case.yaml`** (optional) — the version(s) a case
  turns on, grouped by product (`OCP: ["4.16"]`); a z-stream matches its
  minor (`4.16` covers `4.16.55`). It anchors the scope/attribution
  warnings; absent it, only the unpinned-citation FAIL runs.
- **Family-anchoring keeps the signal clean** — version tokens are
  grouped by major component, so kernel `5.14`, image tags (`427.105.1`),
  and RPM releases never get compared against an OCP minor. 4-octet IPs
  are excluded from token extraction outright.
- Wired into Step 7 as the fourth mechanical pre-check; `C2/version`
  added to the C2 gate's send-back vocabulary; self-tests extended.

## 0.17.0 — 2026-07-19

pipeline: consolidate the seven step-7 acceptance gates into two
judgment gates. Prompted by the "add as little process as you can"
lens from *Project management at Big Tech* (Pragmatic Engineer) — where
a mechanical check already exists, the human's read of the report
should not repeat it.

- **Step 7 gates G1–G7 → C1/C2** — the lead's read of `report.md`
  collapses from seven passes to two: **C1 GROUNDING** (is every claim
  anchored to evidence at the right strength?) absorbs the old
  G1-REF/G2-URL/G3-SPECULATION/G4-BASIS; **C2 COMPLETENESS & FIDELITY**
  (is the report structurally complete and are identifiers/quotes
  reproduced exactly?) absorbs G5-COMPLETE/G6-ARTIFACTS/G7-QUOTE.
  Failure coverage is unchanged — every old trigger survives either as
  a mechanical pre-check (urlcheck/quotecheck) or as a named send-back
  sub-code (`C1/ref`, `C1/url`, `C1/basis`, `C1/spec`, `C2/section`,
  `C2/artifact`, `C2/quote-absent`, `C2/quote-mismatch`). The send-back
  vocabulary keeps the diagnostic granularity of the old seven gates;
  only the reviewer's entry points shrink.
- **Loop-stop granularity moved to the sub-code** — "same gate fails
  twice → NEEDS_HUMAN" is now "same *sub-code* fails twice", preserving
  the old behavior (a specific unresolved defect recurring) under the
  coarser gates rather than stopping on any C1 repeat.
- **Companion updates** — `synthesize.md` (G7-QUOTE→C2/quote,
  G4-BASIS→C1/basis), `urlcheck.py`/`quotecheck.py` docstrings and
  send-back messages, and README gate prose all track the new codes.

## 0.16.1 — 2026-07-19

urlcheck: a second false-live/false-dead gap, the mirror of 0.15.1 —
this time a live host wrongly reported dead.

- **`urlcheck.py` connection-reset classification** — `issues.redhat.com`
  resets automated clients (anti-automation), which `check()` was
  lumping into the catch-all `unreachable` → hard **G2-URL FAIL**, so
  any report citing an OCPBUGS-/RHEL- Jira URL risked a spurious
  send-back (and pressure to drop a valid citation). A connection
  *reset* proves the host resolved and completed the TCP handshake — it
  is provably live — so it is now a non-blocking `warn`, alongside
  5xx/timeout. Unresolvable-host and connection-*refused* stay hard
  FAILs. Found by a case (OCPBUGS-4077
  reported dead while returning HTTP 200 by hand). Fail-open, stdlib-only.
- **selftest.py** — two cases added: a reset from a live host warns (not
  FAILs); a connection refused stays a hard FAIL.

## 0.16.0 — 2026-07-19

Keep facts from mutating mid-collaboration, on both paths: a stage
accidentally overwriting another stage's findings file, and the
telephone-game drift where synthesize subtly rewrites a fact while
copying it into the report.

- **Fan-in write-lock** — `chain.py lock|unlock`: at step 6 the lead
  drops the write bits on the fact base (`case.yaml`, `findings/*.md`,
  `audit/*`). New PreToolUse hook `hooks/evidence-lock.py` denies
  tracked Write/Edit calls against locked files with an explanation
  (instead of a bare permission error an agent might chmod around).
  The chain detects rewrites after the fact; the lock prevents the
  accident. `unlock` is the lead's explicit escape hatch
  (unlock → edit → re-seal → lock). Fail-open, stdlib-only.
- **`quotecheck.py` + gate G7-QUOTE** — the report carries its
  load-bearing facts as attributed verbatim blockquotes
  (`> …` / `> — findings/<stage>.md`); the script verifies each quote
  appears word-for-word (whitespace-normalized) in the file it cites.
  A mutated quote or fabricated attribution FAILs → send-back under
  the new G7-QUOTE gate (step 7 mechanical pre-check #3). synthesize's
  template and rules now require the quote convention.
- **selftest.py** — lock/deny/unlock round-trip and quotecheck
  extraction/mutation/missing-file/no-quotes cases (24 checks total).

## 0.15.1 — 2026-07-18

urlcheck: close a false-live gap found by a tamper/fabrication test case
against a real completed investigation.

- **`urlcheck.py` login-redirect detection** — access.redhat.com
  302-redirects some non-existent/gated paths into the SSO login flow,
  which returns 200; following that redirect made a dead reference look
  live. `check()` now inspects the final URL after redirects and
  classifies a landing on a login/SSO host (or `/auth|/oauth|/saml|…`
  path) as **gated** — existence not content-confirmed, reported
  separately, never counted as a clean live URL and never a hard FAIL.
  401/403/429 fold into the same `gated` class. Canonical fabricated
  errata IDs (e.g. `RHSA-2099:9999/` → 404) still FAIL as before; the
  real 18-URL report regresses clean at 18/18 live.
- **selftest.py** — added offline unit tests for `_is_login` and for
  `check()`'s gated-vs-dead classification (monkeypatched `_request`,
  no network), alongside the existing chain tamper/ledger-edit tests.

## 0.15.0 — 2026-07-18

pipeline: tamper-evident evidence chain — blockchain-style integrity
checking for case evidence:

- **`skills/janus/scripts/chain.py`** (stdlib-only) — per-case
  append-only hash ledger `cases/<id>/chain.jsonl`: each record holds a
  sealed file's sha256 plus the previous record's hash, so post-hoc
  edits to evidence are detectable (visible, never impossible —
  legitimate revisions append new records). `seal` / `verify` CLI;
  flock-serialized appends survive parallel stage writes;
  `artifacts/` (vmcore binaries) stays outside the chain as it stays
  outside git.
- **`hooks/evidence-chain.py`** (PostToolUse, fail-open) — auto-seals
  every Write/Edit into the evidence set (`case.yaml`,
  `findings/*.md`, `results/*.md`, `audit/*`, `verdict.md`); sealing
  never depends on agent diligence (the "make the signal external"
  principle).
- SKILL.md wiring: step 6 verifies+seals the chain before synthesize
  reads findings; step 7 runs `verify` as a mechanical pre-check before
  the named gates (FAIL → `NEEDS_HUMAN_<id>.md`, never quietly
  repaired); verdict.md is sealed after the human writes it, anchoring
  self-improver's ground-truth metrics. New "Evidence chain" section +
  case-tree entry.
- **`skills/janus/scripts/urlcheck.py`** (stdlib-only) — mechanical
  reference-URL liveness check backing gate G2-URL, run as a step-7
  pre-check on `results/report.md`: 404/410 or an unresolvable host is
  a provably fabricated citation (send-back under G2-URL); 401/403/429
  count as reachable (login-walled), 5xx/timeouts warn without
  blocking, and a fully-unreachable network downgrades to a notice —
  air-gapped okp-mcp installs stay usable.

## 0.14.0 — 2026-07-15

deck: pptx quality items C2–C4 from a case's follow-up list (C1 —
body() run-level sizes — had already shipped in 0.12.0):

- **`d.add_code_block(slide, l, t, w, code, lang=…)` (C2 + C4)** — dark
  (#1E1E1E) ROUNDED_RECTANGLE code panel with VS Code Dark+ per-run
  syntax colors (yaml / bash / none), corner radius pinned small
  (`adjustments[0]=0.05`, adj 5000 ≈ 5% — the theme default is far too
  round), every line forced `PP_ALIGN.LEFT` (theme defaults can center
  shape text), auto-height from line count, `Courier New` mono (maps to
  Liberation Mono on Linux LibreOffice). The code stays real text —
  editable in pptx, copy-pastable from the PDF. Verified end-to-end:
  YAML/bash specs → pptx → PDF render with correct colors, JP comments
  in CJKjp, LiberationMono embedded.
- **body() overflow rule (C3)** — new gotcha #9: cap 16pt head / 14pt
  detail, max 5–6 pairs per slide, split beyond that; `body(tight=True)`
  compresses spacing to 1pt before/after. `body()` now warns on stderr
  when the caps are exceeded (build still succeeds); the rendered-PDF
  check remains the real catch.
- build_deck.py: `add_code_block` exposed as a spec op; `code:` values
  are verbatim (no `$today` expansion inside snippets). Date gotcha
  renumbered to #10.

## 0.13.0 — 2026-07-15

deck: declarative builds — writing a fresh Python build script per deck
was the remaining per-deck toil:

- **`scripts/build_deck.py`** — build a pptx from a YAML/JSON deck spec
  (`python3 scripts/build_deck.py deck.yaml`). Each slide is
  `layout:` + a `do:` list of `- <decklib method>: {kwargs}` entries
  (text/body/prose/disclaimer/fit/move/clear/picture/svg/refs/table/
  add_textbox); top-level keys cover template, output, named colors,
  `master_replace`, `keep_slides`, `move_to_end`. Iterating on a deck is
  now editing data, not rewriting code; the Python API stays as the
  escape hatch for what the ops can't express.
- The driver **enforces the gotchas instead of instructing them**:
  `refs` is reordered to run last on its slide (gotcha #7); a wrong
  placeholder `idx` fails loudly with the layout's available idx list
  (raw decklib silently no-ops); `$today` expands to the build date
  (gotcha #9); colors resolve from a named palette or hex; paths resolve
  relative to the spec file.
- SKILL.md: the spec build is the default step 3 (verified end-to-end:
  build → topdf → render, JP fonts intact); the direct-decklib path moved
  to 3b. New prerequisite: `pyyaml`.

## 0.12.0 — 2026-07-15

Pipeline knowledge from a GPU / model-serving case (deploy-then-discover
constraints cost hours of rebuild; written generically — the driving case
IDs stay in the project-local janus-lessons file):

- **doc-search: pre-deployment constraint check** — a new explicit phase
  for GPU / model-serving cases: ROSA Classic Marketplace-AMI
  instance-type allowlist (`rosa list instance-types` listing a type does
  not prove the AMI permits it — self-managed OCP has no such limit; the
  distinction must be stated in findings), GPU AZ availability, node disk
  ≥ 3× model size, serving-image quantization support (e.g. MXFP4). Plus
  a matching failure pattern.
- **lab-verify: pre-deploy gate + model-serving patterns** — confirm the
  doc-search constraint check ran before provisioning GPU/model-serving
  labs; never guess a serving-image tag (list running images with
  `oc get servingruntime -A -o custom-columns=...` and reuse a proven
  one — a guessed vLLM tag ends in ImagePullBackOff, and the same
  existence check applies when bumping an image in IaC); ModelCar disk
  ≥ 3× model size; endpoint clients (e.g. NeMo Guardrails
  `openai_api_base`) target the vLLM container port 8080, not the KServe
  Service port 80.
- **source-trace: TrustyAI guardrails dual-path pattern** — always trace
  both GuardrailsOrchestrator (FMS, legacy) and NemoGuardrails
  (recommended, RHOAI 3.4+), cross-check doc-search for the recommended
  path, and label which implementation each finding applies to; plus a
  generic parallel-implementations failure pattern.
- **synthesize: format-compatibility risk rule** — model/tool-selection
  hypotheses must name model-specific response-format interop risks
  (e.g. a Harmony-format model vs a guardrails self-check yes/no parser)
  explicitly, and list unverified integrations as gaps.
- **decklib: `body()` stamps paragraph-level default sizes** — run-level
  `rPr sz` was already set; `body()` now also writes `pPr/defRPr sz` at
  both levels so renderers that resolve from the paragraph default can't
  fall back to the theme size.

## 0.11.0 — 2026-07-13

deck skill improvements from a case's IMPROVE feedback
(`review-queue/IMPROVE_2026-07-13-deck.md`; items 1–5 shipped, item 6 —
JANUS-report→slide semi-automation — deferred):

- **`d.refs(slide, items)` — overlap-safe reference footnotes** (was a local
  function in each build script). Call it last on a slide: it estimates the
  *rendered-text* bottom of the content (not the placeholder box, which often
  stretches to the slide bottom), places the refs in the free zone above the
  bottom margin, and with 3+ refs or too little room auto-compacts them into
  one wrapped `a | b | c` line a point smaller. Default width stays clear of
  the bottom-right footer chrome. Placement rules are keyword args, not a
  config file.
- **`d.prose(slide, idx, text)` — bullet-free narrative paragraphs.**
  `\n\n` splits spaced paragraphs, single `\n` is an in-paragraph line break;
  fixes `body()` rendering blank lines as empty ▸ bullets (公式見解 slides).
- **`d.svg(slide, src, l, t, …)` — one-call SVG embedding** (path or markup),
  rendered via svgtools/rsvg-convert with optional `light=True` recolor to the
  template palette; replaces the manual SVG→rsvg-convert→picture() dance. The
  svgtools CLI also accepts a bare `.svg` file (documented; already worked).
- **`d.disclaimer(slide, idx, conditions, notes)`** — the standard disclaimer
  pattern: conditions as bullets, notes as smaller grey non-bulleted ※-lines.
- **SKILL.md gotchas #6–#8**: `\n\n`-in-`body()` empty bullets → use `prose()`;
  fixed-top footnotes overlap full-height bodies → use `refs()` last; don't
  hard-code slide numbers in build-script comments — section names only.

All verified visually against the consulting template (5-slide smoke deck →
PDF → page render, including the compact-refs and full-height-body cases).
## 0.10.0 — 2026-07-12

Patterns adopted from [aws/agent-toolkit-for-aws](https://github.com/aws/agent-toolkit-for-aws):

- **Deterministic secret-safety PreToolUse hook.** The "no secret material
  in context" and "JANUS never mutates an AWS support case" invariants were
  prompt-level only; `plugins/janus/hooks/secret-safety.py` now denies them
  mechanically at the harness level: bulk secret dumps
  (`oc/kubectl get secret -o yaml|json`, `oc extract secret`,
  `aws secretsmanager get-secret-value`) and AWS support-case write
  commands. Scoped `-o jsonpath` single-key reads still pass. Findings and
  reports are committed to git, so dumped credentials would persist there —
  this closes the Bash side path that MCP tool grants could not cover.
- **Repo validator (`scripts/validate.py`).** Stdlib-only, CI-friendly
  checks for what the team-developer agent previously audited by judgment:
  marketplace ↔ plugin source paths, plugin.json/.mcp.json/hooks.json
  schema, SKILL.md and agent frontmatter (kebab-case name matching
  directory/filename), hook scripts existing, every SKILL.md pipeline
  stage having an agent definition (and vice versa), and CLAUDE.md
  @-references resolving.
- **doc-search recognizes the awslabs servers' successor.** AWS designated
  the Agent Toolkit for AWS as the successor to awslabs/mcp. When its
  managed `aws-mcp` server is registered, doc-search prefers its no-auth
  `search_documentation` / `retrieve_skill` over aws-docs; `call_aws` and
  `run_script` (live API access, script execution) are deliberately never
  granted to the static stage. The 0.9.0 awslabs servers keep working —
  this is a forward-compatibility path, not a migration.

## 0.9.0 — 2026-07-12

- **doc-search gains the ROSA/AWS layer via three AWS MCP servers.** The AWS
  mirror of the existing mslearn (ARO/Azure) integration, from
  [awslabs/mcp](https://github.com/awslabs/mcp): `aws-knowledge` (hosted,
  read-only, no auth — cross-searches AWS docs/blogs/What's New/API refs),
  `aws-docs` (read-only, no credentials, via `uvx`), and `aws-support`
  (needs AWS credentials + a Business/Enterprise plan). doc-search now
  covers ROSA-the-managed-service questions (supported versions, AWS-SRE
  responsibility split, AWS quotas/VPC/IAM/EC2 limits) the same way mslearn
  covers ARO, while OpenShift-the-product questions stay with okp-mcp.
- **aws-support is granted only its read-only `describe_*` tools.** The
  case create / reply / resolve / attachment-upload write tools are
  deliberately withheld from the doc-search agent — JANUS never mutates an
  AWS support case, keeping the read-only invariant intact.
- All three servers are **optional and environment-specific** — not bundled
  with the plugin. doc-search uses whichever are connected and skips the
  rest silently, noting the gap. Registration commands are documented in the
  README and the skill's MCP-dependencies section.

## 0.8.2 — 2026-07-11

- **source-trace is now positioned as opportunistic.** casket-mcp is an
  unpublished, environment-specific server, so most installs won't have
  it. The lead's preflight already dropped unreachable stages; the skill
  now says explicitly that source-trace's absence is the normal state —
  drop it silently, note the gap once in the report, and don't surface
  setup instructions or treat the case as degraded. Public-facing
  descriptions (plugin.json) no longer name casket as a dependency.

## 0.8.1 — 2026-07-11

- **source-trace: adopt casket's 2026-07-11 phase-id rename.** casket-mcp
  renamed its phase ids from `A/B/C/D` to `a`/`a-rpm`/`b`/`b-operand`, and
  added two new operator-catalog phases `b-certified`/`b-community`.
  source-trace's phase-enumeration guidance, Gaps wording, and the CNV
  multipath reusable pattern now use the new ids.
- **source-trace: new reusable pattern for CNV virt-core downstream gaps.**
  Records that casket's `b-operand` virt-core sources track the public
  upstream tag only (not the true downstream build delta — a deliberate
  casket scope decision, case cnv-downstream-gap 2026-07-11); the fallback
  is errata/Jira or internal access, not a false negative from the
  upstream tree.

## 0.8.0 — 2026-07-11

- **New conditional stage: jira-trace.** Jira ticket deep-dive (e.g. Red
  Hat Jira `RHEL-NNNNN` / `OCPBUGS-NNNNN`) via
  [sooperset/mcp-atlassian](https://github.com/sooperset/mcp-atlassian),
  launched by the lead at fan-in when another stage surfaces a ticket
  key no stage can open — the gap seen in the scsi3pr-multipath case
  (RHEL-65852, RHEL-118722 stayed uninvestigated). Reads ticket fields,
  comment threads, changelogs, clone chains, and attachments;
  `fixVersions` is treated as intent, never as shipped-in-build proof
  (that stays source-trace's call). Strictly read-only: the agent's
  allowlist contains only read tools, and the server is registered with
  `READ_ONLY_MODE=true` as the second boundary.
- doc-search and github-trace now record unopenable Jira keys in Gaps
  (fixed format) so the lead can trigger the follow-up.

## 0.7.0 — 2026-07-11

Working-method discipline: make the pipeline's quality behavior explicit
and enforceable, so output quality no longer depends on which model sits
in each seat.

- **Evidence-basis labels.** Every finding now carries
  `Basis: VERIFIED | REASONED | ASSUMED` alongside Confidence —
  tool-output-backed vs. inferred vs. carried-in. Promotion requires new
  evidence; each stage defines what VERIFIED means for its tools.
- **Named report-acceptance gates.** The lead's quality check is six
  named gates (G1-REF … G6-ARTIFACTS) with mechanical send-back to
  synthesize; the same gate failing twice escalates to `NEEDS_HUMAN_*`.
- **Verbatim stage contract.** The lead copies a fixed six-line contract
  (file-write-first, Basis labels, gap-vs-negative, fallback-before-
  giving-up) into every stage brief, so core rules arrive even if an
  agent skims its own definition.
- **Causation gate (crash-analyze).** A `crash-cause` finding requires
  "X causes Y because Z" with X and Y observed in this vmcore; a missing
  mechanism Z caps the finding at MEDIUM as correlation.
- **Failure-pattern catalogs.** doc-search and source-trace gain compact
  `symptom → wrong move → correct move` catalogs seeded from real case
  history (snippet-only conclusions, corpus-gap vs. negative,
  cross-layer misses, timeout handling).
- **Project-local lessons loop.** `.claude/skills/janus-lessons/SKILL.md`
  is created per project (never overwritten by plugin updates); the lead
  banks human-approved lessons there and injects relevant ones into
  stage briefs; self-improver promotes lessons recurring across ≥2 cases
  into the owning agent's catalog.
- **synthesize** enforces Basis: HIGH hypotheses need ≥1 VERIFIED
  finding (or 2+ independent REASONED from different stages), reports
  the basis distribution, and never promotes a label it cites.
- **Reliable fan-in.** Fix for a real handoff loss (source-trace wrote
  its findings file but the lead never picked it up): `SendMessage` is
  now actually in every stage agent's tools allowlist (the contract
  demanded it but no agent had it), and the lead treats the findings
  file on disk — not notifications — as the authoritative completion
  signal, re-checking `findings/*.md` frontmatter on every wake.
- Intake now verifies each composed stage's MCP server is connected
  (`claude mcp list`); a stage with an unreachable server is dropped
  from the composition and recorded as a gap instead of launched to
  fail.

## 0.6.2 — 2026-07-10

- doc-search: Microsoft Learn (mslearn MCP) for the ARO/Azure layer,
  with an okp-vs-mslearn division-of-labor rule.
- deck: bundled brand template removed (not redistributable); the skill
  now requires a user-supplied .pptx template.
- MIT LICENSE; README setup guidance for all non-casket MCP servers.

## 0.6.1 — 2026-07-10

- lab-verify: linux-mcp read-only node/VM diagnostics (journald,
  systemd, processes, network, storage — local or over SSH), registered
  with `LINUX_MCP_TOOLSET=fixed` as the read-only safety boundary.

## 0.6.0 — 2026-07-10

- New conditional stage **github-trace**: upstream PR/issue/commit
  deep-dive, launched at fan-in when another stage surfaces a GitHub
  reference it cannot open.
- Gap-driven follow-up at fan-in: the lead reads each findings file's
  Gaps and may launch up to 2 static follow-up stages (one round).

## 0.5.x — 2026-07-09 .. 07-10

- 0.5.5: source-trace layer-coverage check (Phase B + Phase D),
  large-tree timeout fallback (scope reduction, never give up),
  version-diff as a first-class method, stricter negative-result
  criteria.
- 0.5.4: source-trace emits GitHub permalinks (INDEX.tsv repo+SHA).
- 0.5.3: reports preserve artifact names verbatim and human-verifiable
  URLs.
- 0.5.2: okp-doc-search skill (query construction, doc_id rules).
- 0.5.1: okp-mcp usage knowledge folded into doc-search.
- 0.5.0: active-team.md folded into the janus SKILL; case.yaml intake
  contract documented.

## 0.4.x — 2026-07-08 .. 07-09

- OpenShift-wide rebrand (research & investigation pipeline, not only
  crash forensics); agent-definition hardening; SKILL deduplication;
  deck skill imported.

## Earlier

Pre-plugin history (full JANUS repo: SPEC/PLAN, labs, cases,
self-improvement loop) lives in the git log before `plugin-slim`
(bceeb62).
