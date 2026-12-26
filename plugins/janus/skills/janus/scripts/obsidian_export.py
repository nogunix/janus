#!/usr/bin/env python3
"""Export a finished case as Obsidian notes: report, findings and cited sources.

    obsidian_export.py cases/<id> --vault NAME|PATH [--folder janus] [--pdf [--pdf-engine E]]

The gated report (results/synthesis.md) is never modified; this writes a
derived copy into the vault at <vault>/<folder>/<case-id>/:

    <case-id>.md        the report, with
                          - Properties (YAML frontmatter) from the report's
                            header and Execution Metadata tables and case.yaml
                          - callouts: Executive Summary, per-hypothesis
                            confidence, verbatim quotes, Gaps
                          - evidence links rewritten so Obsidian resolves them
    findings/<stage>.md every findings file (Properties gain tags + report link)
    audit/<file>        each case file a report/finding links to

Links: the report cites GitHub-style slugs (`#f1-the-official-…`), which
Obsidian cannot resolve. Obsidian matches a link fragment against the
heading *text* after normalising both sides, so each slug is mapped back
to its heading and rewritten as that text (Obsidian's stripHeadingForLink
form, percent-encoded). `#L<a>-L<b>` line ranges have no Obsidian
equivalent: the link keeps its file and the range moves into the text.

--pdf also renders <case-id>.pdf beside the note through the md2pdf skill
(default engine `auto`: ope, the headless Obsidian-syntax renderer, when
installed, else pandoc + WeasyPrint; `--pdf-engine obsidian` uses the
running Obsidian app instead).

Deterministic, stdlib only, offline (no Obsidian app needed).
Exit 0 on success, 1 on a usage/input error.
"""
import argparse
import datetime
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


linkcheck = _load("linkcheck")

LINK_RE = re.compile(r"(?<!!)\[(?P<text>[^\]\n]*)\]\((?P<target>[^)\s]+)\)")
EXTERNAL_RE = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
LINE_FRAG_RE = re.compile(r"^L(\d+)(?:-L(\d+))?$")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
HEADING_RE = re.compile(r"^(#{1,6})\s+(?P<title>.+?)\s*#*\s*$")
HYP_RE = re.compile(r"^(#{2,4})\s+(?P<id>H\d+[a-z]?)\s*[:.\-—]\s*(?P<title>.*)$")
CONF_RE = re.compile(r"\(\s*Confidence\s*[:：]?\s*(?P<level>HIGH|MEDIUM|LOW)(?P<rest>[^)]*)\)", re.I)
ROW_RE = re.compile(r"^\s*\|(.*)\|\s*$")
SEP_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
TALLY_RE = re.compile(r"\b([A-Z]+)\s*:\s*(\d+)")
# Obsidian's stripHeadingForLink: characters a link subpath cannot carry.
LINK_UNSAFE_RE = re.compile(r"([:#|^\\\r\n]|%%|\[\[|\]\])")
# synthesize ranks rejected hypotheses "as REFUTED/RULED-OUT", in or out of
# the (Confidence: …) group.
REJECTED_RE = re.compile(r"\b(REFUTED|RULED[- ]OUT)\b", re.I)
REJECTED_TAIL_RE = re.compile(r"\s*[—–-]*\s*\b(REFUTED|RULED[- ]OUT)\b\s*$", re.I)
CALLOUT_FOR = {"HIGH": "success", "MEDIUM": "warning", "LOW": "question"}
COPY_MAX_BYTES = 5 * 1024 * 1024
SKIP_DIRS = {"artifacts"}  # vmcores, coredumps: never copied into a vault


def step_fence(line, fence):
    """(new fence, line is code) — a fence closes only on the same character,
    at least as long, with nothing after it (so ```` is not closed by ```)."""
    m = FENCE_RE.match(line)
    if fence is None:
        return (m.group(1), True) if m else (None, False)
    if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
            and not line.strip().lstrip(fence[0]):
        return None, True
    return fence, True


# --- tables / parsing -------------------------------------------------------

def strip_md(s):
    s = LINK_RE.sub(lambda m: m.group("text"), s)
    return re.sub(r"\*\*|__", "", s).strip()


