#!/usr/bin/env python3
"""Render a Markdown file to PDF through a running Obsidian desktop app.

Obsidian's CLI (1.12+, Settings > General > Advanced > Command line
interface) has no PDF command, and the "Export to PDF" command opens a
modal plus a native save dialog. This script drives the same export code
non-interactively through `obsidian eval`:

  1. copy INPUT.md (and its relatively-linked images) into a scratch
     folder inside the target vault, since Obsidian renders only vault
     files;
  2. in the app, open the note in a background tab, capture the export
     modal instance without showing it, and call its printToPdf() with a
     preset filepath (no dialog, no auto-open);
  3. remove the scratch folder.

Stdlib only. Exit 0 and print OUTPUT on success; exit 3 (argparse owns 2
for usage errors) when Obsidian or
its CLI is unavailable before any export was attempted (callers may fall
back to pandoc); exit 1 for every other failure, including one after the
export request was sent (its outcome is unknown, so no fallback).
"""
import argparse
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import urllib.parse
import uuid

UNAVAILABLE = 3  # not 2: argparse uses 2 for a usage error
MARGINS = {"default": 0, "none": 1, "minimal": 2}
SCRATCH_PREFIX = "_md2pdf-"
SCRATCH_NAME_RE = re.compile(r"^_md2pdf-[0-9a-f]{8}$")
OWNER_FILE = ".md2pdf-owner.json"
STALE_SCRATCH_S = 600
STALE_FOREIGN_S = 86400  # another host's folder: its process cannot be checked
# Bare destinations may hold one level of balanced parentheses: plot(1).png
IMG_MD = re.compile(r"(?<!\\)(!\[[^\]\n]*\]\()(<[^>\n]+>|(?:[^()\s]|\([^()\s]*\))+)((?:\s+\"[^\"\n]*\")?\))")
# Non-overlapping groups (the second must start with | or #) that also stop
# at `[` (never valid in an Obsidian link), so a run of unterminated `![[`
# is scanned in linear time.
IMG_WIKI = re.compile(r"(?<!\\)!\[\[([^\[\]|#\n]+)((?:[|#][^\[\]\n]*)?)\]\]")
FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
LIST_ITEM_RE = re.compile(r"^( {0,3})([-*+]|\d{1,9}[.)])( +|$)")


def detab(line):
    """Expand leading tabs to 4-column stops (CommonMark's rule for indentation)."""
    col, i = 0, 0
    while i < len(line) and line[i] in " \t":
        col = col + 1 if line[i] == " " else col + 4 - col % 4
        i += 1
    return " " * col + line[i:]


def indent_of(line):
    return len(line) - len(line.lstrip(" "))
BACKTICKS_RE = re.compile(r"`+")


def code_spans(block):
    """(start, end) of inline code spans; may cross lines. Each backtick run
    pairs with the next run of the same length, found in one right-to-left
    pass, so unmatched runs cost nothing extra (no per-opener rescans)."""
    runs = [(m.start(), m.end()) for m in BACKTICKS_RE.finditer(block)]
    nxt, last = [None] * len(runs), {}
    for i in range(len(runs) - 1, -1, -1):
        n = runs[i][1] - runs[i][0]
        nxt[i], last[n] = last.get(n), i
    spans, i = [], 0
    while i < len(runs):
        j = nxt[i]
        if j is None:
            i += 1
            continue
        spans.append((runs[i][0], runs[j][1]))
        i = j + 1
    return spans


