#!/usr/bin/env python3
"""Offline self-tests for the plugin's bundled scripts (CI-friendly).

Covers chain.py (seal → verify → revision → tamper detection →
ledger-edit detection, plus lock/unlock), the evidence-lock hook's deny
logic, the evidence-shell hook's shell-write detection and chain.py's
change refusal, quotecheck.py's quote extraction and verbatim matching, and
urlcheck.py's URL extraction and classification constants, and gates.py's
status classification and end-to-end run (urlcheck skipped), and
build_gslides.py's page-size math, in-place rebuild plan, inline markup
and line normalization, and deck's jpfont.py East-Asian font rewrite.
No network,
no MCP servers; stdlib-only, like validate.py. Exit 1 on any failure.
"""

import errno
import os
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent / "plugins/janus"
SCRIPTS = PLUGIN / "skills/janus/scripts"
HOOKS = PLUGIN / "hooks"

failures = []


def load(name, directory=SCRIPTS):
    spec = importlib.util.spec_from_file_location(name, directory / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check(cond, label):
    print(("ok: " if cond else "FAIL: ") + label)
    if not cond:
        failures.append(label)


def test_chain():
    chain = load("chain")
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "case.yaml").write_text("id: selftest\n")
        finding = case / "findings" / "doc-search.md"
        finding.write_text("F1\n")

        sealed = chain.seal(case)
        check(
            sorted(sealed) == ["case.yaml", "findings/doc-search.md"],
            "seal covers the default targets",
        )
        problems, warnings = chain.verify(case)
        check(not problems and not warnings, "verify passes on an intact chain")

        check(chain.seal(case) == [], "unchanged files are not re-sealed")

        finding.write_text("F1 revised\n")
        chain.seal(case, [finding])
        problems, _ = chain.verify(case)
        check(not problems, "a sealed revision is legitimate")

        finding.write_text("tampered\n")
        problems, _ = chain.verify(case)
        check(
            any("TAMPER" in p for p in problems),
            "an unsealed edit is detected as tamper",
        )

        chain.seal(case, [finding])
        ledger = case / "chain.jsonl"
        lines = ledger.read_text().splitlines()
        record = json.loads(lines[0])
        record["actor"] = "evil"
        lines[0] = json.dumps(record, sort_keys=True)
        ledger.write_text("\n".join(lines) + "\n")
        problems, _ = chain.verify(case)
        check(
            any("hash mismatch" in p for p in problems),
            "an edited ledger record is detected",
        )

    # Review 2026-12: cutting back or deleting the ledger hid a TAMPER as
    # "unsealed", and plain `seal` then accepted the edited file as new.
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-head"
        (case / "findings").mkdir(parents=True)
        (case / "case.yaml").write_text("id: head\n")
        chain.seal(case, ["case.yaml"])
        finding = case / "findings" / "a.md"
        finding.write_text("F1\n")
        chain.seal(case, [finding])
        check(json.loads((case / "chain.head").read_text())["count"] == 2,
              "seal records the ledger length in chain.head")
        finding.write_text("edited\n")
        ledger = case / "chain.jsonl"
        ledger.write_text(ledger.read_text().splitlines()[0] + "\n")
        problems, _ = chain.verify(case)
        check(any("truncated" in p for p in problems),
              "a ledger cut back before a file's first record is a FAIL")
        ledger.unlink()
        problems, _ = chain.verify(case)
        check(any("deleted" in p for p in problems), "a deleted ledger is a FAIL")
        (case / "chain.head").unlink()
        problems, _ = chain.verify(case)
        check(any("already holds evidence" in p for p in problems),
              "no ledger and no head, but findings on disk, is still a FAIL")
        bare = Path(td) / "cases" / "2026-01-01-bare"
        bare.mkdir(parents=True)
        (bare / "case.yaml").write_text("id: bare\n")
        check(chain.verify(bare)[0] == [], "a fresh case with only case.yaml still verifies")
        (bare / "chain.jsonl").write_text("[1]\n")
        check(chain.verify(bare)[0] and "malformed" in chain.verify(bare)[0][0],
              "a ledger line that is not a seal record is reported, not a crash")


def test_findings_truncation_hook():
    """A Write that drops findings is denied; one that keeps them is not.

    From a real case: a resumed stage wrote its own round over a findings file
    that also held two earlier rounds, deleting 19 findings the report
    cited. chain.py verify said "intact" throughout — Write is a tracked
    tool, so the overwrite sealed cleanly. The chain cannot see content
    loss, so this hook is the only thing that can.
    """
    guard = load("findings-truncation", HOOKS)
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        f = case / "findings" / "iac-author.md"
        f.write_text("### F80: a\n### F81: b\n### F140: c\n")

        lost = guard.lost_findings(str(f), "### F160: only the new round\n")
        check(
            lost == ["F80", "F81", "F140"],
            "truncating Write is caught, and names every lost finding in order",
        )
        check(
            guard.lost_findings(str(f), "### F80: a\n### F81: b\n"
                                        "### F140: c\n### F160: d\n") == [],
            "a Write that preserves every finding and adds one is allowed",
        )
        check(
            guard.lost_findings(str(f), "### F80: reworded\n### F81: b\n"
                                        "### F140: c\n") == [],
            "rewriting a finding's body is allowed — only losing one is not",
        )
        check(
            guard.lost_findings(str(case / "findings" / "absent.md"),
                                "### F1: x\n") == [],
            "first write of a new findings file is allowed",
        )
        check(
            guard.lost_findings(str(case / "results" / "synthesis.md"),
                                "no findings here") == [],
            "non-findings paths are out of scope",
        )
        # Review 2026-12: an Edit can delete a finding as surely as a Write.
        cut = guard.edited_content(str(f), {"old_string": "### F81: b\n", "new_string": ""})
        check(guard.lost_findings(str(f), cut) == ["F81"],
              "an Edit that blanks a finding block is caught")
        multi = guard.edited_content(str(f), {"edits": [
            {"old_string": "### F80: a\n", "new_string": "### F80: a2\n"},
            {"old_string": "### F140: c\n", "new_string": ""}]})
        check(guard.lost_findings(str(f), multi) == ["F140"],
              "a MultiEdit whose later edit drops a finding is caught")
        keep = guard.edited_content(str(f), {"old_string": "b\n", "new_string": "b, amended\n"})
        check(guard.lost_findings(str(f), keep) == [],
              "an Edit that amends a finding body is allowed")
        check(guard.edited_content(str(f), {"old_string": "absent", "new_string": ""}) is None,
              "a non-matching Edit is left to the tool to reject")


def test_retire():
    """A sealed file that is intentionally removed can be retired, not deleted.

    Without this there is no legitimate way to remove a sealed path, so
    an accidentally-sealed scratch file leaves a permanent `verify`
    FAIL — and a gate that always fails stops being read. Retirement is
    an append, never an edit: the history stays complete.
    """
    chain = load("chain")
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "case.yaml").write_text("id: selftest\n")
        scratch = case / "findings" / "scratch.md"
        scratch.write_text("temporary\n")
        chain.seal(case)

        scratch.unlink()
        problems, _ = chain.verify(case)
        check(
            any("sealed file missing" in p for p in problems),
            "a sealed file that vanishes is a problem before it is retired",
        )

        check(
            chain.retire(case, ["findings/scratch.md"], reason="scratch") ==
            ["findings/scratch.md"],
            "retire records the removal of a sealed, now-absent file",
        )
        problems, _ = chain.verify(case)
        check(not problems, "verify is clean once the removal is recorded")

        kept = case / "findings" / "doc-search.md"
        kept.write_text("### F1: x\n")
        chain.seal(case)
        check(
            chain.retire(case, ["findings/doc-search.md"]) == [],
            "a file still on disk is never retired",
        )
        check(
            chain.retire(case, ["findings/never-sealed.md"]) == [],
            "a path the ledger never sealed is not retirable",
        )


def test_evidence_drift_hook():
    """A tracked write over out-of-band-drifted evidence is denied.

    The chain seals on every tracked write, so an untracked write
    followed by a tracked one re-seals the drift as legitimate and
    `verify` goes back to reporting intact. Whether an out-of-band write
    is ever noticed then depends on whether anything happens to be
    written afterwards — which is how one case's second shell write
    stayed invisible while its first was caught. This hook checks the
    one moment the evidence still exists: just before the next tracked
    write.
    """
    chain = load("chain")
    drift = load("evidence-drift", HOOKS)
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "results").mkdir(parents=True)
        (case / "findings").mkdir()
        (case / "case.yaml").write_text("id: selftest\n")
        report = case / "results" / "synthesis.md"
        report.write_text("# report\noriginal\n")
        chain.seal(case)

        check(
            drift.drift_reason("Edit", str(report)) is None,
            "a file matching its seal is written without interference",
        )

        report.write_text("# report\nmutated out of band\n")  # shell write
        check(
            drift.drift_reason("Edit", str(report)) is not None,
            "a tracked write over drifted evidence is denied before it re-seals",
        )

        chain.seal(case)  # the lead accepts and re-seals
        check(
            drift.drift_reason("Edit", str(report)) is None,
            "writes resume once the lead has re-sealed",
        )

        fresh = case / "findings" / "fresh.md"
        fresh.write_text("### F1: x\n")
        check(
            drift.drift_reason("Write", str(fresh)) is None,
            "a file the ledger has never sealed is out of scope",
        )


def test_lock():
    chain = load("chain")
    lock_hook = load("evidence-lock", HOOKS)
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "results").mkdir()
        (case / "case.yaml").write_text("id: selftest\n")
        finding = case / "findings" / "doc-search.md"
        finding.write_text("F1\n")
        chain.seal(case)

        check(
            lock_hook.locked_reason("Write", str(finding)) is None,
            "hook allows writes to unlocked evidence",
        )

        locked = chain.lock(case)
        check(
            sorted(locked) == ["case.yaml", "findings/doc-search.md"],
            "lock covers the fact base (case.yaml + findings)",
        )
        check(
            not finding.stat().st_mode & 0o222,
            "lock drops all write bits",
        )
        check(
            lock_hook.locked_reason("Write", str(finding)) is not None
            and lock_hook.locked_reason("Edit", str(finding)) is not None
            and lock_hook.locked_reason("write_file", str(finding)) is not None
            and lock_hook.locked_reason("edit_file", str(finding)) is not None,
            "hook denies Write/Edit and Antigravity write_file/edit_file to locked evidence",
        )
        secret_hook = load("secret-safety", HOOKS)
        check(
            secret_hook.denied_reason("Bash", "oc get secret foo -o yaml") is not None
            and secret_hook.denied_reason("run_command", "oc get secret foo -o yaml") is not None
            and secret_hook.denied_reason("run_command", "oc get secret foo -o jsonpath='{.data.x}'") is None,
            "secret-safety hook guards both Claude Code (Bash) and Antigravity (run_command)",
        )
        for cmd in ("oc get -o yaml secret foo", 'oc get "secret" foo -o "yaml"',
                    'oc get secret foo -o go-template="{{.data}}"',
                    "oc get secret foo -o custom-columns=D:.data",
                    'oc get secret foo -o jsonpath="{.data}"', "kubectl get secret/foo -ojson",
                    "oc config view --raw", "oc whoami -t", "cat ~/.kube/config"):
            check(secret_hook.denied_reason("Bash", cmd) is not None,
                  f"secret-safety denies {cmd!r}")
        for cmd in ("oc get secret foo -o jsonpath='{.metadata.name}'", "oc get secret foo",
                    "oc whoami", "oc --kubeconfig $KUBECONFIG get pods",
                    "gh pr create --body 'chain.head; kubeconfig reads are denied'"):
            check(secret_hook.denied_reason("Bash", cmd) is None,
                  f"secret-safety allows {cmd!r}")
        check(secret_hook.denied_reason("Monitor", "oc get secret foo -o yaml") is not None,
              "secret-safety guards Monitor commands too")
        is_agy, tname, targs = secret_hook.parse_event(
            {"toolCall": {"name": "run_command", "args": {"CommandLine": "ls"}}}
        )
        check(
            is_agy and tname == "run_command" and targs.get("CommandLine") == "ls"
            and secret_hook.deny_payload("no", is_antigravity=True) == {"decision": "deny", "reason": "no"},
            "Antigravity toolCall payload and deny contract are handled",
        )
        check(
            lock_hook.locked_reason("Write", str(case / "results" / "synthesis.md"))
            is None,
            "hook allows writing the (not yet existing) report",
        )
        check(
            lock_hook.locked_reason("Read", str(finding)) is None,
            "hook ignores non-write tools",
        )

        problems, _ = chain.verify(case)
        check(not problems, "verify still passes on a locked case")

        # From JANUS-012: SKILL.md documents a case-relative file
        # argument, but it resolved against the CWD, so the command named
        # nothing and printed "nothing to unlock" with exit 0.
        import contextlib, io, os
        cwd = os.getcwd()
        try:
            os.chdir(td)
            check(chain.unlock(case, ["findings/doc-search.md"]) == ["findings/doc-search.md"],
                  "unlock resolves a case-relative file argument against the case dir")
            check(chain.lock(case, ["findings/doc-search.md"]) == ["findings/doc-search.md"],
                  "lock resolves a case-relative file argument against the case dir")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = chain.main(["chain.py", "unlock", str(case), "findings/nope.md"])
            check(rc == 2 and "not a file" in buf.getvalue(),
                  "unlock naming a file that does not exist is an error, not 'nothing to unlock'")
        finally:
            os.chdir(cwd)

        unlocked = chain.unlock(case)
        check(
            sorted(unlocked) == ["case.yaml", "findings/doc-search.md"]
            and finding.stat().st_mode & 0o200
            and lock_hook.locked_reason("Write", str(finding)) is None,
            "unlock restores owner write and the hook allows again",
        )


def test_evidence_shell_hook():
    """From JANUS-024 / JANUS-027: a python one-off and a `cat >>` changed
    sealed evidence behind the chain; both surfaced only as verify TAMPER,
    and the lead re-sealed the second in the same command line."""
    import contextlib, io
    chain = load("chain")
    hook = load("evidence-shell", HOOKS)
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        case = root / "cases" / "2026-01-01-selftest"
        for d in ("findings", "results", "audit"):
            (case / d).mkdir(parents=True)
        (case / "case.yaml").write_text("id: selftest\n")
        (case / "results" / "synthesis-en.md").write_text("r\n")
        (case / "audit" / "10-note.md").write_text("n\n")
        (case / "findings" / "doc-search.md").write_text("F1\n")
        chain.seal(case)
        rel = "cases/2026-01-01-selftest"

        def denied(cmd, cwd=root, tool="Bash"):
            return hook.shell_write_reason(tool, cmd, str(cwd)) is not None

        check(denied(f"cat >> {rel}/audit/10-note.md <<'EOF'\nmore\nEOF"),
              "shell hook denies a heredoc append to a sealed audit note")
        check(denied("python3 - <<'EOF'\nfrom pathlib import Path\n"
                     f"p = Path('{rel}/results/synthesis-en.md')\n"
                     "p.write_text(p.read_text().replace('#a', '#b'))\nEOF"),
              "shell hook denies a python one-off rewriting a sealed report")
        check(denied("sed -i 's/a/b/' results/synthesis-en.md", case)
              and denied("oc get pods | tee -a audit/10-note.md", case)
              and denied("rm findings/doc-search.md", case)
              and denied(f"echo x >{rel}/case.yaml"),
              "shell hook denies sed -i, tee -a, rm and a redirect onto sealed files")
        check(denied("sed -i 's/a/b/' results/synthesis-en.md", case, "run_command")
              and denied("sed -i 's/a/b/' results/synthesis-en.md", case, "Monitor"),
              "shell hook also guards Antigravity run_command and Monitor")
        check(denied(f"sed -i 's/a/b/' {rel}/results/./synthesis-en.md")
              and denied(f"sed -i 's/a/b/' {rel}/results//synthesis-en.md")
              and denied(f"(cd {rel}/results && sed -i 's/a/b/' synthesis-en.md)"),
              "shell hook sees through ./ and // segments and a subshell cd")
        check(not denied("oc get pods 2>&1 | tee audit/11-new.log", case)
              and not denied(f"echo x > {rel}/findings/new.md"),
              "shell hook allows creating new evidence files with a redirect")
        check(not denied("cp findings/doc-search.md /tmp/x.md", case)
              and not denied("grep -i foo findings/doc-search.md > /dev/null", case)
              and not denied(f"python3 findings.py lint {rel}/findings/doc-search.md")
              and not denied(f"python3 chain.py seal {rel}"),
              "shell hook allows reading sealed files and running the case tools")
        check(not denied("sed -i 's/a/b/' results/synthesis-en.md", case, "Read"),
              "shell hook ignores non-shell tools")
        # #34: a localize stage `cd`-ed into results/ and rewrote the sealed
        # report by bare filename from a python heredoc; nothing matched.
        check(denied(f"cd {case}/results && python3 - <<'EOF'\np='synthesis-en.md'\n"
                     "s=open(p).read()\nopen(p,'w').write(s.replace('a','b'))\nEOF"),
              "shell hook denies a python write to a bare filename after cd into results/")
        check(denied(f"cd {rel} && sed -i 's/a/b/' findings/doc-search.md")
              and denied(f"cd {rel}; cd results && sed -i 's/a/b/' synthesis-en.md")
              and denied("sed -i 's/a/b/' synthesis-en.md", case / "results"),
              "shell hook resolves tokens against chained cd targets and a cwd inside results/")
        check(not denied(f"cd {case}/results && cat synthesis-en.md")
              and not denied(f"cd {case}/results && wc -l synthesis-en.md > /tmp/n.txt")
              and not denied(f"cd {case}/results && echo x > draft.md"),
              "shell hook still allows reads and new files after a cd")
        # PR #38 review: a read earlier in the command must not hide a later write,
        # and a token resolves against the directory in effect where it appears.
        check(denied(f"cat {rel}/results/synthesis-en.md; echo y > {rel}/results/synthesis-en.md"),
              "shell hook checks every occurrence: a read does not mask a later redirect")
        other = root / "cases" / "2026-01-02-other"
        (other / "audit").mkdir(parents=True)
        check(not denied(f"cd {other}/audit && echo x > 10-note.md", case / "audit")
              and denied(f"echo x > 10-note.md; cd {other}/audit", case / "audit"),
              "shell hook resolves a bare name against the cd in effect at that point, not every cd")

        # seal CLI: a changed sealed file is refused without a reason.
        (case / "audit" / "10-note.md").write_text("n\nappended by shell\n")
        (case / "audit" / "12-new.log").write_text("log\n")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = chain.main(["chain.py", "seal", str(case)])
        out = buf.getvalue()
        check(rc == 1 and "REFUSED: audit/10-note.md" in out
              and "sealed: audit/12-new.log" in out,
              "seal CLI refuses a changed sealed file but still seals new ones")
        problems, _ = chain.verify(case)
        check(any("TAMPER: audit/10-note.md" in p for p in problems),
              "a refused change stays visible to verify")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = chain.main(["chain.py", "seal", str(case), "--accept-change"])
        check(rc == 2, "--accept-change without a reason is an error")
        with contextlib.redirect_stdout(io.StringIO()):
            rc = chain.main(["chain.py", "seal", str(case),
                             "--accept-change", "human-approved append"])
        last = json.loads((case / "chain.jsonl").read_text().splitlines()[-1])
        problems, _ = chain.verify(case)
        check(rc == 0 and not problems and last.get("accepted") == "human-approved append",
              "--accept-change re-seals and records the reason in the ledger")
        finding = case / "findings" / "doc-search.md"
        finding.write_text("F2\n")  # what an Edit leaves before the PostToolUse hook runs
        check(chain.seal(case, [finding], actor="hook") == ["findings/doc-search.md"],
              "library seal() stays permissive for the tracked-write hook")