def table_after(lines, heading_pred):
    """First 2-column table below the heading matching heading_pred: {key: value}."""
    start = None
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if m and heading_pred(len(m.group(1)), m.group("title")):
            start = i + 1
            break
    if start is None:
        return {}
    rows, seen_table = {}, False
    for line in lines[start:]:
        if HEADING_RE.match(line):
            break
        if not ROW_RE.match(line):
            if seen_table:
                break
            continue
        seen_table = True
        if SEP_RE.match(line):
            continue
        cells = [c.strip() for c in ROW_RE.match(line).group(1).split("|")]
        if len(cells) >= 2:
            rows[cells[0]] = cells[1]
    rows.pop("Field", None)
    rows.pop("Metric", None)
    return rows


def read_case_yaml(case):
    """The few flat scalars needed; caselint owns real validation."""
    out = {}
    p = case / "case.yaml"
    if not p.is_file():
        return out
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^(id|mode|status|report_language|received_at):\s*(.+?)\s*$", line)
        if m:
            out[m.group(1)] = m.group(2).strip("'\"")
    return out


def hypotheses(lines):
    out = []
    for line in lines:
        m = HYP_RE.match(line)
        if not m:
            continue
        c = CONF_RE.search(m.group("title"))
        out.append({
            "id": m.group("id"),
            "title": REJECTED_TAIL_RE.sub("", CONF_RE.sub("", m.group("title"))).strip(),
            "confidence": c.group("level").upper() if c else None,
            "ruled_out": bool(REJECTED_RE.search(m.group("title"))),
        })
    return out


def yaml_value(v):
    if isinstance(v, bool) or isinstance(v, int):
        return json.dumps(v)
    if isinstance(v, list):
        return "[]" if not v else "\n" + "".join(f"  - {json.dumps(x, ensure_ascii=False)}\n" for x in v).rstrip("\n")
    return json.dumps(v, ensure_ascii=False)  # a JSON string is a YAML scalar


