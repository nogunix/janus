---
name: janus
description: >-
  Autonomous research & investigation pipeline for OpenShift / RHEL /
  OpenShift-Virtualization (CNV/KubeVirt). Case types: kernel crash &
  forensics (vmcore / panic / Oops / OOM / hung-task / guest crash, via
  drgn), upgrade & cross-version compatibility analysis, CVE/errata impact
  assessment, operator/component behavior investigation, release diffing,
  and reproducing or verifying a symptom on a disposable lab (SNO/ROSA/ARO,
  IaC authored first, execution behind a human approval gate).
  Correlates symptoms with CVE/errata/KB via okp (plus versioned-source
  tracing when a source-index server is registered), and produces a
  ranked-hypothesis report handed off to a human review queue.
  Read-only, sandboxed; never spoofs guardrails. Triggers: "vmcoreを解析", "このpanicの原因", "OOM調査",
  "アップグレード互換性を調査", "CVEの影響評価", "オペレータの挙動を調査",
  "バージョン間の差分を調査", "ラボを立てて再現", "ラボで検証", "SNOラボで再現",
  "ケースをObsidianに書き出し".
---

# JANUS — OpenShift research & investigation pipeline

Investigate an OpenShift / RHEL / CNV question — a kernel crash, an
upgrade-compatibility concern, a CVE impact, a component behavior — and lay
**evidence, ranked hypotheses, and repro steps** on the table for a human to
decide. Design principle: **Unix philosophy** — one tool, one job. The lead
(this session) is the shell: it composes small agent stages connected by a
universal finding format (`findings/`), gates the dynamic stages, and
quality-checks the report; it only connects, it does not process. **The
human makes the final call.**

```
{ doc-search, source-trace, crash-analyze, iac-author | [approve] lab-verify } | synthesize [| localize]
```

`localize` runs only when `report_language` ≠ `en`.

## Pipeline stages

| Stage | Role | Output | Tools | Safety | Model |
|---|---|---|---|---|---|
| **doc-search** | Red Hat docs/CVE/KB/Slack search (+ Microsoft Learn for ARO/Azure, AWS docs for ROSA/AWS) | findings/doc-search.md | okp-mcp + rh-docs + rh-security-mcp + rh-api-mcp + slack + mslearn + aws | Static | sonnet |
| **source-trace** | Version-specific source tracing | findings/source-trace.md | casket-mcp (optional) | Static | sonnet |
| **github-trace** | Upstream GitHub PR/issue/commit deep-dive | findings/github-trace.md | github MCP (read-only) | Static | sonnet |
| **jira-trace** | Jira ticket deep-dive (RHEL-/OCPBUGS-/CNV-…) | findings/jira-trace.md | atlassian (Rovo MCP, read-only) | Static | sonnet |
| **lore-trace** | Upstream kernel patch/backport/LKML verification | findings/lore-trace.md | kernel-lore MCP (read-only) | Static | sonnet |
| **cluster-diag** | Live OpenShift diagnostics (events, logs, alerts, metrics) | findings/cluster-diag.md | openshift-mcp (read-only) | Live read | sonnet |
| **crash-analyze** | vmcore/coredump analysis | findings/crash-analyze.md | drgn-mcp + gdb | Static | inherit |
| **iac-author** | Authors + statically validates the lab's IaC | findings/iac-author.md + `iac/` | terraform-mcp / opentofu-mcp + ansible-mcp (authoring subset) | Static | sonnet |
| **lab-verify** | Live cluster verification | findings/lab-verify.md | oc, terraform CLI, bpftrace, linux-mcp | Dynamic | inherit |
| **synthesize** | All findings → English report | results/synthesis.md (en) or results/synthesis-en.md (ja) | Read only | Static | inherit |
| **localize** | English report → Japanese report | results/synthesis.md | Read only | Static | sonnet |

