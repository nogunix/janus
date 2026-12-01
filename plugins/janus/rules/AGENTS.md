# JANUS — Orchestrator (Argon) Rules for Antigravity

When running JANUS under Google Antigravity (`agy`) with **Orchestrator (Argon)**, follow the two-phase Plan / Execute protocol across the investigation pipeline and apply the hybrid subagent model strategy below.

## 1. Orchestrator (Argon) Plan / Execute Division for JANUS

### Phase 1 — Intake & Pipeline Presentation (Steps 1–2)
- **Planner (Argon)**: Derives `case.yaml` fields (`id`, `mode`, `tracks`, `version_scope`, `report_language`, `objectives`, and `theme` or `artifacts`), checks connected MCP servers, determines pipeline composition, and calls `exit_plan_mode` with the exact `case.yaml` content and pipeline summary.
- **Executor**: Creates the case with `python3 plugins/janus/skills/janus/scripts/pipeline.py init <id> --mode … --tracks … [--objective …] [--max-stage-runs N] [--max-depth N]` (writes and seals `case.yaml`, runs `caselint.py`; for a hand-written `case.yaml`, run `caselint.py cases/<id>`), presents the pipeline summary (`→ Proceed?`, naming the `cluster_context` and API server on the `Live read` line when `cluster-diag` is composed), and ends the turn to wait for user approval.