def properties(case, lines, stages):
    cy = read_case_yaml(case)
    head = table_after(lines, lambda lvl, t: lvl == 1)
    meta = table_after(lines, lambda lvl, t: t.strip() == "Execution Metadata")
    hyps = hypotheses(lines)
    live = [h for h in hyps if not h["ruled_out"]]
    props = {"janus_case": cy.get("id") or case.name}
    for key, field in (("date", "Date"), ("classification", "Classification"),
                       ("question", "Question"), ("platform", "Platform")):
        if head.get(field):
            props[key] = strip_md(head[field])
    for key in ("mode", "status", "report_language"):
        if cy.get(key):
            props[key] = cy[key]
    if live:
        props["top_hypothesis"] = f'{live[0]["id"]}: {strip_md(live[0]["title"])}'
        if live[0]["confidence"]:
            props["top_confidence"] = live[0]["confidence"]
    props["hypotheses"] = len(hyps)
    for field, prefix in (("Total findings", "findings"), ("Evidence basis", "basis")):
        for k, n in TALLY_RE.findall(meta.get(field, "")):
            props[f"{prefix}_{k.lower()}"] = int(n)
    rr = re.match(r"\s*(\d+)", meta.get("Review rounds", ""))
    if rr:
        props["review_rounds"] = int(rr.group(1))
    props["stages"] = stages
    props["source"] = str(case.resolve())
    props["exported"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    props["tags"] = ["janus", f'janus/{cy.get("mode", "case")}']
    return props, meta, hyps


# --- links ------------------------------------------------------------------

def obsidian_fragment(heading):
    return urllib.parse.quote(re.sub(r"\s+", " ", LINK_UNSAFE_RE.sub(" ", heading)).strip(), safe="")


def heading_map(path, cache):
    """GitHub slug -> heading text for one file (with -1/-2 duplicate suffixes)."""
    if path not in cache:
        m, seen = {}, {}
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in linkcheck.strip_code(text).splitlines():
            h = HEADING_RE.match(line)
            if not h:
                continue
            base = linkcheck.slug(h.group("title"))
            if not base:
                continue
            n = seen.get(base, 0)
            seen[base] = n + 1
            m.setdefault(base if n == 0 else f"{base}-{n}", h.group("title"))
        cache[path] = m
    return cache[path]


class Exporter:
    def __init__(self, case, dest):
        self.case = case.resolve()
        self.dest = dest
        self.headings = {}
        self.queue = []      # case files still to copy
        self.done = set()
        self.warnings = []

    def map_path(self, src):
        """Where a case file lands in the export (report sits at the root)."""
        return self.dest / src.relative_to(self.case)

    def rewrite_links(self, text, src, out_path):
        """Rewrite case-relative links in `text` (read from src, written to out_path)."""
        def sub(m):
            target, label = m.group("target"), m.group("text")
            if EXTERNAL_RE.match(target) or target.startswith("#"):
                return m.group(0)
            path_part, _, frag = target.partition("#")
            tgt = (src.parent / urllib.parse.unquote(path_part)).resolve()
            try:
                rel = tgt.relative_to(self.case)
            except ValueError:
                self.warnings.append(f"{src.name}: link outside the case left as is: {target}")
                return m.group(0)
            if not tgt.is_file() or rel.parts[0] in SKIP_DIRS or tgt.stat().st_size > COPY_MAX_BYTES:
                self.warnings.append(f"{src.name}: not exported, link points at the case copy: {target}")
                return f"[{label}]({tgt.as_uri()})"
            self.enqueue(tgt)
            new = Path(os.path.relpath(self.map_path(tgt), out_path.parent)).as_posix()
            new = urllib.parse.quote(new)
            suffix = ""
            lm = LINE_FRAG_RE.match(frag)
            if lm:
                suffix = f" (L{lm.group(1)}" + (f"–L{lm.group(2)}" if lm.group(2) else "") + ")"
            elif frag:
                heading = heading_map(tgt, self.headings).get(frag) if tgt.suffix == ".md" else None
                if heading:
                    new += "#" + obsidian_fragment(heading)
                else:
                    self.warnings.append(f"{src.name}: no heading for #{frag} in {rel.as_posix()}; fragment dropped")
            return f"[{label}]({new}){suffix}"

        out, fence = [], None
        for line in text.split("\n"):
            fence, code = step_fence(line, fence)
            out.append(line if code else LINK_RE.sub(sub, line))
        return "\n".join(out)

    def enqueue(self, path):
        if path not in self.done and path not in self.queue:
            self.queue.append(path)

    def drain(self, report_name):
        while self.queue:
            src = self.queue.pop(0)
            self.done.add(src)
            out = self.map_path(src)
            out.parent.mkdir(parents=True, exist_ok=True)
            if src.suffix != ".md":
                shutil.copy2(src, out)
                continue
            text = src.read_text(encoding="utf-8", errors="replace")
            if src.parent.name == "findings":
                text = tag_finding(text, report_name)
            out.write_text(self.rewrite_links(text, src, out), encoding="utf-8")


def tag_finding(text, report_name):
    """Add tags + a report backlink to a findings file's frontmatter."""
    extra = f'janus_report: "[[{report_name}]]"\n'
    if not text.startswith("---\n"):
        return f"---\n{extra}tags:\n  - janus/finding\n---\n\n" + text
    end = text.find("\n---", 4)
    if end < 0:
        return text
    fm = text[4:end + 1]
    if not re.search(r"^tags:", fm, re.M):
        extra += "tags:\n  - janus/finding\n"
    return "---\n" + fm + extra + text[end + 1:]


# --- callouts ---------------------------------------------------------------

def quote_block(lines):
    return [(">" + (" " + l if l.strip() else "")) for l in lines]


def add_callouts(lines, meta):
    out, i, fence = [], 0, None
    while i < len(lines):
        line = lines[i]
        fence, code = step_fence(line, fence)
        if code:
            out.append(line)
            i += 1
            continue
        h = HEADING_RE.match(line)
        if h and len(h.group(1)) == 2 and h.group("title").strip() == "Executive Summary":
            out.append(line)
            j = i + 1
            while j < len(lines) and not HEADING_RE.match(lines[j]):
                j += 1
            body = lines[i + 1:j]
            while body and not body[0].strip():
                body.pop(0)
            while body and not body[-1].strip():
                body.pop()
            out += ["", "> [!summary]"] + quote_block(body) + [""]
            i = j
            continue
        if h and len(h.group(1)) == 2 and h.group("title").strip() == "Execution Metadata":
            out.append(line)
            j = i + 1
            while j < len(lines) and not HEADING_RE.match(lines[j]):
                out.append(lines[j])
                j += 1
            gaps = meta.get("Gaps", "").strip()
            if gaps and gaps.lower() not in ("none", "-", "—", "なし"):
                while out and not out[-1].strip():
                    out.pop()
                out += ["", "> [!warning] Gaps", "> " + gaps, ""]
            i = j
            continue
        hm = HYP_RE.match(line)
        if hm:
            c = CONF_RE.search(hm.group("title"))
            out.append(line)
            rej = REJECTED_RE.search(hm.group("title"))
            if c or rej:
                level = c.group("level").upper() if c else None
                kind = "failure" if rej else CALLOUT_FOR[level]
                title = " — ".join(x for x in (level and f"Confidence: {level}",
                                               rej and rej.group(1).upper().replace(" ", "-")) if x)
                # The blank line after matters: a bare line right below a
                # callout would be pulled into it (lazy continuation).
                out += ["", f"> [!{kind}] {title}", ""]
            i += 1
            continue
        if line.startswith(">") and not re.match(r"^>\s*\[!", line):
            j = i
            while j < len(lines) and lines[j].startswith(">"):
                j += 1
            block = lines[i:j]
            title = "Quote"
            att = re.match(r"^>\s*[—-]+\s*(.+)$", block[-1])
            if att:
                title = "Quote — " + strip_md(att.group(1))
            out.append(f"> [!quote] {title}")
            out += block
            i = j
            continue
        out.append(line)
        i += 1
    return out


# --- main -------------------------------------------------------------------

def obsidian_config_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/obsidian"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", "")) / "obsidian"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "obsidian"


