# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A Claude Code **plugin marketplace** containing one plugin (`janus`) — an
OpenShift/RHEL/CNV research & investigation pipeline. There is no
application to build and no third-party dependencies: the deliverable is
prompts (Markdown) plus a handful of stdlib-only Python scripts. Editing
this repo means editing agent/skill prompts far more often than code.

## Commands

```bash
python3 scripts/validate.py              # repo consistency checks — run before every commit
python3 scripts/selftest.py              # offline self-tests for the plugin's bundled scripts
python3 scripts/sync-agy-agents.py --check    # Antigravity manifest/hooks in sync (validate.py runs it too)
python3 scripts/sync-agy-agents.py --tracked  # regenerate them after editing plugin.json or hooks/hooks.json
```

`.github/workflows/ci.yml` runs `validate.py` and `selftest.py` on every
push and PR; `validate.py`'s `validate_dual_host_sync()` covers the
`--check`. All are stdlib-only and offline (no network, no MCP servers).

`selftest.py` has no test filter. Its test functions are `test_chain`,
`test_findings_truncation_hook`, `test_retire`, `test_evidence_drift_hook`,
`test_lock`, `test_evidence_shell_hook`, `test_approvalcheck`,
`test_hook_error_log`, `test_quotecheck`, `test_outline`,
`test_source_capture_hook`, `test_urlcheck`,
`test_versioncheck`, `test_caselint`, `test_linkcheck`, `test_anchors`,
`test_prosecheck`, `test_reportlint`, `test_sendback`, `test_gates`,
`test_findings`, `test_gslides`, `test_jpfont`, `test_close`,
`test_mcp_boundary_hook`, `test_pipeline`, `test_obsidian_export`,
`test_md2pdf_staging`, `test_ope_pdf` and
`test_validate_progressive_disclosure`. To run one in isolation:

```bash
python3 -c "
import importlib.util
spec = importlib.util.spec_from_file_location('st', 'scripts/selftest.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
m.test_chain(); print('failures:', m.failures)
"
```

The integrity scripts are also CLIs, run against a case directory
(`gates.py` runs all eight step-7 checks in one call and prints only what
is not a clean pass; `caselint.py` runs at intake, before any stage).
`pipeline.py` wraps the lead's mechanical steps around them (see
Architecture), and `agy_pipeline_workflow.py` runs the same Phase 2 as an
Antigravity `run_workflow` template:

```bash
python3 plugins/janus/skills/janus/scripts/pipeline.py init <id> --mode theme|artifact [--theme ...] [--tracks a,b]
python3 plugins/janus/skills/janus/scripts/pipeline.py brief cases/<id> <stage> [--after P | --supplement-of P] [--append FILE]
python3 plugins/janus/skills/janus/scripts/pipeline.py status cases/<id> [--json]
python3 plugins/janus/skills/janus/scripts/pipeline.py freeze cases/<id> [--failed STAGE --reason TEXT]
python3 plugins/janus/skills/janus/scripts/pipeline.py usage cases/<id> <run> --total-tokens N [--tool-uses N --duration-ms N --ended-at now]
python3 plugins/janus/skills/janus/scripts/pipeline.py metrics cases [--json]
python3 plugins/janus/skills/janus/scripts/pipeline.py handoff cases/<id> --status done|needs_human
python3 plugins/janus/skills/janus/scripts/agy_pipeline_workflow.py cases/<id> --stages a,b [--dry-run]
python3 plugins/janus/skills/janus/scripts/caselint.py cases/<id>
python3 plugins/janus/skills/janus/scripts/gates.py cases/<id> [--skip urlcheck] [--verbose]
python3 plugins/janus/skills/janus/scripts/reportlint.py cases/<id> [report.md]
python3 plugins/janus/skills/janus/scripts/sendback.py record|status cases/<id> [sub-code ...]
python3 plugins/janus/skills/janus/scripts/findings.py lint|digest cases/<id>
python3 plugins/janus/skills/janus/scripts/chain.py verify cases/<id>
python3 plugins/janus/skills/janus/scripts/chain.py seal|lock|unlock cases/<id> [file ...]
python3 plugins/janus/skills/janus/scripts/chain.py close cases/<id> [--status done|needs_human|failed]
python3 plugins/janus/skills/janus/scripts/quotecheck.py cases/<id>/results/synthesis.md
python3 plugins/janus/skills/janus/scripts/quotecheck.py cases/<id>     # findings vs source captures
python3 plugins/janus/skills/janus/scripts/outline.py cases/<id>/audit/source-<NNN>-….md
python3 plugins/janus/skills/janus/scripts/urlcheck.py cases/<id>/results/synthesis.md
python3 plugins/janus/skills/janus/scripts/versioncheck.py cases/<id>
python3 plugins/janus/skills/janus/scripts/obsidian_export.py cases/<id> --vault NAME|PATH [--pdf]
```

