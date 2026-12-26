#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
DEFAULT_CSS="$SCRIPT_DIR/../css/default.css"

usage() {
  cat >&2 <<'EOF'
Usage: md2pdf.sh INPUT.md [OUTPUT.pdf] [--engine auto|obsidian|pandoc] [options]
  OUTPUT defaults to INPUT with .pdf extension
  --engine auto      Obsidian if its app + CLI are usable, else pandoc (default)
  --engine obsidian  render through the running Obsidian app (fails if unavailable)
  --engine pandoc    pandoc + weasyprint with the bundled CSS
  pandoc options:    --css FILE
  obsidian options:  --vault NAME --page-size A4 --landscape
                     --margin default|minimal|none --scale 10-100 --include-name
EOF
  exit 1
}

input=""
output=""
engine="auto"
css="$DEFAULT_CSS"
obs_args=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --engine) engine="$2"; shift 2 ;;
    --css) css="$2"; shift 2 ;;
    --vault|--page-size|--margin|--scale|--timeout) obs_args+=("$1" "$2"); shift 2 ;;
    --landscape|--include-name) obs_args+=("$1"); shift ;;
    --help|-h) usage ;;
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

run_pandoc() {
  pandoc "$input" -o "$output" \
    --pdf-engine=weasyprint \
    --css="$css"
  echo "$output"
}

case "$engine" in
  pandoc) run_pandoc ;;
  obsidian)
    exec python3 "$SCRIPT_DIR/obsidian_pdf.py" "$input" "$output" ${obs_args[@]+"${obs_args[@]}"}
    ;;
  auto)
    rc=0
    python3 "$SCRIPT_DIR/obsidian_pdf.py" "$input" "$output" ${obs_args[@]+"${obs_args[@]}"} || rc=$?
    if [[ $rc -eq 2 ]]; then
      echo "md2pdf: falling back to pandoc + weasyprint" >&2
      run_pandoc
    else
      exit $rc
    fi
    ;;
  *) echo "Unknown engine: $engine" >&2; usage ;;
esac
