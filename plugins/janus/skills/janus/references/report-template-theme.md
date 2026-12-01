<!-- Part of the janus skill. Read by the synthesize stage when case.yaml has `mode: theme` (its brief names this file). -->

# Report template — theme mode

Read before writing the first line of the report when `case.yaml` has
`mode: theme` (strategy / architecture / research investigation). An
artifact-mode case reads `report-template-artifact.md` instead — never
both. The synthesize stage's rules (rank rule, Basis carry, C1/link
anchors, C2/quote, URL patterns, Execution Metadata recomputation) still
apply to every section below.

The section headings, table header cells and label vocabulary are a
machine-readable contract: `reportlint.py` checks them by name
(C2/section), and `validate.py` checks that this skeleton carries every
section and Execution Metadata row reportlint requires.

## Correlation angles (step 1)

- Do multiple sources (official docs, community practice, real-world cases)
  converge on the same architectural pattern or constraint?
- Does a community case (Slack) validate or contradict an official
  recommendation (docs)?
- Do IaC comparison findings (Ansible module gaps, Bicep coverage) align
  with the automation maturity the theme demands?
- Does a pricing/cost finding constrain or reshape the strategy?
- Do stakeholder questions in `case.yaml` map to specific findings?
  A finding that directly answers a stakeholder question is convergent
  evidence for the hypothesis it supports.

## Skeleton

Theme mode replaces Hypotheses / Affected Artifacts with strategy-
oriented sections. Header, Execution Metadata, Objectives Assessment,
Executive Summary, Investigation Gaps, References, and Stages Used are
the same as artifact mode — spelled out in full below.

