#!/usr/bin/env python3
"""Japanese prose-quality check for the report (backs gate C2/prose).

The other checks ask whether the report is *true*: hashes intact, URLs
alive, quotes verbatim, versions attributable. None of them ask whether
it is *readable*. For a Japanese-language deliverable that is a real
gap — a technically correct report that mixes ですます and である, runs
200-character sentences, or leaves half-width katakana in is not
something you hand a customer.

Core rules — pure Python, deterministic, offline, always run
------------------------------------------------------------

The four rules textlintrc.json configures from the ja-technical-writing
preset are implemented here with the stdlib alone, so CI, air-gapped
installs and Antigravity get a real verdict instead of a notice:

  no-mix-dearu-desumasu  a sentence in the non-preferred style. The
                         preferred style per context comes from
                         textlintrc.json's preferInBody / preferInList
                         (である in the shipped preset); with no
                         preference set, the minority style is flagged
                         when both occur.
  sentence-length        a sentence longer than sentence-length.max
                         (120) characters.
  max-ten                more than max-ten.max (3) 読点 「、」 in one
                         sentence.
  no-hankaku-kana        half-width katakana (U+FF61-U+FF9F).

textlintrc.json stays the single authority for the limits and the
preferred style: this script reads them from it, and falls back to the
values above only when the file is missing or unreadable.

What must never be checked, and why:

  BlockQuote  the report's attributed evidence quotes. They must match
              findings verbatim (quotecheck.py) — "improving" the wording
              of quoted evidence is falsification, not editing. A
              150-character sentence lifted from a Red Hat KB is not
              localize's prose problem.
  CodeBlock   fenced and indented: commands and captured output.
  Code        inline identifiers — NVRs, symbols, file:line, flags. Their
              characters still count toward sentence length (an inline
              command is part of the sentence the reader has to get
              through), but nothing inside one is ever flagged: no
              katakana, 読点, sentence break or style ending is read from
              it.
  Table       the References / Execution Metadata tables are identifiers,
              not prose.
  Header      headings stay English by contract (gate C2/section reads
              them), so Japanese rules have no business there.

How it reads Markdown: a line-oriented block scan (front matter, fenced
and indented code, HTML comments and blocks, blockquotes with their lazy
continuation lines, tables, ATX and setext headings, thematic breaks,
link reference definitions), then paragraphs and list items are joined
into prose units and split into sentences at 。．！？ outside 「」『』（）.
Inline markup is removed before any rule runs — links keep their text,
images their alt text, emphasis markers vanish — with every remaining
character mapped back to its source line and column, so a FAIL points
at the line to edit.

Optional secondary backend: textlint
------------------------------------

If a `textlint` binary is on PATH, it also runs with textlintrc.json and
contributes the rest of the ja-technical-writing preset (doubled 助詞,
spacing, …). Its findings on the four core rules are dropped — the core
already covered them, and a duplicate would read as two defects. Absent
textlint is silent: the core verdict is complete without it. Installed
but unusable (exit code other than 0/1, no JSON) is a warning, never a
skip — the core rules ran regardless. `npx` is deliberately not tried:
`npx --no-install textlint` fails on every box that has node but not
textlint, which would turn a silent optional backend into a standing
warning.

Two preset rules are turned off in textlintrc.json, on purpose:

  ja-no-weak-phrase        It flags hedging ("〜の可能性がある"). In JANUS
                           hedging is often *correct*: a LOW-confidence
                           hypothesis is supposed to read as uncertain.
  max-kanji-continuous-len Fires constantly on Red Hat product and
                           subsystem names.

This check never rewrites the report. A fixer would mutate prose that
chain.py has sealed and quotecheck.py cross-checks, and it would break
the standing rule that the lead never patches the report itself.
Violations go back under C2/prose to localize, which wrote the Japanese —
not to synthesize, whose English draft is not where the defect lives.

Notices are reserved for "not applicable": no case.yaml, an English
report, no report yet. Each prints `notice:` and exits 0.

Usage: python3 prosecheck.py cases/<id>
Exit: 0 clean (or not applicable), 1 prose problems, 2 usage error.
Stdlib-only, like chain.py.
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "textlintrc.json"
TIMEOUT = 120
DEFAULT_LANGUAGE = "en"
SEVERITY_ERROR = 2

PRESET = "ja-technical-writing"
CORE_RULES = ("no-mix-dearu-desumasu", "sentence-length", "max-ten", "no-hankaku-kana")

DEFAULTS = {
    "sentence_max": 120,
    "ten_max": 3,
    "prefer_body": "である",
    "prefer_list": "である",
}

DEARU = "である"
DESUMASU = "ですます"

# Stand-in for each character of an inline code span or bare URL: it
# keeps the sentence length honest while hiding the content from every
# rule. Private Use Area, so no rule pattern can ever match it.
MASK = "\ue000"

HANKAKU_KANA = re.compile("[\uff61-\uff9f]+")
TERMINATORS = "。．！？"
OPENERS = "「『（(【"
CLOSERS = "」』）)】"
TRAILING = "。．！？!?.　 " + CLOSERS + "\"'”’"

DESUMASU_END = re.compile(
    r"(?:です|ます|ました|ません|ませんでした|でした|ましょう|でしょう)(?:か|ね|よ)?$"
)
DEARU_END = re.compile(
    r"(?:である|であった|であろう|ではない|ではなかった|だ|だった|だろう|る|た|ない|なかった)$"
)

INSTALL_HINT = (
    "npm install -g textlint textlint-rule-preset-ja-technical-writing "
    "textlint-filter-rule-node-types"
)

# --- Markdown block patterns -------------------------------------------------

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
ATX = re.compile(r"^ {0,3}#{1,6}(?:\s|$)")
SETEXT = re.compile(r"^ {0,3}(?:=+|-+)\s*$")
THEMATIC = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
BLOCKQUOTE = re.compile(r"^\s*>")
LIST_ITEM = re.compile(r"^(\s*)(?:[-*+]|\d{1,9}[.)])(?:[ \t]+|$)(?:\[[ xX]\][ \t]+)?")
TABLE_DELIM = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
LINK_REF_DEF = re.compile(r"^ {0,3}\[[^\]^][^\]]*\]:\s")
HTML_BLOCK = re.compile(r"^ {0,3}</?[A-Za-z][\w-]*(?:\s[^>]*)?/?>")
HTML_COMMENT_OPEN = "<!--"

# --- Inline patterns (order matters: code before links before emphasis) ------

INLINE = re.compile(
    r"(?P<code>(?P<ticks>`+)(?P<codetext>.+?)(?P=ticks))"
    r"|(?P<image>!\[(?P<alt>[^\]]*)\]\([^)]*\))"
    r"|(?P<link>\[(?P<linktext>[^\]]+)\](?:\([^)]*\)|\[[^\]]*\]))"
    r"|(?P<autolink><https?://[^>]+>)"
    r"|(?P<url>https?://[\x21-\x7e]+)"
    r"|(?P<footref>\[\^[^\]]+\])"
    r"|(?P<tag></?[A-Za-z][\w-]*(?:\s[^>]*)?/?>)"
    r"|(?P<escape>\\(?P<escaped>[!-/:-@\[-`{-~]))"
    r"|(?P<emph>\*{1,3}|_{2,3}|~~)"
)


def report_language(case_dir):
    """Read `report_language` from case.yaml without a yaml dependency.

    Returns the declared language, DEFAULT_LANGUAGE when the field is
    absent, or None when there is no case.yaml to read."""
    case_yaml = Path(case_dir) / "case.yaml"
    if not case_yaml.is_file():
        return None
    m = re.search(
        r"^report_language:\s*[\"']?([A-Za-z][A-Za-z-]*)",
        case_yaml.read_text(encoding="utf-8"),
        re.M,
    )
    return m.group(1).lower() if m else DEFAULT_LANGUAGE


def load_config(path=CONFIG):
    """The core-rule settings, read from textlintrc.json.

    Falls back to DEFAULTS key by key, so a config that drops one rule's
    options does not silently disable the others."""
    settings = dict(DEFAULTS)
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    preset = (data.get("rules") or {}).get(f"preset-{PRESET}") or {}
    if not isinstance(preset, dict):
        return settings

    def option(rule, key):
        value = preset.get(rule)
        return value.get(key) if isinstance(value, dict) else None

    for rule, key, name in (
        ("sentence-length", "max", "sentence_max"),
        ("max-ten", "max", "ten_max"),
    ):
        value = option(rule, key)
        if isinstance(value, int) and value > 0:
            settings[name] = value
    mix = preset.get("no-mix-dearu-desumasu")
    if isinstance(mix, dict):
        for key, name in (("preferInBody", "prefer_body"), ("preferInList", "prefer_list")):
            if key in mix:
                value = mix[key]
                settings[name] = value if value in (DEARU, DESUMASU) else None
    return settings


# --- Markdown → prose units ---------------------------------------------------


def clean_inline(text, base=0):
    """Strip inline markup. Returns [(char, column)] — column is the
    1-based position of the character in the source line."""
    out = []
    pos = 0
    for m in INLINE.finditer(text):
        for i in range(pos, m.start()):
            out.append((text[i], base + i + 1))
        if m.group("code") is not None:
            start = m.start("codetext")
            out.extend((MASK, base + start + 1) for _ in m.group("codetext"))
        elif m.group("image") is not None:
            out.extend(clean_inline(m.group("alt"), base + m.start("alt")))
        elif m.group("link") is not None:
            out.extend(clean_inline(m.group("linktext"), base + m.start("linktext")))
        elif m.group("url") is not None or m.group("autolink") is not None:
            out.extend((MASK, base + m.start() + 1) for _ in m.group(0))
        elif m.group("escape") is not None:
            out.append((m.group("escaped"), base + m.start("escaped") + 1))
        # footref, tag, emph: dropped
        pos = m.end()
    for i in range(pos, len(text)):
        out.append((text[i], base + i + 1))
    return out


def table_lines(lines):
    """Indices of every line that belongs to a table."""
    marked = set()
    for i, line in enumerate(lines):
        if line.lstrip().startswith("|"):
            marked.add(i)
        if i and TABLE_DELIM.match(line) and "|" in lines[i - 1] and "-" in line:
            marked.update((i - 1, i))
            j = i + 1
            while j < len(lines) and lines[j].strip() and "|" in lines[j]:
                marked.add(j)
                j += 1
    return marked


def prose_units(text):
    """Split a Markdown document into prose units.

    Returns [(context, [(lineno, line_text, prose_start)])], context
    being "body" or "list" and prose_start the column where the prose
    begins (past a list marker or indentation). Everything that is not prose is dropped here, so no rule can
    ever see it."""
    lines = text.splitlines()
    tables = table_lines(lines)
    units = []
    current = []
    context = "body"
    in_list = False
    fence = None
    in_comment = False
    in_quote = False
    in_indented_code = False
    prev_blank = True

    def flush():
        nonlocal current
        if current:
            units.append((context, current))
        current = []

    i = 0
    # YAML front matter
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                i = j + 1
                break

    while i < len(lines):
        line = lines[i]
        lineno = i + 1
        i += 1
        blank = not line.strip()

        if fence:
            m = FENCE.match(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) \
                    and not line.strip()[len(m.group(1)):].strip():
                fence = None
            prev_blank = False
            continue
        if in_comment:
            if "-->" in line:
                in_comment = False
            prev_blank = False
            continue
        if in_indented_code:
            if blank or line.startswith(("    ", "\t")):
                continue
            in_indented_code = False

        if blank:
            flush()
            in_quote = False
            prev_blank = True
            continue

        m = FENCE.match(line)
        if m:
            flush()
            fence = m.group(1)
            prev_blank = False
            continue
        if line.lstrip().startswith(HTML_COMMENT_OPEN):
            flush()
            if "-->" not in line:
                in_comment = True
            prev_blank = False
            continue
        if in_quote or BLOCKQUOTE.match(line):
            # A blockquote swallows its lazy continuation lines up to the
            # next blank line, exactly as CommonMark renders them.
            flush()
            in_quote = True
            prev_blank = False
            continue
        if (i - 1) in tables:
            flush()
            prev_blank = False
            continue
        if line.startswith(("    ", "\t")) and prev_blank and not in_list:
            flush()
            in_indented_code = True
            continue
        if ATX.match(line):
            flush()
            in_list = False
            prev_blank = False
            continue
        if SETEXT.match(line) and current and not in_list_item(current):
            # The paragraph above was a setext heading.
            current = []
            prev_blank = False
            continue
        if THEMATIC.match(line):
            flush()
            prev_blank = False
            continue
        if LINK_REF_DEF.match(line) or HTML_BLOCK.match(line):
            flush()
            prev_blank = False
            continue

        m = LIST_ITEM.match(line)
        if m:
            flush()
            in_list = True
            context = "list"
            current = [(lineno, line, m.end())]
            prev_blank = False
            continue
        if prev_blank and not line.startswith((" ", "\t")):
            in_list = False
            context = "body"
        if not current:
            context = "list" if in_list else "body"
        stripped = len(line) - len(line.lstrip())
        current.append((lineno, line, stripped))
        prev_blank = False
    flush()
    return units


def in_list_item(unit):
    return bool(unit) and LIST_ITEM.match(unit[0][1]) is not None


def unit_chars(unit):
    """Join a unit's lines into one character stream: [(char, line, col)].

    Lines join with nothing when either side of the break is non-ASCII
    (Japanese has no inter-word space) and with a space otherwise."""
    chars = []
    for lineno, line, start in unit:
        cleaned = clean_inline(line[start:].rstrip(), start)
        while cleaned and cleaned[0][0] in " \t":
            cleaned.pop(0)
        if not cleaned:
            continue
        if chars and chars[-1][0].isascii() and cleaned[0][0].isascii():
            chars.append((" ", chars[-1][1], chars[-1][2] + 1))
        chars.extend((c, lineno, col) for c, col in cleaned)
    return chars


def sentences(chars):
    """Split a character stream at sentence terminators that are not
    inside brackets. Returns [[(char, line, col)]], whitespace-trimmed."""
    result, current, depth = [], [], 0
    for item in chars:
        c = item[0]
        current.append(item)
        if c in OPENERS:
            depth += 1
        elif c in CLOSERS and depth:
            depth -= 1
        elif c in TERMINATORS and depth == 0:
            result.append(current)
            current = []
    if current:
        result.append(current)
    trimmed = []
    for s in result:
        while s and s[0][0].isspace():
            s = s[1:]
        while s and s[-1][0].isspace():
            s = s[:-1]
        if s:
            trimmed.append(s)
    return trimmed


def ending_style(text):
    """DESUMASU, DEARU, or None for a sentence's closing form."""
    core = text.rstrip(TRAILING)
    if DESUMASU_END.search(core):
        return DESUMASU
    if DEARU_END.search(core):
        return DEARU
    return None


