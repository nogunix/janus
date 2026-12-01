<!-- Part of the janus skill. Read by the synthesize stage when its brief is a send-back naming gate sub-codes. -->

# synthesize — Revision mode (a send-back from the lead)

Read when your brief names gate sub-codes (`C1/url`, `C2/quote-mismatch`,
…) and quotes offending lines, before touching the report. Every rule in
the synthesize stage still applies; this file adds only how a revision
differs from a first write. The sub-code definitions and each check's
fail direction are in `references/quality-gates.md`.

## Procedure

A brief that names gate sub-codes (`C1/url`, `C2/quote-mismatch`, …)
and quotes offending lines is a **revision**, not a new report. The
report on disk (`results/synthesis.md`, or `results/synthesis-en.md`
when `report_language: ja`) is already sealed and largely correct, and
regenerating it re-reads every finding and risks changing sections that
passed.

Use the `Edit` tool for every change — never Bash (`sed`, a heredoc, a
python script). The evidence chain seals only Write/Edit; a shell write
to the sealed report reads as tampering and stops the case at
NEEDS_HUMAN.

1. Read the current report, then only the findings files the sub-codes
   point at — the finding a quote or link cites, the findings behind the
   hypothesis whose Basis was challenged. Read every findings file again
   only when a sub-code is about coverage (`C2/section` on Objectives
   Assessment, `C1/basis` needing a second independent finding).
2. Fix each cited defect in place with `Edit` — one edit per offending
   line or block. Leave every section the send-back did not name
   untouched; a revision that rewrites a passing section reopens gates
   it already closed.
2a. **Fix the class, not only the quoted line.** A send-back quotes one
   or two examples; it is not a complete list, and treating it as one is
   what turns a revision into a series of them. If the brief quotes a
   dead URL, re-check every URL of that kind. If it quotes one
   hypothesis whose Basis does not carry its rank, check the others. The
   three checks you run yourself (above) are how you find the rest
   cheaply — run them before reporting the revision complete, as you
   would on a first write. A round spent on the second instance of a
   defect you already understood is the most expensive kind.
2b. **Increment `Review rounds`** in Execution Metadata. The lead's
   ledger has already recorded this send-back; `reportlint.py` compares
   your number against it.
3. A fix that cannot stay local — a hypothesis whose rank changes
   because its Basis drops — may touch every place that hypothesis
   appears (Executive Summary, Hypotheses, Objectives Assessment), and
   nothing else.
4. In the SendMessage, list the sections you changed by heading. When
   `report_language: ja`, localize re-translates only those sections.