- **github-trace, jira-trace and lore-trace** are conditional follow-up stages: launch them at fan-in when another stage's findings reference a GitHub PR/issue/commit, a Jira ticket, or an upstream kernel commit / patch / LKML thread that no other stage can open. Include up front only when the case question itself names one.
- **source-trace** is opportunistic (`casket` MCP is optional). When preflight finds no `casket` server connected, drop source-trace silently and note it once as a gap in the report.
- **cluster-diag** is a live read: `cluster` track only, on the `cluster_context` approved at step 2 (see Safety).
- **iac-author and lab-verify** are one lab split at the execution boundary (`iac-author | [approve] lab-verify`). Writing `.tf`/`.yml` touches nothing, so iac-author is static and autonomous; applying that code is lab-verify's job behind `review-queue/APPROVE_<id>.md` via explicit Bash commands recorded in `audit/`. Tool grants keep execution out of every other stage (`validate.py`).

## Periodic agents (outside the pipeline)

| Agent | Trigger | Role | Model |
|---|---|---|---|
| **self-improver** | 10 accumulated verdict.md files, or weekly | Metrics computation, improvement proposals | inherit |
| **upstream-adviser** | After a high-confidence report, or periodic | Drafts upstream contribution proposals | inherit |

## Case directory

```
cases/<id>/
  case.yaml
  artifacts/
  audit/
  iac/               ← iac-author writes, lab-verify executes (outside chain.jsonl)
  findings/          ← the pipeline's data plane (<stage>.md, <stage>-*-supplement.md)
  results/
    synthesis.md     ← final report (synthesis-en.md holds English draft when ja)
  verdict.md         ← human post-hoc evaluation
  chain.jsonl        ← append-only evidence hash ledger
```

### case.yaml (written by the lead at intake — stages only read it)

The **lead creates `cases/<id>/case.yaml` at intake**; no stage ever writes it.
`id` is the next number in *this* project's `cases/` (never continued from a lessons tag). Required fields: `id`, `received_at`, `mode` (`artifact` | `theme`), `status` (`intake` / `scheduled` / `in_progress` / `needs_human` / `done` / `failed`). `mode: artifact` requires `artifacts.vmcore`; `mode: theme` requires `theme`. `tracks` drives pipeline composition. Real binaries (`vmcore`/`vmlinux`) are never committed to git.

Optional fields:
- `version_scope` — product version(s) in scope, grouped by product (e.g. `OCP: ["4.20"]`, `RHEL: ["9.6"]`). A scope entry matches its own z-streams (`4.16` covers `4.16.55`); `versioncheck.py` uses it to flag off-scope drift.
- `related_cases` — ids of earlier cases this one continues. A `done` case is never reopened for a new objective: new scope gets a new case naming the old one here.
- `cluster_context` — kubeconfig context cluster-diag reads; required with the `cluster` track (caselint FAILs without it).
- `report_language` — `en` (default) or `ja`. Headings, table headers and the label vocabulary stay English in both modes (gate C2/section and mechanical checks read them by name). `ja` composes `localize` and enables `prosecheck.py`.
- `max_stage_runs` (default `8`), `max_depth` (default `3`) — the step-5 loop budget: investigation stage runs, and follow-up hops deep. `caselint.py` FAILs a non-positive-integer; `pipeline.py brief` enforces both.

---

## Pipeline composition

The `tracks` field in `case.yaml` determines which stages run:

| tracks | Pipeline |
|---|---|
| `[documentation, source]` | `{ doc-search, source-trace } \| synthesize` |
| `[documentation, source, debug]` | `{ doc-search, source-trace, crash-analyze } \| synthesize` |
| `[documentation, source, debug, sno\|vm]` | `{ doc-search, source-trace, crash-analyze, iac-author \| [approve] lab-verify } \| synthesize` |
| `[iac]` | `iac-author \| synthesize` — reproducible IaC as the deliverable, no lab run |
| `[source]` | `source-trace \| synthesize` |
| `[debug]` | `crash-analyze \| synthesize` |
| `[documentation, source, github]` | `{ doc-search, source-trace, github-trace } \| synthesize` |
| `[documentation, source, jira]` | `{ doc-search, source-trace, jira-trace } \| synthesize` |
| `[documentation, source, lore]` | `{ doc-search, source-trace, lore-trace } \| synthesize` |
| `[documentation, cluster]` | `{ doc-search, cluster-diag } \| synthesize` |

`{ }` = parallel fan-out · `|` = serial pipe · `[approve]` = human safety gate.

---

## Shell rules (how the lead operates)

Mechanical steps run through `scripts/pipeline.py`; the lead keeps the judgment calls. A refusal prints `REFUSED: <what to do instead>`, exit 1 — then read `references/pipeline-cli.md` (flags, exit codes, budget accounting).