def test_approvalcheck():
    """From JANUS-028: lab-verify findings reached handoff with no
    APPROVE file; the approval had been given only in conversation."""
    ac = load("approvalcheck")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        case = root / "cases" / "JANUS-901"
        (case / "findings").mkdir(parents=True)
        problems, warnings, _ = ac.run(case)
        check(not problems and not warnings,
              "approvalcheck: no lab-verify findings needs no approval")
        (case / "findings" / "lab-verify.md").write_text("F1\n")
        problems, _, _ = ac.run(case)
        check(problems and "APPROVE_JANUS-901.md" in problems[0],
              "approvalcheck: lab-verify findings with no approval file is a FAIL")
        queue = root / "review-queue"
        queue.mkdir()
        (queue / "APPROVE_JANUS-9012.md").write_text("# APPROVED\n")
        problems, _, _ = ac.run(case)
        check(bool(problems), "approvalcheck: another case's file (JANUS-9012) does not count")
        local = case / "review-queue"
        local.mkdir()
        (local / "APPROVE_JANUS-901.md").write_text("# APPROVE — **APPROVED 2026-09-01**\n")
        problems, warnings, _ = ac.run(case)
        check(not problems and not warnings,
              "approvalcheck: a case-local cases/<id>/review-queue/ approval counts")
        (local / "APPROVE_JANUS-901.md").unlink()
        (queue / "APPROVE_JANUS-901-lab.md").write_text("# APPROVE — request\n")
        problems, warnings, _ = ac.run(case)
        check(not problems and warnings,
              "approvalcheck: an unmarked request file warns, not passes")
        (queue / "APPROVE_JANUS-901-lab.md").write_text("# APPROVE — lab — **APPROVED 2026-11-18**\n")
        problems, warnings, oks = ac.run(case)
        check(not problems and not warnings and oks,
              "approvalcheck: a marked approval file passes")
        # Review 2026-12: the marker was matched anywhere in the file.
        for body, what in [("# APPROVE — request\n\nOn approval, title it APPROVED <date>.\n",
                            "a request body that mentions APPROVED"),
                           ("# NOT APPROVED — rejected\n", "a NOT APPROVED title"),
                           ("# 未承認 — 承認済になるまで待つ\n", "a 未承認 title")]:
            (queue / "APPROVE_JANUS-901-lab.md").write_text(body)
            problems, warnings, _ = ac.run(case)
            check(not problems and warnings, f"approvalcheck: {what} is not an approval")
        (queue / "APPROVE_JANUS-901-lab.md").write_text(
            "---\ncase: JANUS-901\n---\n\n# APPROVED 2026-12-30 — lab\n")
        check(not ac.run(case)[1], "approvalcheck: the title after YAML frontmatter counts")


def test_hook_error_log():
    """A TAMPER on a stage's own file whose cause was a silently missed
    auto-seal could only be guessed at; the hook now records failures."""
    import io, contextlib
    chain = load("chain")
    hook = load("evidence-chain", HOOKS)
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-hook"
        (case / "findings").mkdir(parents=True)
        f = case / "findings" / "doc-search.md"
        f.write_text("F1\n")
        chain.seal(case)
        problems, warnings = chain.verify(case)
        check(not any("chain-hook-errors" in w for w in warnings),
              "verify: no hook-error warning when the hook never failed")
        hook._record_failure(str(case), str(f), OSError("lock timeout"))
        log = case / "chain-hook-errors.log"
        check(log.is_file() and "seal failed" in log.read_text()
              and "lock timeout" in log.read_text(),
              "evidence-chain hook records a failed seal with the error")
        problems, warnings = chain.verify(case)
        check(not problems and any("chain-hook-errors.log" in w for w in warnings),
              "verify warns while chain-hook-errors.log exists")
        check("chain-hook-errors.log" not in [str(p.relative_to(case)) for p in chain._default_targets(case)],
              "the hook-error log is not part of the evidence set")


def test_quotecheck():
    quotecheck = load("quotecheck")
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "results").mkdir()
        (case / "findings" / "doc-search.md").write_text(
            "### F1: probe timeout\n"
            "- **Detail**: The VM fails on OCP 4.18.41 because the\n"
            "  livenessProbe times out after 30s.\n"
        )
        report = case / "results" / "synthesis.md"

        report.write_text(
            "# Report\n\n"
            "> The VM fails on OCP 4.18.41 because the livenessProbe\n"
            "> times out after 30s.\n"
            "> — findings/doc-search.md\n\n"
            "Analysis follows.\n\n"
            "> just a stylistic blockquote, no attribution\n"
        )
        quotes = quotecheck.extract_quotes(report.read_text())
        check(
            len(quotes) == 1 and quotes[0][0] == "findings/doc-search.md",
            "extract_quotes takes attributed blockquotes, skips plain ones",
        )
        # Review 2026-12: plain substring matching let a drifted version
        # pass (4.18.4 inside 4.18.41), and a loose attribution line made
        # the quote above it a plain, unchecked blockquote.
        saved = report.read_text()
        report.write_text("> The VM fails on OCP 4.18.4\n> — findings/doc-search.md\n")
        problems, _, _ = quotecheck.run(report)
        check(problems and "not found verbatim" in problems[0],
              "quotecheck: 4.18.4 does not match inside 4.18.41")
        report.write_text("> VM fails on OCP 4.18.41 because\n> — findings/doc-search.md\n")
        check(quotecheck.run(report)[0] == [],
              "quotecheck: a quote ending on a token boundary still matches")
        report.write_text("> Fabricated claim\n> — findings/doc-search.md F1\n")
        problems, _, _ = quotecheck.run(report)
        check(problems and "not in a checkable form" in problems[0],
              "quotecheck: an attribution with trailing text is a FAIL, not a skipped quote")
        check(quotecheck._contains("仮想マシンの起動に失敗する", "起動に失敗"),
              "quotecheck: a quote cut from a Japanese sentence still matches")
        report.write_text(saved)
        # Regression: making the attribution clickable (what the reader
        # actually wants) must not stop it being recognised as an
        # attribution — that silently turned every report into a
        # "no attributed quotes" C2/quote-absent send-back.
        linked = (
            "# Report\n\n"
            "> The VM fails on OCP 4.18.41 because the livenessProbe\n"
            "> times out after 30s.\n"
            "> — [F1](../findings/doc-search.md#f1-probe-timeout)\n"
        )
        report.write_text(linked)
        problems, warnings, ok = quotecheck.run(report)
        check(
            not problems and not warnings and ok == 1,
            "a linked attribution is still an attributed quote",
        )
        check(
            quotecheck.source_path(
                "../findings/doc-search.md#f1-probe-timeout", report, case
            )
            == "findings/doc-search.md",
            "the link target resolves to a case-relative evidence path",
        )
        check(
            quotecheck.source_path("../../../etc/passwd", report, case) is None,
            "an attribution pointing outside the case resolves to nothing",
        )

        report.write_text(
            "# Report\n\n"
            "> The VM fails on OCP 4.18.41 because the livenessProbe\n"
            "> times out after 30s.\n"
            "> — findings/doc-search.md\n\n"
            "Analysis follows.\n\n"
            "> just a stylistic blockquote, no attribution\n"
        )
        problems, warnings, ok = quotecheck.run(report)
        check(
            not problems and not warnings and ok == 1,
            "a verbatim quote (reflowed across lines) passes",
        )

        report.write_text(
            "> The VM may fail on OCP 4.18 because the livenessProbe\n"
            "> times out.\n"
            "> — findings/doc-search.md\n"
        )
        problems, _, _ = quotecheck.run(report)
        check(
            any("not found verbatim" in p for p in problems),
            "a mutated quote is detected",
        )

        report.write_text("> anything\n> — findings/nonexistent.md\n")
        problems, _, _ = quotecheck.run(report)
        check(
            any("does not exist" in p for p in problems),
            "an attribution to a missing findings file is detected",
        )

        report.write_text("# Report\n\nNo quotes at all.\n")
        problems, warnings, _ = quotecheck.run(report)
        check(
            not problems and any("no attributed quotes" in w for w in warnings),
            "a report without quotes warns instead of failing",
        )

    _test_quotecheck_findings(quotecheck)

def test_outline():
    """outline.py: the deterministic table of contents source captures are read by."""
    ol = load("outline")
    doc = ("intro line\n"
           "# Top\n\nbody\n"
           "## Sub A\n\n```\n# not a heading\n```\n"
           "## Sub B\nb text\n"
           "# Second\nend\n")
    nodes = ol.outline(doc)
    titles = [n["title"] for n in nodes]
    check(titles == ["(preamble)", "Top", "Sub A", "Sub B", "Second"],
          "outline: preamble + ATX headings, fenced `#` lines ignored")
    by = {n["title"]: n for n in nodes}
    check((by["Top"]["start"], by["Top"]["end"]) == (2, 11)
          and (by["Sub A"]["start"], by["Sub A"]["end"]) == (5, 9)
          and (by["(preamble)"]["start"], by["(preamble)"]["end"]) == (1, 1),
          "outline: a node's range covers its subtree, ending before the next same-level heading")
    check([n["id"] for n in nodes] == ["0000", "0001", "0002", "0003", "0004"],
          "outline: node ids are sequential and zero-padded")
    thin = ol.outline(doc, max_nodes=3)
    check([n["title"] for n in thin] == ["(preamble)", "Top", "Second"],
          "outline: --max-nodes drops the deepest level first")
    flat = "\n".join(f"log line {i}" for i in range(1, 451))
    win = ol.outline(flat)
    check([ (n["start"], n["end"]) for n in win] == [(1, 200), (201, 400), (401, 450)],
          "outline: a long heading-less file falls back to fixed line windows")
    fields = ol.outline("<!-- hdr -->\n<!-- field: content -->\n# Doc\ntext\n<!-- field: comments[0].body -->\nc\n")
    check([(n["title"], n["level"]) for n in fields][1:] ==
          [("[content]", 0), ("Doc", 1), ("[comments[0].body]", 0)],
          "outline: capture field markers are the top level, document headings nest under them")
    check(ol.estimate_tokens("abcd" * 10) == 10 and ol.estimate_tokens("根拠") == 2,
          "outline: token estimate is ASCII/4 plus one per non-ASCII char")
    many = "<!-- hdr -->\n" + "".join(f"# S{i}\ntext {i}\n" for i in range(40))
    nodes = ol.outline(many, max_nodes=40)
    check(len(nodes) == 40 and nodes[-1]["title"].startswith("(… 2 more sections")
          and nodes[-1]["end"] == 81 and nodes[1]["title"] == "S0",
          "outline: siblings over the limit fold into one node instead of vanishing")
    fenced = "# A\n````\n```\n# not a heading\n```\n````\n# B\n"
    check([n["title"] for n in ol.outline(fenced)] == ["A", "B"],
          "outline: a ``` line inside a ```` block does not close it")
    link, qc = load("linkcheck"), load("quotecheck")
    odd = "h\nfirst\u2028second\fthird\r\nlast\n"
    check(ol.file_lines(odd) == link.file_lines(odd) == qc.file_lines(odd)
          == ["h", "first\u2028second\fthird", "last"],
          "outline/linkcheck/quotecheck: one line rule (\\n only), so #L citations agree")


def test_source_capture_hook():
    """hooks/source-capture.py writes, seals, dedups and scopes MCP captures."""
    cap = load("source-capture", HOOKS)
    chain = load("chain")
    check(cap.wanted("okp-mcp", "get_document") and cap.wanted("plugin_aws-core_aws-mcp", "aws___read_documentation")
          and cap.wanted("mimcp", "search") and not cap.wanted("slack", "search_messages")
          and not cap.wanted("openshift-mcp", "pods_log") and not cap.wanted("filesystem", "read_file")
          and cap.wanted("casket", "read_file"),
          "source-capture: only document-reading tools are captured, server-scoped where names are generic")
    check(cap.resolve("call_mcp_tool", {"ServerName": "rhkcs", "ToolName": "get_kcs", "Arguments": "{\"id\": 1}"})
          == ("rhkcs", "get_kcs", {"id": 1}),
          "source-capture: Antigravity call_mcp_tool resolves to server/tool/args")
    body = cap.response_text([{"type": "text", "text": json.dumps(
        {"title": "T", "content": "line one\nline two &amp; three"})}])
    check("- **title**: T" in body and "<!-- field: content -->\nline one\nline two &amp; three" in body,
          "source-capture: JSON results flatten to markdown with the text kept byte-for-byte")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        case = root / "cases" / "C1"
        (case / "audit").mkdir(parents=True)
        (case / "case.yaml").write_text("id: C1\nstatus: in_progress\n")
        payload = {"tool_name": "mcp__okp-mcp__get_document", "tool_input": {"doc_id": "/solutions/1"},
                   "cwd": str(root), "tool_response": [{"type": "text", "text": "# KCS\n\nResolution text.\n"}]}

        def fire(data):
            proc = subprocess.run([sys.executable, str(HOOKS / "source-capture.py")],
                                  input=json.dumps(data), capture_output=True, text=True,
                                  env={"PATH": "/usr/bin:/bin"})
            return proc.returncode, proc.stdout

        rc, out = fire(payload)
        check(rc == 0 and out == "" and not list((case / "audit").glob("source-*")),
              "source-capture: no cases/.active-case → no capture, no output")
        (root / "cases" / ".active-case").write_text("C1\n")
        rc, out = fire(payload)
        caps = sorted((case / "audit").glob("source-*.md"))
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""
        check(rc == 0 and [c.name for c in caps] == ["source-001-okp-mcp-get_document.md"]
              and "audit/source-001-okp-mcp-get_document.md" in ctx,
              "source-capture: a document read is written to audit/source-NNN-<server>-<tool>.md and named")
        check(caps and caps[0].read_text().splitlines()[1:] == ["# KCS", "", "Resolution text."]
              and "sha256=" in caps[0].read_text().splitlines()[0],
              "source-capture: line 1 is the header, the document follows verbatim")
        check(not chain.verify(case)[0] and "audit/source-001-okp-mcp-get_document.md" in (case / "chain.jsonl").read_text(),
              "source-capture: the capture is sealed into chain.jsonl")
        rc, out = fire(payload)
        check(len(list((case / "audit").glob("source-*.md"))) == 1 and "already captured" in out,
              "source-capture: an identical result is not captured twice")
        rc, out = fire(dict(payload, tool_name="mcp__slack__search_messages"))
        check(out == "" and len(list((case / "audit").glob("source-*.md"))) == 1,
              "source-capture: tools outside the allowlist are never captured")
        long_doc = "# Guide\n" + "".join(f"## Section {i}\n" + "word " * 400 + "\n" for i in range(5))
        rc, out = fire(dict(payload, tool_response=long_doc))
        ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
        check("source-002-" in ctx and "Outline" in ctx and "Section 3" in ctx,
              "source-capture: a long document comes back with its outline")
        (case / "case.yaml").write_text("id: C1\nstatus: done\n")
        rc, out = fire(dict(payload, tool_response="# other\n"))
        check(out == "" and len(list((case / "audit").glob("source-*.md"))) == 2,
              "source-capture: a closed case is never captured into")
        rc, out = fire({"tool_name": "mcp__okp-mcp__get_document"})
        check(rc == 0, "source-capture: a malformed payload fails open")
        (case / "case.yaml").write_text("id: C1\nstatus: in_progress\n")
        real_next = cap.next_path
        taken = case / "audit" / "source-003-okp-mcp-get_document.md"
        taken.write_text("<!-- someone else -->\nx\n")
        calls = []

        def racing_next(audit, server, tool):
            calls.append(1)
            return taken if len(calls) == 1 else real_next(audit, server, tool)

        cap.next_path = racing_next
        try:
            path, created = cap.capture(case, "okp-mcp", "get_document", {}, "# raced\n")
        finally:
            cap.next_path = real_next
        check(created and path.name == "source-004-okp-mcp-get_document.md"
              and taken.read_text().startswith("<!-- someone else"),
              "source-capture: a filename taken by a parallel capture is retried, not lost or overwritten")


def _test_quotecheck_findings(quotecheck):
    """Findings mode: a finding's quote is checked against the source capture it cites."""
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "audit").mkdir()
        (case / "audit" / "source-001-okp-mcp-get_document.md").write_text(
            "<!-- janus source capture | sha256=x -->\n# KCS\n\nThe operator blocks the\n"
            "update until an admin acks &amp; waits.\n\nOther text.\n")
        f = case / "findings" / "doc-search.md"

        def verdict(quote_lines, attribution):
            f.write_text("### F1: t\n- **Detail**: d\n" + "".join(f"  > {l}\n" for l in quote_lines)
                         + f"  > — {attribution}\n")
            return quotecheck.run(f, findings_mode=True)

        p, _, ok = verdict(["The operator blocks the update", "until an admin acks & waits."],
                           "audit/source-001-okp-mcp-get_document.md#L4-L5")
        check(not p and ok == 1, "quotecheck findings: a quote inside its cited range passes, entities decoded")
        p, _, _ = verdict(["The operator blocks the update"], "audit/source-001-okp-mcp-get_document.md#L6-L7")
        check(p and "found from L4" in p[0], "quotecheck findings: a quote outside the cited range FAILs and names its line")
        p, _, _ = verdict(["The operator delays the update"], "audit/source-001-okp-mcp-get_document.md")
        check(p and "not found verbatim" in p[0], "quotecheck findings: a mutated quote FAILs")
        p, _, _ = verdict(["x"], "audit/source-001-okp-mcp-get_document.md#L40")
        check(p and "outside" in p[0], "quotecheck findings: a range past the end of the capture FAILs")
        p, _, _ = verdict(["x"], "audit/source-099-none.md")
        check(p and "does not exist" in p[0], "quotecheck findings: a quote citing a missing capture FAILs")
        p, _, _ = verdict(["Other text."], "[src](../audit/source-001-okp-mcp-get_document.md#L7)")
        check(not p, "quotecheck findings: the linked attribution form resolves from findings/")
        f.write_text("### F1: t\n- **Detail**: no quotes here\n")
        p, w, ok = quotecheck.run(f, findings_mode=True)
        check(not p and not w, "quotecheck findings: a findings file without quotes is silent")
        rc = subprocess.run([sys.executable, str(SCRIPTS / "quotecheck.py"), str(case)],
                            capture_output=True, text=True)
        check(rc.returncode == 0 and "no source quotes" in rc.stdout,
              "quotecheck findings: the case-dir form checks every findings file")
        f.write_text("### F1: t\n- **Detail**: d\n  > The operator blocks the\n"
                     "  > update until an admin acks & waits.\n"
                     "  > — audit/source-001-okp-mcp-get_document.md#L4-L5\n")
        p1, _, _ = quotecheck.run(f, findings_mode=True)
        (case / "results").mkdir()
        report = case / "results" / "synthesis.md"
        report.write_text("# R\n\n> The operator blocks the update until an admin acks & waits.\n"
                          "> — [F1](../findings/doc-search.md#f1-t)\n")
        p2, _, ok2 = quotecheck.run(report)
        check(not p1 and not p2 and ok2 == 1,
              "quotecheck: a wrapped finding quote passes against its capture and, reflowed, in the report")


