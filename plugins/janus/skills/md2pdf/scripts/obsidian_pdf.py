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

Stdlib only. Exit 0 and print OUTPUT on success; exit 2 when Obsidian or
its CLI is unavailable (callers may fall back to pandoc); exit 1 otherwise.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import uuid

UNAVAILABLE = 2
MARGINS = {"default": 0, "none": 1, "minimal": 2}
IMG_MD = re.compile(r"(!\[[^\]]*\]\()(<[^>]+>|[^)\s]+)((?:\s+\"[^\"]*\")?\))")
IMG_WIKI = re.compile(r"!\[\[([^\]|#]+)([^\]]*)\]\]")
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


def stage_images(text, src_dir, dst_dir):
    """Copy relatively-linked images next to the staged note; rewrite links."""
    n = [0]

    def copy(rel):
        path = os.path.normpath(os.path.join(src_dir, urllib.parse.unquote(rel)))
        if not os.path.isfile(path) or os.path.splitext(path)[1].lower() not in IMG_EXT:
            return None
        n[0] += 1
        name = f"{n[0]:03d}-{os.path.basename(path)}"
        os.makedirs(os.path.join(dst_dir, "assets"), exist_ok=True)
        shutil.copy2(path, os.path.join(dst_dir, "assets", name))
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

    return IMG_WIKI.sub(wiki, IMG_MD.sub(md, text))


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

    scratch_rel = f"_md2pdf-{uuid.uuid4().hex[:8]}"
    scratch = os.path.join(vault_path, scratch_rel)
    os.makedirs(scratch)
    try:
        with open(src, encoding="utf-8") as fh:
            text = stage_images(fh.read(), os.path.dirname(src), scratch)
        note = os.path.join(scratch, os.path.basename(src))
        with open(note, "w", encoding="utf-8") as fh:
            fh.write(text)

        opts = {
            "filepath": out,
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

        before = os.path.getmtime(out) if os.path.exists(out) else None
        try:
            res = cli(["eval", "code=" + JS.replace("__ARGS__", args)], a.vault, a.timeout)
        except Unavailable as e:
            print(f"md2pdf: Obsidian unavailable: {e}", file=sys.stderr)
            return UNAVAILABLE
        if res.strip() != "=> ok":
            print(f"md2pdf: Obsidian export failed: {res}", file=sys.stderr)
            return 1
        # printToPdf swallows its own errors (it only shows a Notice), so
        # the file on disk is the success signal.
        for _ in range(50):
            if os.path.exists(out) and os.path.getmtime(out) != before and os.path.getsize(out) > 0:
                print(out)
                return 0
            time.sleep(0.1)
        print("md2pdf: Obsidian reported success but wrote no PDF (see Obsidian's notice)", file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