### 1. Intake: read/derive the case and decide the composition

**Lab requests** (build a lab, reproduce or verify on one) take this same path: `init` with an `sno`/`vm` track, the MCP check, step 2. Lab parameters (platform, credentials, cost, teardown) are open questions in the step-2 proposal, never a substitute for it. Read `references/lab-intake.md` first.

`mode = artifact` includes `crash-analyze`; `theme` does not unless `debug` is in `tracks`. `init` writes and seals `case.yaml`, runs `caselint.py`, and prints the composition (for an existing `case.yaml`, run `caselint.py cases/<id>`):

```bash
python3 <skill-dir>/scripts/pipeline.py init <id> --mode theme --theme "<question>" --tracks documentation,source [--objective "<o>" ...]
```

Fix every FAIL before composing (`report_language: jp` would compose `localize` on `≠ en` while skipping `prosecheck` on `== ja`). After intake, change `case.yaml` only with tracked file-edit tools (`Edit` / `edit_file`) — never `sed -i` or shell redirects, which trigger TAMPER in `chain.py`.

Then check each composed stage's required MCP server (`claude mcp list` or `agy mcp list` showing `✔ Connected`):
- `doc-search` → `okp-mcp` (+ optional `rh-docs`, `rh-security-mcp`, `rh-api-mcp`, `mslearn`, `aws-*`, `slack`)
- `source-trace` → `casket` (optional; drop silently if absent)
- `github-trace` → `github` · `jira-trace` → `atlassian` · `lore-trace` → `kernel-lore`
- `cluster-diag` → `openshift-mcp` or `openshift-mcp-server`
- `crash-analyze` → `drgn`
- `iac-author` → `terraform` / `opentofu` and/or `ansible` (runs with either connected, recording the missing half as a gap; drop only when neither is connected)
- `lab-verify` → `linux`

Server names must match the enumerated tool grants (optionality and accepted aliases: `references/mcp-dependencies.md`). A stage whose required server is not shown `✔ Connected` is **dropped and recorded as a gap**, never launched to fail at runtime: still run `init`, then list `<stage>: <server> not connected` in `cases/<id>/audit/dropped-stages.md` (rewritten each step-1 run). No "may fail" / "unconfirmed" caveat; tools visible in your session are not proof (advertised ≠ connected). Step 2 proposes the reduced pipeline; connecting the server is the human's call, then redo step 1. If nothing is left to run, offer options; never answer from memory.

### 2. Present the pipeline to the human

```
Pipeline for <case-id>:
  { doc-search, source-trace } | synthesize

  Static (autonomous): doc-search (sonnet), source-trace (sonnet)
  Live read: none | cluster-diag on context <cluster_context> (API <url>)
  Dynamic (needs approval): none | lab-verify (step-4 APPROVE_<id>.md)
  Dropped (gap): none | <stage> (no <server>)
  → Proceed?
```

Only stages that will run go in the Static/Live/Dynamic lines; `{ }` may show the composed pipeline when `Dropped (gap)` names the rest. The `Live read` line names the context and API server (`oc config current-context`, `oc whoami --show-server`), never "current" — approving it is cluster-diag's gate.

Once the human approves (or amends), go to step 3. This approval is not lab-verify's step-4 sign-off.

### 3. Fan out the static stages

Launch the approved static stages (and `cluster-diag`) simultaneously as background subagents (`Agent` type `janus:<stage>` / `invoke_subagent`), each with the stdout of:

```bash
python3 <skill-dir>/scripts/pipeline.py brief cases/<id> <stage> [--append <file> ...]
```

`brief` copies itself to `audit/briefs/` and fills in the output contract (`findings/<stage>.md`, then `SendMessage` / `send_message`; on failure `status: partial|failed`), the stage contract below with `<id>`/`<stage>`/`<skill-dir>` resolved, absolute paths of the stage's playbooks, plus `references/doc-search-azure.md` / `-aws.md` per platform `case.yaml` names. The lead adds with `--append` (copied verbatim, never by path) relevant `janus-lessons` entries and, for OpenShift symptoms, `ocp-triage-heuristics` sections with 🔍/⚠️ tags kept (⚠️ is report-only).

**The stage contract** (`brief` reads it from this file — edit it only here):

