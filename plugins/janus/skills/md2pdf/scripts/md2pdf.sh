#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

usage() {
  cat >&2 <<'EOF'
Usage: md2pdf.sh INPUT.md [OUTPUT.pdf] [options]
  Renders with ope (obsidian-pdf-exporter), headless: Obsidian callouts,
  highlights, wikilinks, embeds and Mermaid, no Obsidian app.
  OUTPUT defaults to INPUT with .pdf extension.
  --title TEXT            document title (default: a leading, only H1, else the file name)
  --no-toc                leave out the table of contents
  --template NAME|PATH    ope template (see `ope list-templates`)
  --asset-root DIR        only images under DIR are copied (default: the input's directory)
  --timeout SEC           ope export timeout (default 300)
Exit 0 and print OUTPUT on success; 3 when ope is not installed
(uv tool install obsidian-pdf-exporter && ope setup); 1 on any other failure.
EOF
  exit "${1:-1}"
}

args=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --help|-h) usage 0 ;;
    --engine|--css)
      echo "Error: $1 was removed: md2pdf renders with ope only (style it with --template)" >&2
      exit 1 ;;
    *) args+=("$1"); shift ;;
  esac
done
[[ ${#args[@]} -eq 0 ]] && usage

exec python3 "$SCRIPT_DIR/ope_pdf.py" "${args[@]}"
