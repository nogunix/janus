#!/usr/bin/env python3
"""Structure-first map of a long text file: a heading tree with line ranges.

    python3 outline.py <file> [--max-nodes N] [--json]

A stage that fetched a 40,000-token guide does not need all of it in
context to find the one procedure the case turns on, and reading it all
is how the wrong section ends up quoted. The reliable move is the one a
human expert makes with a long manual — read the table of contents,
pick the section, read that section. This script produces the table of
contents mechanically (no model, no network): every heading becomes a
node with an id, its depth, and the line range of its whole subtree, so
the next step is `Read <file> offset=<start> limit=<end-start+1>`.

The idea comes from PageIndex (vectorless, reasoning-based retrieval
over a document tree). Only the deterministic half is borrowed: the
tree is built from the document's own layout. The reasoning over it is
the stage's job.

Node sources, in order of trust:
  * `<!-- field: <path> -->` marker lines, which hooks/source-capture.py
    writes before each long text field of a JSON tool result, as the
    top level (a document's own headings nest under its field);
  * ATX headings (`#` … `######`) outside fenced code;
  * a line that is nothing but `**bold**` (a common heading substitute
    in converted HTML), as a level-6 node;
  * no heading at all in a long file → fixed windows of WINDOW lines,
    titled by their first non-blank line, so a flat log or a JSON dump
    still gets a navigable map.

A preamble before the first node (for a capture, its header comment and
short fields) becomes node 0000. `--max-nodes`
thins the tree by dropping the deepest level while a kept parent covers
every dropped node; siblings still over the limit are folded into one
`(… N more sections)` node, so every line stays on the map. Token counts are an
estimate — ASCII chars / 4 plus one per non-ASCII char — good enough to
decide whether a section is worth reading whole.

Stdlib-only, offline. Exit 2 on usage error, else 0.
"""

import json
import re
import sys
from pathlib import Path

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FIELD_RE = re.compile(r"^<!-- field: (.+?) -->$")
BOLD_RE = re.compile(r"^\*\*(.+?)\*\*\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")
WINDOW = 200
DEFAULT_MAX_NODES = 60


def file_lines(text):
    """Lines as `Read` numbers them: split on `\\n` only (a trailing `\\r`
    dropped), so U+2028 or a form feed inside a line never shifts a
    `#L<n>` citation. outline.py, quotecheck.py and linkcheck.py share
    this rule; keep the three copies identical."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return [l[:-1] if l.endswith("\r") else l for l in lines]


def estimate_tokens(text):
    ascii_chars = sum(1 for c in text if ord(c) < 128)
    return ascii_chars // 4 + (len(text) - ascii_chars)


def _headings(lines):
    found, fence = [], None  # fence: the opener's run, e.g. "````"
    for i, line in enumerate(lines, 1):
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            continue
        if fence is not None:
            # CommonMark: only a run of the same character, at least as
            # long as the opener, with nothing after it, closes the block.
            s = line.strip()
            if s and set(s) == {fence[0]} and len(s) >= len(fence):
                fence = None
            continue
        f = FIELD_RE.match(line.strip())
        if f:
            found.append((i, 0, f"[{f.group(1)}]"))
            continue
        m = HEADING_RE.match(line.strip())
        if m:
            found.append((i, len(m.group(1)), m.group(2).strip()))
            continue
        b = BOLD_RE.match(line.strip())
        if b and b.group(1).strip():
            found.append((i, 6, b.group(1).strip()))
    return found


def _windows(lines):
    nodes = []
    for start in range(1, len(lines) + 1, WINDOW):
        end = min(start + WINDOW - 1, len(lines))
        title = next(
            (l.strip() for l in lines[start - 1:end] if l.strip()), "(blank)"
        )
        nodes.append((start, 1, f"lines {start}-{end}: {title[:60]}"))
    return nodes


def outline(text, max_nodes=DEFAULT_MAX_NODES):
    """Returns a list of nodes: {id, level, title, start, end, tokens}.

    `start`/`end` are 1-based inclusive line numbers covering the node's
    whole subtree (heading through the line before the next heading at
    the same or a shallower level)."""
    lines = file_lines(text)
    if not lines:
        return []
    heads = _headings(lines)
    if not heads:
        heads = _windows(lines) if len(lines) > WINDOW else [(1, 1, "(whole file)")]
    if heads[0][0] > 1 and any(l.strip() for l in lines[: heads[0][0] - 1]):
        heads.insert(0, (1, -1, "(preamble)"))

    nodes = []
    for idx, (start, level, title) in enumerate(heads):
        end = len(lines)
        for nstart, nlevel, _ in heads[idx + 1:]:
            if nlevel <= level or level == -1:
                end = nstart - 1
                break
        body = "\n".join(lines[start - 1:end])
        nodes.append({"level": level, "title": title, "start": start,
                      "end": end, "tokens": estimate_tokens(body)})

    # Thin by dropping the deepest level, but only while every dropped node
    # sits inside a kept one — otherwise the map would lose document lines.
    while len(nodes) > max_nodes:
        deepest = max(n["level"] for n in nodes)
        kept = [n for n in nodes if n["level"] < deepest and n["level"] >= 0]
        dropped = [n for n in nodes if n["level"] == deepest]
        if not kept or not all(any(k["start"] <= d["start"] and d["end"] <= k["end"]
                                   for k in kept) for d in dropped):
            break
        nodes = [n for n in nodes if n["level"] != deepest]
    if len(nodes) > max_nodes:
        # Still too many siblings: keep the first ones and fold the rest
        # into one node, so every line stays reachable from the map.
        rest = nodes[max_nodes - 1:]
        nodes = nodes[:max_nodes - 1] + [{
            "level": min(n["level"] for n in rest),
            "title": f"(… {len(rest)} more sections; run outline.py with a larger --max-nodes)",
            "start": rest[0]["start"],
            "end": max(n["end"] for n in rest),
            "tokens": estimate_tokens("\n".join(lines[rest[0]["start"] - 1:max(n["end"] for n in rest)])),
        }]
    for i, n in enumerate(nodes):
        n["id"] = f"{i:04d}"
    return nodes


def render(nodes, total_lines=None, total_tokens=None):
    out = []
    if total_lines is not None:
        out.append(f"{total_lines} lines, ~{total_tokens} tokens")
    base = min((n["level"] for n in nodes), default=0)
    for n in nodes:
        indent = "  " * max(n["level"] - base, 0)
        out.append(f"{n['id']}  L{n['start']}-L{n['end']}  ~{n['tokens']}t  "
                   f"{indent}{n['title']}")
    return "\n".join(out)


def main(argv):
    args = argv[1:]
    as_json = "--json" in args
    max_nodes = DEFAULT_MAX_NODES
    positional = []
    i = 0
    while i < len(args):
        if args[i] == "--json":
            pass
        elif args[i] == "--max-nodes" and i + 1 < len(args) and args[i + 1].isdigit():
            max_nodes = int(args[i + 1])
            i += 1
        else:
            positional.append(args[i])
        i += 1
    if len(positional) != 1 or max_nodes < 1:
        print("usage: outline.py <file> [--max-nodes N] [--json]")
        return 2
    path = Path(positional[0])
    if not path.is_file():
        print(f"error: no such file: {path}")
        return 2
    text = path.read_text(encoding="utf-8", errors="replace")
    nodes = outline(text, max_nodes)
    if as_json:
        print(json.dumps(nodes, ensure_ascii=False, indent=1))
    else:
        print(render(nodes, len(file_lines(text)), estimate_tokens(text)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
