# JANUS — Claude Code & Antigravity plugin

[![CI](https://github.com/nogunix/janus/actions/workflows/ci.yml/badge.svg)](https://github.com/nogunix/janus/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-Plugin-blueviolet)](https://claude.ai/code)
[![Antigravity](https://img.shields.io/badge/Antigravity-Plugin-4285F4)](https://antigravity.google)
[![GitHub last commit](https://img.shields.io/github/last-commit/nogunix/janus)](https://github.com/nogunix/janus/commits/main)

> **Janus**, the Roman god of gates, has two faces looking in opposite
> directions — and so does this pipeline. One face looks **downstream**,
> where an OpenShift consultant works: the exact RHEL/OCP builds
> customers run, their crashes, upgrades, and CVEs. The other looks
> **upstream**, where the fix belongs: the kernel, Kubernetes, and
> KubeVirt communities. Dig deep enough into Linux and the two views
> meet at the same root cause.

An OpenShift / RHEL / CNV **research & investigation pipeline** for
Claude Code and Antigravity (`agy`) — case types range from kernel crash
forensics to upgrade/compatibility analysis, CVE impact assessment, and
operator/component behavior investigation. JANUS uses the host agent
itself as the orchestrator: the lead session composes a pipeline of small agent stages
per case type, gates the dynamic ones, and
hands a ranked-hypothesis report to a human. It lays evidence and hypotheses on
the table — the human makes the final call.

Every case feeds both faces: `synthesize` hands the consultant a
ranked-hypothesis report grounded in the exact builds involved, and when
the root cause turns out to be everyone's problem, `upstream-adviser`
drafts the contribution proposal to carry it home.

## Usage

Invoke `/janus` with a question or an artifact. The lead classifies the
case, shows you the pipeline it intends to run, fans the stages out on
approval, and hands you a ranked-hypothesis report at
`cases/<id>/results/synthesis.md`.

**CVE impact assessment** (needs okp-mcp or mimcp; rh-security-mcp recommended):

```
/janus Does CVE-2024-1086 affect OpenShift 4.16 worker nodes?
```

→ `{ doc-search, source-trace } | synthesize` — errata/KB sweep plus the
actual code path, cross-referenced into ranked hypotheses. A
well-supported "not affected, and here is why" is a valid outcome.

**Kernel crash forensics** (needs drgn):

```
/janus Analyze the vmcore under cases/2026-07-11-node-panic/artifacts/,
kernel 5.14.0-570.el9. The node panicked during a VM live migration.
```

→ adds `crash-analyze`: drgn triage (crashed thread, dmesg, task states),
then up to 5 observe → hypothesize → probe rounds. Every probe and its
output lands in `cases/<id>/audit/` — the report's claims point at them.

**Upgrade / cross-version compatibility**:

```
/janus What changed between OCP 4.18 and 4.20 that could break VMs
using SCSI-3 persistent reservations over multipath?
```

→ version-diff investigation across layers (kernel, RHEL userspace,
CNV). When a stage surfaces a KubeVirt PR or an `RHEL-NNNNN` ticket it
cannot open, the lead launches `github-trace` / `jira-trace` follow-ups
at fan-in (and `lore-trace` for an upstream kernel commit or LKML
thread). For ARO cases, mslearn covers the Azure layer; for ROSA cases,
the AWS MCP servers cover the AWS layer.

**Live-cluster diagnostics** (needs openshift-mcp, `cluster` track):

```
/janus Why are virt-launcher pods on cluster prod-east stuck in
ContainerCreating since this morning?
```

→ adds `cluster-diag`: events, pod and node logs, alerts and Prometheus
queries against the one kubeconfig context you approve on the pipeline's
`Live read` line. It never mutates the cluster and never reads Secrets or
the kubeconfig.

Japanese prompts work the same way — the skill triggers on phrases like
「vmcoreを解析」「OOM調査」「アップグレード互換性を調査」「CVEの影響評価」.

**Reproducible lab as Infrastructure-as-Code** (needs terraform / ansible):

```
/janus Build the ARO 4.16 lab needed to reproduce this multipath
hypothesis — Terraform + Ansible, ready for review.
```

→ adds `iac-author`: it looks every provider argument and version pin up
in the Terraform or OpenTofu registry rather than recalling it, checks the sharp-edged
values before writing them (instance-type allowlist, GPU AZ availability,
node disk ≥ 3× model size, image tags that actually exist), and writes
`fmt`-ed, `validate`-d, `ansible-lint`-clean code into `cases/<id>/iac/`
with documented variables and no credentials. Anything it could not
confirm is left un-defaulted with a `TODO(iac-author)` at the exact line —
a hole you can see beats a plausible guess that survives review.

Every finding in the report carries **Confidence + Basis
(VERIFIED / REASONED / ASSUMED) + a reference a human can open** — a
CVE/errata URL, a source permalink, or a drgn audit log. Live-cluster
verification (`lab-verify`) is only ever *proposed*: it runs on a
disposable lab, and only after you approve
`review-queue/APPROVE_<id>.md`.

Authoring that IaC and *applying* it are deliberately different stages.
`iac-author` is static and autonomous, because writing a `.tf` changes no
infrastructure; `lab-verify` is the only stage that runs it, behind the
approval gate, as explicit shell commands recorded in `cases/<id>/audit/`.
The ansible MCP's executing tools (`ansible_navigator`,
`ade_setup_environment`) are granted to **no** agent, and the terraform
grants are enumerated rather than wildcarded so that enabling that
server's enterprise tools can never quietly hand an agent `apply_run`.
`scripts/validate.py` fails the build if either rule is broken.

## Architecture

How a case flows through the team — the lead session orchestrates,
small agent stages investigate in parallel, and the human holds every
gate that matters:

```mermaid
flowchart TD
    human(["Human"]) -->|"question / artifact"| intake

    intake["1&nbsp;· Intake — classify the case, write case.yaml, caselint it"] --> fanout
    fanout["2&nbsp;· Fan-out — launch stages in parallel"]

    subgraph stages["Static stages — each writes cases/&lt;id&gt;/findings/&lt;stage&gt;.md"]
        ds["doc-search<br/>okp/mimcp · rhkcs · rh-docs · rh-security · mslearn · aws"]
        st["source-trace<br/>casket (optional)"]
        ca["crash-analyze<br/>drgn · gdb"]
        ia["iac-author<br/>terraform · opentofu · ansible<br/>writes IaC, runs nothing"]
    end

    cd["cluster-diag — LIVE READ<br/>openshift-mcp, approved context only"]

    lv["lab-verify — DYNAMIC<br/>disposable lab, never production"]

    fanout --> ds & st & ca & ia
    fanout -.->|"cluster track, context named<br/>at → Proceed?"| cd
    ia -->|"cases/&lt;id&gt;/iac/"| lv
    fanout -.->|"only after the human approves<br/>APPROVE_&lt;id&gt;.md"| lv

    ds & st & ca & ia --> fanin
    lv -.-> fanin
    cd -.-> fanin
    fanin["3&nbsp;· Fan-in — read findings, spot gaps"]

    follow["github-trace · jira-trace · lore-trace<br/>(conditional, read-only)"]
    fanin -.->|"a stage surfaced a<br/>PR / Jira key / kernel commit<br/>(budget: max_stage_runs · max_depth)"| follow
    follow -.->|"findings/&lt;stage&gt;.md"| fanin

    fanin -->|"pipeline.py freeze<br/>seal + lock the fact base"| syn["synthesize — cross-reference all findings (English)"]
    syn --> report[("results/synthesis.md<br/>ranked hypotheses · Confidence + Basis + refs")]
    syn -.->|"report_language ≠ en"| loc["localize — English draft → Japanese"]
    loc -.-> report
    report --> qc["4&nbsp;· Quality check (gates.py)<br/>chain verify · approval · reportlint · urlcheck · quotecheck · versioncheck · linkcheck · prosecheck (ja) · two judgment gates (C1/C2)"]
    qc -.->|"send-back, by sub-code"| syn
    qc -.->|"C2/prose · translation-only C1/link"| loc
    qc -->|"handoff"| human2(["Human — final call, writes verdict.md"])
```

And how JANUS improves itself — two periodic agents sit outside the
pipeline and feed a human-gated review queue:

```mermaid
flowchart LR
    case["Completed case"] -->|"new failure pattern,<br/>human-approved"| lessons
    lessons[("janus-lessons<br/>project-local staging")] -->|"injected into<br/>stage briefs"| next["Next case"]

    verdicts[("verdict.md × 10<br/>or weekly")] --> si["self-improver<br/>metrics: hit rate, escalation<br/>precision/recall, calibration"]
    lessons -->|"recurs across ≥2 cases"| si
    report[("results/synthesis.md<br/>high-confidence upstream defect")] --> ua["upstream-adviser<br/>advisory only — never<br/>opens issues/PRs itself"]

    si -->|"IMPROVE_&lt;date&gt;.md"| rq[("review-queue/")]
    ua -->|"contribution drafts"| rq
    rq -->|"human approves"| plugin["Plugin agent catalogs<br/>failure & reusable patterns,<br/>process changes"]
```

### Pipeline stages

The pipeline has eleven composable stages connected by a universal
`findings/*.md` format, plus two periodic agents:

```
{ doc-search, source-trace, crash-analyze, iac-author | [approve] lab-verify }
  | synthesize [| localize]
```

- `github-trace`, `jira-trace` and `lore-trace` join conditionally when
  another stage surfaces an upstream PR/issue, a Jira ticket, or an
  upstream kernel commit / `Fixes:` tag / LKML thread.
- `cluster-diag` reads a live OpenShift cluster (events, pod and node
  logs, alerts, Prometheus) from the `cluster` track — read-only, on the
  one context the human approves at `→ Proceed?` (`case.yaml`
  `cluster_context`); it never mutates and never sees Secrets or the
  kubeconfig.
- `localize` runs only when `report_language` ≠ `en`; synthesize always
  reasons and writes in English first.
- Reusable investigation patterns (drgn triage, CVE tracing, refuting an
  a-priori hypothesis, goroutine-leak repro, etc.) are inlined into each
  agent so they travel with the plugin. Tool mechanics (okp-mcp / mimcp
  query rules, rhkcs, rh-security-mcp, casket pinning, cloud doc layers) and
  synthesize's per-mode report templates are progressive-disclosure
  references under `skills/janus/references/`, loaded only when a brief
  names them.

| Stage | Role | Tools | Safety | Model |
|---|---|---|---|---|
| doc-search | Red Hat docs / CVE / KB (+ ARO/Azure, ROSA/AWS layers) | okp-mcp or mimcp, rhkcs, rh-docs, rh-security-mcp, rh-api-mcp, mslearn, aws-*, slack | Static | sonnet |
| source-trace | Version-specific shipped source | casket-mcp (optional), github (fix diffs) | Static | sonnet |
| github-trace | Upstream PR / issue / commit (conditional) | github (read-only) | Static | sonnet |
| jira-trace | Jira tickets (conditional) | atlassian (read-only) | Static | sonnet |
| lore-trace | Upstream kernel patches, `Fixes:`, -stable, LKML (conditional) | kernel-lore (read-only) | Static | sonnet |
| cluster-diag | Live OpenShift events, logs, alerts, metrics | openshift-mcp (read-only) | Live read | sonnet |
| crash-analyze | vmcore / coredump | drgn-mcp, gdb | Static | inherit |
| iac-author | Authors + statically validates lab IaC | terraform / opentofu / ansible MCP (authoring subset) | Static | sonnet |
| lab-verify | Verification on a disposable lab | oc, terraform/tofu CLI, bpftrace, linux-mcp | Dynamic | inherit |
| synthesize | All findings → English report | read only | Static | inherit |
| localize | English report → Japanese | read only | Static | sonnet |
| self-improver *(periodic)* | Metrics + improvement proposals | read only | Advisory | inherit |
| upstream-adviser *(periodic)* | Upstream contribution drafts | okp/mimcp, rhkcs, rh-security, rh-api, github, kernel-lore (read-only) | Advisory | inherit |

`inherit` runs on the session's model (Opus under an Opus lead, Sonnet in
Sonnet-only environments). SKILL.md's roster is the source of truth;
`validate.py` fails when an agent's `model:` disagrees with it.

### The lead's mechanical steps — `pipeline.py`

The lead keeps the judgment calls (composition, which gap to chase,
whether a gate passes) and hands the mechanics to
`skills/janus/scripts/pipeline.py`:

```bash
pipeline.py init <id> --mode theme --theme "<question>" --tracks documentation,source
pipeline.py brief cases/<id> doc-search            # deterministic brief → audit/briefs/
pipeline.py status cases/<id>                      # findings on disk, budget, digest
pipeline.py brief cases/<id> jira-trace --after doc-search   # a budgeted follow-up hop
pipeline.py usage cases/<id> doc-search --total-tokens 41200 --ended-at now   # usage → audit/usage/
pipeline.py freeze cases/<id>                      # lint, verify, anchor map, seal, lock
pipeline.py handoff cases/<id> --status done       # gates.py + sendback check, chain.py close
pipeline.py metrics cases                          # runs vs budget, limits hit, rounds, tokens
```

**Budgeted convergence loop.** Follow-ups no longer stop at a fixed one
round / two stages. Each follow-up is a hop from the stage whose gap it
closes, and the loop runs until every primary objective has VERIFIED
evidence, the case's `max_stage_runs` investigation runs are spent
(default 8), the next hop would exceed `max_depth` (default 3), or no
routable gap is left. `pipeline.py brief` refuses an over-budget hop and
that gap goes into the report; raising a limit is your call, in
`case.yaml`. Full flags and exit codes:
`skills/janus/references/pipeline-cli.md`.

## Prerequisites

| Requirement | Purpose | Required? |
|-------------|---------|-----------|
| [Claude Code](https://claude.ai/code) or [Antigravity](https://antigravity.google) (`agy`) | Plugin host (CLI, desktop, IDE, or web) | **Yes** |
| Python 3.9+ | `validate.py`, `selftest.py`, integrity scripts (`chain.py`, `urlcheck.py`, etc.) | **Yes** |
| Bash 4+ | Shell-based tests and hook scripts | **Yes** |

### MCP servers (per case type)

None of the MCP servers are bundled — paths are machine-specific.
Register each one before running an investigation (see **MCP
dependencies** below for setup commands).

| Server | Used by | Required? |
|--------|---------|-----------|
| [okp-mcp](https://github.com/rhel-lightspeed/okp-mcp) | doc-search, upstream-adviser (CVE / errata / KB) | Recommended (or mimcp) |
| `mimcp` (built into the Offline Knowledge Portal 1.3+) | doc-search, upstream-adviser (CVE / errata / docs, offline; no KCS) | Alternative to okp-mcp |
| [rhkcs-mcp](https://github.com/cldmnky/mcp-servers) (`rhkcs`) | doc-search, upstream-adviser (live KCS solutions) | Optional; recommended with mimcp |
| [MCP server for Red Hat Documentation](https://docs.redhat.com/en/documentation/mcp_server_for_red_hat_documentation/current) (`rh-docs`) | doc-search (live docs.redhat.com) | Recommended |
| [MCP server for Red Hat security content](https://docs.redhat.com/en/documentation/mcp_server_for_red_hat_security_content/1.0) (`rh-security-mcp`) | doc-search, upstream-adviser (live CVE / errata) | Recommended |
| `rh-api-mcp` | doc-search, upstream-adviser (errata by advisory ID, `rh_get_errata`) | Optional; fallback when rh-security-mcp is absent |
| [casket-mcp](https://github.com/nogunix/ocp-source-collector/blob/main/mcp/README.md) | source-trace (versioned source) | Optional |
| [drgn-mcp](https://github.com/walac/drgn-mcp) | crash-analyze (vmcore) | For crash cases |
| [GitHub MCP](https://github.com/github/github-mcp-server) | github-trace, upstream-adviser, source-trace (fix diffs) | Optional |
| [Atlassian Rovo MCP](https://support.atlassian.com/atlassian-rovo-mcp-server/) | jira-trace | Optional |
| [kernel-lore-mcp](https://github.com/nogunix/kernel-lore-mcp) | lore-trace, upstream-adviser | Optional |
| [openshift-mcp-server](https://github.com/openshift/openshift-mcp-server) | cluster-diag (live read-only) | For live-cluster cases |
| [mslearn](https://github.com/MicrosoftDocs/mcp) | doc-search (ARO/Azure layer) | For ARO cases |
| [aws-knowledge](https://knowledge-mcp.global.api.aws) / [aws-docs](https://github.com/awslabs/mcp) | doc-search (ROSA/AWS layer) | For ROSA cases |
| [aws-support](https://github.com/awslabs/mcp) (read-only `describe_*`) | doc-search (ROSA/AWS layer) | Optional |
| [aws-mcp](https://github.com/aws/agent-toolkit-for-aws) (Agent Toolkit for AWS, docs tools only) | doc-search (ROSA/AWS layer) | Optional |
| [terraform-mcp-server](https://github.com/hashicorp/terraform-mcp-server) | iac-author | For lab IaC |
| [opentofu-mcp-server](https://github.com/opentofu/opentofu-mcp-server) | iac-author (alternative or addition to terraform) | For lab IaC |
| [ansible-dev-tools](https://github.com/ansible/ansible-dev-tools) | iac-author | For lab IaC |
| [linux-mcp-server](https://github.com/rhel-lightspeed/linux-mcp-server) | lab-verify | For live verification |
| [slack-mcp](https://github.com/redhat-community-ai-tools/slack-mcp) | doc-search (team context) | Optional |

Register each server under the name used here — a subagent's tool list is a
fixed enumeration, so a differently named server is invisible to the stage.
doc-search's optional layers (cloud docs, rh-docs, rhkcs) and cluster-diag's OpenShift server accept a second name too;
see [Server names matter](#server-names-matter).

### Optional CLI tools

| Tool | Purpose |
|------|---------|
| [textlint](https://github.com/textlint/textlint) + [ja-technical-writing](https://github.com/textlint-ja/textlint-rule-preset-ja-technical-writing) | Japanese report prose check (gate C2/prose) — optional extra rules on top of prosecheck's built-in stdlib checks |
| [ax](https://github.com/yusukebe/ax) | Token-aware web fetching |
| [mdq](https://github.com/yshavit/mdq) | Markdown querying (jq for Markdown) |

## Install

This repo is itself a Claude Code plugin marketplace
(`.claude-plugin/marketplace.json`). Inside a Claude Code session:

```
/plugin marketplace add nogunix/janus   # register straight from GitHub
/plugin install janus@janus             # install the plugin (plugin@marketplace)
```

Or from a local clone (useful when editing the plugin):

```bash
git clone https://github.com/nogunix/janus.git ~/janus
```

```
/plugin marketplace add ~/janus     # register the local marketplace
/plugin install janus@janus         # install the plugin (plugin@marketplace)
```

When editing the plugin, run `python3 scripts/validate.py` before
committing — it checks manifest schema, skill/agent frontmatter,
hook-script paths, and SKILL.md ↔ agents/ stage sync.

Submitted to Anthropic's community marketplace for review; once approved
it will also be installable via `/plugin marketplace add
anthropics/claude-plugins-community` → `janus@claude-community`. Until
then, use the direct-from-GitHub install above — it installs from `main`,
which is always the latest plugin version (tagged releases are cut per
version); see Updating below for picking up later releases.

Restart Claude Code so the skills and agents load, then verify:

- `/plugin` — `janus` shows as installed and enabled
- `/janus` appears in the skill list; the 13 `janus:*` agents (11
  pipeline stages + 2 periodic) appear in the Agent tool list

#### Updating

Claude Code does not load the plugin from the marketplace source. It
loads a copy taken at install time under
`~/.claude/plugins/cache/janus/janus/<version>/`. A `git pull` or a local
edit is therefore not picked up on its own, and neither is a new
release on GitHub, even though `/plugin` lists the clone as
"Read from". To update:

```
/plugin marketplace update janus    # re-read the marketplace (GitHub or local clone)
/plugin update janus@janus          # re-copy the plugin into the cache
```

Then restart Claude Code. Running only `marketplace update` leaves the
old cached version loaded. The same commands work from a shell as
`claude plugin marketplace update janus` and
`claude plugin update janus@janus`. `/plugin` shows the version that is
loaded; compare it with `plugins/janus/.claude-plugin/plugin.json`.

To remove the plugin:

```
/plugin uninstall janus@janus       # remove the plugin
/plugin marketplace remove janus    # remove the marketplace entry
```

### Antigravity (`agy`)

`plugins/janus` also ships a native Antigravity manifest (`plugin.json`) and
root `hooks.json`. Install from a local clone:

```bash
agy plugin install ~/janus/plugins/janus
agy agent                           # verify the 13 agents are listed
```

Or enable workspace-level discovery when working directly inside a clone by
adding `.agents/plugins.json` (`{"entries": [{"path": "plugins"}]}`).

#### Antigravity setup notes

1. **Sync subagent tool definitions** — `plugins/janus/agents/*.md` use Claude
   Code tool names (`Read`, `Write`, `Edit`, `Bash`, `SendMessage`), which
   Antigravity's component registry rejects on direct subagent launch, and
   stages declare the Claude aliases `model: sonnet` / `model: inherit`. Generate
   workspace-local overrides under `.agents/agents/` (gitignored, tools
   mapped and `model:` set to `pro` for heavy stages, `inherit` for light
   ones) before running a case:

   ```bash
   python3 scripts/sync-agy-agents.py
   ```

2. **Reduce MCP approval prompts** — JANUS stages call `call_mcp_tool` dozens
   of times per case. Run `/permissions` in the Antigravity CLI, open **Allow**
   → **+ Add new matcher...**, and add read-only server matchers (e.g.
   `mcp(okp-mcp/*)`, `mcp(mimcp/*)`, `mcp(rhkcs/*)`, `mcp(rh-security-mcp/*)`, `mcp(rh-docs/*)`,
   `mcp(rh-api-mcp/*)`, `mcp(casket/*)`, `mcp(github/*)`, `mcp(kernel-lore/*)`,
   `mcp(mslearn/*)`) or `mcp(*)`. For unattended runs within the workspace, you
   can also start with `agy --mode auto` (JANUS `PreToolUse` hooks remain active).

3. **Red Hat SSO OAuth (`redirect_uri not allowed`)** — `rh-docs` and
   `rh-security-mcp` only allow `http://localhost:<port>/callback`, whereas
   Antigravity's interactive OAuth flow uses `127.0.0.1` / `antigravity.google`.
   If interactive login fails, copy/refresh tokens from Claude Code's
   `~/.claude/.credentials.json` into `~/.gemini/antigravity-cli/mcp_oauth_tokens.json`
   or rely on `okp-mcp` / `mimcp` + `rh-api-mcp`.

4. **Orchestrator (Argon) mode (recommended)** — Select **Orchestrator (Argon)**
   in Antigravity to split the JANUS lead across Planner (Argon) and Executor:
   - **Planner (Argon)** owns Intake & Composition (Steps 1–2), Dynamic Gate
     review (Step 4), Fan-in gap/follow-up decisions (Step 5), and C1/C2
     Judgment Gates (Step 7).
   - **Executor** handles mechanical execution (`pipeline.py init / brief /
     status / freeze / handoff`, `invoke_subagent`, `gates.py`) — or runs
     Phase 2 in one go as a `run_workflow` with
     `skills/janus/scripts/agy_pipeline_workflow.py`.
   - **Hybrid subagent models**: `invoke_subagent` passes `Model: "pro"` for
     heavy-reasoning stages (`crash-analyze`, `lab-verify`, `synthesize`,
     `self-improver`, `upstream-adviser`) and `Model: "inherit"` for all other
     stages (`doc-search`, `source-trace`, `github-trace`, `jira-trace`,
     `lore-trace`, `cluster-diag`, `iac-author`, `localize`). This policy is loaded automatically via
     `plugins/janus/rules/AGENTS.md` and synced to `.agents/` by
     `scripts/sync-agy-agents.py`.

5. **Phase 2 as one `run_workflow`** — after the Planner approves the
   composition, the Executor can run fan-out → status → freeze →
   synthesize [→ localize] → `gates.py` in one workflow:

   ```bash
   python3 plugins/janus/skills/janus/scripts/agy_pipeline_workflow.py \
     cases/<id> --stages doc-search,source-trace
   ```

   It hands back to the Planner (exit 3) on anything needing judgment — an
   outstanding stage, a lint FAIL, listed gaps, a refused freeze. Re-run
   with `--resume --accept-gaps` once the Planner has decided; `--dry-run`
   prints the plan anywhere and launches nothing. Subagent `Model` values
   come from the rules' Hybrid Subagent Model Table at run time.

6. **MCP safety on Antigravity** — Antigravity calls MCP tools through
   `call_mcp_tool`, which bypasses the agents' static `tools:` grants. The
   `hooks/mcp-boundary.py` PreToolUse hook enforces the same boundary on
   both hosts (no executing / mutating tools, no Secret or kubeconfig
   reads). The root `hooks.json` and `plugin.json` are generated from the
   Claude Code files by `python3 scripts/sync-agy-agents.py --tracked`;
   `--check` (and `validate.py`) fails on drift.

## What's in the plugin

```
.claude-plugin/marketplace.json      # marketplace listing → plugins/janus
plugins/janus/
  .claude-plugin/plugin.json         # plugin manifest
  rules/AGENTS.md                    # Antigravity Orchestrator (Argon) & hybrid model rules
  skills/janus/SKILL.md              # /janus — pipeline driver
  skills/janus/references/           # SKILL.md detail, stage playbooks, report templates (on demand)
  skills/janus/scripts/pipeline.py   # lead's mechanical steps: init, brief, status, freeze, handoff + stage budget
  skills/janus/scripts/agy_pipeline_workflow.py # Antigravity run_workflow template for Phase 2
  skills/janus/scripts/gates.py      # runs the eight step-7 checks, prints only non-passes
  skills/janus/scripts/approvalcheck.py # lab work has an approval on record
  skills/janus/scripts/caselint.py   # case.yaml vocabulary check, run at intake
  skills/janus/scripts/reportlint.py # report structure + recomputed counts (C2/section, C1/basis)
  skills/janus/scripts/sendback.py   # send-back ledger + the stopping rule (round cap, repeats)
  skills/janus/scripts/findings.py   # findings format lint + fan-in digest for the lead
  skills/janus/scripts/chain.py      # per-case evidence hash ledger (seal/verify/lock)
  skills/janus/scripts/urlcheck.py   # reference-URL liveness check (backs gate C1/url)
  skills/janus/scripts/quotecheck.py # verbatim-quote fidelity: report vs findings (C2/quote), findings vs source captures (freeze)
  skills/janus/scripts/outline.py    # heading tree + line ranges of a long capture (structure-first reading)
  skills/janus/scripts/versioncheck.py # version-provenance check (backs gate C2/version)
  skills/janus/scripts/linkcheck.py  # evidence links resolve to a real file/anchor (backs C1/link)
  skills/janus/scripts/prosecheck.py # ja report prose, stdlib core rules + optional textlint (gate C2/prose)
  skills/janus/scripts/textlintrc.json # rule limits / preferred style for the above
  skills/janus/scripts/anchors.py    # findings heading → GitHub slug map (evidence links)
  skills/janus/scripts/obsidian_export.py # case → Obsidian notes (Properties, callouts, resolvable evidence links) [+ PDF]
  skills/deck/                       # layer over Anthropic's pptx skill (required): JP fonts, diagrams, PDF/QA
  skills/gslides/                    # report → Google Slides via the gws CLI
  skills/md2pdf/                     # Markdown → PDF (ope, headless Obsidian syntax; CJK)
  skills/okp-doc-search/             # okp-mcp research entry point (→ janus/references/playbook-okp.md; mimcp / rhkcs fallback)
  skills/ocp-triage-heuristics/      # experiential OCP live-cluster triage reference
  plugin.json, hooks.json            # Antigravity manifest + hooks (generated by sync-agy-agents.py --tracked)
  hooks/                             # secret-safety + evidence-lock/-shell/-drift + findings-truncation (PreToolUse denies) + mcp-boundary (MCP-call deny, both hosts) + evidence-chain (PostToolUse auto-seal) + source-capture (PostToolUse verbatim MCP source capture)
  agents/                            # 13 agents (patterns inlined; tool playbooks in skills/janus/references/)
    doc-search  source-trace  github-trace  jira-trace  lore-trace
    cluster-diag  crash-analyze  iac-author  lab-verify  synthesize
    localize  self-improver  upstream-adviser
scripts/validate.py                  # repo consistency checks (CI-friendly, stdlib-only)
scripts/selftest.py                  # offline self-tests for every bundled script and hook (incl. pipeline.py, mcp-boundary.py)
scripts/sync-agy-agents.py           # dual-host sync: Antigravity plugin.json / hooks.json (--tracked, --check) + local .agents/ overrides
.github/workflows/ci.yml             # runs both on every push / PR
```

## MCP dependencies (environment-specific)

The plugin does not bundle MCP config — server paths are machine-specific.
Register each server yourself (`claude mcp add …`) before running an
investigation, then confirm `claude mcp list` shows `✔ Connected` — a tool
being advertised isn't the same as the server being reachable.

**macOS: LAN-hosted MCP servers fail with `EHOSTUNREACH`.** If servers
on another machine in your LAN fail while localhost and internet servers
connect, macOS Local Network Privacy is denying the binary that runs
Claude Code (often an ad-hoc-signed Homebrew `node`). Allow it under
System Settings → Privacy & Security → Local Network, or run Claude Code
from a signed build, then restart the session. Until then, every stage
that depends on those servers degrades or cannot be composed. Record it
as an environment gap, not a negative result.

### okp-mcp — Red Hat docs / CVE / errata / KB
Bridges to the official **Offline Knowledge Portal** (OKP) Solr index.
Requires a Red Hat account (`registry.redhat.io` access + an OKP access key
from <https://access.redhat.com/offline/access/>). The bridge server itself
is public OSS: <https://github.com/rhel-lightspeed/okp-mcp>.

```bash
podman login registry.redhat.io        # needs a Red Hat account
# build the okp-mcp bridge image per github.com/rhel-lightspeed/okp-mcp
podman play kube okp-pod.yaml          # manifest below
claude mcp add --transport http okp-mcp http://localhost:8000/mcp --scope user
```

`okp-pod.yaml` — Solr + bridge in one pod:
```yaml
apiVersion: v1
kind: Pod
metadata:
  name: okp-mcp
spec:
  containers:
    - name: redhat-okp
      image: registry.redhat.io/offline-knowledge-portal/rhokp-rhel9:latest
      ports:
        - containerPort: 8983
          hostPort: 8983
      env:
        - name: ACCESS_KEY
          value: "<your-okp-access-key>"
        - name: SOLR_JETTY_HOST
          value: "0.0.0.0"
      volumeMounts:
        - name: redhat-okp-data
          mountPath: /opt/solr/server/solr/portal/data
    - name: okp-mcp
      image: localhost/okp-mcp:latest
      ports:
        - containerPort: 8000
          hostPort: 8000
      env:
        - name: MCP_SOLR_URL
          value: "http://localhost:8983"
  volumes:
    - name: redhat-okp-data
      persistentVolumeClaim:
        claimName: redhat-okp-data
  restartPolicy: Always
```

### rh-docs — MCP server for Red Hat Documentation (live docs.redhat.com)
Red Hat's hosted MCP server for product documentation (GA 2026-10). doc-search
uses `redhat_docs_search` / `redhat_docs_fetch` for what the docs say *now* —
release notes, deprecations and procedures newer than okp-mcp's snapshot.
It covers docs.redhat.com only (no KCS, CVE or errata) and returns no section
anchors, so it complements okp-mcp rather than replacing it. Needs a Red Hat
account; authentication is Red Hat SSO (OAuth) in the browser.

```bash
claude mcp add --scope user --transport http rh-docs https://docs-mcp.api.redhat.com/mcp
# then in Claude Code: /mcp → rh-docs → Authenticate (Red Hat SSO, once)
```

The Docs team's `mcp.json` snippets name it `Red-Hat-documentation`;
doc-search grants both spellings (see [Server names](#server-names-matter)).
Red Hat's setup page suggests `Red Hat Documentation MCP Server`, but
`claude mcp add` rejects names with spaces — use `rh-docs`.

### rh-security-mcp — MCP server for Red Hat security content (live CVE / errata)
Red Hat's hosted MCP server for CVE and advisory data. doc-search uses it
first for every CVE / errata question: search with product, severity and
date filters, per-product affected state (Fixed / Not affected / Will not
fix …), CVE → advisory mapping, and the fixed RPMs of an advisory. It is
live (CVEs appear the day they are published) where okp-mcp / mimcp is a snapshot,
and it supersedes rh-api-mcp's `rh_get_errata`. It has no KCS solutions,
so okp-mcp or rhkcs stays in the pipeline for workarounds. Same Red Hat
SSO as rh-docs. When rh-security-mcp is not connected, doc-search confirms
advisories with rh-api-mcp's `rh_get_errata`; that takes advisory IDs only,
so a CVE is confirmed through the RHSA that fixes it.

```bash
claude mcp add --scope user --transport http rh-security-mcp https://security-mcp.api.redhat.com/mcp
# then in Claude Code: /mcp → rh-security-mcp → Authenticate (Red Hat SSO, once)
```

`rh-security-mcp` is the name Red Hat's setup page suggests, so no alias is
needed.

### rh-api-mcp — errata lookup by advisory ID (fallback)
A Red Hat Customer Portal API server. JANUS grants it one tool,
`rh_get_errata`: given an advisory ID (`RHSA-2024:4312`) it returns the
live, authoritative advisory — severity, affected products and NVRs, CVE
list, Bugzilla links. It has no search, so it confirms an ID that okp-mcp
or mimcp surfaced rather than discovering one. doc-search and
upstream-adviser use it only when rh-security-mcp is not connected, which
makes it the live-errata path for hosts where Red Hat SSO cannot complete
(see the Antigravity notes). Kernel advisories return very large payloads.
No public server is referenced here; register yours under the name
`rh-api-mcp` so the grant matches.

### mimcp — the Offline Knowledge Portal's built-in MCP server
RHOKP 1.3 and later serve an MCP server, `mimcp`, at `/mcp` on the portal's
web port (8080 in the container), so the portal container alone is enough —
no separate bridge. Red Hat is replacing okp-mcp with it. It has one tool,
`search` (hybrid keyword + semantic, optional product/version filter), over
the same offline corpus: documentation, CVEs and errata, but **no KCS
solutions** and no fetch tool. doc-search uses okp-mcp when both are
connected and mimcp otherwise; pair it with rhkcs for solutions and rh-docs
for opening documents. Do not put `?`, `*` or `~` in its queries: they reach
Solr unescaped and the word they touch stops matching
(`playbook-mimcp.md`).

```bash
# expose the portal's web port, e.g. add to the redhat-okp container above:
#   - containerPort: 8080
#     hostPort: 8085
claude mcp add --scope user --transport http mimcp http://localhost:8085/mcp
```

### rhkcs — live KCS solutions (community server)
`rhkcs-mcp` from [cldmnky/mcp-servers](https://github.com/cldmnky/mcp-servers)
searches the Customer Portal's KCS solutions and articles live
(`search_kcs`) and opens a solution (`get_kcs`). It sees solutions newer than
the offline snapshot, and it is the KCS source when only mimcp is connected.
It is a community project, not a Red Hat product. It needs your Red Hat API
offline token (<https://access.redhat.com/management/api>) in
`RH_API_OFFLINE_TOKEN`.

```bash
# stdio
claude mcp add --scope user -e RH_API_OFFLINE_TOKEN=<token> rhkcs -- rhkcs-mcp
# or HTTP (no client auth — bind to localhost or a trusted network)
rhkcs-mcp -http 127.0.0.1:8092 &
claude mcp add --scope user --transport http rhkcs http://127.0.0.1:8092/mcp
```

The upstream README's `mcpServers` snippet names it `redhat-kcs`; doc-search
and upstream-adviser grant both spellings.

### casket-mcp — versioned OpenShift / RHEL / CNV source code
Used by source-trace to search and read the exact source behind a
specific OCP release — component git trees, operator bundles, SRPMs, and
layered-product operands. Optional: without it, source-trace is skipped
and the report notes a gap.

Its release-aware tools answer what GitHub cannot, because they depend on
what each release **shipped**: `source_for_image` (image digest → built
commit and source tree), `find_dependency_users` (CVE impact on shipped
dependencies), `release_diff` (what changed between two payload patches),
`rpm_source` (RHCOS SRPM with Red Hat patches) and `check_patch_shipped`
(is a fix's diff in each release's shipped source — backports and
non-public build commits included). source-trace fetches a fix's diff
with the GitHub MCP (`get_commit` / `pull_request_read`) for the last one.

casket-mcp is part of
[ocp-source-collector](https://github.com/nogunix/ocp-source-collector).
Full setup (venv, registration, LAN access):
[mcp/README.md](https://github.com/nogunix/ocp-source-collector/blob/main/mcp/README.md).

```bash
# Local (stdio) — run from the ocp-source-collector checkout
claude mcp add casket -- "$CASKET_WORK"/mcp/.venv/bin/python \
  "$CASKET_WORK"/mcp/casket_mcp.py

# Or from another machine on the LAN (HTTP, casket-host runs the server)
claude mcp add --transport http casket http://<CASKET_HOST_IP>:8765/mcp
```

### mslearn — Microsoft Learn docs for the ARO/Azure layer
Public remote server, no auth, used by doc-search. Official server docs:
<https://github.com/MicrosoftDocs/mcp>.
```bash
claude mcp add --transport http mslearn https://learn.microsoft.com/api/mcp
```
Microsoft's own snippet names the server `microsoft-learn`; doc-search
grants both spellings, so either registration works (see
[Server names](#server-names-matter)).

### aws-docs / aws-knowledge / aws-support — AWS docs for the ROSA/AWS layer
The AWS mirror of mslearn, used by doc-search for **ROSA (Red Hat OpenShift
Service on AWS)** and the AWS services beneath it. All optional, from
[awslabs/mcp](https://github.com/awslabs/mcp); doc-search uses whichever are
connected and skips the rest.

- **aws-knowledge** — hosted, read-only, no auth; cross-searches AWS docs /
  blogs / What's New / API references:
  ```bash
  claude mcp add --transport http aws-knowledge https://knowledge-mcp.global.api.aws
  ```
- **aws-docs** — read-only, no credentials; runs via `uvx`:
  ```bash
  claude mcp add aws-docs -- uvx awslabs.aws-documentation-mcp-server@latest
  ```
- **aws-support** — needs AWS credentials + a Business/Enterprise support
  plan. **Only its read-only `describe_*` tools are granted** to doc-search
  (the case create / reply / resolve tools are deliberately withheld — JANUS
  never mutates a support case):
  ```bash
  claude mcp add aws-support --env AWS_PROFILE=<profile> --env AWS_REGION=us-east-1 \
    -- uvx awslabs.aws-support-mcp-server@latest
  ```
- **aws-mcp** — the [Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws),
  AWS's designated successor to the awslabs servers. Usually installed as
  the `aws-core` plugin, which registers it as `plugin:aws-core:aws-mcp`.
  Only its no-auth `aws___search_documentation` /
  `aws___read_documentation` / `aws___retrieve_skill` are granted;
  `aws___call_aws` and `aws___run_script` are refused by `validate.py`.

#### Server names matter
A subagent's tool list is a **fixed enumeration**, so a server registered
under a different name than the one JANUS enumerates is invisible to the
stage — silently, with no error. doc-search therefore grants each optional
layer under two names: JANUS's short one and the one the upstream project's
own install snippet produces. A dot in the registered name
becomes an underscore in the tool name.

| Layer | Short name | Upstream default |
|---|---|---|
| Microsoft Learn | `mslearn` | `microsoft-learn` |
| AWS docs | `aws-docs` | `awslabs.aws-documentation-mcp-server` |
| AWS Knowledge | `aws-knowledge` | `aws-knowledge-mcp-server` |
| AWS Support | `aws-support` | `awslabs.aws-support-mcp-server` |
| Agent Toolkit for AWS | `aws-mcp` | `plugin:aws-core:aws-mcp` |
| Red Hat Documentation | `rh-docs` | `Red-Hat-documentation` |
| Red Hat KCS (rhkcs-mcp) | `rhkcs` | `redhat-kcs` |
| OpenShift MCP (cluster-diag) | `openshift-mcp` | `openshift-mcp-server` |

For OpenShift the second name is the project's own: its README snippets
register the server as the generic `kubernetes`, which cluster-diag does
not see — rename it.

Registering under any **third** name will not work: rename it to one of
the two (`claude mcp remove <name>` then re-add), except for the plugin-
provided `plugin:aws-core:aws-mcp`, whose name the user cannot change —
which is why it is enumerated here.

### slack — optional, bring your own workspace
doc-search can supplement official docs with your team's Slack
discussions. It calls the tools of
[redhat-community-ai-tools/slack-mcp](https://github.com/redhat-community-ai-tools/slack-mcp)
(`search_messages`, `get_thread`, `get_channel_history`,
`list_joined_channels`, …), which runs locally via Podman/Docker
(`quay.io/redhat-ai-tools/slack-mcp`) or its one-shot setup script.
Register it with **`SLACK_MCP_READ_ONLY=1`** so state-mutating tools
(post/react/join) error out — JANUS only reads. Point it at a workspace
you are authorized to search. Slack hits are supplementary evidence
only — findings attribute them as `[slack] #channel, YYYY-MM-DD` and
never rest a conclusion on them alone. Without it, doc-search simply
skips the Slack angle.

### atlassian (Rovo MCP) — optional, Jira ticket deep-dive
Used by the conditional `jira-trace` stage when another stage surfaces a
Jira ticket key (e.g. Red Hat Jira `RHEL-NNNNN` / `OCPBUGS-NNNNN`).
This is Atlassian's official remote server (Jira Cloud sites), with
OAuth 2.1 — no API token to manage. Register it under the name
`atlassian`, then authenticate once from `/mcp`:
```bash
claude mcp add --transport http atlassian -s user https://mcp.atlassian.com/v2/mcp
```
The safety boundary is the tool grant, not a server flag: jira-trace is
granted only `getJiraIssue` / `searchJiraIssuesUsingJql` / `search`, and
`validate.py` fails the build if any agent is granted `executeWrite` or
`executeDestructive` (JANUS never creates, edits, comments on, or
transitions tickets). Without this server, jira-trace is skipped and
ticket references stay in the report as gaps.

### kernel-lore — optional, upstream kernel mailing-list archive
[kernel-lore-mcp](https://github.com/nogunix/kernel-lore-mcp) indexes
lore.kernel.org (LKML and subsystem lists) for patch, thread and trailer
search plus `lore_stable_backport_status`, `lore_fix_status` and
`lore_series_timeline`. Used by the conditional `lore-trace` stage and by
upstream-adviser's existing-tracking check on kernel targets. You host it
yourself (Streamable HTTP, no auth); register its endpoint as
`kernel-lore`:
```bash
claude mcp add --transport http kernel-lore http://<host>:<port>/mcp
```
Every tool is read-only, but the grants are still enumerated; the
LLM-sampling tools (`lore_summarize_thread`, `lore_classify_patch`,
`lore_explain_review_status`) are left out because they return a model's
paraphrase rather than the mail. Without it, lore-trace is skipped and
upstream kernel questions stay with github-trace / doc-search or become
gaps.

### openshift — read-only live cluster diagnostics (cluster-diag)
[openshift-mcp-server](https://github.com/openshift/openshift-mcp-server),
used by `cluster-diag` for events, pod and node logs, kubelet stats,
non-secret resources, Alertmanager alerts/silences and Prometheus
queries. Run it with `--read-only` and register it as `openshift-mcp`
(or `openshift-mcp-server`). It talks to whatever cluster its kubeconfig
selects, so the lead names that context and API server on the pipeline's
`Live read` line, records it as `cluster_context` in `case.yaml`
(`caselint.py` fails a `cluster` track without it), and cluster-diag
verifies the API server before its first real query. That step-2
approval is the gate; `review-queue/APPROVE_<id>.md` stays reserved for
lab-verify. Three layers keep it read-only: only the enumerated read
tools are granted (`validate.py` fails any other grant on this server,
and `configuration_view` — which dumps the kubeconfig — on any server),
and `hooks/mcp-boundary.py` denies `configuration_view`, Secret/OAuth-token
reads, and the mutating tools (`pods_exec`, `resources_create_or_update`,
`nodes_debug_exec`, `vm_lifecycle`, silence writes, …) at call time.

### drgn — vmcore static analysis
Public OSS: <https://github.com/walac/drgn-mcp>, an MCP wrapper around
the [drgn](https://github.com/osandov/drgn) programmable kernel
debugger. Run it sandboxed — network-cut, read-only, unprivileged —
since upstream has no built-in sandboxing:
```bash
git clone https://github.com/walac/drgn-mcp.git
cd drgn-mcp && python3 -m venv .venv && .venv/bin/pip install -e .
claude mcp add drgn -s user -- "$(pwd)/.venv/bin/python" -m drgn_mcp.server
```

### github — upstream PR/issue/commit lookup
Official hosted read-only endpoint of
[github/github-mcp-server](https://github.com/github/github-mcp-server)
— no server to run yourself. The `/readonly` path serves only read
tools, which is the safety boundary here. Used by github-trace and
upstream-adviser:
```bash
claude mcp add --transport http github https://api.githubcopilot.com/mcp/readonly
```

### linux — read-only RHEL node/VM diagnostics
Public OSS: <https://github.com/rhel-lightspeed/linux-mcp-server>,
local or over SSH. Used by lab-verify. Register with `LINUX_MCP_TOOLSET=fixed` (lowercase) so the
arbitrary-script `run_script` toolset stays disabled — that's the safety
boundary that keeps lab-verify read-only:
```bash
pip install git+https://github.com/rhel-lightspeed/linux-mcp-server.git
claude mcp add linux -s user --env LINUX_MCP_TOOLSET=fixed -- linux-mcp-server
```

### terraform — provider/module/policy lookup for IaC authoring
HashiCorp's official
[terraform-mcp-server](https://github.com/hashicorp/terraform-mcp-server),
used by iac-author to write HCL against the current registry schema
instead of from memory. Its default tool set is read-only registry
lookup:
```bash
podman run -d -p 8090:8080 --name terraform-mcp \
  hashicorp/terraform-mcp-server:latest
claude mcp add --transport http terraform http://localhost:8090/mcp
```
Only the enumerated registry tools are granted. Enabling the server's
enterprise tools with a Terraform token adds `create_run` / `apply_run`,
which apply real infrastructure — JANUS never grants
`mcp__terraform__*` as a wildcard for exactly that reason.

### opentofu — OpenTofu registry lookup for IaC authoring
The [OpenTofu MCP server](https://github.com/opentofu/opentofu-mcp-server)
— the OpenTofu counterpart of `terraform` above, read-only by
construction (registry search, provider/module details and versions,
resource and data-source docs). iac-author works with `terraform`,
`opentofu`, or both, and records which CLI (`terraform` / `tofu`) the
lab's code is pinned for:
```bash
claude mcp add opentofu -t streamable-http https://mcp.opentofu.org/mcp
```

### ansible — scaffolding, lint, and best practices for IaC authoring
The [ansible-dev-tools](https://github.com/ansible/ansible-dev-tools) MCP
server, used by iac-author:
```bash
pip install ansible-dev-tools
adt mcp --sse --port 8081        # see the ansible-dev-tools docs for current flags
claude mcp add --transport sse ansible http://localhost:8081/sse
```
**Only the authoring subset is granted** — `ansible_lint`,
`ansible_content_best_practices`, `zen_of_ansible`,
`create_ansible_projects`, `define_and_build_execution_env`,
`adt_check_env`, `ade_environment_info`. Two of this server's tools are
deliberately granted to no agent: `ansible_navigator` runs playbooks
against real targets, and `ade_setup_environment` runs the host package
manager. Playbook execution belongs to lab-verify, post-approval, as an
explicit `ansible-playbook` command in the audit trail.

## Optional tooling

### ax (AI-era curl)

[ax](https://github.com/yusukebe/ax) is a token-aware CLI for web
fetching, page discovery, and structured data extraction — used in place
of `curl` + throwaway parsing scripts.

```bash
brew install oven-sh/bun/bun
git clone --depth 1 https://github.com/yusukebe/ax.git /tmp/ax-src
cd /tmp/ax-src && bun install --ignore-scripts
bun build src/index.ts --compile --outfile ~/bin/ax
npx skills add yusukebe/ax
```

### mdq (jq for Markdown)

[mdq](https://github.com/yshavit/mdq) queries Markdown documents the
way jq queries JSON — extract sections, lists, tables, links, and code
blocks by selector. Useful for filtering findings, reports, and `ax --md`
output.

```bash
brew install mdq
```

### textlint (Japanese reports only, optional)

Not an MCP server, and not required. For `report_language: ja` cases
`scripts/prosecheck.py` runs its four core rules in pure Python on every
install — no CLI, no network. When a `textlint` binary is on PATH it
also runs, adding the rest of the ja-technical-writing preset (doubled
助詞, spacing, …); its findings on the four core rules are dropped as
duplicates. Install it if you want those extra rules:

```bash
npm install -g textlint \
  textlint-rule-preset-ja-technical-writing \
  textlint-filter-rule-node-types
```

The config ships with the plugin at
`skills/janus/scripts/textlintrc.json` and is passed explicitly with
`-c`, so it never collides with a `.textlintrc` of your own. `prosecheck.py`
itself stays stdlib-only, CI needs no npm install, and `npx` is never
invoked, so nothing is ever downloaded mid-investigation.

## Working method (model-agnostic quality)

Investigation quality is enforced by explicit discipline, not by the
model in the seat:

- **Model provenance** — the claim above is only worth as much as your
  ability to check it, so every findings file records `model:` — the
  model that *actually* ran that stage — and the report's Execution
  Metadata carries the roll-up. The Model strategy table states what was
  *assigned*; the cost and refusal ladders substitute a different model
  without announcing it, so the table cannot be read backwards. A stage
  that cannot tell writes `unrecorded` rather than guessing.
  `validate.py` keeps the assigned side honest: every agent's declared
  model must match SKILL.md's roster, and the Model strategy table must
  not contradict it.
- **Evidence-basis labels** — every finding carries
  `Basis: VERIFIED | REASONED | ASSUMED` (tool output observed vs.
  inferred from reading vs. carried in) alongside its confidence, and a
  label is only promoted by new evidence.
- **Named acceptance gates** — the lead checks each report against two
  judgment gates: **C1 GROUNDING** (references, public URLs, no
  speculation language, basis integrity) and **C2 COMPLETENESS &
  FIDELITY** (completeness, verbatim artifact names, verbatim evidence
  quotes). Failures go back to synthesize by sub-code (`C1/basis`,
  `C2/quote-absent`, …); a HIGH hypothesis needs at least one VERIFIED
  finding behind it.
  Three of these checks are mechanical — reference liveness, quote
  fidelity, and the evidence chain (see **Integrity checks** below).
- **Causation gate** — crash-analyze may not record a crash cause
  without "X causes Y because Z" where X and Y are observations from
  this vmcore; correlation without a mechanism caps at MEDIUM.
- **Failure-pattern catalogs** — agents carry
  `symptom → wrong move → correct move` entries seeded from real cases
  (e.g. a search timeout means "reduce scope", never "report negative").
- **Lessons loop** — project-specific lessons are banked (with human
  approval) in `.claude/skills/janus-lessons/SKILL.md`, which plugin
  updates never overwrite; the lead injects relevant entries into stage
  briefs, and recurring ones get promoted into the plugin's own
  catalogs via the self-improver review queue.
- **Declared fail direction** — for each check, what it does when it
  *proves* a defect and what it does when it *cannot tell* are both
  written down, in the **Fail direction** table
  (`skills/janus/references/quality-gates.md`). Fail-closed
  where a defect is provable, fail-open where it is not (an air-gapped
  install has to stay usable), and across every row: **a notice means
  *not checked*, never *passed***.

### Integrity checks (mechanical, before any human-level gate)

Stdlib-only scripts turn "trust the report" into "check the report."
Eight run at handoff, and a failure sends the report back rather than
shipping it; one runs at intake, on the file that configures the work.

**Most of them run twice, and the first run is the author's own.** Each
stage lints its findings file before reporting complete; synthesize runs
`reportlint`, `linkcheck` and `quotecheck` on the report it just wrote,
and localize adds `prosecheck` to its translation. The lead's run at
handoff checks the sealed state and catches a stage that skipped its
own — but by then most defects are already gone. A check an author can
run is worth more than a check that only grades them, because the
alternative is a send-back round: the lead re-reads, writes a brief, the
agent re-reads the report, and the case waits on a defect its author
could have seen in one command.

**Evidence chain — `scripts/chain.py`.** Each case carries an
append-only hash ledger, `cases/<id>/chain.jsonl`. Every record holds
the sha256 of one evidence file plus the previous record's hash — the
same linked-hash idea as a blockchain. It makes edits **visible, never
impossible**: a legitimate revision (a report sent back to synthesize,
an updated finding) appends a new record and the ledger keeps the full
history; an edit that bypasses sealing breaks verification.

```
$ python3 scripts/chain.py verify cases/<id>
FAIL: TAMPER: results/synthesis.md changed after last seal
```

Sealing is mostly automatic — a PostToolUse hook
(`hooks/evidence-chain.py`) seals every write into the evidence set
(`case.yaml`, findings, report, audit logs, verdict) — and the lead
also seals explicitly before synthesis and at close (covering
shell-written files the hook can't see). Deleting a record to cover
tracks fails too: the broken hash link exposes the gap. The upshot is
that the audit trail behind a claim can't be quietly rewritten after
the fact, and the human verdicts self-improver's metrics stand on stay
ground truth.

The chain detects rewrites; `chain.py lock` prevents the accident in
the first place. When the lead closes fan-in it drops the write bits on
the fact base (`case.yaml`, `findings/*.md`, `audit/*`), and a
PreToolUse hook (`hooks/evidence-lock.py`) denies tracked writes to
locked files with an explanation instead of a bare permission error —
so a stage can no longer clobber another stage's findings mid-flight.
`chain.py unlock` is the lead's explicit escape hatch for a legitimate
revision (unlock → edit → re-seal → lock). Because `case.yaml` is part
of that locked fact base, the case's final `status:` is set with
`chain.py close cases/<id> [--status done|needs_human|failed]`. It
verifies the chain (refusing `done` on a tampered one), rewrites the
status line, seals it with the transition recorded as the reason, and
locks the file again.

Both of those key on the Write/Edit tools, so a shell write went around
them. A third PreToolUse hook (`hooks/evidence-shell.py`) denies
redirects, `tee`, `sed -i`, `cp`/`mv`/`rm` and interpreter one-offs
that name an evidence file already sealed in the case's ledger, while
new audit logs written with a redirect still pass. And `chain.py seal`
no longer re-seals a sealed file that changed behind the chain's back
(the thing `verify` reports as TAMPER) unless the lead names the reason
with `--accept-change "<why>"`, which is kept in the ledger record.

**Report structure and arithmetic — `scripts/reportlint.py`.** The
report states things about itself that can be derived from the findings
it was built from: how many HIGH findings there are, how many VERIFIED,
which model ran each stage, how many findings each stage produced. A
derived number is a checkable number, and until this check existed
nothing checked them — a miscount in the one table a reader uses to
size up an investigation was invisible. It recomputes all of them,
along with the template's sections (by the mode `case.yaml` declares),
empty cells and leftover `<placeholders>`, and the Objectives
Assessment vocabulary. Backs gate C2/section.

It also decides the half of C1/basis that is arithmetic. SKILL.md says
a HIGH hypothesis needs one VERIFIED finding or two REASONED ones from
different stages, and that ASSUMED-only evidence cannot rank above LOW.
The report cites findings by number and each finding states its own
Basis, so both halves follow from the files:

```
$ python3 scripts/reportlint.py cases/<id>
FAIL: C2/section: Execution Metadata says total findings HIGH: 3, the findings hold 1
FAIL: C2/section: Execution Metadata says doc-search=opus-x, but doc-search.md records model: sonnet-x
FAIL: C1/basis: H1 (line 44) ranks HIGH on F3=REASONED — HIGH needs one VERIFIED
      finding, or two REASONED ones from different stages
FAIL: C1/ref: H2 (line 71) cites F9, which no findings file defines
warning: 1 finding(s) the report never cites: F2 [LOW/REASONED] in doc-search.md
```

That last FAIL is the sharpest one: a hypothesis resting on evidence
that does not exist. Like linkcheck it **never fails open** — every
input is a local file. What stays with the human reader is what only a
reader can see: whether a filled cell actually says anything, and
whether a claim leans on a finding it never cites.

**Convergence — `scripts/sendback.py`.** The failure mode that only
appears once both sides are agents: the lead names a defect, synthesize
revises, the lead reads again and finds the next one. Each round is
locally reasonable and the loop has no natural end. JANUS had half a
brake — *the same sub-code twice is a NEEDS_HUMAN* — and it leaked
twice over. Distinct sub-codes could cycle indefinitely (`C1/url`, then
`C2/quote-mismatch`, then `C1/basis`, each failing exactly once), and
the rule lived in the lead's memory, which a session restart or a
context compaction erases.

Now every send-back is recorded, and the stopping rule is computed from
the ledger instead of recalled:

```
$ python3 scripts/sendback.py record cases/<id> C1/url
  round 1  2026-10-19T09:17:40Z  C1/url
  round 2  2026-10-19T09:21:02Z  C2/quote-mismatch, C2/section
  round 3  2026-10-19T09:44:55Z  C1/url
ESCALATE: C1/url sent back in rounds 1, 3 — the revision did not take
ESCALATE: stop the loop: write review-queue/NEEDS_HUMAN_<id>.md noting both versions
```

Three verdicts, and the exit code with them: `OK` (targeted revision),
`RECONSIDER` at the third round (ask synthesize to reconsider how the
report is built rather than patch more lines — patching is what got
here), and `ESCALATE` on a repeat or at the cap. Send-backs also name
the *class* of defect rather than only the quoted line, so the next
round is not the second instance of a problem the agent already
understood. The round count lands in the report's Execution Metadata,
where `reportlint.py` checks it against the ledger — making
rounds-to-pass a number self-improver can track across cases.

**Case configuration — `scripts/caselint.py`.** The only check that
runs *before* the work, because `case.yaml` is the one file whose wrong
value is **accepted** downstream rather than rejected. The case that
motivated it: `report_language: jp`. The pipeline composes localize on
`≠ en`, so a Japanese report is produced; `gates.py` runs prosecheck on
`== ja`, so the prose gate prints a skip that reads exactly like an
English case. Both halves behaved as written, and one typo turned a
gate off silently. caselint checks every such field — the `mode`,
`status`, `tracks` and `report_language` vocabularies, an `artifact`
case with no artifact, a malformed `version_scope` — and `gates.py`
now reports an unrecognised language as an ERROR rather than a skip.

**Quote fidelity — `scripts/quotecheck.py`.** The telephone-game
failure the lock can't catch: findings survive intact on disk while a
fact mutates as synthesize copies it into the report — "reproduced"
softens into "may reproduce", a version number drifts. The report is a
legitimately new file, so no hash ledger notices. Instead, the report
carries its load-bearing facts as attributed verbatim quotes
(`> …` / `> — findings/<stage>.md`), and quotecheck verifies each one
appears word-for-word in the file it cites — backing gate C2/quote:

```
$ python3 scripts/quotecheck.py cases/<id>/results/synthesis.md
FAIL: report.md:12: quote not found verbatim in findings/doc-search.md: "…"
```

The same check reaches one hop further back. `hooks/source-capture.py`
saves each document-reading MCP result (KCS, docs, errata, Jira, GitHub,
lore, casket files) verbatim to `cases/<id>/audit/source-<NNN>-….md` —
written and sealed by the hook, never typed by the model — and hands the
stage an outline of a long document (`outline.py`: a heading tree with
line ranges, the structure-first reading PageIndex is built on), so it
reads only the section it needs. A finding then quotes that capture,
`> — audit/source-004-okp-mcp-get_document.md#L141-L146`, and
`quotecheck.py cases/<id>` — run by `pipeline.py freeze` — checks the
quote sits verbatim inside the cited lines. A tool result with no
capture is simply not checked, as before.

**Reference liveness — `scripts/urlcheck.py`.** Backs gate C1/url by
curl-checking every reference URL in the report. A fabricated citation
(the classic LLM failure) dies as a 404 instead of a footnote nobody
clicked:

```
$ python3 scripts/urlcheck.py cases/<id>/results/synthesis.md
FAIL: https://access.redhat.com/errata/RHSA-2099:9999/ (404)
```

The check is deliberately honest about what it can't prove. A portal
that 302-redirects a missing path into an SSO login flow (returns 200)
is classified **gated**, not live — existence unconfirmable without
authenticating, so it's flagged for a human rather than passed or
failed. 401/403/429 fold into the same class. A fully-unreachable
network downgrades to a notice and passes, so air-gapped okp-mcp /
mimcp installs stay usable.

**Version provenance — `scripts/versioncheck.py`.** The drift the quote
check can't see: a fact observed at one product version reworded into a
claim about another. Backs gate C2/version. The one hard FAIL is a
source location cited with no version anywhere in its Ref (no NVR,
casket path, or commit) — which version was read is unrecoverable. The
rest are warnings the lead judges: a Detail/Ref pair crossed *within one
product family* (Detail says 4.16, Ref pins 4.18), or — against the
`version_scope` a case may declare — a finding or report version in that
family but off-scope. Family-anchoring keeps kernel `5.14`, image tags,
and RPM releases from drowning the OCP-minor signal:

```
$ python3 scripts/versioncheck.py cases/<id>
FAIL: findings/source-trace.md F2: source location cited with no version pin
warning: results/synthesis.md: version 4.19 asserted but backed by no finding
```

**Evidence links — `scripts/linkcheck.py`.** The report is meant to be
read by clicking: each claim links straight to the finding behind it, so
a reviewer lands on the evidence instead of grepping for it.

```markdown
H1 rests on [F3](../findings/crash-analyze.md#f3-sigsegv-in-qemu-kvm)
and the [lab trace](../audit/lab-1.log).
```

That affordance creates a new way to lie, which is why the check exists.
`urlcheck.py` only sees `http(s)://`, so a relative link to a finding
that was never written — or to an `#anchor` no heading produces —
renders as an ordinary blue link and resolves to nothing. Backs gate
C1/link:

```
$ python3 scripts/linkcheck.py cases/<id>/results/synthesis.md
FAIL: report.md:8: no such anchor in findings/crash-analyze.md: #f9-does-not-exist
FAIL: report.md:9: evidence file does not exist: findings/source-trace.md
```

Anchors are matched the way GitHub and VS Code generate them (lowercase,
punctuation dropped rather than hyphenated, duplicates suffixed `-1`),
plus explicit `<a id="…">`. Links inside fenced code blocks are ignored,
and a target outside the case directory is a FAIL. Unlike urlcheck this
**never fails open** — local resolution is deterministic and offline, so
a broken link is always a real defect.

**Japanese prose quality — `scripts/prosecheck.py`.** The other checks ask
whether the report is *true*; none ask whether it is *readable*. For a
`report_language: ja` case it checks the
[ja-technical-writing](https://github.com/textlint-ja/textlint-rule-preset-ja-technical-writing)
rules configured in `textlintrc.json` — である/ですます mixing, sentences
over 120 characters, 4+ 読点, half-width katakana — and backs gate
C2/prose. All four are implemented in pure Python, deterministic and
offline, reading their limits and the preferred style from
`textlintrc.json`; [textlint](https://github.com/textlint/textlint),
when installed, adds the rest of the preset as an optional secondary
backend:

```
$ python3 scripts/prosecheck.py cases/<id>
FAIL: synthesis.md:7:47 [ja-technical-writing/no-mix-dearu-desumasu] 本文: "である"調 expected, found "ですます"調: "を確認します" Total: である : 31 ですます: 1
FAIL: synthesis.md:11:3 [ja-technical-writing/no-hankaku-kana] half-width katakana "ｶﾀﾅ" — use full-width
```

Two boundaries make it safe. **It never rewrites** — no `--fix`, because
that would mutate prose `chain.py` has sealed and `quotecheck.py`
cross-checks, and would break the rule that the lead never patches the
report itself; violations go back to localize, which wrote the
Japanese, without re-running synthesize.
And **`ja-no-weak-phrase` is switched off on purpose**: it flags hedging,
but in JANUS a LOW-confidence hypothesis is *supposed* to read as
uncertain. Forcing assertive prose would make the report overclaim —
precisely what the Confidence/Basis labels exist to prevent.

The core rules always run, so the only notices are "not applicable" —
English case, no case.yaml, no report yet — each with exit 0. **A notice
means *not checked*, never *passed***. textlint absent is silent;
textlint installed but broken is a warning, and the core verdict stands
either way. Quoted evidence (blockquotes), fenced and indented code,
inline code, tables and headings are never checked by the core rules;
for textlint the same node types are excluded via
`textlint-filter-rule-node-types`, a backstop for rules added later,
such as `prh` for terminology, which do match inside blockquotes.

**One call at handoff — `scripts/gates.py`.** The lead runs all eight
through a runner that prints one status per check (PASS / WARN / NOTICE
/ FAIL / ERROR / SKIP) and, for anything but a clean pass, only that
check's non-`OK:` lines — so a report with forty live URLs costs the
lead one line, not forty. It reads the checks' exit codes and line
prefixes and never changes a verdict; each script stays a standalone CLI.

```
$ python3 scripts/gates.py cases/<id>
chain         PASS  OK: chain intact (cases/<id>/chain.jsonl)
approval      PASS  OK: no lab-verify findings — no dynamic stage to approve
reportlint    FAIL
  FAIL: C2/section: Execution Metadata says evidence basis VERIFIED: 4, the findings hold 3
  FAIL: C1/basis: H2 (line 71) ranks HIGH on F7=REASONED — HIGH needs one
        VERIFIED finding, or two REASONED ones from different stages
urlcheck      PASS  OK: 41/41 URLs live
quotecheck    FAIL
  FAIL: quote not found verbatim in findings/doc-search.md: "…"
versioncheck  PASS  OK: 6 source Ref(s) version-pinned
linkcheck     PASS  OK: 18/18 evidence links resolve
prosecheck    SKIP
  report_language is en
gates: 2 FAIL (reportlint quotecheck), 5 PASS, 1 SKIP
```

Every check and the lock hook have offline self-tests
(`scripts/selftest.py`) exercising tamper detection, ledger-edit
detection, lock/deny/unlock, quote-mutation detection, the
gated-vs-dead URL split, version-provenance drift, evidence-link
resolution, case.yaml vocabulary, report-metadata recomputation and the
hypothesis rank rule, and prosecheck's four core rules and their
immunity for quotes, code, tables and headings;
`.github/workflows/ci.yml` runs them with `validate.py` on every push
and PR — no npm install needed, because the prose rules are stdlib.

## Safety

Read-only. Dead-artifact analysis (vmcore) is autonomous-safe; live-target work
(lab provisioning, dynamic tracing) requires explicit human approval and a
disposable lab, never production. cluster-diag's live reads run only on the
cluster context you approve at `→ Proceed?`, through an allowlist of read
tools, with `hooks/mcp-boundary.py` denying mutations and Secret /
kubeconfig reads at call time. Never spoofs guardrails; the final
root-cause call is the human's.

## License

MIT License - see the [LICENSE](LICENSE) file for details.

See [CHANGELOG.md](CHANGELOG.md) for version history.
