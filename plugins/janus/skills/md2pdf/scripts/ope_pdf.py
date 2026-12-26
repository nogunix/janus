#!/usr/bin/env python3
"""Render one Markdown file to PDF with ope (obsidian-pdf-exporter), headless.

ope (https://github.com/Spenhouet/obsidian-pdf-exporter, MIT) renders
Obsidian syntax — callouts, highlights, wikilinks, embeds, Mermaid (drawn
in-process, no Node or browser) — through pandoc + WeasyPrint, without the
Obsidian app. It is md2pdf's only engine, installed by the user:

    uv tool install obsidian-pdf-exporter && ope setup    # or: pipx / pip

ope exports a *folder* (one section per `Folder/Folder.md`), so this script:

  1. stages INPUT.md as <tmp>/<stem>/<stem>.md (the root note), copying its
     relatively-linked images with staging.stage_images (only under
     --asset-root, never from code, symlink-safe);
  2. without --title, moves a leading H1 (the only H1) into --title, so the
     title block and the first section do not repeat each other;
  3. runs `ope export` to a run-unique temp file and atomically moves it
     onto OUTPUT.

macOS: WeasyPrint dlopens Pango/GLib by bare name, and dyld does not search
/opt/homebrew/lib (Apple Silicon Homebrew), so a plain `ope export` fails
with "cannot load library 'libgobject-2.0-0'" even after `ope setup` (which
reports the libraries MISSING, runs `brew install pango`, and changes
nothing). This script sets DYLD_FALLBACK_LIBRARY_PATH to the Homebrew /
MacPorts lib directories and runs ope's own Python directly, so the
variable also survives a relocatable `#!/bin/sh` launcher (as uvx creates),
from which SIP would strip DYLD_*.

Stdlib only. Exit 0 and print OUTPUT on success; exit 3 when ope is not
installed or cannot start; exit 1 for any other failure.
"""
import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
UNAVAILABLE = 3
DARWIN_LIB_DIRS = ("/opt/homebrew/lib", "/usr/local/lib", "/opt/local/lib")
H1_RE = re.compile(r"^#\s+(.+?)\s*#*\s*$")
# uv (relocatable): '''exec' "$(dirname -- "$(realpath -- "$0")")"/'python' "$0" "$@"
TRAMPOLINE_RE = re.compile(r"""^'''exec' .*?/'?(python[0-9.]*)'? "\$0" "\$@"$""")
# pip/distlib (long or spaced venv path): '''exec' "/abs/venv/bin/python" "$0" "$@"
TRAMPOLINE_ABS_RE = re.compile(r"""^'''exec' "(/[^"]+)" "\$0" "\$@"$""")
# dyld's own fallback list, which a set DYLD_FALLBACK_LIBRARY_PATH replaces
DYLD_DEFAULT_FALLBACK = ("~/lib", "/usr/local/lib", "/lib", "/usr/lib")
RUN_APP = "import sys; sys.argv[0] = 'ope'; from obsidian_pdf_exporter.main import app; app()"