```
Stage contract:
1. Write cases/<id>/findings/<stage>.md FIRST, then run
   python3 <skill-dir>/scripts/findings.py lint cases/<id>/findings/<stage>.md
   and fix every FAIL before SendMessage (a completion notice, not the
   result). Create and change findings/ and results/ files only with
   Write or Edit — never a shell redirect, heredoc, script or `sed -i`,
   and that includes one-line frontmatter updates such as tool_calls or
   duration_s. The evidence chain seals only Write/Edit; any other write
   to a sealed file reads as tampering and stops the case at NEEDS_HUMAN.
1a. If your findings file already exists — you are a resumed stage, or a
   later round — **append with Edit**. A `Write` replaces the file
   wholesale, so a payload holding only your current round silently
   deletes every earlier one. The evidence chain will not catch it:
   Write is a tracked tool, so the smaller file seals as a legitimate
   change. A PreToolUse hook denies the obvious case, but it is a
   backstop, not a licence to reach for Write first.
2. VERIFIED requires tool output you observed in this session. Never
   promote a Basis without new evidence.
3. A tool failure (timeout, unreachable, not indexed) or an unexplored
   layer/phase/angle is a Gap with a reason, never a Negative Result.
   Attempt at least one scoped fallback before recording either.
4. Negative results are evidence — report them explicitly.
5. Downloads, clones and scratch output go under cases/<id>/artifacts/,
   never /tmp or findings/.
6. A hook captures document-reading MCP results verbatim to
   cases/<id>/audit/source-<NNN>-<server>-<tool>.md and names the file.
   Quote what a claim rests on from it; run quotecheck.py on your file:
     > <text copied from the capture>
     > — audit/source-<NNN>-<server>-<tool>.md#L<a>-L<b>
   Details: <skill-dir>/references/source-capture.md.
```

### 4. Gate dynamic stages

