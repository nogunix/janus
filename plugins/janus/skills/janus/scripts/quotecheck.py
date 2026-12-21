#!/usr/bin/env python3
"""Verbatim-quote fidelity check for the report (backs gate C2/quote).

The telephone-game failure: the findings survive intact on disk while
the fact mutates as synthesize copies it into the report — "reproduced"
softens into "may reproduce", a version number drifts. A hash ledger
cannot see that (the report is a legitimately new file), so the
report's load-bearing facts are quoted verbatim and checked
mechanically against the findings they cite.

Contract (synthesize writes it, this script checks it): a quote is a
markdown blockquote whose last line attributes a case-relative
evidence file —

    > VM live migration fails on OCP 4.18.41 with SIGSEGV in qemu-kvm
    > — findings/crash-analyze.md

The attribution may also be a markdown link, so a reader can click
through to the evidence (see linkcheck.py):

    > VM live migration fails on OCP 4.18.41 with SIGSEGV in qemu-kvm
    > — [F3](../findings/crash-analyze.md#f3-vm-live-migration-fails)

Both forms are accepted. In the linked form the *target* identifies the
source file — the link text is free-form ("F3", a stage name, anything)
and any `#fragment` is dropped, since it selects a place within the file
rather than a different source.

Whitespace-normalized, the quoted text must appear verbatim in the
cited file. A mismatch is a mutated fact; an attribution to a missing
file is a fabricated citation; both FAIL (exit 1) → send back under
C2/quote-mismatch. A report with no attributed quotes gets a warning,
not a FAIL (that residue is the lead's C2/quote-absent judgment call).

Findings mode — the first hop. A finding may quote its primary source
the same way, attributing a capture hooks/source-capture.py wrote
(`audit/source-<NNN>-<server>-<tool>.md`), optionally narrowed to a line
range:

    > The cluster-version operator blocks the update until an
    > administrator acknowledges the removed APIs.
    > — audit/source-004-okp-mcp-get_document.md#L120-L134

A `#L<a>-L<b>` (or `#L<a>`) fragment is not dropped: the quote must
appear inside those lines, and a quote found only elsewhere in the file
FAILs with the line it was found at — the citation points a reviewer at
the wrong place. HTML entities are decoded on both sides for captures
(okp returns `&amp;`-encoded text that a stage rightly quotes decoded).
Quotes are optional in findings, so a findings file without any is
silent. Run it on one file or on every file in `findings/`:

    python3 quotecheck.py cases/<id>/findings/doc-search.md
    python3 quotecheck.py cases/<id>          # all findings files

`pipeline.py freeze` runs the case form and refuses to freeze on a FAIL
(message the stage to fix its quote; the findings are not locked yet).

Usage: python3 quotecheck.py cases/<id>/results/synthesis.md
       python3 quotecheck.py cases/<id>/findings/<stage>.md | cases/<id>
Stdlib-only, offline, like chain.py.
"""

import html
import re
import sys
from pathlib import Path

LINE_RANGE = re.compile(r"^L(\d+)(?:-L?(\d+))?$")

ATTRIBUTION = re.compile(
    r"^>\s*[—–-]{1,2}\s*"
    r"(?:"
    r"\[[^\]]*\]\(\s*(?P<link>[^)\s]+?)\s*\)"  # > — [F3](../findings/x.md#f3)
    r"|`?\(?(?P<plain>(?:findings|audit)/[^\s)`]+?)\)?`?"  # > — findings/x.md
    r")\s*$"
)


def _normalize(text):
    return " ".join(text.split())


def _is_capture(src):
    return src.startswith("audit/source-")


QUOTE_MARKER = re.compile(r"(?m)^[ \t]*(?:>[ \t]?)+")


def _comparable(text, src):
    if _is_capture(src):
        text = html.unescape(text)
    elif src.startswith("findings/"):
        # A finding may itself quote its source as a blockquote. Its line
        # breaks — and so its `>` markers — are not part of the quoted
        # text, and synthesize may reflow it into the report.
        text = QUOTE_MARKER.sub("", text)
    return _normalize(text)