def test_urlcheck():
    urlcheck = load("urlcheck")
    urls = urlcheck.extract_urls(
        "see https://a.example/x. and (https://b.example/y) "
        "plus https://a.example/x again"
    )
    check(
        urls == ["https://a.example/x", "https://b.example/y"],
        "extract_urls dedupes and strips trailing punctuation",
    )
    check(
        404 in urlcheck.DEAD_ERRORS
        and 410 in urlcheck.DEAD_ERRORS
        and 403 in urlcheck.GATED_ERRORS,
        "dead vs gated classification constants",
    )
    check(
        urlcheck._is_login("https://sso.redhat.com/auth/realms/x")
        and urlcheck._is_login("https://access.redhat.com/oauth/authorize")
        and not urlcheck._is_login("https://access.redhat.com/errata/RHSA-2024:2394/"),
        "_is_login flags SSO host and /auth path, not a plain portal URL",
    )

    # check() classification without network: monkeypatch _request.
    orig = urlcheck._request
    try:
        urlcheck._request = lambda u, m: (200, "https://sso.redhat.com/auth/realms/x")
        status, _ = urlcheck.check("https://access.redhat.com/errata/RHSA-2099:9999-x/")
        check(status == "gated", "a 200 that redirects into SSO is gated, not a clean live")

        import urllib.error
        def _dead(u, m):
            raise urllib.error.HTTPError(u, 404, "Not Found", {}, None)
        urlcheck._request = _dead
        status, _ = urlcheck.check("https://access.redhat.com/errata/RHSA-2099:9999/")
        check(status == "dead", "a canonical fabricated errata (404) is dead")

        def _reset(u, m):
            raise ConnectionResetError(errno.ECONNRESET, "Connection reset by peer")
        urlcheck._request = _reset
        status, _ = urlcheck.check("https://issues.redhat.com/browse/OCPBUGS-4077")
        check(status == "warn", "a connection reset from a live host warns, not FAILs")

        def _refused(u, m):
            raise urllib.error.URLError(
                ConnectionRefusedError(errno.ECONNREFUSED, "Connection refused"))
        urlcheck._request = _refused
        status, _ = urlcheck.check("https://nothing.example/x")
        check(status == "unreachable", "a connection refused stays a hard FAIL")

        # A certificate that will not verify is a fact about this machine's
        # trust store, not about the citation. Classifying it as unreachable
        # made a run on a CA-less interpreter print "network appears
        # unavailable" and exit 0 with every URL unchecked — a dead citation
        # would have sailed through gate C1/url.
        import ssl
        def _untrusted(u, m):
            raise urllib.error.URLError(
                ssl.SSLCertVerificationError(
                    1, "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify "
                       "failed: unable to get local issuer certificate"))
        urlcheck._request = _untrusted
        status, _ = urlcheck.check("https://docs.redhat.com/x")
        check(
            status == "trust",
            "a TLS trust failure is its own status, not unreachable",
        )
        check(
            status != "unreachable",
            "a TLS trust failure never counts as a dead/unreachable citation",
        )
    finally:
        urlcheck._request = orig

    # Unverified-anchor detection is offline — no monkeypatching needed.
    status, detail = urlcheck.check(
        "https://access.redhat.com/documentation/en-us/openshift_container_platform"
        "/4.16/html-single/installation_overview/index#connected-to-disconnected"
    )
    check(
        status == "unverified_anchor",
        "a #fragment on access.redhat.com is flagged as unverified_anchor",
    )
    status, detail = urlcheck.check(
        "https://docs.redhat.com/en/documentation/openshift_container_platform"
        "/4.16/html-single/installation_overview/index#some-section"
    )
    check(
        status == "unverified_anchor",
        "a #fragment on docs.redhat.com is flagged as unverified_anchor",
    )
    status, _ = urlcheck.check(
        "https://access.redhat.com/documentation/en-us/openshift_container_platform"
        "/4.16/html-single/installation_overview/index"
    )
    check(
        status != "unverified_anchor",
        "an anchor-free access.redhat.com URL is not flagged",
    )
    check(
        urlcheck._has_unverified_anchor(
            "https://access.redhat.com/errata/RHSA-2024:1234#some-cve"
        ),
        "_has_unverified_anchor detects fragment on access.redhat.com",
    )
    check(
        not urlcheck._has_unverified_anchor(
            "https://access.redhat.com/errata/RHSA-2024:1234"
        ),
        "_has_unverified_anchor passes through anchor-free URL",
    )
    check(
        not urlcheck._has_unverified_anchor(
            "https://github.com/openshift/openshift-docs/issues/123#comment-456"
        ),
        "_has_unverified_anchor does not flag non-Red-Hat domains",
    )


    # Offline: every URL unreachable is a NOTICE-shaped note, and must not
    # print per-URL FAIL lines ahead of it (gates.py and humans both scan
    # line prefixes). One live URL among the dead keeps the hard FAIL.
    import contextlib, io
    real_check = urlcheck.check
    with tempfile.TemporaryDirectory() as td:
        md = Path(td) / "r.md"
        md.write_text("https://a.example/x https://b.example/y\n")
        try:
            urlcheck.check = lambda url: ("unreachable", "no route")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = urlcheck.main(["urlcheck.py", str(md)])
            out = buf.getvalue()
            check(
                rc == 0 and "note:" in out and "FAIL:" not in out,
                "fully offline prints only the note, no FAIL lines",
            )
            urlcheck.check = lambda url: (
                ("ok", "200") if "a.example" in url else ("unreachable", "no route")
            )
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = urlcheck.main(["urlcheck.py", str(md)])
            check(
                rc == 1 and "FAIL: https://b.example/y" in buf.getvalue(),
                "an unreachable host among live ones is still a FAIL",
            )
        finally:
            urlcheck.check = real_check

def test_versioncheck():
    version = load("versioncheck")

    # Helpers: IP octets excluded, z-stream/prefix scope matching, family.
    check(
        version.versions("on 4.16.55 vs 4.18, ip 10.0.0.1, tag 427.105.1")
        == {"4.16.55", "4.18", "427.105.1"},
        "versions() strips 4-octet IPs, keeps dotted version tokens",
    )
    check(
        version._in_scope("4.16.55", {"4.16"}) and version._in_scope("4.16", {"4.16.55"})
        and not version._in_scope("4.18", {"4.16"}),
        "_in_scope matches a z-stream to its minor, rejects a sibling minor",
    )
    check(
        version._pinned("kernel-5.14.0-427.el9_4 kernel.spec:6317")
        and version._pinned("hyperkube@4.16.41 x.go:1")
        and version._pinned("comp@deadbeef1 x.go:1")
        and not version._pinned("pkg/kubelet/eviction/eviction.go:414"),
        "_pinned accepts an NVR/path/sha, rejects a bare file:line",
    )
    # A KCS/BZ ID or a protocol version next to an unpinned file:line used
    # to pass as a pin (a 7+ digit run read as a sha, `TLS 1.3` as a version).
    for ref in ("eviction.go:414 (KCS 7041234)", "eviction.go:414 BZ 2041234",
                "eviction.go:414 TLS 1.3", "eviction.go:414 TLSv1.3",
                "proxy.go:212 (HTTP/1.1 upgrade path)", "x.go:1 TLS 1.2/1.3",
                "x.go:1 TLS 1.2 and 1.3", "x.go:1 HTTP/2"):
        check(not version._pinned(ref), f"_pinned: `{ref}` is not a version pin")
    # ...while an all-digit abbreviated sha still pins when sha context marks it.
    for ref in ("component@4417093 pkg/x.go:120", "x.go:1 commit 4417093",
                "x.go:1 https://github.com/o/r/commit/4417093"):
        check(version._pinned(ref), f"_pinned: `{ref}` is a sha pin")
    check(version.versions("needs TLS 1.2 and 1.3, HTTP/1.1, on OCP 4.16 and OADP 1.4.2")
          == {"4.16", "1.4.2"},
          "versions() drops protocol versions but keeps the product versions beside them")
    # A listed continuation must not eat the head of an adjacent product
    # version (`4.1` of `4.16`, leaving `6` or a fabricated `6.41`).
    check(version.versions("TLS 1.2, 4.16") == {"4.16"}
          and version.versions("TLS 1.2, 4.16.41") == {"4.16.41"}
          and version._pinned("x.go:1 TLS 1.2, 4.16.41"),
          "versions(): a product version right after a protocol list stays whole")
    # From JANUS-012: a lab-verify Ref citing a prior case's findings file
    # by line hard-FAILed as an "unpinned source read".
    check(
        version.source_locations(
            "cases/JANUS-011/findings/source-trace.md:387-391; audit/lab-9.log:3") == []
        and version.source_locations("findings/doc-search.md:12") == [],
        "source_locations() skips citations of a case's own findings/audit files",
    )
    check(
        version.source_locations("pkg/kubelet/eviction/eviction.go:414")
        == ["pkg/kubelet/eviction/eviction.go:414"]
        and version.source_locations("pkg/findings/render.go:9") == ["pkg/findings/render.go:9"],
        "source_locations() still sees real source files, even under a dir named findings",
    )

    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-vc"
        (case / "findings").mkdir(parents=True)
        (case / "results").mkdir(parents=True)
        (case / "case.yaml").write_text(
            "id: vc\nversion_scope:\n  OCP: [\"4.16\"]\n")
        (case / "findings" / "source-trace.md").write_text(
            "### F1: pinned, in-scope z-stream\n"
            "- **Detail**: fix in OCP 4.16 before 4.16.55.\n"
            "- **Ref**: hyperkube@4.16.41 pkg/kubelet/eviction/eviction.go:414\n\n"
            "### F2: unpinned source read\n"
            "- **Detail**: bug here.\n"
            "- **Ref**: pkg/kubelet/eviction/eviction.go:414\n\n"
            "### F3: crossed within family\n"
            "- **Detail**: on OCP 4.16 the operator differs.\n"
            "- **Ref**: cluster-network-operator@4.18.9 pkg/network/render.go:88\n")
        (case / "results" / "synthesis.md").write_text(
            "# Report\nSeen on OCP 4.19 and also 4.16. Kernel 5.14.0 base.\n")

        problems, warnings, notes, ok = version.run(case)
        check(len(problems) == 1 and "F2" in problems[0],
              "the unpinned source citation is the one hard FAIL")
        check(not notes, "a declared version_scope suppresses the skip note")
        joined = " | ".join(warnings)
        check("F3" in joined and "crossed" in joined,
              "a within-family Detail/Ref cross (4.16 vs 4.18) warns")
        check("4.18.9 not in version_scope" in joined,
              "an off-scope finding version in a scoped family warns")
        check("4.19 asserted" in joined,
              "a report version off-scope in a scoped family, backed by no "
              "finding, warns")
        check("4.16.41" not in joined and "5.14.0" not in joined,
              "an in-scope z-stream and a different-family kernel do not warn")

        # A wrapped Detail is read whole; a finding spanning versions its
        # Ref also pins is not crossed; a heading backs a report claim.
        (case / "findings" / "doc-search.md").write_text(
            "### F1: fixed in 4.17.3\n"
            "- **Detail**: the first line names nothing,\n"
            "  but the wrapped line names OCP 4.15.2.\n"
            "- **Ref**: doc 4.16\n\n"
            "### F2: spans two minors\n"
            "- **Detail**: GA on 4.16 and on 4.17.\n"
            "- **Ref**: release notes 4.16 and 4.17\n")
        (case / "results" / "synthesis.md").write_text(
            "# Report\nThe fix shipped in 4.17.3.\n")
        _, warnings, _, _ = version.run(case)
        joined = " | ".join(warnings)
        check("doc-search.md F1" in joined and "4.15.2" in joined,
              "a version on a wrapped Detail line is read, not dropped")
        check(not any("F2" in w and "crossed" in w for w in warnings),
              "a Detail version its Ref also pins is not a crossed attribution")
        check("4.17.3 asserted" not in joined,
              "a report version backed by a finding heading is not unbacked")

        # A protocol version is not a product version in any check: with an
        # OADP 1.4 scope, `TLS 1.2` is neither crossed against the Ref's
        # 1.4.2, off-scope, nor an unbacked report claim.
        (case / "case.yaml").write_text("id: vc\nversion_scope:\n  OADP: [\"1.4\"]\n")
        (case / "findings" / "source-trace.md").write_text(
            "### F1: backup needs TLS 1.2\n"
            "- **Detail**: the server requires TLS 1.2 and HTTP/1.1.\n"
            "- **Ref**: oadp-operator@1.4.2 pkg/server/tls.go:40\n")
        (case / "findings" / "doc-search.md").unlink()
        (case / "results" / "synthesis.md").write_text(
            "# Report\nOADP 1.4.2 requires TLS 1.2/1.3.\n")
        problems, warnings, _, _ = version.run(case)
        check(not problems and not warnings,
              "protocol versions raise no crossed, off-scope or unbacked warning")


def test_caselint():
    cl = load("caselint")

    parsed = cl.parse_yaml(
        "id: c1\n"
        "theme: >\n  a folded question\n  over two lines\n"
        "tracks: [documentation, source]\n"
        "artifacts:\n  vmcore: artifacts/vmcore\n"
        "version_scope:\n  OCP: [\"4.20\"]\n  RHEL:\n    - \"9.6\"\n"
        "context:\n  - repo: /somewhere\n"
        "status: intake  # a trailing comment\n"
    )
    check(parsed["theme"] == "a folded question over two lines",
          "caselint: a folded block scalar joins into one string")
    check(parsed["tracks"] == ["documentation", "source"],
          "caselint: a flow list parses as a list")
    check(parsed["artifacts"] == {"vmcore": "artifacts/vmcore"},
          "caselint: a nested mapping parses one level deep")
    check(parsed["version_scope"] == {"OCP": ["4.20"], "RHEL": ["9.6"]},
          "caselint: version_scope parses flow and block version lists alike")
    check(parsed["context"] == [{"repo": "/somewhere"}],
          "caselint: a block sequence of single-key maps parses as a list")
    check(parsed["status"] == "intake",
          "caselint: a trailing comment is stripped from a scalar")

    good = (
        "id: 2026-01-01-cl\nreceived_at: 2026-01-01T00:00:00+09:00\n"
        "mode: theme\nstatus: intake\n"
        "theme: \"does OCP 4.20 ship the fix?\"\n"
        "tracks: [documentation, source]\n"
        "version_scope:\n  OCP: [\"4.20\"]\n"
        "objectives:\n  - confirm the fix shipped\n"
    )
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-cl"
        case.mkdir(parents=True)
        y = case / "case.yaml"

        y.write_text(good)
        problems, warnings = cl.run(case)
        check(not problems and not warnings, "caselint: a complete case is clean")
        # From JANUS-027/028: new scope landed in a done case and was split
        # out by hand; the new case names the old one in related_cases.
        (case.parent / "2026-01-01-old").mkdir()
        y.write_text(good + "related_cases: [2026-01-01-old]\n")
        problems, warnings = cl.run(case)
        check(not problems and not warnings,
              "caselint: related_cases naming an existing case is clean")
        y.write_text(good + "related_cases: [2026-01-01-typo]\n")
        problems, warnings = cl.run(case)
        check(not problems and any("related_cases" in w for w in warnings),
              "caselint: a related_cases id with no case directory warns")

        y.write_text(good + "report_language: jp\n")
        problems, _ = cl.run(case)
        check(any("report_language" in p and "prose gate" in p for p in problems),
              "caselint: `jp` is a FAIL — localize runs, prosecheck does not")

        y.write_text(good + "report_language: ja\n")
        problems, _ = cl.run(case)
        check(not problems, "caselint: `ja` is accepted")

        y.write_text(good.replace("tracks: [documentation, source]",
                                  "tracks: [documentation, sauce]"))
        problems, _ = cl.run(case)
        check(any("sauce" in p and "composes no stage" in p for p in problems),
              "caselint: a track outside the composition table is a FAIL")

        y.write_text(good.replace("tracks: [documentation, source]",
                                  "tracks: [documentation, source, lore]"))
        problems, _ = cl.run(case)
        check(not problems, "caselint: the `lore` track is accepted")

        y.write_text(good.replace("tracks: [documentation, source]",
                                  "tracks: [documentation, cluster]"))
        problems, _ = cl.run(case)
        check(any("cluster_context" in p for p in problems),
              "caselint: the `cluster` track with no cluster_context is a FAIL")

        y.write_text(good.replace("tracks: [documentation, source]",
                                  "tracks: [documentation, cluster]\n"
                                  "cluster_context: admin/api-lab-example-com:6443"))
        problems, _ = cl.run(case)
        check(not problems, "caselint: the `cluster` track with a cluster_context is accepted")

        y.write_text(good.replace("status: intake", "status: done-ish"))
        problems, _ = cl.run(case)
        check(any("status" in p for p in problems),
              "caselint: a status outside the vocabulary is a FAIL")

        y.write_text(good.replace("mode: theme\n", "mode: artifact\n"))
        problems, _ = cl.run(case)
        check(any("artifacts.vmcore" in p for p in problems),
              "caselint: artifact mode with nothing to open is a FAIL")

        y.write_text(good.replace("mode: theme\n", "mode: artifact\n")
                     + "artifacts:\n  vmcore: artifacts/vmcore\n")
        problems, _ = cl.run(case)
        check(not problems, "caselint: artifact mode with a vmcore is clean")

        y.write_text(good.replace("  OCP: [\"4.20\"]", "  OCP: [\"four.twenty\"]"))
        problems, _ = cl.run(case)
        check(any("not a version token" in p for p in problems),
              "caselint: a malformed version_scope token is a FAIL")

        y.write_text(good.replace("version_scope:\n  OCP: [\"4.20\"]\n", ""))
        _, warnings = cl.run(case)
        check(any("4.20" in w and "version_scope" in w for w in warnings),
              "caselint: a version in the theme with no scope declared warns")

        y.write_text(good.replace("tracks: [documentation, source]\n", ""))
        _, warnings = cl.run(case)
        check(any("`tracks`" in w for w in warnings),
              "caselint: a case with no tracks warns")

        y.write_text(good.replace("id: 2026-01-01-cl", "id: typo-here"))
        _, warnings = cl.run(case)
        check(any("directory name" in w for w in warnings),
              "caselint: an id that is not the directory name warns")

        y.write_text("mode: theme\ntheme: x\n")
        problems, _ = cl.run(case)
        check(sum("no `" in p for p in problems) == 3,
              "caselint: every missing required key is reported")

        import contextlib, io
        y.write_text(good)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cl.main(["caselint.py", str(case)])
        check(rc == 0 and "OK:" in buf.getvalue(), "caselint: a clean case exits 0")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = cl.main(["caselint.py", str(case / "nope")])
        check(rc == 2, "caselint: a missing case.yaml is a usage error, not a FAIL")


def test_linkcheck():
    link = load("linkcheck")

    check(
        link.slug("F1: VM migration fails on OCP 4.18.41")
        == "f1-vm-migration-fails-on-ocp-41841",
        "slug drops punctuation rather than hyphenating it (GitHub's rule)",
    )
    check(link.slug("根拠となる所見") == "根拠となる所見", "slug keeps Japanese headings")

    dupes = link.anchors("# same\n\n# same\n\n# same\n")
    check(
        dupes == {"same", "same-1", "same-2"},
        "duplicate headings get GitHub's -1/-2 suffixes",
    )
    check(
        link.anchors('<a id="f7"></a>\n\n### F7: t\n') >= {"f7", "f7-t"},
        "explicit <a id> anchors count alongside heading slugs",
    )

    fenced = "```\n[x](../findings/nope.md)\n```\n[y](../findings/real.md)\n"
    targets = [t for t, _ in link.extract_links(fenced)]
    check(
        targets == ["../findings/real.md"],
        "links inside a fenced code block are not checked",
    )
    check(
        not link.extract_links("[cve](https://example.com/a) [m](mailto:a@b.c)"),
        "external links are urlcheck's job, not linkcheck's",
    )

    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-link"
        (case / "findings").mkdir(parents=True)
        (case / "audit").mkdir()
        (case / "results").mkdir()
        (case / "findings" / "crash-analyze.md").write_text(
            "### F3: SIGSEGV in qemu-kvm\ndetail\n", encoding="utf-8"
        )
        (case / "audit" / "lab-1.log").write_text("out\n")
        report = case / "results" / "synthesis.md"

        report.write_text(
            "# R\n\n"
            "[F3](../findings/crash-analyze.md#f3-sigsegv-in-qemu-kvm)\n"
            "[log](../audit/lab-1.log)\n"
            "[toc](#r)\n",
            encoding="utf-8",
        )
        problems, warnings, ok = link.run(report)
        check(
            not problems and ok == 3,
            "valid finding-anchor, log and same-file links all resolve",
        )

        report.write_text("# R\n\n[F9](../findings/crash-analyze.md#f9-nope)\n", encoding="utf-8")
        problems, _, _ = link.run(report)
        check(
            len(problems) == 1 and "no such anchor" in problems[0],
            "an anchor no heading produces is a FAIL",
        )

        report.write_text("# R\n\n[gone](../findings/source-trace.md)\n", encoding="utf-8")
        problems, _, _ = link.run(report)
        check(
            len(problems) == 1 and "does not exist" in problems[0],
            "a link to a findings file that was never written is a FAIL",
        )

        report.write_text("# R\n\n[esc](../../../../etc/passwd)\n", encoding="utf-8")
        problems, _, _ = link.run(report)
        check(
            len(problems) == 1 and "escapes the case directory" in problems[0],
            "a link outside the case directory is a FAIL",
        )

        report.write_text("# R\n\nprose with no links.\n", encoding="utf-8")
        problems, warnings, _ = link.run(report)
        check(
            not problems and any("no local evidence links" in w for w in warnings),
            "a report with no links warns, but does not FAIL",
        )

    _test_linkcheck_line_ranges(link)

def _test_linkcheck_line_ranges(link):
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "results").mkdir(parents=True)
        (case / "audit").mkdir()
        (case / "audit" / "source-001-x-y.md").write_text("a\nb\nc\n")
        report = case / "results" / "synthesis.md"
        report.write_text("# R\n\n[s](../audit/source-001-x-y.md#L2-L3) [t](../audit/source-001-x-y.md#L1)\n")
        p, _, ok = link.run(report)
        check(not p and ok == 2, "linkcheck: a #L<a>-L<b> line range inside the file resolves")
        report.write_text("# R\n\n[s](../audit/source-001-x-y.md#L2-L9)\n")
        p, _, _ = link.run(report)
        check(p and "outside" in p[0], "linkcheck: a line range past the end of the file FAILs")