If the pipeline has a dynamic stage:
1. Write `review-queue/APPROVE_<id>.md` (quoting `iac-author`'s "What this builds" table when composed; on approval, title it `APPROVED <date>`) and present it to the human.
2. Approved → launch `lab-verify`, after `findings/iac-author.md` exists when `iac-author` is composed (`brief … lab-verify` refuses until both hold).
3. Rejected → skip; pass to `synthesize` as a gap.

If `iac-author` failed or left `TODO(iac-author)` markers, do not launch `lab-verify`; route them per `references/lab-intake.md`.

### 5. Fan in (collect) — and gap-driven follow-up

**The findings file on disk is the authoritative completion signal.** On every wake while stages are outstanding, run `pipeline.py status cases/<id>` (briefed vs `findings/`, unlaunched → gaps, budget, digest) — read that, not the full files. Exit `0` = all files on disk (**proceed even if a notification never arrived**), `3` = outstanding, `1` = `lint FAIL` (have that stage fix its file before step 6). A stage silent well past its expected duration with no file is failed: `freeze --failed <stage> --reason "<why>"` notes it in `audit/`. Record each returned run's host-reported usage with `pipeline.py usage` (flags: `references/pipeline-cli.md`).

**Budgeted convergence loop.** From the digest, route gaps to follow-up stages, read their findings, and repeat until the first of:
- **converged** — every primary objective has `VERIFIED` evidence (`status` lists VERIFIED findings; whether they answer the objectives is the lead's call): stop early;
- **budget spent** — `max_stage_runs` investigation runs (default 8; every brief counts, relaunches do not);
- **depth reached** — the parent is at `max_depth` (default 3; initial stages are depth 1);
- **no routable gap** in the table below.

Brief each hop from the stage whose gap it closes (`brief cases/<id> <stage> --after <parent>`, or `--supplement-of <parent> --source <tag>` for a same-stage follow-up). `brief` refuses a hop over either limit; that gap goes to the report as a gap. Check a hop's server as in step 1 first; not connected → record it as a drop; that gap is no longer routable.

| Gap signal in findings | Follow-up stage |
|---|---|
| GitHub PR/issue/commit referenced but not investigated, or `release_diff` range handed off | github-trace |
| source-trace `partial` because casket lacks the add-on product's minor (e.g. RHOAI: one minor per OCP mount) | github-trace on `red-hat-data-services/<repo>` branch `rhoai-X.Y`, pinned to a tag or SHA |
| Jira ticket (RHEL-/OCPBUGS-/CNV-…) referenced but not opened | jira-trace |
| Upstream kernel SHA, `Fixes:` tag or LKML Message-ID unchecked; stable-backport question | lore-trace |
| casket phase/layer "unexplored (reason: ...)" or symbol/version question from crash-analyze | source-trace |
| `TODO(iac-author)` marked *service-semantics* | doc-search (or lead step-5a supplement) |

Follow-ups are static-track only. A supplement writes `<stage>-<source>-supplement.md` with `supplement_of:`; its brief names the next free finding block.

### 5a. Lead-side supplemental searches

When a stage fails or returns `status: partial` with MCP gaps the lead's own session can reach, the lead runs those searches itself and writes `<stage>-<source>-supplement.md` (`supplement_of:` / `source:` frontmatter, findings from F20 in blocks of 10). Read `references/findings-format.md` first; run `findings.py lint` on it after.

### 6. Launch synthesize

Freeze the fact base, then brief `synthesize` (read `references/evidence-chain.md` if `freeze` reports non-OK):

```bash
python3 <skill-dir>/scripts/pipeline.py freeze cases/<id>
python3 <skill-dir>/scripts/pipeline.py brief cases/<id> synthesize --append cases/<id>/audit/dropped-stages.md  # when it exists
```

`freeze` runs findings lint, quotecheck and `chain.py verify`, writes `audit/anchor-map.tsv`, then seals and locks — nothing if a step fails. The brief names `audit/anchor-map.tsv` (never pasted), the `mode:` report template, and the `reportlint.py` / `linkcheck.py` / `quotecheck.py` runs `synthesize` does on its own report. **Synthesize always writes in English**: `results/synthesis.md` for `en`; `results/synthesis-en.md` for `ja`, then step 6a. A send-back revision re-runs `brief … synthesize` (a relaunch, not charged).

### 6a. Launch localize (only when `report_language` ≠ `en`)

After `results/synthesis-en.md` exists, launch `localize` with `pipeline.py brief cases/<id> localize` (anchor map plus its `prosecheck.py` / `linkcheck.py` / `quotecheck.py` / `reportlint.py` runs).

**Do not specify a Japanese prose style in the brief** — style is governed by `scripts/textlintrc.json` (である調 by default).

### 7. Quality check (the lead's own job) — named gates

Run the eight mechanical pre-checks in one call:

```bash
python3 <skill-dir>/scripts/gates.py cases/<id>
```

`gates.py` prints one status line per check, and every FAIL line carries its sub-code. `chain` or `approval` FAIL → note in `audit/` and write `review-queue/NEEDS_HUMAN_<id>.md` (synthesize cannot fix it).

**A notice means *not checked*, never *passed*.** Read `references/quality-gates.md` at step 7 every time, even when all eight pass: the **C1 (GROUNDING)** / **C2 (COMPLETENESS & FIDELITY)** judgment gates need its sub-code definitions (each check's routing and fail directions are there too).

Record every send-back before writing the revision brief, with `sendback.py record cases/<id> <sub-code> [...]` (on a `ja` report, `C2/prose` and translation-only `C1/link` go to localize alone, not synthesize), and obey the verdict (`OK` → targeted in-place revision naming the defect class; `RECONSIDER` → last allowed round; `ESCALATE` → stop, write `review-queue/NEEDS_HUMAN_<id>.md`). Both gates pass → `review-queue/DONE_<id>.md`.

**Close the case every time a handoff file is written**, and again whenever a later round re-closes it. `case.yaml` is locked since step 6; never Edit it. `handoff` requires the `review-queue/` file — for `done` also a passing `gates.py` and no `sendback.py` ESCALATE — then runs `chain.py close` (rewrites `status:`, seals, relocks; refuses `done` on an unverifiable chain).

```bash
python3 <skill-dir>/scripts/pipeline.py handoff cases/<id> --status done          # DONE_<id>.md
python3 <skill-dir>/scripts/pipeline.py handoff cases/<id> --status needs_human   # NEEDS_HUMAN_<id>.md
```

Obsidian notes/PDF: `scripts/obsidian_export.py --help`.

### What the lead does NOT do

Never read source, search docs, chase PRs/Jira, analyze crashes, write IaC, build labs, write stage findings, write/patch the report directly, or intervene in a running stage.

---

## Inter-stage data format & Evidence chain

- **Findings format**: YAML frontmatter (`stage`, `case`, `date`, `status`, `model`, `tool_calls`, `duration_s`) + `### F<N>:` blocks with `Confidence`, `Basis` (`VERIFIED | REASONED | ASSUMED`), `Type`, `Detail`, `Ref`. Full schema in `references/findings-format.md`.
- **Evidence chain**: `cases/<id>/chain.jsonl` is an append-only sha256 ledger; `hooks/evidence-chain.py` auto-seals tracked writes; the `evidence-lock` / `-shell` / `-drift` and `findings-truncation` hooks deny writes that would break it. Full semantics in `references/evidence-chain.md`.

## Safety (invariant)

- **Static stages are autonomous**; **live reads (`cluster-diag`)** never mutate and need only the step-2 approval naming the cluster context; **dynamic stages (`lab-verify`) require human approval** via `review-queue/APPROVE_<id>.md` and run on a disposable lab, never production.
- **No remediation** (root cause only) and **no guardrail spoofing**.
- **No secret material or Terraform state in context**: `hooks/secret-safety.py` denies bulk secret dumps and AWS support-case writes in Bash; `hooks/mcp-boundary.py` denies Secret/kubeconfig reads and mutating MCP tools. Never read `terraform.tfstate`.
- **Provisioning happens only in `lab-verify`** post-approval via explicit Bash commands logged in `audit/`.
- **Parallelism cap: 4 stages.** Keep vmcore/debuginfo and any scratch files under `cases/<id>/`, never `/tmp`.

## Model strategy

| Stage | Model | Rationale |
|---|---|---|
| doc-search | sonnet | Search and organization |
| source-trace | sonnet | Symbol tracing and diff extraction |
| github-trace | sonnet | PR/issue reading and link following |
| jira-trace | sonnet | Ticket reading and link following |
| lore-trace | sonnet | Mailing-list search and thread reading |
| cluster-diag | sonnet | Read-only API/metric queries |
| crash-analyze | inherit | Heavy reasoning — the session's model (see below) |
| iac-author | sonnet | Registry lookup and templating against a documented schema |
| lab-verify | inherit | Heavy reasoning — as crash-analyze |
| synthesize | inherit | Heavy reasoning — contradiction resolution, hypothesis ranking |
| localize | sonnet | Translation against a fixed anchor map and prosecheck |

Light stages use `sonnet`; heavy-reasoning stages use `inherit` (Opus when available, Sonnet otherwise; family aliases only, versioned IDs rejected by `validate.py`). On Antigravity, `scripts/sync-agy-agents.py` maps `model:` to `pro` or `inherit`. **Each findings file records the resolved `model:` that actually ran** (surfaced in Execution Metadata); record any budget/refusal substitution in `cases/<id>/audit/`.

## Failure handling, Escalation & Learning loop

- **Failure handling**: a failed stage gets `status: failed` and an `audit/` note, never blocks other stages, and becomes `NEEDS_HUMAN_*` if the gap is critical. Batch accumulated `NEEDS_HUMAN_*` files into `review-queue/CONSULT_<date>.md`.
- **Learning loop (`janus-lessons`)**: project-local lessons in `.claude/skills/janus-lessons/SKILL.md` (`.agents/skills/…` in Antigravity); create on first case if absent, `--append` relevant entries into briefs, and add `- <symptom> → <wrong move> → <correct move> [case: <project>/<id>]` entries at case close only with human approval. `self-improver` (every 10 `verdict.md` files or weekly) proposes promoting lessons seen in `≥2` cases via `review-queue/IMPROVE_*`.
- **Reference assets (`ocp-triage-heuristics`)**: read-only OpenShift SRE reference at `skills/ocp-triage-heuristics/SKILL.md`, appended into briefs for OpenShift cases (always for `cluster-diag`; 🔍 DIAGNOSTIC read-only, ⚠️ REMEDIATION report-only).
- **Antigravity (`agy`)**: read `references/antigravity-host.md` before step 3 (agent overrides, Orchestrator split, quota recovery); Phase 2 `run_workflow` (`scripts/agy_pipeline_workflow.py`) is documented in `references/pipeline-cli.md`.