def file_lines(text):
    """Lines as `Read` numbers them: split on `\\n` only (a trailing `\\r`
    dropped), so U+2028 or a form feed inside a line never shifts a
    `#L<n>` citation. outline.py, quotecheck.py and linkcheck.py share
    this rule; keep the three copies identical."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [l[:-1] if l.endswith("\r") else l for l in lines]


def line_range(raw):
    """(start, end) for a `#L<a>[-L<b>]` fragment, else None."""
    _, _, fragment = raw.partition("#")
    m = LINE_RANGE.match(fragment.strip())
    if not m:
        return None
    start = int(m.group(1))
    return start, int(m.group(2) or start)


def case_dir_of(path):
    return path.parent.parent if path.parent.name in ("results", "findings") else path.parent


def source_path(raw, report_path, case_dir):
    """Resolve an attribution target to a case-relative evidence path.

    Accepts both the case-relative plain form (`findings/x.md`) and a
    link target relative to the report (`../findings/x.md#anchor`). Any
    fragment is dropped — it selects a place *within* the file, not a
    different source. Returns None for a target that escapes the case
    directory or does not name evidence."""
    raw = raw.split("#", 1)[0].strip()
    if not raw:
        return None
    if raw.startswith(("findings/", "audit/")):
        candidate = case_dir / raw
    else:
        candidate = report_path.parent / raw
    try:
        rel = candidate.resolve().relative_to(case_dir.resolve())
    except ValueError:
        return None  # points outside the case — never valid evidence
    return rel.as_posix() if rel.parts and rel.parts[0] in ("findings", "audit") else None


def extract_quotes(text):
    """Returns (src, quoted_text, line_no) per attributed blockquote."""
    quotes = []
    block, start = [], 0
    for i, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(">"):
            if not block:
                start = i
            block.append(line.lstrip())
            continue
        if block:
            quotes.extend(_from_block(block, start))
            block = []
    if block:
        quotes.extend(_from_block(block, start))
    return quotes


def _from_block(block, start):
    m = ATTRIBUTION.match(block[-1])
    if not m:
        return []  # a plain blockquote, not an evidence quote
    body = _normalize(" ".join(line.lstrip(">").strip() for line in block[:-1]))
    return [(m.group("link") or m.group("plain"), body, start)]


def run(report_path, findings_mode=False):
    """Returns (problems, warnings, ok_count)."""
    report_path = Path(report_path).resolve()
    case_dir = case_dir_of(report_path)
    problems, warnings, ok = [], [], 0
    quotes = extract_quotes(report_path.read_text(encoding="utf-8"))
    if not quotes:
        if not findings_mode:
            warnings.append(
                "no attributed quotes found — evidence-backed claims should "
                "quote their finding verbatim (> …\\n> — findings/<stage>.md)"
            )
        return problems, warnings, ok
    sources = {}
    for raw, body, line_no in quotes:
        where = f"{report_path.name}:{line_no}"
        src = source_path(raw, report_path, case_dir)
        if src is None:
            problems.append(
                f"{where}: attribution does not point at case evidence: {raw}"
            )
            continue
        if not body:
            problems.append(f"{where}: empty quote attributed to {src}")
            continue
        if src not in sources:
            src_path = case_dir / src
            sources[src] = (
                file_lines(src_path.read_text(encoding="utf-8"))
                if src_path.is_file()
                else None
            )
        lines = sources[src]
        if lines is None:
            problems.append(f"{where}: attributed file does not exist: {src}")
            continue
        quoted = _comparable(body, src)
        rng = line_range(raw)
        if rng is not None:
            start, end = rng
            if start < 1 or end < start or end > len(lines):
                problems.append(
                    f"{where}: cited range L{start}-L{end} is outside {src} "
                    f"({len(lines)} lines)"
                )
                continue
            if quoted in _comparable("\n".join(lines[start - 1:end]), src):
                ok += 1
                continue
            hit = _locate(lines, quoted, src)
            if hit:
                problems.append(
                    f"{where}: quote is in {src} but not inside the cited "
                    f"L{start}-L{end} (found from L{hit}) — fix the range"
                )
                continue
        elif quoted in _comparable("\n".join(lines), src):
            ok += 1
            continue
        problems.append(
            f'{where}: quote not found verbatim in {src}: "{body[:80]}…"'
            if len(body) > 80
            else f'{where}: quote not found verbatim in {src}: "{body}"'
        )
    return problems, warnings, ok


def _locate(lines, quoted, src, span=400):
    """First line a whitespace-normalized quote starts on, or None.

    Scans windows of `span` lines; the start is the last window start
    that still contains the quote. Linear in the file, so a miss on a
    large capture stays cheap."""
    found = None
    for i in range(1, len(lines) + 1):
        window = _comparable("\n".join(lines[i - 1:i - 1 + span]), src)
        if quoted in window:
            found = i
        elif found is not None:
            return found
    return found


def findings_targets(target):
    target = Path(target)
    if target.is_dir():
        return sorted((target / "findings").glob("*.md"))
    return [target]


def main(argv):
    if len(argv) != 2:
        print("usage: quotecheck.py cases/<id>/results/synthesis.md "
              "| cases/<id>/findings/<stage>.md | cases/<id>")
        return 2
    target = Path(argv[1])
    if not target.exists():
        print(f"error: no such file: {target}")
        return 2
    findings_mode = target.is_dir() or target.resolve().parent.name == "findings"
    files = findings_targets(target) if findings_mode else [target]
    problems, warnings, ok = [], [], 0
    for f in files:
        p, w, o = run(f, findings_mode)
        problems += p
        warnings += w
        ok += o
    for w in warnings:
        print(f"warning: {w}")
    for p in problems:
        print(f"FAIL: {p}")
    what = "their cited sources" if findings_mode else "their cited findings"
    if problems:
        print(
            f"{len(problems)} quote(s) diverge from the sources they cite — "
            + ("message the stage to fix its findings file"
               if findings_mode else "send back to synthesize under C2/quote-mismatch")
        )
        return 1
    if ok:
        print(f"OK: {ok}/{ok} quotes verbatim in {what}")
    elif findings_mode:
        print("OK: no source quotes in the findings checked")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