# --- the core checker ---------------------------------------------------------


def check_text(text, name="synthesis.md", settings=None):
    """Run the four core rules over a Markdown document.

    Returns a list of problem lines `name:line:col [rule] message`, sorted
    by position. Pure function: no I/O, so selftest drives it directly."""
    settings = settings or dict(DEFAULTS)
    found = []  # (line, col, rule, message)
    styled = {"body": [], "list": []}  # (style, line, col, ending)

    def rule_id(rule):
        return f"{PRESET}/{rule}"

    for context, unit in prose_units(text):
        chars = unit_chars(unit)
        for s in sentences(chars):
            string = "".join(c for c, _, _ in s)
            line, col = s[0][1], s[0][2]
            if len(string) > settings["sentence_max"]:
                found.append((line, col, rule_id("sentence-length"),
                              f"sentence is {len(string)} characters "
                              f"(max {settings['sentence_max']})"))
            ten = string.count("、")
            if ten > settings["ten_max"]:
                found.append((line, col, rule_id("max-ten"),
                              f"{ten} 読点 「、」 in one sentence "
                              f"(max {settings['ten_max']})"))
            style = ending_style(string)
            if style:
                tail = string.rstrip(TRAILING)[-6:] or string[-6:]
                styled[context].append((style, s[-1][1], s[-1][2], tail))
        joined = "".join(c for c, _, _ in chars)
        for m in HANKAKU_KANA.finditer(joined):
            _, line, col = chars[m.start()]
            found.append((line, col, rule_id("no-hankaku-kana"),
                          f"half-width katakana \"{m.group(0)}\" — use full-width"))

    for context, key in (("body", "prefer_body"), ("list", "prefer_list")):
        entries = styled[context]
        totals = {DEARU: 0, DESUMASU: 0}
        for style, *_ in entries:
            totals[style] += 1
        prefer = settings.get(key)
        if prefer is None:
            if not (totals[DEARU] and totals[DESUMASU]):
                continue
            prefer = DEARU if totals[DEARU] >= totals[DESUMASU] else DESUMASU
        other = DESUMASU if prefer == DEARU else DEARU
        label = "本文" if context == "body" else "箇条書き"
        for style, line, col, tail in entries:
            if style != other:
                continue
            found.append((line, col, rule_id("no-mix-dearu-desumasu"),
                          f"{label}: \"{prefer}\"調 expected, found \"{other}\"調: "
                          f"\"{tail}\" Total: {DEARU} : {totals[DEARU]} "
                          f"{DESUMASU}: {totals[DESUMASU]}"))

    found.sort(key=lambda f: (f[0], f[1], f[2]))
    return [f"{name}:{line}:{col} [{rule}] {msg}" for line, col, rule, msg in found]


