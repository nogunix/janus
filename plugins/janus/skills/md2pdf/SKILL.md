---
name: md2pdf
description: >-
  Convert Markdown to PDF with proper Japanese typography — rendered through the
  Obsidian desktop app (its CLI) when available, else pandoc + weasyprint.
  Use when asked to create / generate a PDF from a markdown file, convert md
  to PDF, or produce a printable document. Handles CJK fonts, tables, code blocks,
  SVG images, and mermaid diagrams. Triggers: "PDFにして", "PDF作成", "md to pdf",
  "ドキュメントをPDFに".
---

# md2pdf

Convert Markdown to a print-ready PDF with proper Japanese (CJK) rendering.
Two engines:

- **obsidian** (default when usable) — renders through the running Obsidian
  desktop app, so the PDF looks exactly like Obsidian's reading view: the
  vault's theme and CSS snippets, callouts, native mermaid, MathJax.
- **pandoc** — pandoc + weasyprint with the bundled `css/default.css`.
  Headless; the fallback when Obsidian is not available (Linux, CI, app
  closed, CLI disabled).

## When to use
- "PDFにして", "PDF作成して", "mdからPDF生成"
- "このマークダウンをPDFに変換"
- "レポートをPDFで出力"
- Final output of janus synthesize: `synthesis.md` → `synthesis.pdf`

## Prerequisites
- obsidian engine: Obsidian 1.12+ desktop **running**, with
  Settings > General > Advanced > Command line interface turned on, so that
  `obsidian` is on PATH. Check: `scripts/obsidian_pdf.py --check x` prints the
  vault path (exit 3 = unavailable).
- pandoc engine: `pandoc` and `weasyprint` (brew / apt / pip).
  Check: `pandoc --version && weasyprint --version`

All helper files live in `scripts/` and `css/` next to this file.

## Workflow

### 1. Convert

```bash
scripts/md2pdf.sh INPUT.md [OUTPUT.pdf]                     # auto: obsidian, else pandoc
scripts/md2pdf.sh INPUT.md OUTPUT.pdf --engine obsidian     # obsidian or fail
scripts/md2pdf.sh INPUT.md OUTPUT.pdf --engine pandoc [--css FILE]
```

`auto` falls back to pandoc only when Obsidian is unavailable (exit 3 from
`obsidian_pdf.py`, with the reason on stderr, before any export request);
a bad option, or any failure once the export request was sent (error,
timeout), is an error, not a fallback. An explicit `--css` makes `auto`
use pandoc; with `--engine obsidian` it is an error. Tell the user which
engine produced the PDF.

Obsidian options: `--vault NAME` (default: the active vault; an unknown name exits 3),
`--asset-root DIR` (only images under it are copied; default: the input's
directory),
`--page-size A4` (default A4), `--landscape`, `--margin default|minimal|none`,
`--scale 10-100`, `--include-name` (print the file name as a title; off by
default because reports carry their own H1).

### 2. Verify the output

Open the PDF and check:
- Japanese text renders correctly (not Chinese glyphs)
- Tables, code blocks and images are present and sized correctly
- mermaid diagrams rendered (obsidian engine) or were pre-rendered (pandoc)

## How the obsidian engine works

Obsidian renders only files inside a vault, and its CLI has no PDF command —
"Export to PDF" opens a modal plus a native save dialog. `obsidian_pdf.py`:

1. removes scratch folders an interrupted run left — only `_md2pdf-<8 hex>/`
   folders whose owner marker names md2pdf, older than 10 minutes, whose
   process is gone (another host's: older than a day) — then copies INPUT.md
   into a new `_md2pdf-<random>/` at the vault root with its own marker,
   copying relatively-linked images (`![](rel)` and `![[rel]]`, not inside
   fenced/indented code or code spans) under `--asset-root` into `assets/`
   (opened without following symlinks) and rewriting those links;
2. runs `obsidian eval` pinned to that vault: opens the note in a background
   tab, captures the export modal instance without showing it, and calls its
   `printToPdf()` with a run-unique temp filepath (no dialog, no auto-open);
3. moves the temp PDF onto OUTPUT (atomic replace; this run's file is the
   success signal, since Obsidian reports its own failures only as a notice)
   and deletes the scratch folder, warning on stderr if it could not.

The scratch folder exists for seconds, but sync plugins (Obsidian Sync, git)
can still see it — prefer a dedicated vault via `--vault` for this.
The eval relies on Obsidian internals (`MarkdownView.printToPdf`, the modal's
`printToPdf(opts)`); if an Obsidian update breaks it, the script fails with
the eval error — use `--engine pandoc` and fix the JS in `obsidian_pdf.py`.

## CSS customization (pandoc engine)

The bundled `css/default.css` provides:
- **Fonts**: Hiragino Kaku Gothic ProN (macOS) → Noto Sans CJK JP (Linux) fallback
- **Page**: A4, 2cm margins
- **Tables**: bordered, zebra-striped header
- **Code**: monospace with light grey background
- **Headings**: h1 with bottom border, h2 with light border

To override, copy `css/default.css`, edit, and pass with `--css`. For the
obsidian engine, style with the vault's theme or a CSS snippet instead
(`@media print` rules apply).

## Gotchas
1. **Obsidian CLI disabled / app not running.** `auto` silently uses pandoc;
   `--engine obsidian` exits 3 with the reason. The user enables the CLI in
   Settings > General > Advanced and keeps Obsidian open.
2. **Chinese glyphs instead of Japanese (pandoc).** weasyprint picks the first
   CJK font it finds. The CSS font-family order matters — `Hiragino Kaku
   Gothic ProN` (macOS) or `Noto Sans CJK JP` (Linux) must come before any
   Chinese variant. `Noto Sans JP` is often NOT installed — use `Noto Sans CJK JP`.
3. **Relative links.** Images are staged with the note (obsidian) or resolved
   relative to the input file (pandoc: run from the input's directory or use
   absolute paths). Non-image relative links (e.g. evidence links to
   `findings/*.md`) stay as text links in either engine.
4. **Large tables overflow the page.** Keep table content concise, use
   `--landscape` / `--scale` (obsidian) or `font-size: 9pt` (pandoc).
5. **Mermaid with pandoc.** pandoc doesn't render mermaid natively. Use the
   obsidian engine, or pre-render mermaid blocks to SVG/PNG.

## Files
- `scripts/md2pdf.sh` — CLI wrapper: `md2pdf.sh INPUT.md [OUTPUT.pdf] [--engine auto|obsidian|pandoc] [options]`
- `scripts/obsidian_pdf.py` — obsidian engine (stdlib only; exit 3 = Obsidian unavailable)
- `css/default.css` — pandoc-engine stylesheet with Japanese font support