def test_anchors():
    anchors_mod = load("anchors")
    link = load("linkcheck")

    # anchors.py slug must match linkcheck.py slug on every input
    cases = [
        ("F1: VM migration fails on OCP 4.18.41", "f1-vm-migration-fails-on-ocp-41841"),
        ("F10: OCP 4.16→4.17 アップグレード: Operator 更新の停止",
         "f10-ocp-416417-アップグレード-operator-更新の停止"),
        ("F4: EXAMPLE-1234 — OCP 4.16/4.17 Operator 更新 (ON_QA, 修正中)",
         "f4-example-1234-ocp-416417-operator-更新-on_qa-修正中"),
        ("F1: 管理者 ACK が必須 — Kubernetes 1.32 API 削除への対応",
         "f1-管理者-ack-が必須-kubernetes-132-api-削除への対応"),
        ("根拠となる所見", "根拠となる所見"),
    ]
    for title, expected in cases:
        a_slug = anchors_mod.slug(title)
        l_slug = link.slug(title)
        check(
            a_slug == l_slug,
            f"anchors.slug == linkcheck.slug for '{title[:40]}…'",
        )
        check(
            a_slug == expected,
            f"slug value correct for '{title[:40]}…'",
        )

    with tempfile.TemporaryDirectory() as td:
        findings = Path(td) / "findings"
        findings.mkdir()
        f = findings / "doc-search.md"
        f.write_text(
            "### F1: probe timeout\n\n"
            "### F10: OCP 4.16→4.17 アップグレード: Operator 更新の停止\n\n"
            "### F1: probe timeout\n"
        )
        rows = list(anchors_mod.extract(f))
        check(
            rows[0] == ("f1-probe-timeout", "F1: probe timeout"),
            "extract yields correct (slug, title) for F1",
        )
        check(
            rows[1][0] == "f10-ocp-416417-アップグレード-operator-更新の停止",
            "extract handles version arrows and Japanese correctly",
        )
        check(
            rows[2] == ("f1-probe-timeout-1", "F1: probe timeout"),
            "duplicate headings get -1 suffix (same as linkcheck)",
        )

    check(
        not anchors_mod._has_nonascii("f1-probe-timeout"),
        "_has_nonascii returns False for ASCII-only slugs",
    )
    check(
        anchors_mod._has_nonascii("f1-管理者-ack-が必須"),
        "_has_nonascii returns True for Japanese slugs",
    )


def test_prosecheck():
    """The four core rules are pure Python and must give a real verdict
    here, in CI, with no claude CLI and no textlint. textlint is an
    optional secondary backend: absent it is silent, broken it warns,
    and either way the core rules have already run."""
    prose = load("prosecheck")
    rules = prose.load_config()
    check(
        rules["sentence_max"] == 120 and rules["ten_max"] == 3
        and rules["prefer_body"] == "である" and rules["prefer_list"] == "である",
        "core-rule limits and preferred style are read from textlintrc.json",
    )
    check(
        prose.load_config(Path("/nonexistent/textlintrc.json")) == prose.DEFAULTS,
        "a missing textlintrc.json falls back to the shipped defaults",
    )

    def flagged(text, rule):
        return [p for p in prose.check_text(text) if f"/{rule}]" in p]

    # Each rule fires on prose ...
    mixed = flagged("本文である。設定を確認します。\n", "no-mix-dearu-desumasu")
    check(
        len(mixed) == 1 and mixed[0].startswith("synthesis.md:1:")
        and "Total: である : 1 ですます: 1" in mixed[0],
        "mixed である/ですます flags the non-preferred sentence with totals",
    )
    check(
        not flagged("本文である。確認した。問題はない。\n", "no-mix-dearu-desumasu"),
        "a consistently である report is not flagged",
    )
    check(
        len(flagged("- 箇条書きである\n- 箇条書きです\n", "no-mix-dearu-desumasu")) == 1,
        "list items are checked against preferInList",
    )
    long_line = "あ" * 121 + "。\n"
    check(
        len(flagged(long_line, "sentence-length")) == 1
        and not flagged("あ" * 119 + "。\n", "sentence-length"),
        "a sentence over 120 characters is flagged, one at 120 is not",
    )
    check(
        len(flagged("あ" * 70 + "\n" + "い" * 70 + "。\n", "sentence-length")) == 1,
        "a sentence wrapped across lines is measured whole",
    )
    check(
        len(flagged("これは、あれで、それで、どれで、問題である。\n", "max-ten")) == 1
        and not flagged("これは、あれで、それで、問題である。\n", "max-ten"),
        "4 読点 in one sentence is flagged, 3 is not",
    )
    check(
        not flagged("これは、あれである。それで、どれで、問題である。\n", "max-ten"),
        "読点 are counted per sentence, not per line",
    )
    kana = flagged("半角ｶﾀｶﾅは禁止である。\n", "no-hankaku-kana")
    check(
        len(kana) == 1 and kana[0].startswith("synthesis.md:1:3 ") and "ｶﾀｶﾅ" in kana[0],
        "half-width katakana is flagged at its line and column",
    )
    check(
        not flagged("全角カタカナである。\n", "no-hankaku-kana"),
        "full-width katakana is not flagged",
    )
    check(
        not flagged("「引用。中です」と書いてある。\n", "no-mix-dearu-desumasu"),
        "a terminator inside 「」 does not split the sentence",
    )

    # ... and never on what is not prose.
    bad = "ﾊﾝｶｸ、a、b、c、dです。" + "あ" * 130 + "。"
    immune = {
        "a blockquote": f"本文である。\n\n> {bad}\n続きの引用です。\n",
        "a fenced code block": f"本文である。\n\n```\n{bad}\n```\n",
        "a tilde fence": f"本文である。\n\n~~~text\n{bad}\n~~~\n",
        "an indented code block": f"本文である。\n\n    {bad}\n",
        "a table": f"本文である。\n\n| a | b |\n|---|---|\n| {bad} | x |\n",
        "an ATX heading": f"# {bad}\n\n本文である。\n",
        "a setext heading": f"{bad}\n======\n\n本文である。\n",
        "an HTML comment": f"本文である。\n\n<!-- {bad} -->\n",
    }
    for label, text in immune.items():
        check(prose.check_text(text) == [], f"{label} is never flagged")
    check(
        prose.check_text("`ｶﾅ、、、、です。` は除外である。\n") == [],
        "inline code is never flagged (katakana, 読点, 。, style ending)",
    )
    check(
        prose.check_text("[リンクです](https://example.com/ｱ)の後である。\n") == [],
        "a link keeps its text and drops its URL",
    )
    check(
        len(flagged("`" + "x" * 115 + "` を実行する。\n", "sentence-length")) == 1,
        "inline code still counts toward sentence length",
    )

    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-prose"
        (case / "results").mkdir(parents=True)
        report = case / "results" / "synthesis.md"
        report.write_text("# report\n\n本文である。\n", encoding="utf-8")

        check(prose.report_language(case) is None, "a missing case.yaml reads as None")

        (case / "case.yaml").write_text("id: prose\nstatus: done\n")
        check(
            prose.report_language(case) == prose.DEFAULT_LANGUAGE,
            "an absent report_language defaults to en",
        )

        problems, warnings, notices = prose.run(case)
        check(
            not problems and len(notices) == 1 and "skipped" in notices[0],
            "an English report is skipped with a notice, never a FAIL",
        )

        (case / "case.yaml").write_text('id: prose\nreport_language: "JA"\n')
        check(
            prose.report_language(case) == "ja",
            "report_language is case-insensitive and quote-tolerant",
        )

        # Pin textlint absent: the core verdict must stand on its own,
        # with no notice — that is the whole point of the stdlib rules.
        original_textlint = prose.textlint_command
        prose.textlint_command = lambda: None
        try:
            problems, warnings, notices = prose.run(case)
            check(
                not problems and not warnings and not notices,
                "a clean Japanese report passes with no textlint and no notice",
            )
            report.write_text("# report\n\n本文である。確認します。\n", encoding="utf-8")
            problems, _, notices = prose.run(case)
            check(
                len(problems) == 1 and not notices
                and "no-mix-dearu-desumasu" in problems[0],
                "a dirty Japanese report FAILs offline, without any backend",
            )
            report.write_text("# report\n\n本文である。\n", encoding="utf-8")
        finally:
            prose.textlint_command = original_textlint

        # The polarity hint: each sentence in the non-preferred style is
        # its own violation, so a report written wholly in the wrong style
        # looks like a mixed one. The totals tell them apart, and the hint
        # must fire on exactly that shape and no other.
        hint = prose.style_polarity_hint(prose.check_text("本文です。これもです。\n"))
        check(
            hint is not None and "ですます調" in hint and "2 of these" in hint,
            "the core checker's own output triggers the polarity hint",
        )
        wrong_polarity = (
            'synthesis.md:34:252 [ja-technical-writing/no-mix-dearu-desumasu] '
            '本文: "である"調 でなければなりません => "ですます"調 の箇所が'
            'あります: "ます。" Total: である : 0 ですます: 46'
        )
        hint = prose.style_polarity_hint([wrong_polarity, wrong_polarity])
        check(
            hint is not None and "ですます調" in hint and "2 of these" in hint,
            "zero of the preferred form is reported as a polarity mismatch",
        )
        check(
            "preferInBody" in hint,
            "the hint names the preset key the reader has to go look at",
        )
        check(
            prose.style_polarity_hint(
                [wrong_polarity.replace("である : 0", "である : 12")]
            )
            is None,
            "a genuinely mixed report gets no polarity hint",
        )
        check(
            prose.style_polarity_hint(
                [wrong_polarity.replace("である : 0", "である : 03")]
            )
            is None,
            "a zero that is only a leading digit does not trigger the hint",
        )
        check(
            prose.style_polarity_hint(
                ["x [ja-technical-writing/sentence-length] too long"]
            )
            is None
            and prose.style_polarity_hint([]) is None,
            "non-style failures and an empty list produce no hint",
        )

        # A broken textlint is a warning, never a skip: the core rules
        # already ran, so the verdict stands and nothing reads as a pass
        # that was not checked.
        report.write_text("# report\n\n本文である。確認します。\n", encoding="utf-8")
        try:
            for label, cmd in (
                ("a non-zero exit with no output", ["false"]),
                ("a zero exit with no output", ["true"]),
                ("a command that does not exist", ["janus-no-such-textlint"]),
            ):
                prose.textlint_command = lambda cmd=cmd: cmd
                problems, warnings, notices = prose.run(case)
                check(
                    len(problems) == 1 and len(warnings) == 1 and not notices,
                    f"textlint as {label} warns while the core rules still FAIL",
                )
                check(
                    "core rules only" in warnings[0],
                    f"textlint as {label} says only the core rules ran",
                )
        finally:
            prose.textlint_command = original_textlint

        report.unlink()
        _, _, notices = prose.run(case)
        check(
            any("no report yet" in n for n in notices),
            "a case with no report yet is a notice, not a FAIL",
        )

    check(
        prose.is_core("r.md:1:1 [ja-technical-writing/sentence-length] x")
        and prose.is_core("r.md:1:1 [max-ten] x")
        and not prose.is_core("r.md:1:1 [ja-technical-writing/no-doubled-joshi] x"),
        "textlint findings on the core rules are recognised as duplicates",
    )

    # parse_results (textlint JSON) unit tests — unchanged behaviour
    payload = json.dumps(
        [
            {
                "filePath": "/x/results/synthesis.md",
                "messages": [
                    {
                        "line": 12,
                        "column": 3,
                        "ruleId": "sentence-length",
                        "message": "Line 12 exceeds\nthe maximum",
                        "severity": 2,
                    },
                    {
                        "line": 20,
                        "column": 1,
                        "ruleId": "no-doubled-joshi",
                        "message": "doubled joshi",
                        "severity": 1,
                    },
                ],
            }
        ]
    )
    problems, warnings = prose.parse_results(payload)
    check(
        len(problems) == 1 and "synthesis.md:12:3" in problems[0],
        "severity 2 becomes a problem, anchored at file:line:column",
    )
    check(
        "sentence-length" in problems[0] and "\n" not in problems[0],
        "the rule id is kept and the message is flattened to one line",
    )
    check(
        len(warnings) == 1 and "no-doubled-joshi" in warnings[0],
        "severity 1 becomes a warning, not a problem",
    )
    check(prose.parse_results("") == ([], []), "an empty payload is not an error")


RL_CASE_YAML = (
    "id: 2026-01-01-rl\nreceived_at: 2026-01-01T00:00:00+09:00\n"
    "mode: artifact\nstatus: done\n"
    "artifacts:\n  vmcore: artifacts/vmcore\n"
    "objectives:\n  - find the cause\n"
)
RL_DOC_SEARCH = (
    "---\nstage: doc-search\ncase: 2026-01-01-rl\ndate: 2026-01-01\n"
    "status: complete\nmodel: sonnet-x\n---\n\n"
    "### F1: probe timeout\n- **Confidence**: HIGH\n- **Basis**: VERIFIED\n"
    "- **Ref**: KB 123\n\n"
    "### F2: a secondary note\n- **Confidence**: LOW\n- **Basis**: REASONED\n"
    "- **Ref**: KB 124\n"
)
RL_CRASH = (
    "---\nstage: crash-analyze\ncase: 2026-01-01-rl\ndate: 2026-01-01\n"
    "status: partial\nmodel: opus-x\n---\n\n"
    "### F3: sigsegv in qemu-kvm\n- **Confidence**: MEDIUM\n"
    "- **Basis**: REASONED\n- **Ref**: audit/drgn-1.log\n"
)
RL_REPORT = """# Investigation Report — 2026-01-01-rl

| Field | Value |
|---|---|
| Case ID | 2026-01-01-rl |
| Date | 2026-01-01 |
| Classification | crash |
| Question | why did it crash |
| Platform | OCP 4.20 |

## Execution Metadata
| Metric | Value |
|---|---|
| Stages completed | doc-search |
| Stages failed/skipped | crash-analyze (partial) |
| Models used | doc-search=sonnet-x, crash-analyze=opus-x, synthesize=sonnet-x |
| Total findings | HIGH: 1, MEDIUM: 1, LOW: 1 |
| Evidence basis | VERIFIED: 1, REASONED: 2, ASSUMED: 0 |
| Review rounds | 0 |
| Gaps | lab-verify not approved |

## Objectives Assessment
| Objective | Status | Evidence |
|---|---|---|
| find the cause | Achieved | F1, F2 |

## Executive Summary
The livenessProbe times out.

## Hypotheses

### H1: the probe times out (Confidence: HIGH)
**Evidence:**
- [docs] F1 — the timeout is documented
- [drgn] F3 — the crash lands in the same path

## Affected Artifacts
| Artifact | What changed / role | Source |
|---|---|---|
| osc-operator.yaml | carries the probe | F1 |

## Investigation Gaps
- lab-verify was not approved

## References
| Source | Reference | URL / Location |
|---|---|---|
| docs | KB 123 | https://access.redhat.com/solutions/123 |

## Stages Used
| Stage | Status | Findings |
|---|---|---|
| doc-search | complete | 2 |
| crash-analyze | partial | 1 |
"""


def rl_case(root, report=RL_REPORT):
    case = Path(root) / "cases" / "2026-01-01-rl"
    (case / "findings").mkdir(parents=True)
    (case / "results").mkdir()
    (case / "case.yaml").write_text(RL_CASE_YAML)
    (case / "findings" / "doc-search.md").write_text(RL_DOC_SEARCH)
    (case / "findings" / "crash-analyze.md").write_text(RL_CRASH)
    (case / "results" / "synthesis.md").write_text(report)
    return case