# --- optional secondary backend: textlint -------------------------------------


def textlint_command():
    """The textlint invocation, or None if no textlint binary is on PATH."""
    if shutil.which("textlint"):
        return ["textlint"]
    return None


def parse_results(payload):
    """Turn textlint's `-f json` payload into (problems, warnings).

    Payload shape: [{"filePath": ..., "messages": [{"line", "column",
    "message", "ruleId", "severity"}]}]."""
    problems, warnings = [], []
    for result in json.loads(payload or "[]"):
        name = Path(result.get("filePath", "synthesis.md")).name
        for msg in result.get("messages", []):
            where = f"{name}:{msg.get('line', '?')}:{msg.get('column', '?')}"
            rule = msg.get("ruleId") or "textlint"
            text = " ".join(str(msg.get("message", "")).split())
            line = f"{where} [{rule}] {text}"
            if msg.get("severity", SEVERITY_ERROR) >= SEVERITY_ERROR:
                problems.append(line)
            else:
                warnings.append(line)
    return problems, warnings


def is_core(problem):
    """True when a textlint line reports one of the rules the core owns."""
    m = re.search(r"\[([^\]]+)\]", problem)
    return bool(m) and m.group(1).rsplit("/", 1)[-1] in CORE_RULES


def run_textlint(report):
    """Returns (problems, warnings) from textlint, minus the core rules.

    Absent textlint → ([], []): the backend is optional and its absence
    says nothing about the report. Present but unusable → a warning."""
    cmd = textlint_command()
    if cmd is None or not CONFIG.is_file():
        return [], []
    try:
        proc = subprocess.run(
            cmd + ["-c", str(CONFIG), "-f", "json", str(report)],
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return [], [f"textlint could not run ({e}) — core rules only ({INSTALL_HINT})"]

    # textlint's contract: 0 = clean, 1 = lint problems reported. Anything
    # else, or no JSON at all, means it did not inspect the report — most
    # often the preset or filter package is missing.
    stdout = (proc.stdout or "").strip()
    if proc.returncode not in (0, 1) or not stdout:
        detail = " ".join((proc.stderr or "").split())[:200]
        detail = detail or f"exit {proc.returncode}, no output"
        return [], [f"textlint could not run ({detail}) — core rules only ({INSTALL_HINT})"]
    try:
        problems, warnings = parse_results(stdout)
    except (json.JSONDecodeError, AttributeError, TypeError):
        detail = " ".join(stdout.split())[:200]
        return [], [f"textlint output unreadable ({detail}) — core rules only"]
    return (
        [p for p in problems if not is_core(p)],
        [w for w in warnings if not is_core(w)],
    )


def run(case_dir):
    """Returns (problems, warnings, notices).

    A notice means "not applicable, not checked" — the caller exits 0.
    Otherwise the core rules always run; textlint adds to them when
    installed."""
    case_dir = Path(case_dir)
    report = case_dir / "results" / "synthesis.md"

    language = report_language(case_dir)
    if language is None:
        return [], [], [f"no case.yaml in {case_dir} — prose check skipped"]
    if language != "ja":
        return [], [], [f"report_language: {language} — Japanese prose check skipped"]
    if not report.is_file():
        return [], [], [f"no report yet at {report} — prose check skipped"]

    text = report.read_text(encoding="utf-8")
    problems = check_text(text, report.name, load_config())
    extra, warnings = run_textlint(report)
    return problems + extra, warnings, []


def style_polarity_hint(problems):
    """Tell a genuinely mixed report apart from a consistent one in the
    wrong polarity.

    Every sentence of the non-preferred style is its own violation, so a
    report written wholly in the style the preset does not want produces
    dozens of `no-mix-dearu-desumasu` FAILs that read like mixing. The
    tell is the running total each message carries: zero occurrences of
    the preferred form means nothing is mixed — the writing and the
    preset simply disagree, and the fix is one style conversion, not a
    hunt for stray sentences.

    Returns a hint string, or None when the totals do not say this.
    """
    mixed = [p for p in problems if "no-mix-dearu-desumasu" in p]
    for problem in mixed:
        match = re.search(r"Total:\s*(である|ですます)\s*:\s*0(?!\d)", problem)
        if not match:
            continue
        absent = match.group(1)
        present = "ですます" if absent == "である" else "である"
        return (
            f"{len(mixed)} of these are no-mix-dearu-desumasu with "
            f"'{absent}' at zero — the report is internally consistent in "
            f"{present}調, not mixed. That is the opposite polarity to "
            "textlintrc.json's no-mix-dearu-desumasu.preferInBody / "
            ".preferInList. Before sending back a whole-report rewrite, "
            "check the localize brief for a style instruction contradicting "
            "the preset (SKILL.md step 6a: the brief must not name a style)."
        )
    return None


def main(argv):
    if len(argv) != 2:
        print("usage: prosecheck.py cases/<id>")
        return 2
    case_dir = Path(argv[1])
    if not case_dir.is_dir():
        print(f"error: no such case directory: {case_dir}")
        return 2

    problems, warnings, notices = run(case_dir)
    for n in notices:
        print(f"notice: {n}")
    for w in warnings:
        print(f"warning: {w}")
    # Before the FAIL flood, not after it: the polarity case produces
    # dozens of lines, and a hint printed under all of them is a hint
    # nobody reads.
    hint = style_polarity_hint(problems)
    if hint:
        print(f"hint: {hint}")
    for p in problems:
        print(f"FAIL: {p}")

    if problems:
        print(
            f"{len(problems)} prose issue(s) in the Japanese report — "
            "send back to localize under C2/prose"
        )
        return 1
    if not notices:
        print("OK: Japanese report prose passes the ja-technical-writing core rules")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
