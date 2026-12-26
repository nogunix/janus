#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEFAULT_CSS="$SCRIPT_DIR/../css/default.css"

usage() {
  cat >&2 <<'EOF'
Usage: md2pdf.sh INPUT.md [OUTPUT.pdf] [--engine auto|ope|pandoc|obsidian] [options]
  OUTPUT defaults to INPUT with .pdf extension
  --engine auto      ope if installed, else pandoc (default; never starts Obsidian)
  --engine ope       ope (obsidian-pdf-exporter): Obsidian syntax, headless (fails if not installed)
  --engine pandoc    pandoc + weasyprint with the bundled CSS
  --engine obsidian  render through the running Obsidian app (fails if unavailable)
  common options:    --asset-root DIR --timeout SEC (ope / obsidian)
  ope options:       --title TEXT --no-toc --template NAME|PATH
  pandoc options:    --css FILE (with auto, an explicit --css selects pandoc)
  obsidian options:  --vault NAME --page-size A4 --landscape
                     --margin default|minimal|none --scale 10-100 --include-name
EOF
  exit "${1:-1}"
}

input=""
output=""
engine="auto"
css="$DEFAULT_CSS"
css_set=0
common_args=()
ope_args=()
obs_args=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --engine) engine="$2"; shift 2 ;;
    --css) css="$2"; css_set=1; shift 2 ;;
    --asset-root|--timeout) common_args+=("$1" "$2"); shift 2 ;;
    --title|--template) ope_args+=("$1" "$2"); shift 2 ;;
    --no-toc) ope_args+=("$1"); shift ;;
    --vault|--page-size|--margin|--scale) obs_args+=("$1" "$2"); shift 2 ;;
    --landscape|--include-name) obs_args+=("$1"); shift ;;
    --help|-h) usage 0 ;;
    -*) echo "Unknown option: $1" >&2; usage ;;
    *)
      if [[ -z "$input" ]]; then input="$1"
      elif [[ -z "$output" ]]; then output="$1"
      else usage
      fi
      shift
      ;;
  esac
done

[[ -z "$input" ]] && usage
[[ ! -f "$input" ]] && echo "Error: $input not found" >&2 && exit 1
[[ -z "$output" ]] && output="${input%.md}.pdf"

# A stylesheet only applies to pandoc: never drop one silently.
if [[ $css_set -eq 1 ]]; then
  case "$engine" in
    auto) engine="pandoc" ;;
    ope|obsidian) echo "Error: --css applies to the pandoc engine only (style ope with --template, Obsidian with a vault CSS snippet)" >&2; exit 1 ;;
  esac
fi

run_pandoc() {
  pandoc "$input" -o "$output" \
    --pdf-engine=weasyprint \
    --css="$css"
  echo "$output"
}

run_ope() {
  python3 "$SCRIPT_DIR/ope_pdf.py" "$input" "$output" \
    ${common_args[@]+"${common_args[@]}"} ${ope_args[@]+"${ope_args[@]}"}
}

case "$engine" in
  pandoc) run_pandoc ;;
  ope) run_ope ;;
  obsidian)
    exec python3 "$SCRIPT_DIR/obsidian_pdf.py" "$input" "$output" \
      ${common_args[@]+"${common_args[@]}"} ${obs_args[@]+"${obs_args[@]}"}
    ;;
  auto)
    rc=0
    run_ope || rc=$?
    # 3 = ope not installed / cannot start, before any export. Every other
    # failure (bad option, export error) is returned as is.
    if [[ $rc -eq 3 ]]; then
      echo "md2pdf: falling back to pandoc + weasyprint" >&2
      run_pandoc
    else
      exit $rc
    fi
    ;;
  *) echo "Unknown engine: $engine" >&2; usage ;;
esac