def test_reportlint():
    rl = load("reportlint")

    def problems_for(report):
        with tempfile.TemporaryDirectory() as td:
            return rl.run(rl_case(td, report))

    problems, warnings = problems_for(RL_REPORT)
    check(not problems and not warnings,
          "reportlint: a complete, consistent report is clean")

    # From JANUS-011: an anchor link to `#f8b-…` upper-cased to `F8B`,
    # which no file defines, so citing a suffixed finding by link was a
    # C1/ref FAIL.
    idx = {("doc-search", "F8b"): {"file": "doc-search.md", "stage": "doc-search"}}
    keys, unknown, _ = rl.resolve_citations(
        "see [doc-search F8b](../findings/doc-search.md#f8b-collector-leak) "
        "and [x](../findings/doc-search.md#f99-gone) "
        "and [y](../findings/doc-search.md#f99-gone)", idx)
    check(keys == [("doc-search", "F8b")],
          "reportlint: a link to a suffixed finding (#f8b-…) resolves to F8b")
    check(unknown == ["F99 (in doc-search.md)"],
          "reportlint: an unknown linked finding is reported once, not per link")
    # Review 2026-12: a stage-named citation of an id that stage lacks fell
    # through to the bare-id pass and bound to another stage's finding.
    idx2 = {("doc-search", "F9"): {"file": "doc-search.md", "stage": "doc-search"},
            ("jira-trace", "F1"): {"file": "jira-trace.md", "stage": "jira-trace"}}
    keys, unknown, _ = rl.resolve_citations("per jira-trace F9", idx2)
    check(keys == [] and unknown == ["F9 (in jira-trace)"],
          "reportlint: `jira-trace F9` does not borrow doc-search's F9")
    keys, _, _ = rl.resolve_citations("see F9", idx2)
    check(keys == [("doc-search", "F9")], "reportlint: a plain bare F9 still resolves")
    check(rl.HYPOTHESIS_RE.match("### H2 (HIGH) title") and rl.HYPOTHESIS_RE.match("### H3")
          and not rl.HYPOTHESIS_RE.match("### Hypotheses"),
          "reportlint: an H<n> heading without a separator starts its own block")

    problems, _ = problems_for(RL_REPORT.replace("## References", "## Sources"))
    check(any("References" in p and "C2/section" in p for p in problems),
          "reportlint: a renamed required section is a C2/section FAIL")

    problems, _ = problems_for(RL_REPORT.replace("HIGH: 1, MEDIUM: 1", "HIGH: 3, MEDIUM: 1"))
    check(any("HIGH: 3, the findings hold 1" in p for p in problems),
          "reportlint: a stated finding count is recomputed from the findings")

    problems, _ = problems_for(RL_REPORT.replace("REASONED: 2", "REASONED: 9"))
    check(any("REASONED: 9" in p for p in problems),
          "reportlint: the evidence-basis tally is recomputed too")

    problems, _ = problems_for(RL_REPORT.replace(", synthesize=sonnet-x", ""))
    check(any("synthesize=" in p for p in problems),
          "reportlint: a report that does not say what wrote it is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("crash-analyze=opus-x", "crash-analyze=sonnet-x"))
    check(any("records model: opus-x" in p for p in problems),
          "reportlint: a model the findings do not record is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| crash-analyze | partial | 1 |",
                                                 "| crash-analyze | complete | 1 |"))
    check(any("Stages Used calls crash-analyze" in p for p in problems),
          "reportlint: a Stages Used status contradicting the stage is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| doc-search | complete | 2 |",
                                                 "| doc-search | complete | 7 |"))
    check(any("credits doc-search with 7" in p for p in problems),
          "reportlint: a Stages Used findings count is recomputed")

    problems, _ = problems_for(RL_REPORT.replace("| Date | 2026-01-01 |", "| Date | <date> |"))
    check(any("placeholder" in p for p in problems),
          "reportlint: a leftover template placeholder is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| Gaps | lab-verify not approved |", "| Gaps |  |"))
    check(any("`Value` is empty" in p for p in problems),
          "reportlint: an empty metadata cell is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| Evidence basis | VERIFIED: 1, REASONED: 2, ASSUMED: 0 |\n", ""))
    check(any("no `evidence basis` row" in p for p in problems),
          "reportlint: a missing Execution Metadata row is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| Stages failed/skipped |", "| **Stages failed / skipped** |"))
    check(not problems,
          "reportlint: a metric row's spacing and emphasis do not change its identity")

    problems, _ = problems_for(RL_REPORT.replace("| find the cause | Achieved |", "| find the cause | Done |"))
    check(any("Achieved | Partial | Not achieved" in p for p in problems),
          "reportlint: an objective status outside the vocabulary is a FAIL")

    # --- the rank rule (C1/basis) and dangling references (C1/ref)
    problems, _ = problems_for(RL_REPORT.replace("- [docs] F1 — the timeout is documented\n", ""))
    check(any("C1/basis" in p and "ranks HIGH" in p for p in problems),
          "reportlint: HIGH on one REASONED finding fails the rank rule")

    two_reasoned = RL_REPORT.replace("- [docs] F1 — the timeout is documented",
                                     "- [docs] F2 — a second, independent read")
    problems, _ = problems_for(two_reasoned)
    check(not any("C1/basis" in p for p in problems),
          "reportlint: two REASONED findings from different stages carry HIGH")

    problems, _ = problems_for(RL_REPORT.replace("- [drgn] F3 — the crash lands in the same path",
                                                 "- [drgn] F9 — the crash lands in the same path"))
    check(any("C1/ref" in p and "F9" in p for p in problems),
          "reportlint: a cited finding number that does not exist is a FAIL")

    assumed = RL_REPORT.replace("(Confidence: HIGH)", "(Confidence: MEDIUM)")
    assumed_findings = RL_DOC_SEARCH.replace("**Basis**: VERIFIED", "**Basis**: ASSUMED").replace(
        "**Confidence**: HIGH", "**Confidence**: LOW")
    with tempfile.TemporaryDirectory() as td:
        case = rl_case(td, assumed.replace("HIGH: 1, MEDIUM: 1, LOW: 1", "HIGH: 0, MEDIUM: 1, LOW: 2")
                       .replace("VERIFIED: 1, REASONED: 2", "VERIFIED: 0, REASONED: 2")
                       .replace("ASSUMED: 0", "ASSUMED: 1")
                       .replace("- [drgn] F3 — the crash lands in the same path\n", ""))
        (case / "findings" / "doc-search.md").write_text(assumed_findings)
        problems, warnings = rl.run(case)
    check(any("ASSUMED findings only" in p for p in problems),
          "reportlint: MEDIUM on ASSUMED-only evidence is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace(
        "- [docs] F1 — the timeout is documented\n- [drgn] F3 — the crash lands in the same path",
        "- documented somewhere"))
    check(any("ranks HIGH but cites no finding" in p for p in problems),
          "reportlint: a HIGH hypothesis citing nothing is a C1/basis FAIL, not a warning")
    problems, _ = problems_for(RL_REPORT.replace("### H1: the probe times out (Confidence: HIGH)",
                                                 "### H1: the probe times out"))
    check(any("states no Confidence" in p for p in problems),
          "reportlint: a hypothesis with no Confidence is a FAIL")

    # --- review rounds against the send-back ledger
    problems, warnings = problems_for(RL_REPORT.replace("| Review rounds | 0 |",
                                                        "| Review rounds | 2 |"))
    check(not problems and any("nothing backs the number" in w for w in warnings),
          "reportlint: rounds with no ledger warns, never FAILs")

    with tempfile.TemporaryDirectory() as td:
        case = rl_case(td, RL_REPORT.replace("| Review rounds | 0 |",
                                             "| Review rounds | 1 |"))
        (case / "audit").mkdir()
        (case / "audit" / "sendbacks.jsonl").write_text(
            '{"round": 1, "at": "2026-01-01T00:00:00Z", "codes": ["C1/url"]}\n')
        problems, warnings = rl.run(case)
        check(not problems, "reportlint: rounds matching the ledger is clean")
        (case / "audit" / "sendbacks.jsonl").write_text(
            '{"round": 1, "codes": ["C1/url"]}\n{"round": 2, "codes": ["C2/section"]}\n')
        problems, _ = rl.run(case)
        check(any("says 1 review round(s), audit/sendbacks.jsonl records 2" in p
                  for p in problems),
              "reportlint: a rounds count the ledger contradicts is a FAIL")

    problems, _ = problems_for(RL_REPORT.replace("| Review rounds | 0 |", "| Review rounds | none |"))
    check(any("states no number" in p for p in problems),
          "reportlint: a non-numeric rounds cell is a FAIL")

    # --- warnings
    _, warnings = problems_for(RL_REPORT.replace("| find the cause | Achieved | F1, F2 |",
                                                 "| find the cause | Achieved | F1 |"))
    check(any("never cites" in w and "F2" in w for w in warnings),
          "reportlint: a finding the report drops is a warning, not a FAIL")

    # --- stages each number from F1: ids collide across files
    jira = (
        "---\nstage: jira-trace\ncase: 2026-01-01-rl\ndate: 2026-01-01\n"
        "status: complete\nmodel: sonnet-x\n---\n\n"
        "### F1: ticket says otherwise\n- **Confidence**: MEDIUM\n"
        "- **Basis**: REASONED\n- **Ref**: OCPBUGS-1\n"
    )
    collided = (
        RL_REPORT
        .replace("HIGH: 1, MEDIUM: 1, LOW: 1", "HIGH: 1, MEDIUM: 2, LOW: 1")
        .replace("VERIFIED: 1, REASONED: 2,", "VERIFIED: 1, REASONED: 3,")
        .replace("| doc-search | complete | 2 |",
                 "| doc-search | complete | 2 |\n| jira-trace | complete | 1 |")
        .replace("crash-analyze=opus-x,", "crash-analyze=opus-x, jira-trace=sonnet-x,")
        .replace("| find the cause | Achieved | F1, F2 |",
                 "| find the cause | Achieved | doc-search F1, F2, jira-trace F1 |")
    )

    def collided_run(report):
        with tempfile.TemporaryDirectory() as td:
            case = rl_case(td, report)
            (case / "findings" / "jira-trace.md").write_text(jira)
            return rl.run(case)

    named = collided.replace("- [docs] F1 — the timeout is documented",
                             "- [docs] doc-search F1 — the timeout is documented")
    problems, warnings = collided_run(named)
    check(not any("Execution Metadata says" in p for p in problems),
          "reportlint: colliding ids across files are all counted, none overwritten")
    check(not any("C1/" in p for p in problems) and not any("bare" in w for w in warnings),
          "reportlint: `doc-search F1` resolves to that file's F1 for the rank rule")

    linked = collided.replace(
        "- [docs] F1 — the timeout is documented",
        "- [docs] [F1](../findings/doc-search.md#f1-probe-timeout) — the timeout is documented")
    problems, warnings = collided_run(linked)
    check(not any("C1/" in p for p in problems) and not any("bare" in w for w in warnings),
          "reportlint: a link to the finding's anchor resolves a colliding id")

    problems, warnings = collided_run(collided)
    check(any("bare F1" in w and "jira-trace.md" in w for w in warnings),
          "reportlint: a bare id two files define is flagged as ambiguous")
    check(any("C1/basis" in p and "ranks HIGH" in p for p in problems),
          "reportlint: an ambiguous id is left out of the rank rule, not guessed")

    import contextlib, io
    with tempfile.TemporaryDirectory() as td:
        case = rl_case(td)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rl.main(["reportlint.py", str(case)])
        check(rc == 0 and "OK:" in buf.getvalue(), "reportlint: a clean report exits 0")

        # synthesize self-checks the English draft before localize exists.
        draft = case / "results" / "synthesis-en.md"
        draft.write_text((case / "results" / "synthesis.md").read_text())
        (case / "results" / "synthesis.md").unlink()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rl.main(["reportlint.py", str(case), str(draft)])
        check(rc == 0 and "synthesis-en.md" in buf.getvalue(),
              "reportlint: an explicit report path checks the ja draft")
        (case / "results" / "synthesis.md").write_text(draft.read_text())
        draft.unlink()
        (case / "results" / "synthesis.md").unlink()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = rl.main(["reportlint.py", str(case)])
        check(rc == 2, "reportlint: a missing report is an error, not a FAIL")


def test_sendback():
    sb = load("sendback")

    def rounds(*per_round):
        return [{"round": n, "codes": list(c)} for n, c in enumerate(per_round, 1)]

    check(sb.verdict(rounds(("C1/url",)))[0] == "OK",
          "sendback: one round is a targeted revision")
    check(sb.verdict(rounds(("C1/url",), ("C2/section",)))[0] == "OK",
          "sendback: two distinct sub-codes still converge")
    status, lines = sb.verdict(rounds(("C1/url",), ("C2/section",), ("C1/basis",)))
    check(status == "RECONSIDER" and any("step back" in l for l in lines),
          "sendback: the third round asks for a rethink, not another patch")
    status, lines = sb.verdict(rounds(("C1/url",), ("C2/section",), ("C1/url",)))
    check(status == "ESCALATE" and any("rounds 1, 3" in l for l in lines),
          "sendback: a repeated sub-code escalates wherever it repeats")
    four = rounds(("C1/url",), ("C2/section",), ("C1/basis",), ("C2/prose",))
    check(sb.verdict(four)[0] == "ESCALATE" and not sb.repeated(four),
          "sendback: four distinct rounds hit the cap — the gap the old rule left")

    import contextlib, io
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-sb"
        case.mkdir(parents=True)

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sb.main(["sendback.py", "status", str(case)])
        check(rc == 0 and "no send-backs recorded" in buf.getvalue(),
              "sendback: an unused ledger reads as the first look, not an error")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sb.main(["sendback.py", "record", str(case), "C1/url"])
        check(rc == 0 and (case / "audit" / "sendbacks.jsonl").is_file(),
              "sendback: record creates audit/ and the ledger")
        check((case / "chain.jsonl").is_file(),
              "sendback: the ledger is sealed, so chain verify does not call it unsealed")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sb.main(["sendback.py", "record", str(case), "C1/url"])
        check(rc == 1 and "ESCALATE" in buf.getvalue(),
              "sendback: a repeat exits 1 so the loop cannot be continued by habit")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = sb.main(["sendback.py", "record", str(case), "C1/typo"])
        check(rc == 2 and "not a gate sub-code" in buf.getvalue(),
              "sendback: an unknown sub-code is rejected — a typo would read as new")

        check(len(sb.read(case)) == 2, "sendback: the rejected round was not recorded")


def test_gates():
    gates = load("gates")
    import contextlib, io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = gates.main(["gates.py", ".", "--skip", "chian"])
    check(rc == 2 and "names no check" in buf.getvalue(), "gates: a misspelt --skip is an error")
    check(gates.classify(0, ["trust-unverified: https://x (TLS ...)", "OK: 1 live"]) == "WARN",
          "gates: a trust-unverified URL is WARN, not PASS")
    check(gates.classify(0, ["OK: 3/3 quotes verbatim"]) == "PASS", "gates: exit 0 + OK only is PASS")
    check(gates.classify(0, ["warning: x", "OK: y"]) == "WARN", "gates: a warning line is WARN")
    check(
        gates.classify(0, ["FAIL: x", "note: network unavailable"]) == "NOTICE",
        "gates: a note outranks the lines before it — not checked, never passed",
    )
    check(gates.classify(1, ["FAIL: x"]) == "FAIL", "gates: exit 1 is FAIL")
    check(gates.classify(2, ["error: no such file"]) == "ERROR", "gates: other exits are ERROR")

    chain = load("chain")
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "2026-01-01-selftest"
        (case / "findings").mkdir(parents=True)
        (case / "results").mkdir()
        (case / "case.yaml").write_text("id: selftest\nreport_language: en\n")
        (case / "findings" / "doc-search.md").write_text(
            "### F1: probe timeout\n- **Detail**: The livenessProbe times out.\n"
        )
        report = case / "results" / "synthesis.md"
        report.write_text(
            "# Report\n\n> The livenessProbe times out.\n"
            "> — [F1](../findings/doc-search.md#f1-probe-timeout)\n"
        )
        chain.seal(case)
        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gates.main(["gates.py", str(case), "--skip", "urlcheck",
                             "--skip", "reportlint"])
        out = buf.getvalue()
        check(rc == 0, "gates: a clean case exits 0")
        check("prosecheck    SKIP" in out, "gates: prosecheck is skipped for an en report")
        check("quotecheck    PASS" in out, "gates: a verbatim linked quote passes")

        report.write_text("# Report\n\n> Mutated quote.\n> — findings/doc-search.md\n")
        chain.seal(case)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gates.main(["gates.py", str(case), "--skip", "urlcheck",
                             "--skip", "reportlint"])
        out = buf.getvalue()
        check(rc == 1 and "quotecheck    FAIL" in out, "gates: a mutated quote fails the run")
        check("1 FAIL (quotecheck)" in out, "gates: the summary names the failing check")

        # reportlint is wired in, and a bare report is not a structured one.
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            gates.main(["gates.py", str(case), "--skip", "urlcheck"])
        check("reportlint    FAIL" in buf.getvalue(),
              "gates: reportlint runs on the case directory")

        (case / "case.yaml").write_text("id: selftest\nreport_language: jp\n")
        chain.seal(case)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = gates.main(["gates.py", str(case), "--skip", "urlcheck",
                             "--skip", "reportlint", "--skip", "quotecheck"])
        out = buf.getvalue()
        check(rc == 1 and "prosecheck    ERROR" in out and "caselint" in out,
              "gates: a report_language that is neither en nor ja is an ERROR, "
              "not a silent SKIP")


def test_findings():
    fnd = load("findings")
    good = (
        "---\nstage: doc-search\ncase: c1\ndate: 2026-01-01\nstatus: complete\n"
        "model: claude-sonnet\ntool_calls: 3\nduration_s: 60\n---\n\n"
        "# doc-search — c1\n\n## Findings\n\n"
        "### F1: probe timeout\n- **Confidence**: HIGH\n- **Basis**: VERIFIED\n"
        "- **Type**: known-issue\n- **Detail**: d\n- **Ref**: KB 123\n\n"
        "```markdown\n### F9: inside a fence is not a finding\n```\n\n"
        "## Gaps\n- casket not connected\n"
    )
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "c1"
        (case / "findings").mkdir(parents=True)
        f = case / "findings" / "doc-search.md"
        f.write_text(good)
        problems, warnings = fnd.lint_file(f)
        check(not problems and not warnings, "findings: a well-formed file lints clean")
        _, findings, sections = fnd.parse(f)
        check([x["id"] for x in findings] == ["F1"], "findings: headings inside a code fence are ignored")
        check(any("casket" in l for l in sections.get("Gaps", [])), "findings: the Gaps section is captured")

        f.write_text(good.replace("model: claude-sonnet\n", ""))
        problems, _ = fnd.lint_file(f)
        check(any("`model`" in p for p in problems), "findings: an omitted model key is a FAIL")

        f.write_text(good.replace("**Basis**: VERIFIED", "**Basis**: ASSUMED"))
        problems, _ = fnd.lint_file(f)
        check(any("ASSUMED" in p for p in problems), "findings: HIGH on an ASSUMED basis is a FAIL")

        f.write_text(good.replace("status: complete", "status: done"))
        problems, _ = fnd.lint_file(f)
        check(any("status" in p for p in problems), "findings: a status outside the vocabulary is a FAIL")

        f.write_text(good.replace("- **Ref**: KB 123\n", "").replace("## Gaps\n- casket not connected\n", ""))
        problems, warnings = fnd.lint_file(f)
        check(any("no Ref" in p for p in problems), "findings: a finding with no Ref is a FAIL")
        check(any("Gaps" in w for w in warnings), "findings: a missing Gaps section only warns")

        # From JANUS-010: every finding written as `#### F<n>:` under group
        # headings. lint said OK; digest showed zero F lines; reportlint
        # failed every citation.
        f.write_text(good.replace("### F1: probe timeout", "#### F1: probe timeout"))
        problems, _ = fnd.lint_file(f)
        check(any("not parsed as a finding" in p for p in problems),
              "findings: a level-4 `#### F1:` heading is a FAIL, not silently skipped")
        check(any("no `### F<n>:` finding parses" in p for p in problems),
              "findings: status complete with zero parseable findings is a FAIL")
        f.write_text(good.replace("### F1: probe timeout", "### F1 (supplementary): probe timeout"))
        problems, _ = fnd.lint_file(f)
        check(any("not parsed as a finding" in p for p in problems),
              "findings: `### F1 (supplementary):` — a heading reportlint cannot parse — is a FAIL")
        f.write_text(good.replace("status: complete", "status: failed")
                     .replace("### F1: probe timeout", "## Notes"))
        problems, _ = fnd.lint_file(f)
        check(not any("parses" in p for p in problems),
              "findings: a failed stage with no findings is allowed")

        f.write_text(good)
        sup = case / "findings" / "doc-search-slack-supplement.md"
        sup.write_text(good.replace("model: claude-sonnet\n", "model: claude-sonnet\nsupplement_of: doc-search.md\n"))
        problems, _ = fnd.lint_file(sup, fnd.case_ids(fnd.findings_files(case)))
        check(any("reuses F1" in p for p in problems), "findings: a supplement reusing its parent's numbers is a FAIL")

        import contextlib, io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = fnd.main(["findings.py", "digest", str(case)])
        out = buf.getvalue()
        check("F1 [HIGH/VERIFIED] probe timeout" in out, "findings: digest lists one line per finding")
        check(rc == 1 and "lint FAIL" in out, "findings: digest carries lint verdicts and exits 1 on a FAIL")

        sup.unlink()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = fnd.main(["findings.py", "digest", str(case)])
        check(rc == 0 and "lint: OK" in buf.getvalue(),
              "findings: digest says lint: OK for a clean file instead of staying silent")

    check(fnd.shared_ids({"a.md": {"F1", "F2", "F10"}, "b.md": {"F1", "F10"},
                          "c.md": {"F3"}}) == ["F1", "F10"],
          "findings: ids two files define are reported, in numeric order")


def test_gslides():
    gs = load("build_gslides", PLUGIN / "skills/gslides/scripts")
    check([round(v, 3) for v in gs.page_number_position("bottom_right")] == [9.3, 5.25]
          and [round(v, 3) for v in gs.page_number_position("bottom_center")] == [4.8, 5.25],
          "gslides: page numbers on the API-created 10x5.625 page sit where they always did")
    x, y = gs.page_number_position("bottom_right", (13.333, 7.5))
    check(round(x, 3) == 12.633 and y == 7.125,
          "gslides: page numbers follow a larger template page instead of landing mid-slide")
    check(gs.page_size_in({"pageSize": {"width": {"magnitude": 12192000},
                                        "height": {"magnitude": 6858000}}}) == (13.333333333333334, 7.5)
          and gs.page_size_in({}) == gs.DEFAULT_PAGE_SIZE,
          "gslides: pageSize is read from the GET response, default when absent")

    new, lay, old = ["n1", "n2", "n3"], ["p2", "p4", "p6"], ["o1", "o2", "o3"]
    full = gs.slide_requests(new, lay, old)
    check([next(iter(r)) for r in full] == ["createSlide"] * 3 + ["deleteObject"] * 3,
          "gslides: full build creates every slide before deleting any (the API keeps one)")
    part = gs.slide_requests(new, lay, old, targets=[2, 3])
    check([(next(iter(r)), r.get("createSlide", {}).get("insertionIndex"),
            r.get("deleteObject", {}).get("objectId")) for r in part]
          == [("createSlide", 1, None), ("deleteObject", None, "o2"),
              ("createSlide", 2, None), ("deleteObject", None, "o3")],
          "gslides: --slides replaces each target at its own index, others untouched")
    pn = gs.build_page_numbers(new, {"skip_first": True}, {}, only={1})
    check([r["createShape"]["elementProperties"]["pageObjectId"]
           for r in pn if "createShape" in r] == ["n2"],
          "gslides: a partial rebuild re-adds page numbers only on rebuilt slides")
    try:
        gs.parse_positions("2,9", 3)
        check(False, "gslides: --slides rejects a position past the spec")
    except SystemExit:
        check(True, "gslides: --slides rejects a position past the spec")
    gs.ID_PREFIX = gs.run_prefix()
    check(gs.oid("slide_01").startswith("u") and gs.oid("slide_01") != "slide_01"
          and len(gs.ID_PREFIX) <= 8,
          "gslides: --update prefixes object IDs so new and old generations never collide")
    gs.ID_PREFIX = ""

    import shutil
    if shutil.which("yq"):
        with tempfile.TemporaryDirectory() as td:
            spec_path = Path(td) / "deck.yaml"
            spec_path.write_text('title: "T"\nbrand: {colors: {a: "37A3A3"}}\n'
                                 'slides:\n  - layout: BLANK\n    do:\n'
                                 '      - shape: {text: "x", bold: true, xi: 1.5}\n')
            import builtins
            real_import = builtins.__import__

            def no_yaml(name, *a, **k):  # hide PyYAML even where it is installed
                if name == "yaml":
                    raise ImportError(name)
                return real_import(name, *a, **k)
            builtins.__import__ = no_yaml
            try:
                got = gs.load_spec(str(spec_path))
            finally:
                builtins.__import__ = real_import
            check(got == {"title": "T", "brand": {"colors": {"a": "37A3A3"}},
                          "slides": [{"layout": "BLANK", "do": [
                              {"shape": {"text": "x", "bold": True, "xi": 1.5}}]}]},
                  "gslides: without PyYAML a YAML spec loads through yq")

    plain, spans = gs.parse_markup("A 🚀 **bold** and {accent:red}")
    check(plain == "A 🚀 bold and red" and spans == [(5, 9, None), (14, 17, "accent")],
          "gslides: markup ranges count UTF-16 units, so text after an emoji is not shifted")
    check(gs.parse_markup('{"k": 1} and **') == ('{"k": 1} and **', []),
          "gslides: braces and stray ** that are not markup stay literal")
    rev = gs.line_request("lin_001", "s1", {"x1i": 5, "y1i": 1, "x2i": 3, "y2i": 1,
                                            "arrow": "end"}, {})
    lp = rev[1]["updateLineProperties"]["lineProperties"]
    check(rev[0]["createLine"]["elementProperties"]["transform"]["translateX"] == 3 * 914400
          and lp["startArrow"] == "FILL_ARROW" and lp["endArrow"] == "NONE",
          "gslides: a right-to-left line is normalized and its arrow moves to the other end")
    check(gs.line_request("lin_002", "s1", {"x1i": 1, "y1i": 3, "x2i": 2, "y2i": 1}, {}) == [],
          "gslides: an up-right diagonal is skipped rather than drawn flipped")


