---
name: md2pdf
description: >-
  Convert Markdown to PDF with proper Japanese typography, headless through
  ope (obsidian-pdf-exporter: Obsidian callouts, highlights, wikilinks, embeds,
  mermaid) — no Obsidian app, works in CI. Use when asked to create / generate
  a PDF from a markdown file, convert md to PDF, or produce a printable
  document. Handles CJK fonts, tables, code blocks, SVG images, and mermaid
  diagrams. Triggers: "PDFにして", "PDF作成", "md to pdf", "ドキュメントをPDFに".
---

# md2pdf

Convert Markdown to a print-ready PDF with proper Japanese (CJK) rendering,
through [ope](https://github.com/Spenhouet/obsidian-pdf-exporter)
(obsidian-pdf-exporter, MIT). ope renders Obsidian syntax — callouts,
highlights, wikilinks, embeds, mermaid drawn in-process (no Node, no
browser) — through pandoc + WeasyPrint, with a title block, table of
contents and running header/footer. No Obsidian app; the same command runs
on a laptop and in CI. ope is the only engine: when it is missing, md2pdf
fails (exit 3) instead of quietly producing a different PDF.

## When to use
- "PDFにして", "PDF作成して", "mdからPDF生成"
- "このマークダウンをPDFに変換"
- "レポートをPDFで出力"
- Final output of janus synthesize: `synthesis.md` → `synthesis.pdf`

## Prerequisites
- `uv tool install obsidian-pdf-exporter && ope setup` (or pipx / pip;
  `ope setup` installs Pango and pandoc, e.g. `brew install pango`).
  In CI, use ope's container image (`ghcr.io/spenhouet/obsidian-pdf-exporter`)
  or the same two commands.
- Check: `scripts/ope_pdf.py --check x` prints the version (exit 3 = not
  installed).

All helper files live in `scripts/` next to this file.

## Workflow

### 1. Convert

```bash
scripts/md2pdf.sh INPUT.md [OUTPUT.pdf] [--title T] [--no-toc] [--template NAME|PATH]
                  [--asset-root DIR] [--timeout SEC]
```

- `--title`: the title block. Without it, a leading H1 that is the only H1
  becomes the title (so the title block and section 1 do not repeat); with
  it, the document's own heading stays in the body.
- `--template`: ope template name or path (`ope list-templates`) — the
  place for styling.
- `--asset-root DIR`: only images under it are copied (default: the input's
  directory).

ope exports a *folder*, so `ope_pdf.py` stages INPUT.md as
`<tmp>/<stem>/<stem>.md` (its root note) with its relatively-linked images
(`staging.py`: `![](rel)` and `![[rel]]` under `--asset-root`, copied to
`assets/` without following symlinks; never inside fenced/indented code or
code spans), and writes through a run-unique temp file. Links to other
notes stay as text (one summary line on stderr). Properties (frontmatter)
are dropped from the PDF.

On macOS it sets `DYLD_FALLBACK_LIBRARY_PATH` to the Homebrew lib dirs
(keeping dyld's defaults after them): dyld does not search
`/opt/homebrew/lib`, so WeasyPrint cannot load Pango, and `ope setup` does
not fix that (it reports the libraries MISSING and still claims success).
It runs ope's own Python so the variable also survives a `/bin/sh` launcher
(uvx, or pip with a long venv path), from which SIP strips `DYLD_*`.

### 2. Verify the output

Open the PDF and check:
- Japanese text renders correctly (not Chinese glyphs)
- Tables, code blocks and images are present and sized correctly
- mermaid diagrams and callouts rendered

## Gotchas
1. **ope not installed** — exit 3 with the install command on stderr. Suggest
   `uv tool install obsidian-pdf-exporter && ope setup`; there is no fallback
   engine.
2. **Japanese.** ope's template names Latin fonts; Japanese falls back
   through Pango/fontconfig (Hiragino on macOS). On Linux install
   `fonts-noto-cjk` (or the distro's Noto Sans CJK JP), or the fallback may
   pick a Chinese variant.
3. **Relative links.** Images are staged with the note. Non-image relative
   links (e.g. evidence links to `findings/*.md`) stay as text.
4. **Wide tables.** ope moves pages with wide tables to landscape by itself.
5. **Removed options.** `--engine` and `--css` are gone (the pandoc and
   Obsidian-app engines were removed); style with `--template`.

## Files
- `scripts/md2pdf.sh` — CLI wrapper: `md2pdf.sh INPUT.md [OUTPUT.pdf] [options]`
- `scripts/ope_pdf.py` — runs ope (stdlib only; exit 3 = ope not installed)
- `scripts/staging.py` — copies a note's relatively-linked images (stdlib only)
