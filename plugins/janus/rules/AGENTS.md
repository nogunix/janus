# JANUS — Orchestrator (Argon) Rules for Antigravity

When running JANUS under Google Antigravity (`agy`) with **Orchestrator (Argon)**, follow the two-phase Plan / Execute protocol across the investigation pipeline and apply the hybrid subagent model strategy below.

## 1. Orchestrator (Argon) Plan / Execute Division for JANUS

### Phase 1 — Intake & Pipeline Presentation (Steps 1–2)
- **Planner (Argon)**: Derives `case.yaml` fields (`id`, `mode`, `tracks`, `version_scope`, `report_language`, `objectives`, and `theme` or `artifacts`), checks connected MCP servers, determines pipeline composition, and calls `exit_plan_mode` with the exact `case.yaml` content and pipeline summary.
- **Executor**: Writes `cases/<id>/case.yaml` via `write_file`, runs `python3 plugins/janus/skills/janus/scripts/caselint.py cases/<id>`, presents the pipeline summary (`→ Proceed?`, naming the `cluster_context` and API server on the `Live read` line when `cluster-diag` is composed), and ends the turn to wait for user approval.

### Phase 2 — Static Fan-out, Fan-in Digest & Synthesis (Steps 3–6)
- **Planner (Argon)**: Once the user approves the pipeline, prepares stage briefs (including relevant `janus-lessons`, `ocp-triage-heuristics`, platform reference paths, and the verbatim Stage contract) and calls `exit_plan_mode`.
- **Executor**:
  1. Launches approved static stages concurrently via `invoke_subagent` using the **Hybrid Subagent Model Table** below.
  2. On wakeup, verify via `ls cases/<id>/findings/*.md` that **all** composed static stages have written their findings (if any composed stages are still running, wait for them to finish, or explicitly record timed-out stages before proceeding), then run `python3 plugins/janus/skills/janus/scripts/findings.py digest cases/<id>`.
  3. Hands back (`enter_plan_mode` / `[plan review]`) to Planner if:
     - `iac-author` completed and `lab-verify` is in the pipeline with human approval still pending (i.e. `review-queue/APPROVE_<id>.md` is not yet approved and `lab-verify` has not run — Step 4 dynamic stage approval gate; after an approved `lab-verify` run completes, proceed to synthesis), OR
     - `findings.py digest` reveals stage failures, `lint FAIL`, or follow-up gap signals (`github-trace`, `jira-trace`, `lore-trace`, `source-trace`, supplemental searches) requiring judgment (Step 5).
  4. Otherwise, seals and locks the evidence chain (`chain.py verify cases/<id>`, `chain.py seal cases/<id>`, `chain.py lock cases/<id>`), generates the anchor map (`anchors.py cases/<id>/findings/`), invokes `synthesize` (`Model: "pro"`), invokes `localize` (`Model: "inherit"`, when `report_language` ≠ `en`), runs `python3 plugins/janus/skills/janus/scripts/gates.py cases/<id>`, and hands back (`enter_plan_mode`) to Planner for Step 7 judgment review.

### Phase 3 — Quality Check & Handoff (Step 7)
- **Planner (Argon)**: Inspects `gates.py` output and evaluates judgment gates **C1 (GROUNDING)** and **C2 (COMPLETENESS & FIDELITY)** on `cases/<id>/results/synthesis.md`, then calls `exit_plan_mode` to either:
  - Record send-back sub-codes (`python3 plugins/janus/skills/janus/scripts/sendback.py record cases/<id> <sub-code> ...`) and re-invoke `synthesize` / `localize`, OR
  - Write `review-queue/DONE_<id>.md` (or `review-queue/NEEDS_HUMAN_<id>.md`) and close `cases/<id>/case.yaml` via `python3 plugins/janus/skills/janus/scripts/chain.py close cases/<id>` (or `--status needs_human`).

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