def test_jpfont():
    jf = load("jpfont", PLUGIN / "skills/deck/scripts")
    font = "Noto Sans CJK JP"
    tag = f'<a:ea typeface="{font}"/>'
    xml, n = jf.set_ea('<a:r><a:rPr lang="ja-JP"/><a:t>日本</a:t></a:r>', font)
    check(n == 1 and f'<a:rPr lang="ja-JP">{tag}</a:rPr>' in xml,
          "jpfont: a self-closing rPr gains the East-Asian font")
    xml, _ = jf.set_ea('<a:rPr><a:latin typeface="Arial"/><a:cs typeface="X"/>'
                       '<a:hlinkClick r:id="rId2"/></a:rPr>', font)
    check(f'<a:latin typeface="Arial"/>{tag}<a:cs typeface="X"/>' in xml,
          "jpfont: ea is inserted after latin and before cs (schema order)")
    xml, _ = jf.set_ea('<a:endParaRPr><a:ea typeface="Noto Sans CJK SC"/></a:endParaRPr>', font)
    check(xml == f'<a:endParaRPr>{tag}</a:endParaRPr>',
          "jpfont: an existing ea typeface is replaced, not duplicated")
    xml, n = jf.set_ea('<a:r><a:t>x</a:t></a:r>', font)
    check(n == 1 and f'<a:r><a:rPr>{tag}</a:rPr><a:t>' in xml,
          "jpfont: a bare run without rPr gets one")
    once, _ = jf.set_ea('<a:rPr b="1"><a:solidFill/></a:rPr><a:r><a:t>y</a:t></a:r>', font)
    twice, _ = jf.set_ea(once, font)
    check(once == twice and jf.missing(once, font) == 0,
          "jpfont: idempotent, and --check finds nothing left after a run")
    check(jf.missing('<a:r><a:rPr lang="ja-JP"/><a:t>z</a:t></a:r><a:r><a:t>w</a:t></a:r>', font) == 2,
          "jpfont: --check counts both a font-less rPr and a bare run")


def test_close():
    chain = load("chain")
    import contextlib, io, json as _json
    with tempfile.TemporaryDirectory() as td:
        case = Path(td) / "cases" / "JANUS-999"
        (case / "findings").mkdir(parents=True)
        (case / "case.yaml").write_text(
            "id: JANUS-999\nmode: theme\nstatus: in_progress  # set at intake\n"
            "theme: >\n  status: not-top-level\n"
        )
        (case / "findings" / "doc-search.md").write_text("F1\n")
        chain.seal(case)
        chain.lock(case)  # the fan-in lock that blocked the lead's Edit

        old, new = chain.close(case)
        text = (case / "case.yaml").read_text()
        check(old == "in_progress" and new == "done"
              and "status: done  # set at intake" not in text
              and "status: done # set at intake" in text
              and "  status: not-top-level" in text,
              "close rewrites only the top-level status line, keeping its comment")
        check(not (case / "case.yaml").stat().st_mode & 0o222,
              "close leaves case.yaml locked")
        problems, _ = chain.verify(case)
        last = _json.loads((case / "chain.jsonl").read_text().splitlines()[-1])
        check(not problems and last["file"] == "case.yaml"
              and "in_progress -> done" in last.get("accepted", ""),
              "close seals case.yaml with the transition as the accepted reason")
        check(chain.close(case) == ("done", "done"), "close is idempotent")

        # A tampered chain may not be closed as done, only as needs_human.
        f = case / "findings" / "doc-search.md"
        chain.unlock(case, ["findings/doc-search.md"])
        f.write_text("F1 edited out of band\n")
        (case / "case.yaml").chmod(0o644)
        (case / "case.yaml").write_text((case / "case.yaml").read_text().replace(
            "status: done", "status: in_progress"))
        chain.seal(case, ["case.yaml"], reason="test reset")
        try:
            chain.close(case)
            refused = False
        except ValueError:
            refused = True
        check(refused, "close refuses `done` on a chain that does not verify")
        check(chain.close(case, "needs_human")[1] == "needs_human",
              "close allows `needs_human` on a tampered chain")

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = chain.main(["chain.py", "close", str(case), "--status", "bogus"])
        check(rc == 1 and "must be one of" in buf.getvalue(),
              "close rejects a status outside done|needs_human|failed")

        two = Path(td) / "cases" / "JANUS-998"
        two.mkdir(parents=True)
        (two / "case.yaml").write_text("id: x\nstatus: intake\nstatus: intake\n")
        try:
            chain.close(two)
            dup = False
        except ValueError:
            dup = True
        check(dup, "close refuses a case.yaml with two top-level status lines")


def test_mcp_boundary_hook():
    mb = load("mcp-boundary", HOOKS)

    # Fail direction (#31): fail-open on Claude Code, fail-closed on Antigravity.
    agy = lambda args: json.dumps({"toolCall": {"name": "call_mcp_tool", "args": args}})
    cc_bad = [("{bad", "invalid JSON"), ("[1]", "non-object payload"),
              (json.dumps({"tool_name": "mcp__x__y", "tool_input": [1]}), "non-object tool_input")]
    for raw, what in cc_bad:
        check(mb.evaluate(raw) == (False, None),
              f"mcp-boundary: Claude Code {what} fails open")
    for raw, what in [('{"toolCall": oops', "invalid JSON"),
                      (json.dumps({"toolCall": {"name": "call_mcp_tool", "args": [1]}}),
                       "non-object args")]:
        is_agy, reason = mb.evaluate(raw)
        check(is_agy and reason and "could not check this call" in reason,
              f"mcp-boundary: Antigravity {what} fails closed")
    for arguments, what in [("{kind: Secret", "unparsable string"), ("[1]", "JSON list"), (7, "number")]:
        is_agy, reason = mb.evaluate(agy({"ServerName": "openshift-mcp",
                                          "ToolName": "resources_get", "Arguments": arguments}))
        check(reason and "cannot check its arguments" in reason,
              f"mcp-boundary: call_mcp_tool Arguments as {what} is denied")
    for arguments in (None, "", "  ", {}, '{"kind": "Pod"}'):
        check(mb.evaluate(agy({"ServerName": "openshift-mcp", "ToolName": "resources_get",
                               "Arguments": arguments})) == (True, None),
              f"mcp-boundary: call_mcp_tool Arguments {arguments!r} still allowed")
    real = mb.denied_reason
    def boom(*a):
        raise RuntimeError("bug")
    mb.denied_reason = boom
    try:
        is_agy, reason = mb.evaluate(agy({"ServerName": "x", "ToolName": "y"}))
        check(is_agy and reason and "RuntimeError" in reason,
              "mcp-boundary: an exception in the hook fails closed on Antigravity")
        check(mb.evaluate(json.dumps({"tool_name": "mcp__x__y", "tool_input": {}})) == (False, None),
              "mcp-boundary: an exception in the hook fails open on Claude Code")
    finally:
        mb.denied_reason = real
    proc = subprocess.run([sys.executable, str(HOOKS / "mcp-boundary.py")],
                          input='{"toolCall": oops', capture_output=True, text=True)
    check(proc.returncode == 0 and json.loads(proc.stdout).get("decision") == "deny",
          "mcp-boundary: the CLI emits an Antigravity deny on an unparsable payload")
    # Host from the command line, not the payload (PR #33 review)
    for raw, what in [('{"toolC', "payload truncated before the toolCall key"),
                      ("", "empty payload"),
                      ("[" * 3000 + "]" * 3000, "deeply nested JSON (RecursionError)")]:
        is_agy, reason = mb.evaluate(raw, "antigravity")
        check(is_agy and reason and "could not check this call" in reason,
              f"mcp-boundary: --host antigravity fails closed on {what}")
        check(mb.evaluate(raw, "claude-code") == (False, None) and mb.evaluate(raw)[1] is None,
              f"mcp-boundary: Claude Code fails open on {what}")
    check(mb.evaluate(json.dumps({"tool_name": "mcp__ansible__ansible_navigator", "tool_input": {}}),
                      "antigravity")[0] is True,
          "mcp-boundary: --host overrides the host the payload shape suggests")
    # Write tools under their current names, matched by verb (review 2026-12)
    cc = lambda t: json.dumps({"tool_name": t, "tool_input": {}})
    for t in ("mcp__github__issue_write", "mcp__github__pull_request_review_write",
              "mcp__github__add_comment_to_pending_review",
              "mcp__github__create_pull_request_with_copilot",
              "mcp__atlassian__createJiraIssue", "mcp__atlassian__transitionJiraIssue",
              "mcp__ocp__pods_exec", "mcp__kube__resources_delete"):
        check(mb.evaluate(cc(t))[1], f"mcp-boundary: {t} is denied")
    for t in ("mcp__github__get_commit", "mcp__github__issue_read", "mcp__github__search_issues",
              "mcp__atlassian__getJiraIssue", "mcp__atlassian__executeRead",
              "mcp__ocp__pods_log", "mcp__alertmgr__create_silence"):
        check(mb.evaluate(cc(t))[1] is None, f"mcp-boundary: {t} is allowed")
    ag = lambda t: json.dumps({"toolCall": {"name": t, "args": {}}})
    for t in ("mcp_plugin_aws-core_aws-mcp_aws___call_aws", "mcp_aws_mcp_aws___run_script",
              "mcp_openshift_mcp_pods_exec"):
        check(mb.evaluate(ag(t), "antigravity")[1],
              f"mcp-boundary: Antigravity {t} is denied whatever the server/tool split")
    check(mb.evaluate(ag("mcp_casket_read_file"), "antigravity")[1] is None,
          "mcp-boundary: Antigravity read tool is still allowed")
    for raw, what in [(json.dumps({"foo": 1}), "a payload with no tool"),
                      (json.dumps({"toolCall": None}), "a null toolCall"),
                      (agy({"serverName": "casket"}), "call_mcp_tool with no tool name")]:
        check(mb.evaluate(raw, "antigravity")[1], f"mcp-boundary: Antigravity denies {what}")
    check(mb.evaluate(agy({"serverName": "ocp", "toolName": "pods_exec", "arguments": {}}),
                      "antigravity")[1],
          "mcp-boundary: lowercase call_mcp_tool keys are still checked")
    check(mb.host_arg(["--host", "antigravity"]) == "antigravity"
          and mb.host_arg(["--host=claude-code"]) == "claude-code" and mb.host_arg([]) is None,
          "mcp-boundary: --host parses in both forms")
    proc = subprocess.run([sys.executable, str(HOOKS / "mcp-boundary.py"), "--host", "antigravity"],
                          input='{"toolC', capture_output=True, text=True)
    check(proc.returncode == 0 and json.loads(proc.stdout).get("decision") == "deny",
          "mcp-boundary: the CLI with --host antigravity denies a truncated payload")
    proc = subprocess.run([sys.executable, str(HOOKS / "mcp-boundary.py")],
                          input="[" * 3000 + "]" * 3000, capture_output=True, text=True)
    check(proc.returncode == 0 and not proc.stdout.strip(),
          "mcp-boundary: the CLI on Claude Code exits 0 without a traceback on deep nesting")

    check(
        mb.denied_reason("mcp__ansible__ansible_navigator", {}) is not None
        and mb.denied_reason("mcp__ansible__ade_setup_environment", {}) is not None
        and mb.denied_reason("mcp__ansible__ansible_lint", {}) is None,
        "mcp-boundary: Claude Code ansible executing tools denied, authoring allowed",
    )
    check(
        mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "ansible", "ToolName": "ansible_navigator", "Arguments": {}},
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "ansible", "ToolName": "ansible_lint", "Arguments": {}},
        )
        is None,
        "mcp-boundary: Antigravity call_mcp_tool ansible executing tools denied, authoring allowed",
    )
    check(
        mb.denied_reason("mcp__terraform__apply_run", {}) is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "terraform", "ToolName": "create_run", "Arguments": {}},
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "terraform", "ToolName": "get_latest_provider_version", "Arguments": {}},
        )
        is None,
        "mcp-boundary: Terraform enterprise mutating tools denied, registry tools allowed",
    )
    check(
        mb.denied_reason("mcp__atlassian__executeWrite", {}) is not None
        and mb.denied_reason("mcp__atlassian__executeDestructive", {}) is not None
        and mb.denied_reason("mcp__plugin_aws-core_aws-mcp__aws___call_aws", {}) is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "aws-mcp", "ToolName": "aws___run_script", "Arguments": {}},
        )
        is not None,
        "mcp-boundary: Atlassian write and AWS live API/script tools denied on both hosts",
    )
    check(
        mb.denied_reason("mcp__github__create_issue", {}) is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "github", "ToolName": "create_pull_request", "Arguments": {}},
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "github", "ToolName": "pull_request_read", "Arguments": {}},
        )
        is None,
        "mcp-boundary: GitHub write tools denied, read-only tools allowed",
    )
    check(
        mb.denied_reason("mcp__openshift-mcp__configuration_view", {}) is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "openshift-mcp", "ToolName": "configuration_view", "Arguments": {}},
        )
        is not None,
        "mcp-boundary: openshift-mcp configuration_view kubeconfig dump denied",
    )
    check(
        mb.denied_reason(
            "mcp__openshift-mcp__resources_get",
            {"apiVersion": "v1", "kind": "Secret", "name": "pull-secret"},
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {
                "ServerName": "openshift-mcp",
                "ToolName": "resources_list",
                "Arguments": '{"apiVersion":"v1","kind":"secrets"}',
            },
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {
                "ServerName": "openshift-mcp",
                "ToolName": "resources_get",
                "Arguments": {"apiVersion": "oauth.openshift.io/v1", "kind": "OAuthAccessToken", "name": "tok"},
            },
        )
        is not None
        and mb.denied_reason(
            "call_mcp_tool",
            {
                "ServerName": "openshift-mcp",
                "ToolName": "resources_get",
                "Arguments": {"apiVersion": "v1", "kind": "Pod", "name": "apiserver"},
            },
        )
        is None,
        "mcp-boundary: Kubernetes Secret/OAuth token reads denied, Pod reads allowed",
    )

    for server in ("openshift-mcp", "openshift-mcp-server", "kubernetes"):
        check(
            all(
                mb.denied_reason(f"mcp__{server}__{tool}", {}) is not None
                for tool in ("pods_exec", "pods_delete", "resources_create_or_update",
                             "nodes_debug_exec", "vm_lifecycle", "create_silence")
            )
            and mb.denied_reason(f"mcp__{server}__configuration_view", {}) is not None
            and all(
                mb.denied_reason(f"mcp__{server}__{tool}", {}) is None
                for tool in ("pods_log", "events_list", "nodes_log", "get_alerts",
                             "execute_range_query", "get_silences")
            ),
            f"mcp-boundary: {server} mutating tools and configuration_view denied, "
            "cluster-diag read tools allowed",
        )
    check(
        mb.denied_reason(
            "call_mcp_tool",
            {"ServerName": "openshift-mcp-server", "ToolName": "pods_run", "Arguments": {}},
        )
        is not None
        and mb.denied_reason("mcp_openshift-mcp-server_resources_delete", {}) is not None
        and mb.denied_reason("mcp_openshift-mcp-server_pods_list", {}) is None,
        "mcp-boundary: OpenShift mutating tools denied on Antigravity (call_mcp_tool and mcp_*)",
    )
    check(
        mb.denied_reason("mcp__alertmanager__create_silence", {}) is None
        and mb.denied_reason("mcp__kernel-lore__lore_stable_backport_status", {}) is None
        and mb.denied_reason("mcp_kernel-lore_lore_thread", {}) is None,
        "mcp-boundary: kube write names are server-scoped; kernel-lore reads allowed",
    )

    sync_mod = load("sync-agy-agents", Path(__file__).resolve().parent)
    check(not sync_mod.check_tracked_sync(), "dual-host sync: tracked plugin.json and hooks.json match")
    agy_cmds = [h["command"] for groups in sync_mod.build_agy_hooks(
        json.loads((PLUGIN / "hooks/hooks.json").read_text()))["janus"].values()
        for g in groups for h in g["hooks"]]
    check(agy_cmds and all(c.endswith(" --host antigravity") for c in agy_cmds),
          "dual-host sync: every generated Antigravity hook command passes --host antigravity")
    try:
        sync_mod.build_agy_hooks({"hooks": {"PreToolUse": [{"matcher": "UnknownTool", "hooks": []}]}})
        unmapped_rejected = False
    except ValueError:
        unmapped_rejected = True
    check(unmapped_rejected, "dual-host sync: unmapped Claude Code hook matcher raises ValueError")


PIPE_FINDINGS = (
    "---\nstage: {stage}\ncase: {cid}\ndate: 2026-01-01\nstatus: complete\n"
    "model: sonnet\ntool_calls: 1\nduration_s: 1\n---\n\n# {stage}\n\n## Findings\n\n"
    "### F1: probe timeout\n- **Confidence**: HIGH\n- **Basis**: VERIFIED\n"
    "- **Type**: known-issue\n- **Detail**: d\n- **Ref**: KB 123\n\n## Gaps\n- none\n"
)