def open_under(root, rel):
    """Open root/rel for reading without following any symlink on the way, so
    the bytes read come from the file that passed the containment check even
    if an entry is swapped for a symlink in between (CWE-367)."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(root, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        parts = [p for p in rel.split(os.sep) if p not in ("", ".")]
        for part in parts[:-1]:
            nfd = os.open(part, os.O_RDONLY | nofollow | getattr(os, "O_DIRECTORY", 0), dir_fd=fd)
            os.close(fd)
            fd = nfd
        ffd = os.open(parts[-1], os.O_RDONLY | nofollow, dir_fd=fd)
    finally:
        os.close(fd)
    if not stat.S_ISREG(os.fstat(ffd).st_mode):
        os.close(ffd)
        raise OSError(f"not a regular file: {rel}")
    return ffd
IMG_EXT = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".bmp", ".avif"}

# One line, no backslashes: the CLI rewrites \n / \t inside values.
# Parameters arrive percent-encoded JSON for the same reason.
JS = (
    "const a=JSON.parse(decodeURIComponent('__ARGS__'));"
    "let f=null;for(let i=0;i<100&&!f;i++){f=app.vault.getAbstractFileByPath(a.note);if(!f)await sleep(100);}"
    "if(!f)throw new Error('note not indexed: '+a.note);"
    "const leaf=app.workspace.getLeaf('tab');"
    "try{"
    "await leaf.openFile(f,{active:false});"
    "const v=leaf.view;if(!v||typeof v.printToPdf!=='function')throw new Error('no markdown view');"
    "let p=app.setting,base=null;"
    "while((p=Object.getPrototypeOf(p))&&p!==Object.prototype){if(Object.prototype.hasOwnProperty.call(p,'open'))base=p;}"
    "if(!base)throw new Error('modal prototype not found');"
    "const orig=base.open;let m=null;base.open=function(){m=this;};"
    "try{v.printToPdf();}finally{base.open=orig;}"
    "if(!m||typeof m.printToPdf!=='function')throw new Error('export modal not captured');"
    "await m.printToPdf(a.opts);"
    "}finally{leaf.detach();}"
    "return 'ok';"
)


def cli(args, vault, timeout):
    # vault= must precede the command; after it, the CLI ignores it.
    cmd = ["obsidian"] + ([f"vault={vault}"] if vault else []) + args
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise Unavailable("obsidian CLI not found on PATH")
    except subprocess.TimeoutExpired:
        raise Unavailable(f"obsidian CLI timed out after {timeout}s (is Obsidian running?)")
    out = (r.stdout + r.stderr).strip()
    if "Command line interface is not enabled" in out:
        raise Unavailable("Obsidian CLI is disabled: Settings > General > Advanced > Command line interface")
    # The CLI exits 0 on its own errors, so classify by output.
    if r.returncode != 0 or out.startswith(("Error:", "Vault not found")):
        raise Unavailable(out or f"obsidian exited {r.returncode}")
    return out


class Unavailable(Exception):
    pass


def stage_images(text, src_dir, dst_dir, asset_root, warnings):
    """Copy relatively-linked images next to the staged note; rewrite links.

    Only images under asset_root are copied: the vault may be synced, so a
    document must not be able to pull arbitrary readable files into it.
    Code blocks, code spans and escaped `\\![` are left untouched.
    """
    n = [0]
    root = os.path.realpath(asset_root)

    def copy(rel):
        path = os.path.realpath(os.path.join(src_dir, urllib.parse.unquote(rel)))
        if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in IMG_EXT:
            return None
        if os.path.commonpath([root, path]) != root:
            warnings.append(f"image outside --asset-root not copied: {rel}")
            return None
        try:
            fd = open_under(root, os.path.relpath(path, root))
        except OSError as e:
            warnings.append(f"image not copied ({e.strerror or e}): {rel}")
            return None
        n[0] += 1
        name = f"{n[0]:03d}-{os.path.basename(path)}"
        os.makedirs(os.path.join(dst_dir, "assets"), exist_ok=True)
        with os.fdopen(fd, "rb") as fsrc, open(os.path.join(dst_dir, "assets", name), "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst)
        return "assets/" + name

    def md(m):
        target = m.group(2).strip("<>")
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("/"):
            return m.group(0)
        new = copy(target)
        return m.group(0) if new is None else f"{m.group(1)}<{new}>{m.group(3)}"

    def wiki(m):
        new = copy(m.group(1).strip())
        return m.group(0) if new is None else f"![[{new}{m.group(2)}]]"

    def prose(seg):
        return IMG_WIKI.sub(wiki, IMG_MD.sub(md, seg))

    def chunk(block):
        parts, last = [], 0
        for a, b in code_spans(block):
            parts += [prose(block[last:a]), block[a:b]]
            last = b
        return "".join(parts) + prose(block[last:])

    # Classify lines: fenced code, indented code, or prose; only prose is
    # rewritten. Columns are relative to the enclosing list item's content
    # column (CommonMark): inside "- Example:" an indented code block starts
    # at 2+4 columns and a fence at 2-5, while a line at 2-5 columns is
    # the item's paragraph text.
    out, buf = [], []
    fence, fence_base = None, 0
    prev_blank, prev_code = True, False
    list_col = None  # content column of the open list item, if any

    def flush():
        if buf:
            out.append(chunk("\n".join(buf)))
            buf.clear()

    for raw in text.split("\n"):
        line = detab(raw)
        blank = not line.strip()
        ind = indent_of(line)
        if fence is not None:
            out.append(raw)
            m = FENCE_RE.match(line[min(ind, fence_base):])
            # Closes only on the same character, at least as long, nothing after.
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not line.strip().lstrip(fence[0]):
                fence = None
            continue
        if blank:
            if prev_code:
                out.append(raw)  # inside or right after an indented code block
            else:
                buf.append(raw)
            prev_blank = True
            continue
        # Leaving the list item: a non-blank line after a blank one that is
        # indented less than the item's content (lazy lines stay in it).
        if list_col is not None and prev_blank and ind < list_col:
            list_col = None
        base = list_col or 0
        if ind >= base + 4 and (prev_code or prev_blank):
            flush()
            out.append(raw)
            prev_blank, prev_code = False, True
            continue
        m = FENCE_RE.match(line[base:]) if ind >= base else None
        if m:
            flush()
            fence, fence_base = m.group(1), base
            out.append(raw)
            prev_blank, prev_code = False, False
            continue
        li = LIST_ITEM_RE.match(line[base:]) if ind >= base else None
        if li:
            gap = len(li.group(3))
            # 1-4 spaces after the marker set the content column; 5+ means
            # the content is itself indented code, so the column is marker+1.
            list_col = base + len(li.group(1)) + len(li.group(2)) + (gap if 1 <= gap <= 4 else 1)
        buf.append(raw)
        prev_blank, prev_code = False, False
    flush()
    return "\n".join(out)


def write_owner(scratch):
    with open(os.path.join(scratch, OWNER_FILE), "w") as fh:
        json.dump({"tool": "md2pdf", "pid": os.getpid(), "host": socket.gethostname(),
                   "started": time.time()}, fh)


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def sweep_stale(vault_path):
    """Remove scratch folders an interrupted earlier run left behind.

    Only a folder this tool provably owns is touched: exact `_md2pdf-<8 hex>`
    name and an owner marker naming md2pdf. On this host its process must be
    gone and it must be older than STALE_SCRATCH_S; from another host (synced
    vault), older than STALE_FOREIGN_S. Anything else is left alone.
    """
    now, host = time.time(), socket.gethostname()
    for entry in os.scandir(vault_path):
        if not (entry.is_dir(follow_symlinks=False) and SCRATCH_NAME_RE.match(entry.name)):
            continue
        try:
            with open(os.path.join(entry.path, OWNER_FILE)) as fh:
                owner = json.load(fh)
            if owner.get("tool") != "md2pdf":
                continue
            age = now - float(owner["started"])
            if owner.get("host") == host:
                if age <= STALE_SCRATCH_S or pid_alive(int(owner["pid"])):
                    continue
            elif age <= STALE_FOREIGN_S:
                continue
        except (OSError, ValueError, KeyError, TypeError):
            continue  # no readable marker: not provably ours
        try:
            shutil.rmtree(entry.path)
            print(f"md2pdf: removed stale scratch folder {entry.path}", file=sys.stderr)
        except OSError as e:
            print(f"md2pdf: cannot remove stale scratch folder {entry.path}: {e}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input")
    ap.add_argument("output", nargs="?")
    ap.add_argument("--vault", help="vault name (default: the CLI's active vault)")
    ap.add_argument("--page-size", default="A4", choices=["A3", "A4", "A5", "Legal", "Letter", "Tabloid"])
    ap.add_argument("--landscape", action="store_true")
    ap.add_argument("--margin", default="default", choices=sorted(MARGINS))
    ap.add_argument("--scale", type=int, default=100, help="downscale percent, 10-100")
    ap.add_argument("--include-name", action="store_true", help="print the file name as a title")
    ap.add_argument("--asset-root", help="only images under this directory are copied (default: the input's directory)")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--check", action="store_true", help="only test that Obsidian + CLI are usable")
    a = ap.parse_args()

    try:
        # eval, not `vault info=path`: without vault= the latter resolves the
        # vault from the cwd, eval uses the app's active vault.
        res = cli(["eval", "code=[app.vault.getName(),app.vault.adapter.getBasePath()].join('|')"], a.vault, 15)
        name, _, vault_path = (res[3:] if res.startswith("=> ") else res).partition("|")
        # Safety net: never stage files into a vault other than the one named.
        if a.vault and name != a.vault:
            raise Unavailable(f'CLI answered from vault "{name}", not "{a.vault}"')
        if not os.path.isdir(vault_path):
            raise Unavailable(f"vault path not available: {vault_path}")
        vault = a.vault or name  # pin every later call to this vault
        if a.check:
            print(vault_path)
            return 0
    except Unavailable as e:
        print(f"md2pdf: Obsidian unavailable: {e}", file=sys.stderr)
        return UNAVAILABLE

    src = os.path.abspath(a.input)
    if not os.path.isfile(src):
        print(f"Error: {a.input} not found", file=sys.stderr)
        return 1
    out = os.path.abspath(a.output or os.path.splitext(src)[0] + ".pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # Obsidian writes to a name only this run uses; the file appearing there
    # is attributable to this export, and the final path is replaced atomically.
    run_id = uuid.uuid4().hex[:8]
    tmp_out = os.path.join(os.path.dirname(out), f".{os.path.basename(out)}.{run_id}.tmp")

    sweep_stale(vault_path)
    scratch_rel = f"{SCRATCH_PREFIX}{run_id}"
    scratch = os.path.join(vault_path, scratch_rel)
    os.makedirs(scratch)
    write_owner(scratch)
    warnings = []
    rc = 1
    try:
        with open(src, encoding="utf-8") as fh:
            text = stage_images(fh.read(), os.path.dirname(src), scratch,
                                a.asset_root or os.path.dirname(src), warnings)
        for w in warnings:
            print(f"md2pdf: {w}", file=sys.stderr)
        note = os.path.join(scratch, os.path.basename(src))
        with open(note, "w", encoding="utf-8") as fh:
            fh.write(text)

        opts = {
            "filepath": tmp_out,
            "includeName": a.include_name,
            "pageSize": a.page_size,
            "landscape": a.landscape,
            "marginsType": MARGINS[a.margin],
            "scale": max(10, min(a.scale, 100)) / 100,
            "open": False,
        }
        if opts["marginsType"] in (1, 2):
            opts["margins"] = {"top": 0, "left": 0, "bottom": 0, "right": 0}
        args = urllib.parse.quote(json.dumps({"note": f"{scratch_rel}/{os.path.basename(src)}", "opts": opts}), safe="")

        # From here on the request has been sent: any failure is an export
        # error (exit 1), never "unavailable", so the wrapper does not start
        # a second renderer while the first may still be running.
        try:
            res = cli(["eval", "code=" + JS.replace("__ARGS__", args)], vault, a.timeout)
        except Unavailable as e:
            print(f"md2pdf: Obsidian export failed: {e}", file=sys.stderr)
            return 1
        if res.strip() != "=> ok":
            print(f"md2pdf: Obsidian export failed: {res}", file=sys.stderr)
            return 1
        # printToPdf swallows its own errors (it only shows a Notice), so
        # this run's file on disk is the success signal.
        for _ in range(50):
            if os.path.exists(tmp_out) and os.path.getsize(tmp_out) > 0:
                os.replace(tmp_out, out)
                print(out)
                rc = 0
                return 0
            time.sleep(0.1)
        print("md2pdf: Obsidian reported success but wrote no PDF (see Obsidian's notice)", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        if os.path.exists(scratch):
            print(f"md2pdf: warning: scratch folder not removed, delete it by hand: {scratch}"
                  f" (a later run removes it after {STALE_SCRATCH_S // 60} min)", file=sys.stderr)
        if rc != 0 and os.path.exists(tmp_out):
            try:
                os.remove(tmp_out)
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
