# Lab intake and the lab gates

Read this when a request asks for a lab (build one, reproduce or verify
a symptom on one) or the case has an `sno`, `vm` or `iac` track: at
step 1 before you answer, and again at step 4.

## Step 1: a lab request is a normal case

A lab request is not a requirements interview. Run the same intake as
for any other case, in this order:

1. `pipeline.py init <id> --mode theme --theme "<request>" --tracks documentation,source,vm`
   (use `sno` when the lab itself is the subject; use `iac` alone when
   the deliverable is IaC with no lab run). Add `debug` only when an
   artifact is supplied.
2. The step-1 MCP check for every composed stage:
   - `iac-author` needs `terraform` / `opentofu` and/or `ansible`. It runs
     with either one, records the missing half as a gap, and is dropped
     only when neither is connected.
   - `lab-verify` needs `linux`.
   - `doc-search` needs `okp-mcp`.

   A stage whose server is not `✔ Connected` is dropped and listed in
   `audit/dropped-stages.md`.
3. Step 2's proposal.

Do not state domain facts about the symptom (what fails, why, on which
topology) before a stage has produced findings. That is the
investigation's output, not intake.

## Step 2: the proposal carries the lab questions

The proposal stays the step-2 template. Add the lab parameters the
request leaves open as **open questions under it**, for example:

- target platform (ROSA / ARO / DEMO / local SNO);
- credentials and pull secret: who supplies them, and confirm that
  they never enter `cases/`;
- cost ceiling;
- teardown deadline.

End by asking the human to approve or amend the pipeline and to decide
about each dropped stage (connect the server and redo step 1, or
proceed without it). Answers to the lab questions alone do not approve
the pipeline.

When the case composes lab-verify (an `sno` or `vm` track), show it on
the `Dynamic (needs approval)` line, or on `Dropped (gap)` when `linux`
is not connected. Never show it as Static. An `iac`-only case composes
no lab-verify: keep `Dynamic (needs approval): none`.

## Two approvals, never merged

| Gate | When | What it approves | Record |
|---|---|---|---|
| Step-2 pipeline approval | before any stage runs | the composition: which stages run, and what was dropped | the human's reply |
| Step-4 lab sign-off | after `findings/iac-author.md` exists, when iac-author ran | executing the authored IaC and the verification plan on a disposable lab | `review-queue/APPROVE_<id>.md`, titled `APPROVED <date>` |

The step-2 approval lets iac-author author IaC, which is static and
changes no infrastructure. It does not let lab-verify run.
`pipeline.py brief … lab-verify` refuses without an `APPROVED` marker in
the approval file, and, once iac-author has been launched, until
`findings/iac-author.md` exists. Do not word the proposal as "once you
answer, I'll write the IaC and then run the lab". Say that lab-verify
waits for the step-4 `APPROVE_<id>.md` sign-off, which quotes
iac-author's "What this builds" table.

Lab work the lead runs itself still writes a `findings/<stage>.md` that
passes `findings.py lint`.

## Step 4: routing `TODO(iac-author)` markers

Do not launch lab-verify if iac-author has `status: failed` or any
unresolved `TODO(iac-author)` markers. Route each marker to whoever can
close it:

- *provider argument, module version, lint finding* → `iac-author`;
- *cloud-service semantics* → a step-5a supplement or `doc-search`
  (`iac-author` has no cloud-doc tools);
- *live-cluster or real-credential question* → `lab-verify` in the
  approved window, if the marker names the probe command.
