---
name: md2pdf
description: >-
  Convert Markdown to PDF with proper Japanese typography — headless through
  ope (obsidian-pdf-exporter: Obsidian callouts, highlights, wikilinks, mermaid)
  when installed, else pandoc + weasyprint; the running Obsidian app on request.
  Use when asked to create / generate a PDF from a markdown file, convert md
  to PDF, or produce a printable document. Handles CJK fonts, tables, code blocks,
  SVG images, and mermaid diagrams. Triggers: "PDFにして", "PDF作成", "md to pdf",
  "ドキュメントをPDFに".
---

# md2pdf

Convert Markdown to a print-ready PDF with proper Japanese (CJK) rendering.
Three engines:

- **ope** (default when installed) — [obsidian-pdf-exporter](https://github.com/Spenhouet/obsidian-pdf-exporter)
  (MIT), headless: renders Obsidian syntax (callouts, highlights, wikilinks,
  embeds, mermaid drawn in-process — no Node, no browser) through pandoc +
  WeasyPrint, with a title block, table of contents and running header/footer.
  No Obsidian app, works on Linux and in CI.
- **pandoc** — pandoc + weasyprint with the bundled `css/default.css`. The
  fallback when ope is not installed; plain Markdown only (callouts render as
  quotes, mermaid stays code).
- **obsidian** (explicit only) — renders through the running Obsidian desktop
  app: pixel-for-pixel Obsidian reading view with the vault's theme and CSS
  snippets. `auto` never selects it, so nothing ever starts the app.

## When to use
- "PDFにして", "PDF作成して", "mdからPDF生成"
- "このマークダウンをPDFに変換"
- "レポートをPDFで出力"
- Final output of janus synthesize: `synthesis.md` → `synthesis.pdf`

## Prerequisites
- ope engine: `uv tool install obsidian-pdf-exporter && ope setup` (or pipx /
  pip; `ope setup` installs Pango and pandoc, e.g. `brew install pango`).
  Check: `scripts/ope_pdf.py --check x` prints the version (exit 3 = not
  installed). Not bundled: an optional, user-installed tool.
- pandoc engine: `pandoc` and `weasyprint` (brew / apt / pip).
  Check: `pandoc --version && weasyprint --version`
- obsidian engine: Obsidian 1.12+ desktop **running**, with
  Settings > General > Advanced > Command line interface turned on, so that
  `obsidian` is on PATH. Check: `scripts/obsidian_pdf.py --check x` prints the
  vault path (exit 3 = unavailable).

All helper files live in `scripts/` and `css/` next to this file.

## Workflow

### 1. Convert

```bash
scripts/md2pdf.sh INPUT.md [OUTPUT.pdf]                     # auto: ope, else pandoc
scripts/md2pdf.sh INPUT.md OUTPUT.pdf --engine ope [--title T] [--no-toc] [--template NAME|PATH]
scripts/md2pdf.sh INPUT.md OUTPUT.pdf --engine pandoc [--css FILE]
scripts/md2pdf.sh INPUT.md OUTPUT.pdf --engine obsidian     # the running app, or fail
```

`auto` falls back to pandoc only when ope is not installed or cannot start
(exit 3 from `ope_pdf.py`, reason on stderr); a bad option or a failed
export is an error, not a fallback. An explicit `--css` makes `auto` use
pandoc; with `--engine ope|obsidian` it is an error. Tell the user which
engine produced the PDF.

ope engine: ope exports a *folder*, so `ope_pdf.py` stages INPUT.md as
`<tmp>/<stem>/<stem>.md` (its root note) with the relatively-linked images
(same staging rules as below), turns a single leading H1 into `--title` (so
the title block and section 1 do not repeat), and writes through a
run-unique temp file. Links to other notes stay as text (one summary line on
stderr). Properties (frontmatter) are dropped from the PDF. On macOS it sets
`DYLD_FALLBACK_LIBRARY_PATH` to the Homebrew lib dirs: dyld does not search
`/opt/homebrew/lib`, so WeasyPrint cannot load Pango, and `ope setup` does
not fix that (it reports the libraries MISSING and still claims success).
It runs ope's own Python so the variable also survives a `/bin/sh` launcher
(uvx), from which SIP strips `DYLD_*`.

Common options: `--asset-root DIR` (only images under it are copied;
default: the input's directory), `--timeout SEC`.
Obsidian options: `--vault NAME` (default: the active vault; an unknown name
exits 3), `--page-size A4` (default A4), `--landscape`,
`--margin default|minimal|none`, `--scale 10-100`, `--include-name` (print the
file name as a title; off by default because reports carry their own H1).

### 2. Verify the output

Open the PDF and check:
- Japanese text renders correctly (not Chinese glyphs)
- Tables, code blocks and images are present and sized correctly
- mermaid diagrams and callouts rendered (ope / obsidian engines); with pandoc they
  stay as code / quotes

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
1. **ope not installed.** `auto` uses pandoc and says so on stderr; callouts
   and mermaid then do not render. Suggest
   `uv tool install obsidian-pdf-exporter && ope setup`. `--engine obsidian`
   needs the app running with its CLI enabled (Settings > General > Advanced),
   and the CLI may answer `Vault not found.` when no vault window is active —
   pass `--vault NAME`.
2. **Japanese with ope.** ope's template names Latin fonts; Japanese falls
   back through Pango/fontconfig (Hiragino on macOS). On Linux install
   `fonts-noto-cjk` (or the distro's Noto Sans CJK JP), or the fallback may
   pick a Chinese variant.
3. **Chinese glyphs instead of Japanese (pandoc).** weasyprint picks the first
   CJK font it finds. The CSS font-family order matters — `Hiragino Kaku
   Gothic ProN` (macOS) or `Noto Sans CJK JP` (Linux) must come before any
   Chinese variant. `Noto Sans JP` is often NOT installed — use `Noto Sans CJK JP`.
4. **Relative links.** Images are staged with the note (ope / obsidian) or
   resolved relative to the input file (pandoc: run from the input's
   directory or use absolute paths). Non-image relative links (e.g. evidence
   links to `findings/*.md`) stay as text in every engine.
5. **Large tables overflow the page.** ope turns pages with wide tables
   landscape by itself; otherwise use `--landscape` / `--scale` (obsidian) or
   `font-size: 9pt` (pandoc).
6. **Mermaid with pandoc.** pandoc doesn't render mermaid natively. Use the
   ope engine, or pre-render mermaid blocks to SVG/PNG.

## Files
- `scripts/md2pdf.sh` — CLI wrapper: `md2pdf.sh INPUT.md [OUTPUT.pdf] [--engine auto|ope|pandoc|obsidian] [options]`
- `scripts/ope_pdf.py` — ope engine (stdlib only; exit 3 = ope not installed)
- `scripts/obsidian_pdf.py` — obsidian engine (stdlib only; exit 3 = Obsidian unavailable)
- `css/default.css` — pandoc-engine stylesheet with Japanese font support
