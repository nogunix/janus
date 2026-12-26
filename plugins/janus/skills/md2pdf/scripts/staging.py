#!/usr/bin/env python3
"""Image staging for md2pdf: copy a note's relatively-linked images next to it.

ope exports a folder, so md2pdf copies the note into a scratch folder as its
root note. Relative images have to come along. stage_images() rewrites
Markdown (`![a](p.png)`) and wiki (`![[p.png]]`) image links to copies under
`assets/`, and:

  * copies only images under --asset-root (default: the note's directory);
  * opens them component by component with O_NOFOLLOW (symlink-safe);
  * leaves code alone: fenced and indented code (list-item aware), code
    spans, and escaped `\\![`.

Stdlib only.
"""
import os
import re
import shutil
import stat
import urllib.parse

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