def test_pipeline():
    pl = load("pipeline")
    cl = load("caselint")
    chain = load("chain")
    import contextlib, io

    def run(*argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = pl.main(["pipeline.py"] + [str(a) for a in argv])
        return rc, out.getvalue()

    check(cl.budget({}) == {"max_stage_runs": 8, "max_depth": 3},
          "caselint: the stage budget defaults to 8 runs, depth 3")
    base = {"id": "x", "received_at": "t", "mode": "theme", "status": "intake",
            "theme": "q", "tracks": ["documentation"], "objectives": ["o"]}
    for bad in ("0", "eight", "-1", "2.5"):
        problems, warnings = [], []
        cl.check_budget(dict(base, max_stage_runs=bad), problems, warnings)
        check(problems and "max_stage_runs" in problems[0],
              f"caselint: max_stage_runs `{bad}` is a FAIL")
    problems, warnings = [], []
    cl.check_budget(dict(base, max_stage_runs="3", max_depth="5"), problems, warnings)
    check(not problems and warnings and "max_depth 5" in warnings[0],
          "caselint: a max_depth the run budget can never reach only warns")

    check(set(s for v in pl.TRACK_STAGES.values() for s in v) <= set(pl.roster()),
          "pipeline: every track maps to a stage in the SKILL.md roster")
    check(pl.stage_contract().startswith(
        "Stage contract:\n1. Write cases/<id>/findings/<stage>.md FIRST"),
        "pipeline: the Stage contract is read out of references/stage-contract.md")

    with tempfile.TemporaryDirectory() as td:
        cases = Path(td) / "cases"
        case = cases / "P1"
        rc, out = run("init", "P1", "--cases-dir", cases, "--mode", "theme",
                      "--theme", "Does ROSA 4.20 ship the fix?",
                      "--tracks", "documentation,source", "--scope", "OCP=4.20",
                      "--objective", "confirm: the fix shipped",
                      "--max-stage-runs", "3", "--max-depth", "2")
        out_init = out
        parsed = cl.parse_yaml((case / "case.yaml").read_text())
        check(rc == 0 and "OK:" in out and "{ doc-search, source-trace } | synthesize" in out,
              "pipeline init: writes a case.yaml caselint accepts and prints the composition")
        check(parsed.get("objectives") == ["confirm: the fix shipped"]
              and cl.budget(parsed) == {"max_stage_runs": 3, "max_depth": 2},
              "pipeline init: a colon in an objective and the budget round-trip")
        check(not chain.verify(case)[0] and "case.yaml" in (case / "chain.jsonl").read_text(),
              "pipeline init: case.yaml is sealed at intake")
        rc, out = run("init", "P1", "--cases-dir", cases, "--mode", "theme", "--theme", "x")
        check(rc == 1 and "already exists" in out, "pipeline init: refuses to overwrite a case.yaml")
        check("tracks include github" not in out_init,
              "pipeline init: no github warning without a github track")
        rc, out = run("init", "G1", "--cases-dir", cases, "--mode", "theme",
                      "--theme", "How does the RHOAI 3.5 operator load guardrails config?",
                      "--tracks", "documentation,source,github")
        check(rc == 0 and "warning: tracks include github" in out,
              "pipeline init: warns on a github track the question names no PR/issue/commit for")
        for i, ref in enumerate(("Does kubevirt/kubevirt#1234 fix it?",
                                 "Is https://github.com/openshift/api/pull/9 in 4.20?",
                                 "Did commit 1a2b3c4d ship in 4.20?")):
            rc, out = run("init", f"G2{i}", "--cases-dir", cases, "--mode", "theme",
                          "--theme", ref, "--tracks", "documentation,github")
            check(rc == 0 and "tracks include github" not in out,
                  f"pipeline init: no github warning when the question names one ({ref})")

        rc, out = run("brief", case, "doc-search")
        brief = (case / "audit" / "briefs" / "doc-search.md").read_text()
        check(rc == 0 and brief == out, "pipeline brief: stdout is the brief written to audit/briefs/")
        proc = subprocess.run([sys.executable, str(pl.SKILL_DIR / "scripts" / "pipeline.py"),
                               "brief", str(case), "doc-search"], capture_output=True, text=True)
        check("# launch: Agent type janus:doc-search" in proc.stderr
              and "janus:" not in proc.stdout,
              "pipeline brief: stderr names the namespaced subagent type; the brief itself does not")

        # usage (#32): append per run, fail open with no figures, totals in status
        rc, out = run("usage", case, "doc-search")
        check(rc == 0 and "notice: no usage figures" in out
              and not (case / pl.USAGE).exists(),
              "pipeline usage: no figures is a notice and records nothing")
        rc, out = run("usage", case, "source-trace", "--total-tokens", "5")
        check(rc == 1 and "not a briefed run" in out,
              "pipeline usage: refuses a run that was never briefed")
        rc, out = run("usage", case, "doc-search", "--total-tokens", "12000",
                      "--tool-uses", "9", "--duration-ms", "41000", "--host", "claude-code")
        run("usage", case, "doc-search", "--total-tokens", "3000")
        tot = pl.usage_totals(case)
        check(rc == 0 and tot["runs"]["doc-search"]["total_tokens"] == 15000
              and tot["runs"]["doc-search"]["records"] == 2
              and tot["total"]["tool_uses"] == 9 and tot["recorded"] == ["doc-search"],
              "pipeline usage: a relaunch's usage adds to the same run")
        check(Path(pl.USAGE).parent != Path("audit") and pl.USAGE.startswith("audit/")
              and pl.USAGE not in (case / "chain.jsonl").read_text(),
              "pipeline usage: the ledger is unsealed and outside the top-level audit/* the lock covers")
        check(f"python3 {pl.SKILL_DIR}/scripts/findings.py lint cases/P1/findings/doc-search.md" in brief
              and not any(p in brief.split("## Stage contract")[1]
                          for p in ("<skill-dir>", "<id>", "<stage>")),
              "pipeline brief: the contract's placeholders are resolved (absolute skill dir)")
        check("2. VERIFIED requires tool output you observed in this session." in brief,
              "pipeline brief: the Stage contract is copied verbatim")
        check(str(pl.REFERENCES / "doc-search-aws.md") in brief and "doc-search-azure" not in brief,
              "pipeline brief: a ROSA case gets the AWS platform reference only")
        check(all(str(pl.REFERENCES / f) in brief
                  for f in ("playbook-okp.md", "playbook-rh-security.md"))
              and "playbook-casket" not in brief,
              "pipeline brief: doc-search gets its own tool playbooks, not another stage's")
        check(all((pl.REFERENCES / f).is_file()
                  for refs in pl.STAGE_PLAYBOOKS.values() for f, _ in refs)
              and all((pl.REFERENCES / f"report-template-{m}.md").is_file() for m in pl.REPORT_MODES),
              "pipeline: every playbook and report template a brief can name exists")
        rc, out = run("brief", case, "synthesize")
        check(rc == 1 and "freeze" in out, "pipeline brief: synthesize is refused before freeze")

        rc, out = run("status", case, "--json")
        st = json.loads(out)
        check(rc == 3 and st["outstanding"] == ["findings/doc-search.md"]
              and st["not_launched"] == ["source-trace"]
              and st["budget"]["runs"] == 1 and st["budget"]["remaining"] == 2,
              "pipeline status: an outstanding stage, an unlaunched one, and the budget")
        rc, out = run("freeze", case)
        check(rc == 1 and "findings/doc-search.md" in out,
              "pipeline freeze: refuses while an active stage has no findings file")

        (case / "findings" / "doc-search.md").write_text(PIPE_FINDINGS.format(stage="doc-search", cid="P1"))
        rc, out = run("brief", case, "source-trace")
        check(rc == 0 and str(pl.REFERENCES / "playbook-casket.md") in out
              and "playbook-okp" not in out,
              "pipeline brief: source-trace gets the casket playbook")
        rc, _ = run("brief", case, "jira-trace", "--after", "source-trace")
        jira = [r for r in pl.runs(case) if r["stage"] == "jira-trace"]
        check(rc == 0 and jira and jira[0]["depth"] == 2 and jira[0]["after"] == "source-trace",
              "pipeline brief: a follow-up hop is one deeper than its parent, parent recorded")
        rc, out = run("brief", case, "doc-search", "--supplement-of", "doc-search", "--source", "slack")
        check(rc == 1 and "budget spent: 3/3" in out,
              "pipeline brief: a run past max_stage_runs is refused")
        rc, _ = run("brief", case, "doc-search")
        check(rc == 0 and len(pl.investigation_runs(case)) == 3,
              "pipeline brief: relaunching a briefed stage is not charged")

        for stage in ("source-trace", "jira-trace"):
            (case / "findings" / f"{stage}.md").write_text(PIPE_FINDINGS.format(stage=stage, cid="P1"))
        rc, out = run("status", case)
        check(rc == 0 and "3/3 investigation runs used" in out and "== digest ==" in out
              and "doc-search F1" in out,
              "pipeline status: complete, budget spent, VERIFIED findings listed, digest run")

        check((case.parent / ".active-case").read_text().strip() == case.name,
              "pipeline brief: cases/.active-case points source-capture at the case")
        jira_file = case / "findings" / "jira-trace.md"
        good = jira_file.read_text()
        (case / "audit" / "source-001-okp-get_document.md").write_text("<!-- hdr -->\nThe real text.\n")
        jira_file.write_text(good + "\n> The altered text.\n> — audit/source-001-okp-get_document.md#L2\n")
        rc, out = run("freeze", case)
        check(rc == 1 and "quotecheck.py FAILed" in out and not chain.verify(case)[0],
              "pipeline freeze: a findings quote that misquotes its source capture refuses the freeze")
        jira_file.write_text(good)
        rc, out = run("freeze", case)
        amap = case / "audit" / "anchor-map.tsv"
        rc_a, anchors_out = pl._run("anchors.py", case / "findings")
        check(rc == 0 and amap.is_file() and amap.read_text() == anchors_out
              and "findings/doc-search.md\t#f1-probe-timeout" in anchors_out,
              "pipeline freeze: audit/anchor-map.tsv is byte-for-byte anchors.py output")
        check(not (case / "findings" / "doc-search.md").stat().st_mode & 0o222
              and not amap.stat().st_mode & 0o222 and not chain.verify(case)[0],
              "pipeline freeze: findings and the anchor map are sealed and locked")
        rc, out = run("freeze", case)
        check(rc == 0 and "unchanged: audit/anchor-map.tsv" in out, "pipeline freeze: re-running is idempotent")

        rc, out = run("brief", case, "synthesize")
        check(rc == 0 and str(case.resolve() / "audit" / "anchor-map.tsv") in out
              and "reportlint.py" in out and "Stage contract:" not in out,
              "pipeline brief: synthesize gets the anchor-map path and its own checks")
        check(str(pl.REFERENCES / "report-template-theme.md") in out
              and "report-template-artifact" not in out
              and str(pl.REFERENCES / "report-revision.md") in out,
              "pipeline brief: synthesize gets only the report template matching mode: theme")
        rc, out = run("usage", case, "synthesis", "--total-tokens", "40000")
        check(rc == 0 and "synthesis" in pl.usage_totals(case)["recorded"],
              "pipeline usage: synthesize's usage records after freeze (the lock does not cover it)")

        # metrics (#30)
        rc, out = run("metrics", cases, "--json")
        rows = json.loads(out)
        p1 = next(r for r in rows if r["case"] == "P1")
        check(rc == 0 and p1["max_stage_runs"] == 3 and p1["runs"] >= 1
              and p1["usage_total"]["total_tokens"] >= 55000
              and p1["crash_analyze_rounds"] is None and "doc-search" in p1["stages"],
              "pipeline metrics: budget use, usage totals and per-stage frontmatter per case")
        check(pl.peak_concurrency([
            {"ended_at": "2026-12-11T00:10:00Z", "duration_ms": 300000},
            {"ended_at": "2026-12-11T00:12:00Z", "duration_ms": 300000},
            {"ended_at": "2026-12-11T00:30:00Z", "duration_ms": 60000},
            {"ended_at": "2026-12-11T00:31:00Z"}]) == 2
              and pl.peak_concurrency([{"run": "x"}]) is None,
              "pipeline metrics: peak concurrency from overlapping usage intervals; None without data")
        check(pl.peak_concurrency([
            {"at": "2026-12-11T01:00:00Z", "duration_ms": 300000},
            {"at": "2026-12-11T01:00:00Z", "duration_ms": 300000}]) is None,
              "pipeline metrics: the recording time is never used as a run's end time")
        check(p1["briefed"] and p1["budget_exhausted"] == (p1["runs"] >= p1["max_stage_runs"])
              and p1["max_depth_reached"] == (p1["deepest"] >= p1["max_depth"])
              and "ended" not in p1,
              "pipeline metrics: limits reached are facts; no inferred stop reason")
        rc, out = run("usage", case, "doc-search", "--duration-ms", "1000", "--ended-at", "now")
        rc2, out2 = run("usage", case, "doc-search", "--ended-at", "yesterday", "--tool-uses", "1")
        check(rc == 0 and pl.read_usage(case)[-1].get("ended_at", "").endswith("Z")
              and rc2 == 1 and "--ended-at takes" in out2,
              "pipeline usage: --ended-at now stamps the end time; a malformed one is refused")
        # #36: host timestamps carry milliseconds
        rc, out = run("usage", case, "doc-search", "--tool-uses", "1",
                      "--ended-at", "2026-12-12T09:29:15.549Z")
        check(rc == 0 and pl.read_usage(case)[-1]["ended_at"] == "2026-12-12T09:29:15Z"
              and pl.parse_utc("2026-12-12T09:29:15+00:00") == "2026-12-12T09:29:15Z"
              and pl.parse_utc("2026-13-40T00:00:00Z") is None,
              "pipeline usage: --ended-at accepts fractional seconds, stored at second precision")
        # #35: figures from a subagent transcript, idle gaps left out
        tr = Path(td) / "agent-x.jsonl"
        recs = [
            {"type": "user", "timestamp": "2026-12-12T09:00:00.000Z"},
            {"type": "assistant", "timestamp": "2026-12-12T09:00:10.000Z",
             "message": {"id": "m1", "usage": {"input_tokens": 2, "cache_read_input_tokens": 100,
                                                "cache_creation_input_tokens": 50, "output_tokens": 10},
                         "content": [{"type": "tool_use"}, {"type": "tool_use"}]}},
            {"type": "assistant", "timestamp": "2026-12-12T09:00:11.000Z",
             "message": {"id": "m1", "usage": {"input_tokens": 2, "cache_read_input_tokens": 100,
                                                "cache_creation_input_tokens": 50, "output_tokens": 10},
                         "content": [{"type": "text"}]}},
            {"type": "user", "timestamp": "2026-12-12T09:00:40.000Z"},
            # parked on the lead overnight, then one more call
            {"type": "assistant", "timestamp": "2026-12-13T09:00:00.000Z",
             "message": {"id": "m2", "usage": {"input_tokens": 3, "cache_read_input_tokens": 200,
                                                "cache_creation_input_tokens": 5, "output_tokens": 20},
                         "content": [{"type": "tool_use"}]}},
            {"type": "user", "timestamp": "2026-12-13T09:00:20.500Z"},
        ]
        tr.write_text("".join(json.dumps(r) + "\n" for r in recs) + "not json\n")
        u = pl.transcript_usage(tr)
        check(u == {"total_tokens": 228, "input_tokens": 5, "output_tokens": 30,
                    "cache_read_tokens": 300, "cache_write_tokens": 55, "tool_uses": 3,
                    "duration_ms": 60500, "started_at": "2026-12-12T09:00:00Z",
                    "ended_at": "2026-12-13T09:00:20Z"},
              "pipeline usage: transcript figures dedupe per call, last-call total, idle gaps excluded")
        check(pl.transcript_usage(tr, idle_gap_s=10**6)["duration_ms"] > 86_400_000,
              "pipeline usage: --idle-gap-s widens what counts as active time")
        rc, out = run("usage", case, "doc-search", "--from-transcript", str(tr),
                      "--tool-uses", "7", "--replace")
        rows = [r for r in pl.read_usage(case) if r["run"] == "doc-search"]
        check(rc == 0 and len(rows) == 1 and rows[0]["tool_uses"] == 7
              and rows[0]["total_tokens"] == 228 and rows[0]["source"] == "transcript"
              and rows[0]["ended_at"] == "2026-12-13T09:00:20Z" and "replaced" in out,
              "pipeline usage: --from-transcript records, flags win, --replace drops earlier rows")
        check(rows[0]["started_at"] == "2026-12-12T09:00:00Z"
              and not (case / (pl.USAGE + ".tmp")).exists()
              and any(r["run"] == "synthesis" for r in pl.read_usage(case)),
              "pipeline usage: --replace swaps in a complete ledger and keeps other runs; started_at kept")
        # PR #38 review: an idle-gapped run's elapsed span, not its active time, sets overlap
        check(pl.peak_concurrency([
            {"started_at": "2026-12-12T00:00:00Z", "ended_at": "2026-12-13T00:00:20Z", "duration_ms": 60000},
            {"ended_at": "2026-12-12T00:00:20Z", "duration_ms": 10000}]) == 2,
              "pipeline metrics: peak concurrency uses started_at when a row has it")
        rc, out = run("usage", case, "doc-search", "--from-transcript", str(Path(td) / "nope.jsonl"))
        check(rc == 1 and "no such file" in out, "pipeline usage: a missing transcript is refused")
        # #37: measured usage apart from the stage's self-report
        stg = pl.case_metrics(case)["stages"]["doc-search"]
        check(stg.get("measured", {}).get("tool_uses") == 7
              and stg.get("self_reported") == {"tool_calls": "1", "duration_s": "1"}
              and "tool_calls" not in stg,
              "pipeline metrics: measured usage per stage, frontmatter kept apart as self_reported")
        syn = pl.case_metrics(case)["stages"].get("synthesis", {})
        check(syn.get("stage") == "synthesize" and syn.get("measured", {}).get("total_tokens") == 40000,
              "pipeline metrics: report stages with no findings file still get measured usage")
        art = pl.render_brief(case, {"mode": "artifact"},
                              {"stage": "synthesize", "output": "results/synthesis.md", "depth": 1})
        check(str(pl.REFERENCES / "report-template-artifact.md") in art
              and "report-template-theme" not in art,
              "pipeline brief: an artifact case's synthesize gets only the artifact template")
        check(not chain.verify(case)[0], "pipeline brief: a post-freeze brief does not fight the chain")

        rc, out = run("handoff", case, "--status", "done")
        check(rc == 1 and "DONE_P1.md" in out, "pipeline handoff: refuses with no review-queue file")
        queue = Path(td) / "review-queue"
        queue.mkdir()
        (queue / "DONE_P1.md").write_text("# DONE\n")
        rc, out = run("handoff", case, "--status", "done", "--skip", "urlcheck")
        check(rc == 1 and "gates.py has a FAIL" in out, "pipeline handoff: done needs gates.py to pass")
        try:
            rc, out = run("handoff", case, "--status", "done", "--skip", "reportlint")
        except SystemExit as e:
            rc, out = e.code, ""
        check(rc not in (0, None) and "status: done" not in (case / "case.yaml").read_text(),
              "pipeline handoff: only urlcheck may be skipped on the way to done")
        (queue / "NEEDS_HUMAN_P1.md").write_text("# NEEDS_HUMAN\n")
        rc, out = run("handoff", case, "--status", "needs_human")
        check(rc == 0 and "status: needs_human" in (case / "case.yaml").read_text()
              and not (case / "case.yaml").stat().st_mode & 0o222,
              "pipeline handoff: needs_human closes case.yaml via chain.py close")
        check(not (case.parent / ".active-case").exists(),
              "pipeline handoff: closing the case removes cases/.active-case")

        # Depth, supplements and the dynamic-stage gate on a roomier budget.
        case2 = cases / "P2"
        run("init", "P2", "--cases-dir", cases, "--mode", "theme", "--theme", "Does ARO ship it?",
            "--tracks", "documentation,source,sno", "--objective", "o", "--max-depth", "2")
        run("brief", case2, "source-trace")
        run("brief", case2, "jira-trace", "--after", "source-trace")
        rc, out = run("brief", case2, "doc-search", "--after", "jira-trace")
        check(rc == 1 and "exceeds max_depth 2" in out, "pipeline brief: a hop past max_depth is refused")
        n_runs = len(pl.investigation_runs(case2))
        rc, out = run("brief", case2, "jira-trace", "--after", "source-trace")
        check(rc == 0 and len(pl.investigation_runs(case2)) == n_runs,
              "pipeline brief: repeating a follow-up's own command is a free relaunch")
        (case2 / "findings" / "doc-search.md").write_text(PIPE_FINDINGS.format(stage="doc-search", cid="P2"))
        rc, out = run("brief", case2, "jira-trace", "--after", "doc-search")
        check(rc == 1 and "--supplement-of" in out and "relaunch" in out,
              "pipeline brief: the same stage from another parent must be a supplement")
        (case2 / "findings" / "doc-search.md").unlink()
        (case2 / "findings" / "source-trace.md").write_text(PIPE_FINDINGS.format(stage="source-trace", cid="P2"))
        rc, out = run("brief", case2, "source-trace", "--supplement-of", "source-trace", "--source", "rpm")
        check(rc == 0 and "findings/source-trace-rpm-supplement.md" in out and "from F20" in out,
              "pipeline brief: a supplement gets its file name and the next finding block")
        st = json.loads(run("status", case2, "--json")[1])
        check(st["budget"]["follow_up_from"] == ["source-trace"],
              "pipeline status: follow-ups are offered only from stages shallower than max_depth")
        rc, out = run("brief", case2, "lab-verify")
        check(rc == 1 and "APPROVE_P2.md" in out, "pipeline brief: lab-verify needs an approval on record")
        rc, out = run("brief", case2, "doc-search")
        check(rc == 0 and "doc-search-azure.md" in out, "pipeline brief: an ARO case gets the Azure reference")
        rc, out = run("freeze", case2, "--failed", "jira-trace")
        check(rc == 1 and "--reason" in out, "pipeline freeze: --failed needs a reason")

        # The Antigravity run_workflow template, end to end on a fake host
        # whose "subagents" write their files.
        wf = load("agy_pipeline_workflow")
        models = wf.agy_models()
        check(models.get("crash-analyze") == "pro" and models.get("doc-search") == "inherit",
              "agy workflow: models come from the rules/AGENTS.md table")
        run("init", "P3", "--cases-dir", cases, "--mode", "theme", "--theme", "q",
            "--tracks", "documentation,source", "--objective", "o")
        case3 = cases / "P3"
        calls = []

        class FakeHost(wf.LocalHost):
            def run(self, argv):
                proc = __import__("subprocess").run([str(a) for a in argv],
                                                    capture_output=True, text=True)
                return proc.returncode, proc.stdout + proc.stderr

            def invoke(self, stage, prompt, model):
                calls.append((stage, model))
                if stage == "synthesize":
                    (case3 / "results" / "synthesis.md").write_text("# Report\n")
                else:
                    (case3 / "findings" / f"{stage}.md").write_text(
                        PIPE_FINDINGS.format(stage=stage, cid="P3"))

        res = wf.run_workflow(case3, ["doc-search", "source-trace"], FakeHost(), models=models)
        check(res["handback"] and "Gaps" in res["handback"] and res["step"] == "status",
              "agy workflow: listed Gaps hand back to the Planner before freeze")
        res = wf.run_workflow(case3, ["doc-search", "source-trace"], FakeHost(), resume=True,
                              accept_gaps=True, models=models)
        check(res["step"] == "gates" and res["handback"] is None
              and [c[0] for c in calls] == ["doc-search", "source-trace", "synthesize"]
              and (case3 / "audit" / "anchor-map.tsv").is_file() and "gates:" in res["gates"],
              "agy workflow: fan-out -> status -> freeze -> synthesize -> gates")


def test_validate_progressive_disclosure():
    import contextlib, io, shutil

    val = load("validate", Path(__file__).resolve().parent)

    def run_check(fn, plugin_copy):
        orig_root = val.REPO_ROOT
        val.REPO_ROOT = plugin_copy.parent.parent
        val.errors.clear()
        try:
            with contextlib.redirect_stderr(io.StringIO()):
                fn(plugin_copy)
            return list(val.errors)
        finally:
            val.REPO_ROOT = orig_root
            val.errors.clear()

    with tempfile.TemporaryDirectory() as td:
        pdir = Path(td) / "plugins" / "janus"
        shutil.copytree(PLUGIN, pdir)

        check(not run_check(val.validate_skill_references, pdir),
              "validate_skill_references: clean repo copy passes")
        check(not run_check(val.validate_report_templates, pdir),
              "validate_report_templates: clean repo copy passes")
        check(not run_check(val.validate_okp_doc_id_sync, pdir),
              "validate_okp_doc_id_sync: clean repo copy passes")
        check(not run_check(val.validate_tool_grants, pdir),
              "validate_tool_grants: clean repo copy passes")
        jt = pdir / "agents" / "jira-trace.md"
        orig_jt = jt.read_text()
        for grant, what in [("mcp__github__issue_write", "a tool mcp-boundary denies"),
                            ("mcp__atlassian__*", "a wildcard on a write-capable server")]:
            jt.write_text(orig_jt.replace("tools: [", f"tools: [{grant}, ", 1))
            errs = run_check(val.validate_tool_grants, pdir)
            check(any(grant in e for e in errs), f"validate_tool_grants: {what} fails")
        jt.write_text(orig_jt)

        # 1. Orphan reference file is rejected
        orphan = pdir / "skills" / "janus" / "references" / "orphan-test.md"
        orphan.write_text("# orphan\n")
        errs = run_check(val.validate_skill_references, pdir)
        check(any("orphan-test.md" in e for e in errs),
              "validate_skill_references: unreferenced file fails")
        orphan.unlink()

        # 2. Broken reference from an agent prompt is rejected
        ds = pdir / "agents" / "doc-search.md"
        orig_ds = ds.read_text()
        ds.write_text(orig_ds + "\nRead `references/missing-playbook.md`.\n")
        errs = run_check(val.validate_skill_references, pdir)
        check(any("missing-playbook.md" in e for e in errs),
              "validate_skill_references: missing agent reference fails")
        ds.write_text(orig_ds)

        # 3. Misplaced Execution Metadata metric row (moved to another table) fails
        tpl = pdir / "skills" / "janus" / "references" / "report-template-artifact.md"
        orig_tpl = tpl.read_text()
        moved = orig_tpl.replace("| Gaps |", "| Other |", 1).replace(
            "## Stages Used\n", "## Stages Used\n| Gaps | 0 |\n", 1
        )
        tpl.write_text(moved)
        errs = run_check(val.validate_report_templates, pdir)
        check(any("Execution Metadata row 'gaps'" in e for e in errs),
              "validate_report_templates: metric moved outside Execution Metadata fails")
        tpl.write_text(orig_tpl)

        # 4. Duplicate okp doc_id format outside playbook-okp.md fails
        ds.write_text(orig_ds + "\nCopy: `/errata/{RHSA-YYYY:NNNNN}/`\n")
        errs = run_check(val.validate_okp_doc_id_sync, pdir)
        check(any("/errata/{RHSA-YYYY:NNNNN}/" in e for e in errs),
              "validate_okp_doc_id_sync: duplicated doc_id format outside playbook fails")
        ds.write_text(orig_ds)

    # 5. SKILL.md body size: warn above SKILL_BODY_WARN_BYTES, fail above
    #    SKILL_BODY_MAX_BYTES, silent at or below each boundary.
    with tempfile.TemporaryDirectory() as td:
        skill = Path(td) / "size-test" / "SKILL.md"
        skill.parent.mkdir()
        head = "---\nname: size-test\ndescription: body-size boundary self-test skill\n---\n"
        warn_at, max_at = val.SKILL_BODY_WARN_BYTES, val.SKILL_BODY_MAX_BYTES
        orig_root = val.REPO_ROOT
        val.REPO_ROOT = Path(td)
        try:
            for size, want_warn, want_err in [
                (warn_at, False, False), (warn_at + 1, True, False),
                (max_at, True, False), (max_at + 1, False, True),
            ]:
                skill.write_text(head + "x" * size)
                val.errors.clear()
                buf = io.StringIO()
                with contextlib.redirect_stderr(buf):
                    val.validate_named_md(skill, "skill")
                got_warn = "WARN:" in buf.getvalue() and f"body is {size} bytes" in buf.getvalue()
                got_err = any(f"body is {size} bytes" in e for e in val.errors)
                check(got_warn == want_warn and got_err == want_err,
                      f"validate_named_md: a {size}-byte SKILL.md body "
                      f"{'fails' if want_err else 'warns' if want_warn else 'is silent'}")
        finally:
            val.REPO_ROOT = orig_root
            val.errors.clear()


def test_obsidian_export():
    """obsidian_export.py: a vault copy of the case whose evidence links Obsidian can resolve."""
    ox = load("obsidian_export")
    with tempfile.TemporaryDirectory() as td:
        case, vault = Path(td) / "cases" / "c1", Path(td) / "vault"
        for d in ("findings", "results", "audit", "artifacts"):
            (case / d).mkdir(parents=True)
        vault.mkdir()
        (case / "case.yaml").write_text("id: c1\nmode: artifact\nstatus: done\nreport_language: en\n")
        (case / "audit" / "source-001-x.md").write_text("line\n" * 20)
        (case / "artifacts" / "vmcore").write_text("x")
        (case / "findings" / "doc-search.md").write_text(
            "---\nstage: doc-search\nmodel: m\n---\n\n# doc-search\n\n## Findings\n\n"
            "### F1: Fix in 4.18.41: kernel #3 (see KCS)\n- **Ref**: [cap](../audit/source-001-x.md#L2-L4)\n")
        (case / "results" / "synthesis.md").write_text(
            "# Investigation Report — c1\n\n| Field | Value |\n|---|---|\n| Date | 2026-01-02 |\n"
            "| Question | Why [x](https://e.x)? |\n\n## Execution Metadata\n| Metric | Value |\n|---|---|\n"
            "| Total findings | HIGH: 1, MEDIUM: 0, LOW: 0 |\n| Evidence basis | VERIFIED: 1, REASONED: 0, ASSUMED: 0 |\n"
            "| Review rounds | 2 |\n| Gaps | no lab |\n\n## Executive Summary\nIt is the kernel.\n\n"
            "## Hypotheses\n\n### H1: Kernel bug (Confidence: HIGH)\n**Evidence:**\n"
            "- [docs] [F1](../findings/doc-search.md#f1-fix-in-41841-kernel-3-see-kcs) — shows it\n\n"
            "> exact words\n> — [F1](../findings/doc-search.md#f1-fix-in-41841-kernel-3-see-kcs)\n\n"
            "### H2: Config (Confidence: LOW — RULED-OUT)\n\n"
            "### H0: Driver (Confidence: HIGH) — REFUTED\n\n"
            "````\n```\n[ignored](../findings/nope.md#x)\n> not a quote\n````\n[core](../artifacts/vmcore) [gone](../findings/doc-search.md#nope)\n")
        out, copied, warns = ox.export(case, vault)
        text = out.read_text()
        check(out == vault / "janus" / "c1" / "c1.md", "obsidian_export: report lands at <vault>/janus/<id>/<id>.md")
        check(text.startswith("---\njanus_case: \"c1\"\n") and 'question: "Why x?"' in text
              and "findings_high: 1\n" in text and "basis_verified: 1\n" in text and "review_rounds: 2\n" in text
              and 'top_hypothesis: "H1: Kernel bug"' in text and 'top_confidence: "HIGH"' in text
              and '  - "janus/artifact"' in text,
              "obsidian_export: Properties come from the report tables, case.yaml and the live top hypothesis")
        check("(findings/doc-search.md#F1%20Fix%20in%204.18.41%20kernel%203%20%28see%20KCS%29)" in text,
              "obsidian_export: a GitHub slug becomes the heading text in Obsidian's link-safe, encoded form")
        check("> [!success] Confidence: HIGH\n\n**Evidence:**" in text
              and "> [!failure] Confidence: LOW — RULED-OUT" in text
              and "> [!failure] Confidence: HIGH — REFUTED" in text,
              "obsidian_export: hypothesis confidence callouts, blank line so the next paragraph stays outside")
        check("> [!summary]\n> It is the kernel." in text and "> [!warning] Gaps\n> no lab" in text
              and "> [!quote] Quote — F1\n> exact words" in text,
              "obsidian_export: summary, gaps and verbatim-quote callouts")
        check("[ignored](../findings/nope.md#x)" in text and "[!quote] Quote\n> not a quote" not in text,
              "obsidian_export: links and quotes inside a fence are untouched, even past a shorter inner fence")
        check("[core](file://" in text and not (vault / "janus" / "c1" / "artifacts").exists(),
              "obsidian_export: artifacts are never copied into the vault; the link points at the case copy")
        check("[gone](findings/doc-search.md)" in text and any("#nope" in w for w in warns),
              "obsidian_export: an unknown fragment is dropped with a warning, the file link kept")
        f1 = (vault / "janus" / "c1" / "findings" / "doc-search.md").read_text()
        check('janus_report: "[[c1]]"' in f1 and "  - janus/finding" in f1 and f1.startswith("---\nstage: doc-search"),
              "obsidian_export: findings keep their frontmatter and gain tags + a report backlink")
        check("[cap](../audit/source-001-x.md) (L2–L4)" in f1
              and (vault / "janus" / "c1" / "audit" / "source-001-x.md").is_file(),
              "obsidian_export: a cited capture is copied; its line range moves into the link text")
        check((case / "results" / "synthesis.md").read_text().count("[!") == 0,
              "obsidian_export: the gated report is never modified")
        hyps = ox.hypotheses(["### H1: Driver (Confidence: HIGH — REFUTED)", "### H2: Fw (Confidence: MEDIUM)"])
        check([h["ruled_out"] for h in hyps] == [True, False] and hyps[0]["title"] == "Driver",
              "obsidian_export: REFUTED counts as rejected, so it is never the top hypothesis")
        cwd = os.getcwd()
        try:
            os.chdir(td)  # td has a `vault/` directory: a bare name must not resolve to it
            try:
                ox.resolve_vault("vault")
                bare_ok = False
            except SystemExit:
                bare_ok = True
            check(bare_ok and ox.resolve_vault("./vault") == vault.resolve(),
                  "obsidian_export: a bare --vault is a registered name, never a same-named cwd directory")
        finally:
            os.chdir(cwd)


def test_md2pdf_staging():
    """md2pdf staging.py: which images are staged next to the note, and what is never touched."""
    import shutil
    import socket
    import time
    op = load("staging", PLUGIN / "skills/md2pdf/scripts")
    with tempfile.TemporaryDirectory() as td:
        src, outside = Path(td) / "doc", Path(td) / "outside"
        src.mkdir()
        outside.mkdir()
        for name in ("p.png", "plot(1).png"):
            (src / name).write_bytes(b"\x89PNG")
        (outside / "secret.png").write_bytes(b"\x89PNG")

        def staged(text):
            dst = Path(tempfile.mkdtemp(dir=td))
            warns = []
            return op.stage_images(text, str(src), str(dst), str(src), warns), warns

        cases = {
            "plain image": ("![x](p.png)\n", True),
            "balanced parens": ("![x](plot(1).png)\n", True),
            "wiki embed": ("![[p.png|100]]\n", True),
            "escaped": ("\\![x](p.png)\n", False),
            "code span across lines": ("`a\n![x](p.png)` b\n", False),
            "fence closed only by a fence as long": ("````\n```\n![x](p.png)\n````\n", False),
            "top-level indented code": ("para\n\n    ![x](p.png)\n", False),
            "list continuation is prose": ("- item\n\n    ![x](p.png)\n", True),
            "indented code inside a list item": ("- Example:\n\n      ![x](p.png)\n", False),
            "fence inside a list item": ("- a\n\n  ```\n  ![x](p.png)\n  ```\n", False),
            "nested list code": ("- a\n  - b\n\n        ![x](p.png)\n", False),
            "paragraph after the list": ("- a\n\npara ![x](p.png)\n", True),
        }
        wrong = [k for k, (t, want) in cases.items() if ("assets/" in staged(t)[0]) != want]
        check(not wrong, f"md2pdf staging: images rewritten only outside code ({wrong or 'all cases'})")
        text, warns = staged("![s](../outside/secret.png)\n")
        check("assets/" not in text and any("asset-root" in w for w in warns),
              "md2pdf staging: an image outside --asset-root is not copied")

        (src / "d").mkdir()
        os.symlink(str(outside), str(src / "evil"))
        os.symlink(str(outside / "secret.png"), str(src / "d" / "h.png"))
        blocked = []
        for rel in ("evil/secret.png", "d/h.png"):
            try:
                os.close(op.open_under(str(src), rel))
            except OSError:
                blocked.append(rel)
        check(len(blocked) == 2, "md2pdf staging: open_under follows no symlink in any path component")

        blk = "".join("x" + "`" * i + " y " for i in range(1, 801))
        t0 = time.time()
        op.code_spans(blk)
        check(time.time() - t0 < 0.5, "md2pdf staging: unmatched backtick runs are paired in linear time")



def test_ope_pdf():
    """md2pdf ope_pdf.py: ope discovery, macOS loader path, staging, exit codes (fake ope, offline)."""
    op = load("ope_pdf", PLUGIN / "skills/md2pdf/scripts")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        venv = td / "venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").write_text("#!/bin/sh\n")
        (venv / "python").chmod(0o755)
        tramp = venv / "ope"
        q3 = "'" * 3
        tramp.write_text("#!/bin/sh\n" + q3 + "exec' \"$(dirname -- \"$(realpath -- \"$0\")\")\"/'python' \"$0\" \"$@\"\n' " + q3 + "\n")
        cmd = op.ope_command(which=lambda _: str(tramp))
        check(cmd[:2] == [str((venv / "python").resolve()), "-c"],
              "ope_pdf: the sh trampoline is bypassed for ope's own Python (SIP strips DYLD_* from /bin/sh)")
        abs_py = td / "deep venv" / "bin" / "python"
        abs_py.parent.mkdir(parents=True)
        abs_py.write_text("#!/bin/sh\n")
        abs_py.chmod(0o755)
        pipt = td / "ope-pip"
        pipt.write_text("#!/bin/sh\n" + q3 + f"exec' \"{abs_py}\" \"$0\" \"$@\"\n' " + q3 + "\n")
        check(op.ope_command(which=lambda _: str(pipt))[:2] == [str(abs_py), "-c"],
              "ope_pdf: pip/distlib's quoted absolute-path trampoline is bypassed too")
        envsh = td / "ope-env"
        envsh.write_text("#!/usr/bin/env python3\n")
        check(op.ope_command(which=lambda _: str(envsh)) == [str(envsh)],
              "ope_pdf: an env-shebang launcher is run as is")
        try:
            op.ope_command(which=lambda _: None)
            missing = False
        except op.Unavailable:
            missing = True
        check(missing, "ope_pdf: no ope on PATH is 'unavailable'")
        env = op.ope_env({"DYLD_FALLBACK_LIBRARY_PATH": "/x"}, "darwin", lambda d: d == "/opt/homebrew/lib")
        check(env["DYLD_FALLBACK_LIBRARY_PATH"] == "/x:/opt/homebrew/lib"
              and "DYLD_FALLBACK_LIBRARY_PATH" not in op.ope_env({}, "linux"),
              "ope_pdf: Homebrew lib dirs join DYLD_FALLBACK_LIBRARY_PATH on macOS only")
        fresh = op.ope_env({}, "darwin", lambda d: d == "/opt/homebrew/lib")["DYLD_FALLBACK_LIBRARY_PATH"].split(":")
        check(fresh[0] == "/opt/homebrew/lib" and fresh[-2:] == ["/lib", "/usr/lib"],
              "ope_pdf: an unset DYLD_FALLBACK_LIBRARY_PATH keeps dyld's defaults after the Homebrew dirs")
        title, body = op.split_title("---\na: 1\n---\n# Report — c1\n\n## S\n```\n# not\n```\n")
        check(title == "Report — c1" and body == "---\na: 1\n---\n## S\n```\n# not\n```\n",
              "ope_pdf: a single H1 (outside code, after frontmatter) becomes the title")
        check(op.split_title("# A\n# B\n")[0] is None, "ope_pdf: two H1s stay in the body")
        later = "Intro\n\n## A\n\n# Appendix\n"
        check(op.split_title(later) == (None, later), "ope_pdf: an H1 below other text stays a section heading")

        # Full run against a fake `ope` that records its arguments and writes a PDF.
        bindir = td / "bin"
        bindir.mkdir()
        log = td / "args.txt"
        fake = bindir / "ope"
        fake.write_text(
            "#!/bin/sh\n"
            f"echo \"$@\" >> '{log}'\n"
            "[ \"$1\" = version ] && { echo 'obsidian-pdf-exporter 0.0'; exit 0; }\n"
            "root=$2; out=$4\n"
            f"cp \"$root\"/*.md '{td}/staged.md'; ls \"$root\"/assets > '{td}/assets.txt' 2>/dev/null\n"
            "echo '  23 links to 3 targets outside the PDF kept as text'\n"
            "printf '%%PDF-1.7 fake' > \"$out\"\n")
        fake.chmod(0o755)
        doc = td / "doc"
        doc.mkdir()
        (doc / "p.png").write_bytes(b"\x89PNG")
        (doc / "r.md").write_text("# My report\n\n![p](p.png)\n\n    ![code](p.png)\n")
        out = td / "out" / "r.pdf"
        old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{bindir}{os.pathsep}{old_path}"
        try:
            rc = op.main([str(doc / "r.md"), str(out), "--no-toc"])
        finally:
            os.environ["PATH"] = old_path
        args = log.read_text().splitlines()[-1]
        staged = (td / "staged.md").read_text()
        check(rc == 0 and out.read_bytes().startswith(b"%PDF") and not list(out.parent.glob(".*.tmp.pdf")),
              "ope_pdf: the run-unique temp PDF is moved onto OUTPUT")
        check("--title My report" in args and "--no-toc" in args and staged.startswith("![p](<assets/001-p.png>)")
              and "    ![code](p.png)" in staged and (td / "assets.txt").read_text().strip() == "001-p.png",
              "ope_pdf: the note is staged as the folder's root note, H1 → --title, images via stage_images")
        os.environ["PATH"] = f"{bindir}{os.pathsep}{old_path}"
        try:
            op.main([str(doc / "r.md"), str(td / "t.pdf"), "--title", "Customer copy"])
        finally:
            os.environ["PATH"] = old_path
        check("--title Customer copy" in log.read_text().splitlines()[-1]
              and (td / "staged.md").read_text().startswith("# My report"),
              "ope_pdf: an explicit --title leaves the document's own H1 in the body")
        os.environ["PATH"] = str(td / "nowhere")
        try:
            rc3 = op.main([str(doc / "r.md"), str(td / "x.pdf")])
        finally:
            os.environ["PATH"] = old_path
        check(rc3 == op.UNAVAILABLE == 3, "ope_pdf: exit 3 when ope is missing, so md2pdf auto falls back to pandoc")


def main():
    test_chain()
    test_lock()
    test_close()
    test_evidence_shell_hook()
    test_mcp_boundary_hook()
    test_approvalcheck()
    test_hook_error_log()
    test_findings_truncation_hook()
    test_evidence_drift_hook()
    test_retire()
    test_quotecheck()
    test_outline()
    test_source_capture_hook()
    test_urlcheck()
    test_versioncheck()
    test_linkcheck()
    test_caselint()
    test_reportlint()
    test_sendback()
    test_anchors()
    test_prosecheck()
    test_gates()
    test_findings()
    test_gslides()
    test_jpfont()
    test_pipeline()
    test_obsidian_export()
    test_md2pdf_staging()
    test_ope_pdf()
    test_validate_progressive_disclosure()
    if failures:
        print(f"{len(failures)} self-test(s) failed")
        return 1
    print("all self-tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