### Phase 2 — Static Fan-out, Fan-in Digest & Synthesis (Steps 3–6)
- **Planner (Argon)**: Once the user approves the pipeline, chooses the stages and the lead additions each brief needs (relevant `janus-lessons`, `ocp-triage-heuristics`) and calls `exit_plan_mode`. Briefs themselves are rendered by `pipeline.py brief cases/<id> <stage> [--append <file>]` (verbatim Stage contract, resolved paths, absolute paths of the stage's `references/` playbooks and platform layers, the `mode:` report template for synthesize, `audit/anchor-map.tsv` for synthesize/localize), never hand-assembled.
- **Executor** — run `python3 plugins/janus/skills/janus/scripts/agy_pipeline_workflow.py cases/<id> --stages <s1,s2,…>` as a `run_workflow`, or the same steps by hand:
  1. Launches approved static stages concurrently via `invoke_subagent`, each with the stdout of `pipeline.py brief`, using the **Hybrid Subagent Model Table** below.
  2. On wakeup, runs `pipeline.py status cases/<id>` (exit `0` = every briefed stage has its findings file, `3` = outstanding, `1` = lint FAIL). It prints the `findings.py digest` and the remaining budget. Wait for outstanding stages, or treat a stage silent well past its expected duration as failed (`pipeline.py freeze cases/<id> --failed <stage> --reason "<why>"`).
  3. Hands back (`enter_plan_mode` / `[plan review]`) to Planner if:
     - `iac-author` completed and `lab-verify` is in the pipeline with human approval still pending (i.e. `review-queue/APPROVE_<id>.md` is not yet approved and `lab-verify` has not run — Step 4 dynamic stage approval gate; after an approved `lab-verify` run completes, proceed to synthesis), OR
     - the digest reveals stage failures, `lint FAIL`, or gap signals (`github-trace`, `jira-trace`, `lore-trace`, `source-trace`, supplemental searches) requiring judgment (Step 5).
  4. Otherwise runs `pipeline.py freeze cases/<id>` (lint, `chain.py verify`, `audit/anchor-map.tsv`, `chain.py seal`, `chain.py lock`), invokes `synthesize` (`Model: "pro"`) and then `localize` (`Model: "inherit"`, when `report_language` ≠ `en`) with their `pipeline.py brief` output, runs `python3 plugins/janus/skills/janus/scripts/gates.py cases/<id>`, and hands back (`enter_plan_mode`) to Planner for Step 7 judgment review.

### Budgeted convergence loop (Step 5, Planner's call)
Follow-up hops replace the old fixed one-round / two-stage cap. While gaps remain, the Planner routes each one to a follow-up stage briefed as a hop from the stage whose gap it closes (`pipeline.py brief cases/<id> <stage> --after <parent>`, or `--supplement-of <parent> --source <tag>` for a same-stage follow-up). The Executor runs the hop and returns to step 2. The loop ends at the first of:
- **converged**: every primary objective in `case.yaml` has `VERIFIED` evidence — stop early;
- **budget spent**: `max_stage_runs` investigation runs (default `8`; relaunches are free);
- **depth reached**: the parent is already at `max_depth` (default `3`; initial stages are depth 1);
- **no routable gap** remains.
`pipeline.py brief` refuses a hop over either limit; that gap is carried into the report as a gap. Raising a limit is the human's decision, made in `case.yaml`.

### Phase 3 — Quality Check & Handoff (Step 7)
- **Planner (Argon)**: Inspects `gates.py` output and evaluates judgment gates **C1 (GROUNDING)** and **C2 (COMPLETENESS & FIDELITY)** on `cases/<id>/results/synthesis.md`, then calls `exit_plan_mode` to either:
  - Record send-back sub-codes (`python3 plugins/janus/skills/janus/scripts/sendback.py record cases/<id> <sub-code> ...`) and re-invoke `synthesize` / `localize` (on a `report_language: ja` case, `C2/prose` and translation-only `C1/link` short-circuit to `localize` alone — `synthesize` is not re-run), OR
  - Write `review-queue/DONE_<id>.md` (or `review-queue/NEEDS_HUMAN_<id>.md`) and close `cases/<id>/case.yaml` via `python3 plugins/janus/skills/janus/scripts/pipeline.py handoff cases/<id> --status done` (or `--status needs_human`). For `done`, `gates.py` must pass and `sendback.py` must not ESCALATE; `handoff` then runs `chain.py close`.

## 2. Hybrid Subagent Model Table (`invoke_subagent`)

Pass the `Model` argument explicitly when invoking stages via `invoke_subagent` (and keep `.agents/agents/` synced via `python3 scripts/sync-agy-agents.py`):

| Stage / Agent | `invoke_subagent` `Model` | Rationale |
|---|---|---|
| `doc-search` | `"inherit"` | Fast Executor tier for portal/docs/CVE search |
| `source-trace` | `"inherit"` | Fast Executor tier for casket-mcp tracing and diffing |
| `github-trace` | `"inherit"` | Fast Executor tier for GitHub PR/issue reading |
| `jira-trace` | `"inherit"` | Fast Executor tier for Jira ticket reading |
| `lore-trace` | `"inherit"` | Fast Executor tier for kernel mailing-list search and thread reading |
| `cluster-diag` | `"inherit"` | Fast Executor tier for read-only live cluster queries |
| `crash-analyze` | `"pro"` | Heavy reasoning for vmcore/coredump forensics |
| `iac-author` | `"inherit"` | Fast Executor tier for registry lookup and IaC templating |
| `lab-verify` | `"pro"` | Heavy reasoning for live cluster verification and tracing |
| `synthesize` | `"pro"` | Heavy reasoning for cross-stage synthesis and ranking |
| `localize` | `"inherit"` | Fast Executor tier for English-to-Japanese translation |
| `self-improver` | `"pro"` | Heavy reasoning for retrospective metrics and process proposals |
| `upstream-adviser` | `"pro"` | Heavy reasoning for upstream defect evaluation |

## 3. Evidence Chain & Tool Discipline

- **Always** use tracked file tools (`write_file`, `edit_file`) for creating or modifying files under `cases/<id>/` (`case.yaml`, `findings/*.md`, `results/*.md`) so `hooks/evidence-chain.py` seals every change. Never use shell redirects, heredocs, or `sed -i` on tracked case files.
- Never alter `model: inherit` inside `plugins/janus/agents/*.md` or `SKILL.md` tables; Antigravity overrides belong only in generated `.agents/agents/*.md` (via `scripts/sync-agy-agents.py`) and `invoke_subagent(Model=...)` arguments.