def resolve_vault(arg):
    """A vault path, or a vault name registered in obsidian.json.

    Only a value that looks like a path (has a separator, or starts with
    `~` or `.`) is taken as one, so a bare name never resolves to a
    same-named directory in the cwd.
    """
    if os.sep in arg or "/" in arg or arg.startswith(("~", ".")):
        p = Path(arg).expanduser()
        if p.is_dir():
            return p.resolve()
        raise SystemExit(f"obsidian_export: no such vault directory: {arg}")
    try:
        vaults = json.loads((obsidian_config_dir() / "obsidian.json").read_text())["vaults"]
    except (OSError, ValueError, KeyError):
        vaults = {}
    hits = [Path(v["path"]) for v in vaults.values() if Path(v.get("path", "")).name == arg]
    if len(hits) == 1 and hits[0].is_dir():
        return hits[0]
    raise SystemExit(f"obsidian_export: no vault named or at {arg!r}" +
                     (" (name is ambiguous)" if len(hits) > 1 else ""))


def export(case, vault, folder="janus", report=None):
    case = Path(case).resolve()
    report = Path(report).resolve() if report else case / "results" / "synthesis.md"
    if not report.is_file():
        raise SystemExit(f"obsidian_export: report not found: {report}")
    case_id = read_case_yaml(case).get("id") or case.name
    dest = Path(vault) / folder / case_id
    dest.mkdir(parents=True, exist_ok=True)
    ex = Exporter(case, dest)

    findings = sorted((case / "findings").glob("*.md"))
    stages = [f.stem for f in findings]
    lines = report.read_text(encoding="utf-8").split("\n")
    props, meta, _ = properties(case, lines, stages)

    out_report = dest / f"{case_id}.md"
    body = "\n".join(add_callouts(lines, meta))
    body = ex.rewrite_links(body, report, out_report)
    fm = "---\n" + "".join(f"{k}:" + ("" if yaml_value(v).startswith("\n") else " ") + yaml_value(v) + "\n" for k, v in props.items()) + "---\n\n"
    out_report.write_text(fm + body, encoding="utf-8")

    for f in findings:
        ex.enqueue(f.resolve())
    ex.drain(case_id)
    return out_report, sorted(ex.done), ex.warnings


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("case", help="cases/<id>")
    ap.add_argument("--vault", required=True, help="vault name (from obsidian.json) or path")
    ap.add_argument("--folder", default="janus", help="folder inside the vault (default: janus)")
    ap.add_argument("--report", help="report to export (default: results/synthesis.md)")
    ap.add_argument("--pdf", action="store_true", help="also render <case-id>.pdf via the md2pdf skill")
    ap.add_argument("--pdf-engine", default="auto", choices=["auto", "ope", "pandoc", "obsidian"],
                    help="md2pdf engine for --pdf (default: auto = ope if installed, else pandoc)")
    a = ap.parse_args(argv)

    vault = resolve_vault(a.vault)
    out, copied, warnings = export(a.case, vault, a.folder, a.report)
    print(out)
    print(f"  + {len(copied)} linked case file(s) under {out.parent}", file=sys.stderr)
    for w in warnings:
        print(f"  warn: {w}", file=sys.stderr)
    if a.pdf:
        md2pdf = HERE.parent.parent / "md2pdf" / "scripts" / "md2pdf.sh"
        pdf = out.with_suffix(".pdf")
        cmd = [str(md2pdf), str(out), str(pdf), "--engine", a.pdf_engine]
        if a.pdf_engine == "obsidian":
            cmd += ["--vault", vault.name]
        r = subprocess.run(cmd)
        if r.returncode != 0:
            print(f"obsidian_export: notes exported, PDF failed (md2pdf exit {r.returncode})", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
