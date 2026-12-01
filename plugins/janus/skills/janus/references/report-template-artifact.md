<!-- Part of the janus skill. Read by the synthesize stage when case.yaml has `mode: artifact` (its brief names this file). -->

# Report template — artifact mode

Read before writing the first line of the report when `case.yaml` has
`mode: artifact` (crash / CVE / defect investigation). A theme-mode case
reads `report-template-theme.md` instead — never both. The synthesize
stage's rules (rank rule, Basis carry, C1/link anchors, C2/quote, URL
patterns, Execution Metadata recomputation) still apply to every
section below.

The section headings, table header cells and label vocabulary are a
machine-readable contract: `reportlint.py` checks them by name
(C2/section), and `validate.py` checks that this skeleton carries every
section and Execution Metadata row reportlint requires.

## Correlation angles (step 1)

- Does the crash stack trace point to a function that source-trace shows was recently patched?
- Does the crashing code path match a known CVE from doc-search?
- Does lab-verify confirm or contradict the hypotheses from other stages?
- Do multiple stages independently point to the same cause? → **convergent evidence**
- Separate mechanism-confidence from exact-attribution-confidence
  (a crash mechanism can be HIGH while the exact-CVE attribution stays LOW).

## Skeleton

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

### H1: <title> (Confidence: HIGH/MEDIUM/LOW)
**Evidence:**
- [docs] [F<N>](../findings/doc-search.md#f<n>-<slug>) — <what it shows>
- [source] [F<N>](../findings/source-trace.md#f<n>-<slug>) — <what it shows>
- [drgn] [F<N>](../findings/crash-analyze.md#f<n>-<slug>) — <what it shows>
- [lab] [F<N>](../findings/lab-verify.md#f<n>-<slug>) — <what it shows>

> <the decisive sentence(s), copied verbatim from the finding>
> — [F<N>](../findings/<stage>.md#f<n>-<slug>)

**Counter-evidence:**
- <if any>

**If true — recommended action:**
- <install errata / apply config / upgrade>

### H2: ...

## Affected Artifacts
| Artifact | What changed / role | Source |
|---|---|---|
| <exact file/resource name, e.g. osc-operator.yaml> | <one line> | [F<N>](../findings/<stage>.md#f<n>-<slug>) |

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

**Affected Artifacts** is always present: if no finding names a concrete
artifact, write "none" — do not drop the section. When a github-trace
finding carries a PR's per-commit breakdown, reflect it here.