def _load_staging():
    spec = importlib.util.spec_from_file_location("md2pdf_staging", os.path.join(HERE, "staging.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Unavailable(Exception):
    pass


def ope_command(which=shutil.which):
    """argv prefix that runs ope through its own Python (a sh launcher would drop DYLD_*)."""
    exe = which("ope")
    if not exe:
        raise Unavailable("ope not found on PATH (uv tool install obsidian-pdf-exporter && ope setup)")
    real = os.path.realpath(exe)
    try:
        with open(real, "r", encoding="utf-8", errors="replace") as fh:
            head = [fh.readline().rstrip("\n") for _ in range(3)]
    except OSError:
        return [exe]
    py = None
    if head[0].startswith("#!/bin/sh") and len(head) > 1:
        m = TRAMPOLINE_ABS_RE.match(head[1])
        if m:
            py = m.group(1)
        else:
            m = TRAMPOLINE_RE.match(head[1])
            if m:
                py = os.path.join(os.path.dirname(real), m.group(1))
    elif head[0].startswith("#!") and "python" in head[0]:
        interp = head[0][2:].strip().split()[0]
        if os.path.basename(interp) != "env":  # `#!/usr/bin/env python3`: run the launcher itself
            py = interp
    if py and os.path.isfile(py) and os.access(py, os.X_OK):
        return [py, "-c", RUN_APP]
    return [exe]


def ope_env(environ=None, platform=sys.platform, isdir=os.path.isdir):
    env = dict(os.environ if environ is None else environ)
    if platform == "darwin":
        dirs = [d for d in DARWIN_LIB_DIRS if isdir(d)]
        prev = [p for p in env.get("DYLD_FALLBACK_LIBRARY_PATH", "").split(":") if p]
        if prev:
            merged = prev + [d for d in dirs if d not in prev]
        else:  # setting the variable replaces dyld's defaults: keep them after ours
            defaults = [os.path.expanduser(d) for d in DYLD_DEFAULT_FALLBACK]
            merged = dirs + [d for d in defaults if d not in dirs]
        env["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(merged)
    return env


def split_title(text):
    """(title, body): a leading H1 becomes the title when it is the only H1 (outside code).

    Leading means the first non-blank line after the frontmatter. An H1 further
    down is a section heading and stays in the body.
    """
    lines = text.split("\n")
    start = 0
    if lines and lines[0] == "---":
        for i in range(1, len(lines)):
            if lines[i] in ("---", "..."):
                start = i + 1
                break
    h1s, fence = [], None
    for i in range(start, len(lines)):
        m = re.match(r"^ {0,3}(`{3,}|~{3,})", lines[i])
        if fence is None and m:
            fence = m.group(1)
            continue
        if fence is not None:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            continue
        h = H1_RE.match(lines[i])
        if h:
            h1s.append((i, h.group(1)))
    if len(h1s) != 1:
        return None, text
    i, title = h1s[0]
    if any(lines[j].strip() for j in range(start, i)):
        return None, text
    body = lines[:i] + lines[i + 1:]
    if i < len(body) and not body[i].strip():
        del body[i]  # the blank line under the heading
    return title, "\n".join(body)


def run_ope(cmd, args, env, timeout):
    try:
        return subprocess.run(cmd + args, env=env, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as e:
        raise Unavailable(str(e))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--asset-root", help="only images under this directory are copied (default: the input's directory)")
    ap.add_argument("--title", help="document title (default: a leading, only H1, else the file name)")
    ap.add_argument("--no-toc", action="store_true", help="leave out the table of contents")
    ap.add_argument("--template", help="ope template name or path (see `ope list-templates`)")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--check", action="store_true", help="only test that ope is usable")
    a = ap.parse_args(argv)

    env = ope_env()
    try:
        cmd = ope_command()
        r = run_ope(cmd, ["version"], env, 60)
        if r.returncode != 0:
            raise Unavailable(" ".join((r.stdout + r.stderr).strip().splitlines()[-1:]) or f"exit {r.returncode}")
        if a.check:
            print(r.stdout.strip())
            return 0
    except (Unavailable, subprocess.TimeoutExpired) as e:
        print(f"md2pdf: ope unavailable: {e}", file=sys.stderr)
        return UNAVAILABLE

    src = os.path.abspath(a.input)
    if not os.path.isfile(src):
        print(f"Error: {a.input} not found", file=sys.stderr)
        return 1
    out = os.path.abspath(a.output or os.path.splitext(src)[0] + ".pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp_out = os.path.join(os.path.dirname(out), f".{os.path.basename(out)}.{uuid.uuid4().hex[:8]}.tmp.pdf")

    stem = os.path.splitext(os.path.basename(src))[0]
    work = tempfile.mkdtemp(prefix="md2pdf-ope-")
    try:
        root = os.path.join(work, stem)
        os.makedirs(root)
        with open(src, encoding="utf-8") as fh:
            text = fh.read()
        # An explicit --title leaves the document's own heading in place.
        title, body = (None, text) if a.title else split_title(text)
        warnings = []
        body = _load_staging().stage_images(
            body, os.path.dirname(src), root, a.asset_root or os.path.dirname(src), warnings)
        for w in warnings:
            print(f"md2pdf: {w}", file=sys.stderr)
        with open(os.path.join(root, stem + ".md"), "w", encoding="utf-8") as fh:
            fh.write(body)

        args = ["export", root, "--output", tmp_out, "--title", a.title or title or stem]
        if a.no_toc:
            args.append("--no-toc")
        if a.template:
            args += ["--template", a.template]
        try:
            r = run_ope(cmd, args, env, a.timeout)
        except subprocess.TimeoutExpired:
            print(f"md2pdf: ope timed out after {a.timeout}s", file=sys.stderr)
            return 1
        # Links to other notes are expected in a one-file export: ope warns
        # once per link, then sums them up; keep only the sum.
        logs = r.stdout + r.stderr
        summary = re.search(r"(\d+) links? to \d+ targets? outside the PDF", logs)
        for line in logs.splitlines():
            if ("Warning" in line or "ERROR" in line or "Error" in line) and "outside the PDF" not in line:
                print(f"md2pdf: ope: {line.strip()}", file=sys.stderr)
        if summary:
            print(f"md2pdf: ope: {summary.group(1)} link(s) to other notes kept as text", file=sys.stderr)
        if r.returncode != 0 or not os.path.isfile(tmp_out) or os.path.getsize(tmp_out) == 0:
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-5:])
            print(f"md2pdf: ope export failed (exit {r.returncode}):\n{tail}", file=sys.stderr)
            return 1
        os.replace(tmp_out, out)
        print(out)
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)
        if os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