## Tracked repo vs. local state — read this before editing

`.gitignore` excludes `/.claude/`, `/cases/`, `/labs/`, `/review-queue/`,
`/intake/`, `/docs/`, `/tools/`, `/schema/`, `/teams/`. Only
`plugins/janus/`, `scripts/`, `.claude-plugin/`, `.github/`, and the
top-level docs actually ship.

This matters constantly: `.claude/agents/` holds ~20 agent files from the
local install and full-history branch, while **only the 13 files in
`plugins/janus/agents/` are the plugin**. Editing `.claude/agents/*.md`
changes nothing that ships. Same for `.claude/skills/janus-lessons/` —
that is deliberately project-local (plugin updates must never overwrite
it), not a plugin skill.

## Architecture

Claude Code itself is the runtime. The **lead session** (driven by
`plugins/janus/skills/janus/SKILL.md`, the `/janus` skill) orchestrates;
each agent in `plugins/janus/agents/` is one **stage**. Stages never call
each other — they are connected only by files on disk.

```
{ doc-search, source-trace, crash-analyze, cluster-diag,
  iac-author | [human-approved] lab-verify }
  [+ github-trace / jira-trace / lore-trace follow-ups, budgeted]
  | synthesize [| localize]
```

13 agents ship: 11 pipeline stages (the diagram) plus two periodic
agents outside it.

- **`cases/<id>/findings/<stage>.md` is the data plane.** Every stage
  writes its findings file first, *then* sends a completion message; the
  lead treats the file on disk — not the message — as the completion
  signal. A universal finding format (YAML frontmatter + `F<N>:` blocks
  with Confidence/Basis/Ref) is what makes stages composable.
- **github-trace, jira-trace and lore-trace are conditional follow-ups**,
  launched at fan-in when another stage surfaces a PR/issue, Jira key, or
  upstream kernel commit / LKML thread it cannot open. Include them up
  front only if the case question itself names one.
- **cluster-diag is a live read, not a dynamic stage.** It queries a real
  cluster through openshift-mcp, so it runs only from the `cluster` track
  on the `cluster_context` the human approves at step 2 (`caselint.py`
  fails a `cluster` track without one). It never mutates: grants on the
  OpenShift server are allowlisted by `validate_cluster_read_grants()`
  (which also bars `configuration_view` everywhere), and
  `hooks/mcp-boundary.py` denies kubeconfig/Secret reads and mutating
  tools at call time. `APPROVE_<id>.md` stays lab-verify's.
- **The lead's mechanical steps are a script, its judgment is not.**
  `pipeline.py` does case creation (`init` writes, seals and caselints
  `case.yaml`), deterministic stage briefs (`brief` renders SKILL.md's
  Stage contract verbatim with paths resolved, the stage's playbook
  paths, and the `mode:` report template for synthesize, into
  `audit/briefs/`), `status`, the fan-in `freeze` (lint → chain verify →
  `audit/anchor-map.tsv` → seal → lock) and the `handoff` close. Which
  stages to compose, which gap to follow and whether a gate passes stay
  with the lead. Details: `skills/janus/references/pipeline-cli.md`.
- **Follow-ups run in a budgeted convergence loop**, not a fixed cap
  (the old 1-round / 2-stage limit is gone). Each follow-up is a hop
  from the stage whose gap it closes (`brief --after P` /
  `--supplement-of P`); the loop stops when every primary objective has
  VERIFIED evidence, when `max_stage_runs` investigation runs are spent
  (default 8; relaunches, synthesize and localize are free), when the
  parent sits at `max_depth` (default 3), or when no routable gap is
  left. Both limits live in `case.yaml`, are validated by `caselint.py`
  and enforced by `pipeline.py brief`, which refuses an over-budget hop;
  raising one is the human's call.
- **synthesize reasons in English, localize translates.** The report is
  always drafted in English; when `report_language` ≠ `en`, localize
  turns `results/synthesis-en.md` into `results/synthesis.md`. The split
  is deliberate — keep it.