```markdown
# Investigation Report — <case-id>

| Field | Value |
|---|---|
| Case ID | <id> |
| Date | <date> |
| Classification | <type> |
| Question | <the question> |
| Platform | <version> |

## Execution Metadata
| Metric | Value |
|---|---|
| Stages completed | <list> |
| Stages failed/skipped | <list> |
| Models used | <stage>=<model>, … , synthesize=<your own model> |
| Total findings | HIGH: N, MEDIUM: M, LOW: L |
| Evidence basis | VERIFIED: N, REASONED: M, ASSUMED: L |
| Review rounds | N (0 on the first write; +1 for each send-back) |
| Gaps | <unavailable stages/tools> |

## Objectives Assessment
| Objective | Status | Evidence |
|---|---|---|
| <from case.yaml> | Achieved / Partial / Not achieved | <finding ref> |

## Executive Summary
<2-3 sentences: what was asked, what was found, confidence level.>

## Hypotheses

Theme-mode hypotheses are strategy recommendations, not root causes.
Each hypothesis is a strategic option or architectural pattern, ranked
by evidence strength. The same ranking rules apply: HIGH requires
convergent evidence from 2+ sources/stages.

### H1: <strategy title> (Confidence: HIGH/MEDIUM/LOW)
**Evidence:**
- [docs] [F<N>](../findings/<file>.md#f<n>-<slug>) — <what it shows>
- [slack] [F<N>](../findings/<file>.md#f<n>-<slug>) — <real-world validation>
- [mslearn] [F<N>](../findings/<file>.md#f<n>-<slug>) — <official guidance>

> <the decisive sentence(s), copied verbatim from the finding>
> — [F<N>](../findings/<file>.md#f<n>-<slug>)

**Counter-evidence / Constraints:**
- <if any — e.g. module gaps, undocumented procedures, cost implications>

**If adopted — implementation path:**
- <concrete steps, referencing specific findings>

### H2: ...

## Comparison Tables

Use comparison tables to present structured analysis when the theme
involves evaluating alternatives. Common patterns:

- **IaC tool comparison** (Ansible vs Bicep vs CLI vs Terraform)
- **Architecture option comparison** (e.g. traffic switching methods)
- **Build step classification** (per-cluster vs shared, manual vs automatable)

| <Dimension> | <Option A> | <Option B> | Source |
|---|---|---|---|
| <criterion> | <evaluation> | <evaluation> | [F<N>](../findings/...) |

## Stakeholder Questions

When `case.yaml` contains `stakeholder_questions`, answer each one
directly, citing the supporting findings. This section maps findings
to the business questions that motivated the investigation.

| Question | Answer Summary | Evidence |
|---|---|---|
| <from case.yaml> | <1-2 sentence answer> | [F<N>](../findings/...), [F<M>](...) |

## Architecture / Design Analysis

Optional: include when the theme requires architectural description
(e.g. traffic flow, deployment topology, network design). Use diagrams
in ASCII or describe the architecture in structured prose. Reference
specific findings for each architectural decision.

## Cost / Impact Analysis

Optional: include when cost implications are part of the theme. Cite
pricing findings with source URLs.

## Investigation Gaps
- <stages that were unavailable and what that means for conclusions>

## References
| Source | Reference | URL / Location |
|---|---|---|
| docs | CVE-YYYY-NNNNN | https://access.redhat.com/security/cve/CVE-YYYY-NNNNN |
| docs | RHSA-YYYY:NNNN | https://access.redhat.com/errata/RHSA-YYYY:NNNN |
| rh-security | CVE-YYYY-NNNNN / RHSA-YYYY:NNNN (rh-security-mcp) | https://access.redhat.com/security/cve/CVE-YYYY-NNNNN or https://access.redhat.com/errata/RHSA-YYYY:NNNN |
| rh-api | RHSA-YYYY:NNNN (rh-api-mcp) | https://access.redhat.com/errata/RHSA-YYYY:NNNN |
| docs | KB solution NNNNN | https://access.redhat.com/solutions/NNNNN |
| source | component@NVR file:line | https://github.com/<org>/<repo>/blob/<sha>/<path>#L<line> (from finding; else local ref) |
| drgn | script | [audit/drgn-N.log](../audit/drgn-N.log) |
| lab | command (ver) | [audit/lab-N.log](../audit/lab-N.log) |
| lore | <subject> (<message-id>) | https://lore.kernel.org/all/<message-id>/ |
| cluster | tool + arguments (context) | [audit/cluster-diag-N.txt](../audit/cluster-diag-N.txt) |

## Stages Used
| Stage | Status | Findings |
|---|---|---|
| doc-search | complete/partial/missing | N |
| source-trace | complete/partial/missing | N |
| github-trace | complete/partial/missing/not-triggered | N |
| jira-trace | complete/partial/missing/not-triggered | N |
| lore-trace | complete/partial/missing/not-triggered | N |
| cluster-diag | complete/partial/missing | N |
| crash-analyze | complete/partial/missing | N |
| lab-verify | complete/partial/missing | N |
```

**Section inclusion rules for theme mode**: Hypotheses and Stakeholder
Questions are always present. Comparison Tables, Architecture / Design
Analysis, and Cost / Impact Analysis are included only when findings
support them — do not generate empty sections.

## Resilience: large finding sets

Theme-mode cases routinely produce 15–25 findings across multiple
supplement files. To avoid stalling on large cases:

1. **Plan the structure first.** Before writing any prose, list the
   sections you will include and which findings map to each. Write
   this plan as a comment to yourself (not in the report). This
   prevents mid-report restructuring that causes stalls.
2. **Write section by section.** Write each section to completion
   before moving to the next. Do not attempt to hold the entire
   report in working memory before writing.
3. **Supplement file links.** Supplement files use the parent stage
   name with a suffix: `../findings/doc-search-mslearn-supplement.md`.
   Build the `#fragment` from the supplement file's own headings,
   not from the parent file's headings.
4. **Finding number uniqueness.** Finding numbers are globally unique
   within a case. When referencing F20 from a supplement file, the
   link target is the supplement file, not the parent: e.g.
   `[F20](../findings/doc-search-slack-supplement.md#f20-<slug>)`.
