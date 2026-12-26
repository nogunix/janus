# pipeline.py and the Antigravity workflow

Read when a `pipeline.py` subcommand prints `REFUSED`, when you need a
flag not shown in SKILL.md, or before running Phase 2 on Antigravity.
The script's docstring is the full reference; this is the working subset.

## Subcommands

| Command | Does | Exit |
|---|---|---|
| `init <id> --mode theme\|artifact [--theme T] [--vmcore P] [--coredump P] [--tracks a,b] [--scope OCP=4.20[,4.19]] [--objective O ...] [--related-case ID ...] [--report-language en\|ja] [--max-stage-runs N] [--max-depth N] [--cases-dir cases]` | writes `cases/<id>/case.yaml` plus `artifacts/ audit/ findings/ results/`, seals it, runs `caselint.py`, prints the composition. Refuses an existing `case.yaml`. Warns (non-fatal) when `--tracks` has `github` but the theme and objectives name no PR, issue or commit — github-trace is a fan-in follow-up. | caselint's |
| `brief <case> <stage> [--after P \| --supplement-of P [--source TAG]] [--platform azure\|aws\|none] [--append FILE ...]` | prints the brief and writes it to `audit/briefs/<output-stem>.md` | 0, or 1 refused |
| `status <case> [--json]` | briefed stages vs `findings/` on disk, never-launched composed stages, budget, VERIFIED findings, objectives, `findings.py digest` | 0 complete, 3 outstanding, 1 lint FAIL |
| `freeze <case> [--failed STAGE ... --reason TEXT]` | missing-file check → `findings.py lint` → `quotecheck.py` (findings quotes vs. `audit/source-*` captures) → `chain.py verify` → `audit/anchor-map.tsv` → `chain.py seal` → `chain.py lock` | 0, or 1 refused (nothing sealed or locked) |
| `usage <case> <run> [--total-tokens N] [--input-tokens N] [--output-tokens N] [--cache-read-tokens N] [--cache-write-tokens N] [--tool-uses N] [--duration-ms N] [--from-transcript JSONL [--idle-gap-s S]] [--replace] [--ended-at now\|ISO] [--host claude-code\|antigravity]` | appends one subagent run's usage to `audit/usage/runs.jsonl` (`<run>` = the brief's output stem). Run it when each stage returns, with the figures the host gave (Claude Code: `total_tokens`, `tool_uses`, `duration_ms` in a foreground Agent result) and `--ended-at now`; recording later, pass the real end time (fractional seconds are accepted, stored at second precision) or leave it out. A background `janus:<stage>` teammate's completion message carries **no** figures: pass `--from-transcript ~/.claude/projects/<project>/<session>/subagents/agent-<agentId>.jsonl` instead, which derives all seven fields plus `started_at` / `ended_at` (`total_tokens` = the last call's whole context; class totals summed once per API call; `duration_ms` = active time, gaps over `--idle-gap-s`, default 300, left out so a stage parked on the lead does not report a day of work). Explicit flags override what the transcript gives. Rows for one run add up (relaunches); `--replace` drops the run's earlier rows first, to correct a mistaken record. Peak concurrency uses only `started_at` / `ended_at` (or `ended_at` − `duration_ms` when a row has no `started_at`), never the recording time. Telemetry for loop and effort measurements: unsealed, outside the fan-in lock, so synthesize and localize record after `freeze`. No figures → a notice, nothing recorded; `status` totals it and lists unrecorded runs. | 0; 1 on an unbriefed run |
| `metrics <case \| cases-dir> [--json]` | read-only: per case, investigation runs vs `max_stage_runs`, deepest hop vs `max_depth` and which limits were reached (never why the loop stopped: that is the lead's unrecorded judgment), crash-analyze rounds used, per-stage `model` / `status`, `measured` usage (`tool_uses` / `duration_ms` / `total_tokens` from the usage ledger) and the frontmatter's `tool_calls` / `duration_s` under `self_reported` (stage estimates, found far off the transcript — compare effort on `measured`), usage totals and peak concurrency (from rows with `ended_at` and `duration_ms`; unknown otherwise). self-improver reads it; cases from before `pipeline.py` report `no briefs`. | 0 |
| `handoff <case> --status done\|needs_human [--skip CHECK ...]` | requires `review-queue/{DONE,NEEDS_HUMAN}_<id>.md`; for `done` also `gates.py` exit 0 and no `sendback.py` ESCALATE; then `chain.py close` | close's, or 1 refused |

## Budget accounting

- A **run** is one investigation-stage brief with a new output file.
  Re-briefing the same output (resumed stage, quota recovery, synthesize
  send-back) is a relaunch and is not charged. `synthesize` and
  `localize` are never charged.
- **Depth**: a brief with no parent is depth 1. `--after P` and
  `--supplement-of P` are depth(P) + 1. A parent that was never briefed
  but has a lead-written `findings/P.md` counts as depth 1.
  Example: `crash-analyze → source-trace → jira-trace` is depth 3.
- A second run of a stage that already has `findings/<stage>.md` must be
  a supplement (`--supplement-of`), written to
  `findings/<parent>-<source>-supplement.md`. The brief names the first
  free finding block (F20, F30, ...).
- Limits come from `case.yaml` through `caselint.budget()`, the same
  function `caselint.py` validates with. Raising a limit is the human's
  call, made in `case.yaml`.

## Refusals that are not budget

- `lab-verify`: needs `review-queue/APPROVE_<id>*.md` carrying `APPROVED`
  / `承認済`, and `findings/iac-author.md` on disk if iac-author was briefed.
- `synthesize`: needs `audit/anchor-map.tsv` (run `freeze` first).
- `localize`: needs `report_language` ≠ `en` and `results/synthesis-en.md`.

## Files it writes, and the evidence hooks

- `case.yaml` (init only, before any seal exists, then sealed).
- `audit/briefs/*.md`: a subdirectory, outside the chain's `audit/*` and
  the fan-in lock, so a post-freeze synthesize brief does not hit
  `evidence-lock.py`. Each brief opens with a `<!-- pipeline: {...} -->`
  line; `status` and the budget read only those lines.
- `audit/anchor-map.tsv`: inside the chain. `freeze` seals it before
  locking, and on a re-freeze with changed findings it unlocks, rewrites
  and re-seals it with the reason recorded in the ledger.
- `audit/stage-failed-<stage>.md` (`freeze --failed`), sealed by the
  same freeze.

## Obsidian export: `obsidian_export.py`

Run when the human asks for the case as Obsidian notes (or an Obsidian PDF),
normally after `handoff`. It reads the case and writes only into the vault —
the gated `results/synthesis.md` and everything under `cases/` stay untouched.

```bash
python3 <skill-dir>/scripts/obsidian_export.py cases/<id> --vault NAME|PATH [--folder janus] [--pdf]
```

- Output: `<vault>/<folder>/<id>/<id>.md` (the report), `findings/*.md`, and
  each `audit/` file a report or finding links to. `artifacts/` (vmcores,
  coredumps) and files over 5 MB are never copied; their links point at the
  case copy (`file://`). Re-running overwrites those files only.
- The report gains Properties (date, question, platform, mode, status, top
  hypothesis and confidence, finding/basis tallies, review rounds, stages,
  tags `janus`, `janus/<mode>`) and callouts (Executive Summary, a
  confidence callout per hypothesis — `failure` for RULED-OUT — verbatim
  quotes, Gaps). Findings gain `tags: janus/finding` and a `janus_report`
  backlink.
- Evidence links: GitHub slugs are rewritten to the heading text in
  Obsidian's link-safe form, so a click lands on the finding; `#L<a>-L<b>`
  moves into the link text. An unresolvable fragment is dropped with a
  `warn:` line.
- `--pdf` renders `<id>.pdf` beside the note through the md2pdf skill:
  `--pdf-engine auto` (default) uses ope — headless, renders the callouts —
  when installed, else pandoc + WeasyPrint; `--pdf-engine obsidian` uses the
  running Obsidian app. The notes are exported even when the PDF step fails
  (exit 1).
- `--vault` takes a vault name registered in Obsidian's `obsidian.json`, or
  a path — only a value with a `/` or a leading `~` / `.` is read as a path,
  so a bare name never lands in a same-named directory under the cwd.
- A hypothesis marked REFUTED or RULED-OUT (inside or after the
  `(Confidence: …)` group) gets a `failure` callout and is never the
  `top_hypothesis`.

## Antigravity: `agy_pipeline_workflow.py`

`scripts/agy_pipeline_workflow.py` is the Executor's Phase 2 from
`rules/AGENTS.md` as one `run_workflow` script:

```
parallel(brief + invoke_subagent per approved static stage, cap 4)
  -> pipeline.py status --json
  -> pipeline.py freeze
  -> brief + invoke synthesize  [-> brief + invoke localize]
  -> gates.py   (output returned for the Planner's Phase 3)
```

It hands back (returns `handback`, exit 3 from the CLI) on a refused
brief, an outstanding stage, a lint FAIL, listed Gaps (follow-ups are the
Planner's call), or a freeze refusal. After the Planner decides, re-run
with `--resume` (skip the fan-out) and `--accept-gaps`. Subagent `Model`
values are read from the rules' Hybrid Subagent Model Table at run time.
Inside Antigravity the host's `invoke_subagent`, `run_command` and
`parallel` are used. If your agy build names their keyword arguments
differently, adjust only the `AgyHost` class. `--dry-run` prints the plan
anywhere and launches nothing.