- **source-trace is opportunistic** — casket-mcp
  ([ocp-source-collector](https://github.com/nogunix/ocp-source-collector))
  is environment-specific, so not every install has it. Its absence is
  the normal state: drop the stage silently, do not treat the case as
  degraded.
- **iac-author and lab-verify are one lab split at the execution
  boundary.** Authoring IaC changes no infrastructure, so iac-author is
  static and autonomous; applying it is the whole of lab-verify, behind
  the approval gate, via explicit Bash so the command lands in `audit/`
  and the evidence chain. Agent tool grants for the terraform/ansible MCP
  servers are **enumerated, never wildcarded**, and the two executing
  ansible tools (`ansible_navigator`, `ade_setup_environment`) are granted
  to no agent — `validate.py`'s `validate_tool_grants()` fails the build
  otherwise. `mcp__terraform__*` is barred because that server gains
  `create_run`/`apply_run` once a user enables its enterprise tools.
- **self-improver and upstream-adviser sit outside the pipeline**, feeding
  human-gated proposals into `review-queue/`. Both are advisory —
  upstream-adviser never opens an issue, PR or mailing-list patch itself.
- **Two hosts, one source.** The plugin runs under Claude Code and
  Antigravity (`agy`). The Claude Code files are the source of truth:
  `.claude-plugin/plugin.json` → `plugins/janus/plugin.json` and
  `hooks/hooks.json` → `plugins/janus/hooks.json` are *generated* by
  `scripts/sync-agy-agents.py --tracked` (never hand-edit them;
  `validate_dual_host_sync()` fails on drift), and its default mode also
  writes gitignored `.agents/` overrides (tools mapped, `model:` rewritten)
  plus `.agents/rules/janus-orchestrator.md` from `rules/AGENTS.md`, the
  Antigravity Planner/Executor split. Antigravity host notes live in
  `skills/janus/references/antigravity-host.md`.

Model assignment: light stages (including localize) are `sonnet`;
crash-analyze, lab-verify, synthesize, self-improver and upstream-adviser
are `inherit`, so they run on the session's model (Opus when the lead is
Opus, Sonnet in Sonnet-only environments such as Vertex AI). Antigravity
does not resolve family aliases, so `scripts/sync-agy-agents.py` rewrites
each generated override to `model: pro` (its `PRO_AGENTS`) or
`model: inherit`. Each findings file records
the resolved model that actually ran (`model:`); see the Model strategy
table in `SKILL.md` before changing it. Assignments name a **family alias**
(`opus` / `sonnet` / `haiku` / `inherit`), never a versioned ID, so a model
release needs no edit here — `validate.py`'s `validate_model_aliases()`
fails on an agent `model:` that is not an alias and on any
`claude-<family>-<N>` ID shipped in agents, skills, scripts or hooks.

### Quality is enforced by mechanism, not by the model

The central design premise is that investigation quality must survive a
model swap. Understanding these before editing agent prompts avoids
accidentally removing load-bearing discipline:

- **Basis labels** — `VERIFIED | REASONED | ASSUMED`, promoted only by new
  evidence. A HIGH-confidence hypothesis needs a VERIFIED finding behind it.
- **Two judgment gates at handoff** — C1 GROUNDING and C2 COMPLETENESS &
  FIDELITY. Failures go back to synthesize by *sub-code* (`C1/basis`,
  `C1/url`, `C2/quote-absent`, `C2/version`, …) — except that on a
  Japanese report `C2/prose` and a translation-only `C1/link`
  short-circuit to localize without re-running synthesize. Sub-codes carry the
  diagnostic granularity of the seven gates they replaced in 0.17.0 —
  keep them named.
- **The review loop has to converge.** An agent reviewer and an agent
  author can keep each other busy indefinitely, so `sendback.py` records
  every send-back in `cases/<id>/audit/sendbacks.jsonl` and computes the
  stopping rule from the ledger rather than the lead's memory: a
  sub-code recorded twice, or a cap of three rounds, is NEEDS_HUMAN. The
  round count lands in the report's Execution Metadata, where
  `reportlint.py` checks it against the ledger.
- **The author checks first.** Each stage lints its own findings file;
  synthesize runs reportlint/linkcheck/quotecheck on the report it
  wrote, localize adds prosecheck. The lead's step-7 run checks the
  sealed state and catches a stage that skipped its own.
- **Eight mechanical pre-checks** back those gates: `chain.py` (append-only
  hash ledger making edits visible, plus `lock` freezing the fact base at
  fan-in), `approvalcheck.py` (lab work with no approval on record),
  `reportlint.py` (the report against its own template and
  against the findings — sections, cells, and every figure that can be
  recomputed: the confidence/basis tallies, the per-stage `model:` keys,
  the Stages Used counts, and the rank rule over each hypothesis's cited
  findings), `quotecheck.py` (report quotes must appear verbatim in the
  finding they cite; in findings mode, run by `freeze`, a finding's quote
  must sit verbatim inside the cited line range of the `audit/source-*`
  capture it names), `urlcheck.py` (dead citations), `versioncheck.py`
  (version-provenance drift), `linkcheck.py` (every local evidence link in
  the report resolves to a real file and anchor — the offline counterpart
  to urlcheck), and `prosecheck.py` (Japanese report prose: four
  deterministic stdlib rules — style mixing, >120-char sentences, 4+ 読点,
  half-width katakana — that never touch quotes, code, tables or
  headings; textlint, if installed, adds the rest of the preset and is
  silent when absent).
  `caselint.py` sits outside the eight: it runs at intake on `case.yaml`,
  where a wrong value is *accepted* downstream rather than rejected
  (`report_language: jp` composes localize and skips prosecheck), and
  where the loop budget and `cluster_context` are checked.
- **Hooks in `plugins/janus/hooks/`** enforce this at tool level, on
  both hosts: `secret-safety.py`, `evidence-shell.py`, `evidence-lock.py`,
  `evidence-drift.py` and `findings-truncation.py` are PreToolUse denies
  on Bash / file writes; `mcp-boundary.py` is the PreToolUse deny on MCP
  calls (`mcp__*` on Claude Code, `call_mcp_tool` on Antigravity, where
  static `tools:` grants do not apply). It blocks executing and mutating
  tools (ansible/terraform runs, Atlassian writes, GitHub writes, AWS
  `call_aws`/`run_script`, Kubernetes mutations and pod launches) and
  argument-level credential reads (`configuration_view`, `Secret` /
  OAuth-token resources) that a grant list cannot see. Unlike the other
  hooks it fails closed on Antigravity, where it is the only MCP boundary:
  an unparsable payload or a hook exception denies the call there, while
  Claude Code (static grants first) stays fail-open. The host comes from
  `--host antigravity`, which `sync-agy-agents.py` appends to every
  generated Antigravity hook command, never from the payload.
  `evidence-chain.py` is the PostToolUse auto-seal, and
  `source-capture.py` the PostToolUse capture: it writes document-reading
  MCP results verbatim to `cases/<id>/audit/source-<NNN>-….md` (case from
  `cases/.active-case`, which `pipeline.py` maintains), seals them, and
  returns an `outline.py` heading tree for a long one — the
  structure-first reading borrowed from PageIndex. Fail-open: no capture
  means the quote is not source-checked, never failed.

Checks are deliberately fail-open where they cannot prove a negative — an
SSO-gated URL is classified `gated` rather than passed or failed, and a
fully unreachable network downgrades to a notice so air-gapped installs
stay usable. Preserve that property when touching them.

## Conventions

- **Tool mechanics live in on-demand playbooks; agents keep an index.**
  Stage prompts carry their role, I/O contract, reasoning loop, Basis
  rules and gate rules inline; tool-specific mechanics sit in
  `skills/janus/references/` — `playbook-okp.md` (okp-mcp),
  `playbook-rh-security.md` (rh-security-mcp / rh-api-mcp / rh-docs),
  `playbook-casket.md` (casket queries, NVR/SHA pinning),
  `doc-search-{azure,aws}.md` (platform layers), and synthesize's
  `report-template-{artifact,theme}.md` + `report-revision.md`. Each agent
  has a table naming its files and the moment to read them;
  `pipeline.py brief` passes their absolute paths (`STAGE_PLAYBOOKS`, the
  platform detector, and the `mode:` template for synthesize), and the
  agent falls back to `<skill-dir>/references/` or a Glob. **A rule an
  agent must apply on every run (Basis semantics, pinning, quoting, gate
  sub-codes, `model:` recording) stays in the agent** — only mechanics
  move. okp-mcp has exactly one home: `playbook-okp.md`, which both
  `agents/doc-search.md` and `skills/okp-doc-search/SKILL.md` point at
  (the 0.20.1 → 0.20.2 drift came from two copies). `validate.py`'s
  `validate_okp_doc_id_sync()` fails when the playbook's doc_id table
  loses a row or the errata/CVE bare-`/` form, when either reader stops
  citing it, or when any other prompt carries a doc_id format again —
  plus it rejects a list of retired okp-mcp claims everywhere.
  `validate_report_templates()` checks both templates against
  `reportlint.py`'s section and Execution Metadata lists.
- **`validate.py` enforces SKILL.md ↔ `agents/` sync**: a stage named in
  SKILL.md must have `agents/<stage>.md`, and every agent file must be
  mentioned in SKILL.md. Adding or removing a stage is a multi-file change
  — agent file, SKILL.md, README (including the agent *count* in prose),
  and `plugin.json`'s description.
- **SKILL.md stays lean; detail lives in `skills/janus/references/`.**
  The lead loads SKILL.md on every `/janus` run, so sections it needs
  only conditionally (check internals and fail direction, findings
  schema, evidence-chain semantics, MCP setup) sit in reference files
  that SKILL.md names with the moment to read them. The same holds for
  every plugin skill (gslides splits its spec, escape hatches and
  gotchas into `skills/gslides/references/`). `validate.py`'s
  `validate_skill_references()` checks every SKILL.md and every
  `agents/*.md`: it fails on a named file that is missing, or a reference
  file that no SKILL.md and no agent names (a citation from another
  reference file does not count). A backticked `references/…` path
  resolves against the skill it is written in — the janus skill for
  agents — so cite another skill's file as `gslides/references/…`.
  The roster and Model strategy tables must stay in the janus SKILL.md —
  `validate.py` parses them there.
- **Versioning**: bump `plugins/janus/.claude-plugin/plugin.json`, run
  `python3 scripts/sync-agy-agents.py --tracked` so
  `plugins/janus/plugin.json` follows, and add a `CHANGELOG.md` entry in
  the same commit — these have drifted before.
  `validate.py` fails when the current version has no CHANGELOG section.
  Do not tag by hand: `.github/workflows/release.yml` tags `v<version>`
  and publishes that CHANGELOG section as the GitHub release once the
  bump lands on main.
  Commit subject style: `<area>: <summary> (<version>)`, e.g.
  `source-trace: comment≠fact + snapshot-pinned line numbers (0.19.1)`.
  Omit the version for changes that do not bump the plugin.
- **Language**: agent-to-agent content (SKILL.md, agent prompts, findings
  format) is written in English; human-facing prose may be Japanese.
  This covers every plugin skill's SKILL.md and `references/`, which
  Claude reads, not the user. Japanese stays only where it is matched or
  emitted: trigger phrases (`description`, "When to use") and data that
  lands in the output (sample deck text, `%Y年%-m月%-d日`, textlint terms).
- **Scripts stay stdlib-only and offline-testable** — that is why CI needs
  no install step.
- `plugins/janus/.mcp.json` is intentionally empty. MCP server paths are
  machine-specific and users register them; do not commit server config.
- `plugins/janus/skills/deck/template/` is gitignored (a licensed brand
  template). The deck skill must keep working with any user-supplied
  `.pptx`.

## Web fetching — use `ax`, not curl

When fetching URLs, exploring web pages, or extracting structured data
from HTML, use the `ax` CLI (`~/bin/ax`) instead of curl + throwaway
parsing scripts. `ax` is token-aware and outputs structured data shaped
for a context window.

```bash
ax <url>                                    # curl parity — never silent
ax <url> --outline                          # discover page structure
ax <url> '.item' --row 'title=a, href=a@href'  # extract structured data
ax <url> --md --budget 800                  # read docs as markdown
ax <url> --table                            # HTML table → keyed rows
```

Key flags: `--budget <tokens>` caps output size, `--offset N` paginates,
`--locate 'text'` finds CSS selectors. See `ax --help` or `ax agent-context`
for the full reference.

## Markdown querying — use `mdq` for structured extraction

When extracting specific sections, lists, tables, or links from Markdown
files (findings, reports, documentation), use `mdq` (jq for Markdown)
instead of grep or ad-hoc regex.

```bash
mdq '# Section'                  # extract a section by heading
mdq '# Section | -'              # list items within a section
mdq '- [ ]'                      # uncompleted tasks
mdq '- [x]'                      # completed tasks
mdq '[]()'                       # all links
mdq ':-: header :-: row'         # filter table columns/rows
mdq --output json '# Section'    # output as JSON (pipe to jq)
```

Combines well with `ax`: `ax <url> --md | mdq '# Section'`.
See `mdq --help` or the [tutorial](https://github.com/yshavit/mdq/wiki/Tutorial).

## Safety invariants

Read-only by default. Dead-artifact analysis (vmcore, coredump) is
autonomous-safe; anything that changes or executes on a live target (lab
provisioning, dynamic tracing, GDB attach) requires explicit human
approval via `review-queue/APPROVE_<id>.md` and runs on a disposable lab,
never production. The one live target reached without that file is
cluster-diag's read-only query of the cluster context the human names at
the step-2 pipeline approval — gated by that approval, the read-grant
allowlist and `mcp-boundary.py`, never mutating. In `skills/ocp-triage-heuristics/SKILL.md`, every item is
tagged 🔍 DIAGNOSTIC or ⚠️ REMEDIATION — remediation items are
report-only, since JANUS never mutates cluster state autonomously. The
final root-cause call belongs to the human.
