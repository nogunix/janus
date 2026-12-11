#!/usr/bin/env python3
"""The lead's mechanical pipeline steps as one CLI.

SKILL.md used to walk the lead through about fifteen mechanical steps by
hand: copy the Stage contract verbatim into every brief with three
placeholders substituted, poll `ls findings/*.md`, run `chain.py verify /
seal / lock`, paste `anchors.py` stdout into the synthesize brief, run
`gates.py`, call `chain.py close`. Each hand-copy was a place to drift —
a clipped anchor map, a contract with `<skill-dir>` left unexpanded, a
fifth follow-up stage nobody counted. This script does those steps the
same way every time and leaves the lead only the judgment calls.

    pipeline.py init <case-id> --mode theme|artifact [options]
    pipeline.py brief <case-dir> <stage> [--after P | --supplement-of P]
    pipeline.py status <case-dir> [--json]
    pipeline.py freeze <case-dir> [--failed STAGE ... --reason TEXT]
    pipeline.py handoff <case-dir> --status done|needs_human [--skip CHECK ...]

init     writes cases/<id>/case.yaml (+ artifacts/ audit/ findings/
         results/), runs caselint.py on it, and seals it. Refuses to
         overwrite an existing case.yaml — after intake, case.yaml changes
         only through tracked Edit calls.
brief    renders a stage brief deterministically and writes a copy to
         cases/<id>/audit/briefs/<output-stem>.md. Investigation stages get
         the Stage contract copied verbatim out of SKILL.md with `<id>`,
         `<stage>` and `<skill-dir>` resolved; doc-search and source-trace
         get the absolute paths of their tool playbooks
         (references/playbook-*.md), and doc-search also of
         references/doc-search-{azure,aws}.md when the case touches that
         platform; synthesize gets the report template matching the case's
         `mode:` (references/report-template-<mode>.md) and the revision
         procedure; synthesize and localize get the path of
         audit/anchor-map.tsv. Each new investigation run is charged
         against the case's budget (`max_stage_runs`, default 8) and its
         follow-up depth (`max_depth`, default 3); a run over budget is
         refused, exit 1. Re-briefing the same output (a resumed or
         relaunched stage, a synthesize send-back) is free.
status   compares the briefed (active) stages against findings/*.md on
         disk, lists composed stages never launched, reports the remaining
         budget, and runs `findings.py digest`. Exit 0 when every active
         stage has its file, 3 while one is outstanding, 1 on a lint FAIL.
freeze   refuses while an active stage has no findings file (unless named
         with --failed, which records an audit note instead), then runs
         `findings.py lint`, `chain.py verify`, saves `anchors.py` output
         to audit/anchor-map.tsv, and runs `chain.py seal` and `lock`.
handoff  checks review-queue/{DONE,NEEDS_HUMAN}_<id>.md exists; for `done`
         also requires `gates.py` to exit 0 and `sendback.py status` not to
         ESCALATE; then runs `chain.py close`.

Briefs live in audit/briefs/, a subdirectory, on purpose: the evidence
chain and the fan-in lock cover audit/* (top-level files) only, so the
synthesize brief written after `freeze` never fights the lock, and the
briefs themselves are the ledger of which stage runs were spent. Each
brief opens with a `<!-- pipeline: {...} -->` line carrying its stage,
output, depth and parent; `status` and the budget read those lines and
nothing else.

Every check is reused, never reimplemented: caselint/findings/approvalcheck
are imported, chain/anchors/gates/sendback run as their own CLIs so their
refusal semantics (e.g. `chain.py seal` refusing an out-of-band change)
stay exactly what they are on the command line.

Stdlib-only, offline.
"""

import argparse
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL_DIR = HERE.parent
SKILL_MD = SKILL_DIR / "SKILL.md"
REFERENCES = SKILL_DIR / "references"

REPORT_STAGES = ("synthesize", "localize")
# The composition table in SKILL.md, one track at a time. A track maps to
# stages, not to a whole pipeline expression, so combinations compose.
TRACK_STAGES = {
    "documentation": ("doc-search",),
    "source": ("source-trace",),
    "debug": ("crash-analyze",),
    "github": ("github-trace",),
    "jira": ("jira-trace",),
    "iac": ("iac-author",),
    "sno": ("iac-author", "lab-verify"),
    "vm": ("iac-author", "lab-verify"),
}
DYNAMIC_STAGES = ("lab-verify",)
BRIEFS = "audit/briefs"
ANCHOR_MAP = "audit/anchor-map.tsv"
META_RE = re.compile(r"^<!-- pipeline: (\{.*\}) -->$")
STAGE_ROW_RE = re.compile(r"^\| \*\*([a-z-]+)\*\* \|")
CONTRACT_RE = re.compile(r"```\n(Stage contract:\n.*?)```", re.S)
# Platform layers doc-search loads only when the case touches them.
PLATFORMS = {
    "azure": (
        re.compile(r"\bARO\b|\bazure\b", re.I),
        "doc-search-azure.md",
        "ARO/Azure",
    ),
    "aws": (
        re.compile(r"\bROSA\b|\bAWS\b|\bGPU\b|\bEC2\b|\bbedrock\b", re.I),
        "doc-search-aws.md",
        "ROSA/AWS",
    ),
}
# Tool playbooks a stage reads before its first call to those tools
# (progressive disclosure: the mechanics live in references/, the agent
# keeps an index). (file, what it covers).
STAGE_PLAYBOOKS = {
    "doc-search": (
        ("playbook-okp.md", "okp-mcp"),
        ("playbook-rh-security.md", "rh-security-mcp / rh-api-mcp / rh-docs"),
    ),
    "source-trace": (("playbook-casket.md", "casket-mcp"),),
}
REPORT_MODES = ("artifact", "theme")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(script, *args):
    """A sibling script as its own CLI: (exit code, combined output)."""
    proc = subprocess.run(
        [sys.executable, str(HERE / script)] + [str(a) for a in args],
        capture_output=True,
        text=True,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class PipelineError(Exception):
    """A refusal: the message says what to do instead."""


# --- reading the skill and the case --------------------------------------

def roster():
    """Pipeline-stage names, in table order, from SKILL.md — the same table
    validate.py checks against agents/, so a new stage needs no edit here."""
    stages, in_table = [], False
    for line in SKILL_MD.read_text(encoding="utf-8").splitlines():
        if line.startswith("| Stage | Role"):
            in_table = True
            continue
        if in_table:
            m = STAGE_ROW_RE.match(line)
            if m:
                stages.append(m.group(1))
            elif not line.startswith("|---"):
                break
    return stages


def investigation_stages():
    return [s for s in roster() if s not in REPORT_STAGES]


def stage_contract():
    """The Stage contract block from SKILL.md, verbatim."""
    m = CONTRACT_RE.search(SKILL_MD.read_text(encoding="utf-8"))
    if not m:
        raise PipelineError(f"no ``` Stage contract: ``` block found in {SKILL_MD}")
    return m.group(1).rstrip("\n")


def load_case(case_dir):
    case_yaml = Path(case_dir) / "case.yaml"
    if not case_yaml.is_file():
        raise PipelineError(f"no case.yaml in {case_dir} — run `pipeline.py init` first")
    case = _load("caselint").parse_yaml(case_yaml.read_text(encoding="utf-8"))
    return case if isinstance(case, dict) else {}


def budget(case):
    return _load("caselint").budget(case)


def report_language(case):
    lang = case.get("report_language")
    return str(lang).strip().lower() if lang else "en"


def composed(case):
    """Stages the case's tracks compose, in roster order."""
    wanted = set()
    if case.get("mode") == "artifact":
        wanted.add("crash-analyze")
    tracks = case.get("tracks") or []
    if isinstance(tracks, str):
        tracks = [tracks]
    for track in tracks:
        wanted.update(TRACK_STAGES.get(track, ()))
    stages = [s for s in investigation_stages() if s in wanted]
    stages.append("synthesize")
    if report_language(case) != "en":
        stages.append("localize")
    return stages


def platforms(case):
    """Platform layers the case text names (theme, question, title,
    version_scope products, objectives)."""
    parts = [str(case.get(k, "")) for k in ("theme", "question", "title", "platform")]
    scope = case.get("version_scope")
    if isinstance(scope, dict):
        parts.extend(scope.keys())
    objectives = case.get("objectives")
    if isinstance(objectives, list):
        parts.extend(str(o) for o in objectives)
    text = " ".join(parts)
    return [name for name, (rx, _, _) in PLATFORMS.items() if rx.search(text)]


def runs(case_dir):
    """Every brief written so far, from the meta line each one opens with."""
    out = []
    for path in sorted((Path(case_dir) / BRIEFS).glob("*.md")):
        first = path.read_text(encoding="utf-8").split("\n", 1)[0]
        m = META_RE.match(first)
        if not m:
            continue
        try:
            meta = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        meta["brief"] = f"{BRIEFS}/{path.name}"
        out.append(meta)
    return out


def investigation_runs(case_dir):
    return [r for r in runs(case_dir) if r.get("stage") not in REPORT_STAGES]


# --- init ------------------------------------------------------------------

def _scalar(value):
    """A YAML scalar caselint's parser reads back as the same string."""
    text = str(value)
    if re.fullmatch(r"[\w./+-][\w ./+()-]*", text) and ": " not in text:
        return text
    return json.dumps(text, ensure_ascii=False)


def render_case(args, case_id):
    lines = [
        f"id: {case_id}",
        f"received_at: {datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"mode: {args.mode}",
        "status: intake",
    ]
    if args.theme:
        lines.append("theme: >")
        lines.extend(f"  {line}" for line in args.theme.strip().splitlines() if line.strip())
    if args.vmcore or args.coredump:
        lines.append("artifacts:")
        if args.vmcore:
            lines.append(f"  vmcore: {_scalar(args.vmcore)}")
        if args.coredump:
            lines.append(f"  coredump: {_scalar(args.coredump)}")
    if args.tracks:
        tracks = [t.strip() for t in args.tracks.split(",") if t.strip()]
        lines.append(f"tracks: [{', '.join(tracks)}]")
    if args.scope:
        lines.append("version_scope:")
        for item in args.scope:
            product, _, versions = item.partition("=")
            vs = ", ".join(json.dumps(v.strip()) for v in versions.split(",") if v.strip())
            lines.append(f"  {product.strip()}: [{vs}]")
    if args.objective:
        lines.append("objectives:")
        lines.extend(f"  - {_scalar(o)}" for o in args.objective)
    if args.related_case:
        lines.append(f"related_cases: [{', '.join(args.related_case)}]")
    if args.report_language:
        lines.append(f"report_language: {args.report_language}")
    if args.max_stage_runs is not None:
        lines.append(f"max_stage_runs: {args.max_stage_runs}")
    if args.max_depth is not None:
        lines.append(f"max_depth: {args.max_depth}")
    return "\n".join(lines) + "\n"


# A GitHub reference the case question itself names: a github.com URL, an
# owner/repo#N or bare #N, "PR"/"pull request"/"issue" with a number, or a
# 7-40 hex commit SHA with at least one digit.
GITHUB_REF = re.compile(
    r"github\.com/|[\w.-]+/[\w.-]+#\d+|(?<![\w&])#\d+\b"
    r"|\b(?:PR|pull request|issue)\s*#?\d+|\b(?=[0-9a-f]*\d)[0-9a-f]{7,40}\b",
    re.IGNORECASE)


def github_upfront_warning(args):
    """github-trace is a conditional follow-up; warn when a case composes it
    up front with no GitHub reference in its question (issue #24)."""
    tracks = [t.strip() for t in (args.tracks or "").split(",")]
    if "github" not in tracks:
        return None
    text = "\n".join([args.theme or ""] + list(args.objective or []))
    if GITHUB_REF.search(text):
        return None
    return ("warning: tracks include github, but the theme and objectives name no "
            "GitHub PR, issue or commit. github-trace is a conditional follow-up: "
            "compose it at fan-in for a gap the initial stages cannot close "
            "(SKILL.md step 5), not up front. With casket connected it mostly "
            "duplicates source-trace on weaker branch-head pins.")


def cmd_init(args):
    case_dir = Path(args.cases_dir) / args.case_id
    case_yaml = case_dir / "case.yaml"
    if case_yaml.exists():
        raise PipelineError(
            f"{case_yaml} already exists — after intake, change case.yaml only "
            "with tracked Edit calls, never by regenerating it"
        )
    for sub in ("artifacts", "audit", "findings", "results"):
        (case_dir / sub).mkdir(parents=True, exist_ok=True)
    case_yaml.write_text(render_case(args, args.case_id), encoding="utf-8")
    print(f"wrote {case_yaml}")
    _load("chain").seal(case_dir, ["case.yaml"])
    rc, out = _run("caselint.py", case_dir)
    print(out.rstrip())
    if rc == 0:
        case = load_case(case_dir)
        print("composition: " + render_composition(case))
        warning = github_upfront_warning(args)
        if warning:
            print(warning)
    return rc


def render_composition(case):
    stages = composed(case)
    static = [s for s in stages if s not in REPORT_STAGES]
    head = ", ".join(static)
    tail = " | ".join(s for s in stages if s in REPORT_STAGES)
    if not static:
        return tail
    return (f"{{ {head} }} | {tail}" if len(static) > 1 else f"{head} | {tail}")


# --- brief -----------------------------------------------------------------

def _next_block(case_dir, parent):
    """First finding number for a new supplement of `parent`: the next
    block of 10 above every number its file and earlier supplements use,
    never below F20 (references/findings-format.md)."""
    fnd = _load("findings")
    top = 0
    findings_dir = Path(case_dir) / "findings"
    files = [findings_dir / f"{parent}.md"] + sorted(findings_dir.glob(f"{parent}-*-supplement.md"))
    for path in files:
        if path.is_file():
            for x in fnd.parse(path)[1]:
                top = max(top, int(re.sub(r"\D", "", x["id"]) or 0))
    return max(20, (top // 10 + 1) * 10)


def _output(case, stage, supplement_of, source):
    if stage == "synthesize":
        return "results/synthesis-en.md" if report_language(case) != "en" else "results/synthesis.md"
    if stage == "localize":
        return "results/synthesis.md"
    if supplement_of:
        tag = source or (stage if stage != supplement_of else "followup")
        return f"findings/{supplement_of}-{tag}-supplement.md"
    return f"findings/{stage}.md"


def _gate(case_dir, case, stage, existing):
    """Refusals that are not budget: preconditions SKILL.md states."""
    case_dir = Path(case_dir)
    if stage == "lab-verify":
        ac = _load("approvalcheck")
        _, files = ac.approval_files(case_dir)
        marked = [p for p in files
                  if ac.MARKER.search(p.read_text(encoding="utf-8", errors="replace"))]
        if not marked:
            raise PipelineError(
                f"lab-verify is a dynamic stage: no review-queue/APPROVE_{case_dir.name}.md "
                "carrying an APPROVED marker — present the approval request and wait "
                "for the human (SKILL.md step 4)"
            )
        if any(r.get("stage") == "iac-author" for r in existing) and not (
            case_dir / "findings" / "iac-author.md"
        ).is_file():
            raise PipelineError(
                "iac-author was launched but findings/iac-author.md is not on disk — "
                "lab-verify runs only after it exists"
            )
    if stage == "synthesize" and not (case_dir / ANCHOR_MAP).is_file():
        raise PipelineError(
            f"no {ANCHOR_MAP} — run `pipeline.py freeze {case_dir}` before briefing synthesize"
        )
    if stage == "localize":
        if report_language(case) == "en":
            raise PipelineError("report_language is en — localize is not composed")
        if not (case_dir / "results" / "synthesis-en.md").is_file():
            raise PipelineError(
                "results/synthesis-en.md is not on disk — launch localize after synthesize completes"
            )


def plan_run(case_dir, case, stage, after=None, supplement_of=None, source=None):
    """The meta for a new brief, or a PipelineError naming the refusal."""
    known = roster()
    if stage not in known:
        raise PipelineError(f"`{stage}` is not a pipeline stage ({', '.join(known)})")
    if source and not supplement_of:
        raise PipelineError("--source names a supplement; it needs --supplement-of")
    parent = supplement_of or after
    if parent and stage in REPORT_STAGES:
        raise PipelineError(f"{stage} is not a follow-up stage")
    existing = runs(case_dir)
    output = _output(case, stage, supplement_of, source)
    previous = [r for r in existing if r.get("output") == output]

    if previous and parent is None:
        # A relaunch of a run already paid for (resume, quota recovery,
        # synthesize send-back): same output, same depth, no new charge.
        meta = dict(previous[-1])
        meta.pop("brief", None)
        meta["relaunches"] = int(meta.get("relaunches", 0)) + 1
        meta["at"] = _now()
        _gate(case_dir, case, stage, existing)
        return meta, False
    if previous:
        raise PipelineError(
            f"{output} was already briefed — a same-stage follow-up is a supplement: "
            f"brief it with --supplement-of {supplement_of or stage} --source <tag>"
        )

    depth = 1
    if parent:
        parent_runs = [r for r in existing if r.get("stage") == parent
                       and not str(r.get("output", "")).endswith("-supplement.md")]
        parent_runs = parent_runs or [r for r in existing if r.get("stage") == parent]
        if parent_runs:
            depth = max(int(r.get("depth", 1)) for r in parent_runs) + 1
        elif (Path(case_dir) / "findings" / f"{parent}.md").is_file():
            depth = 2  # lead-written or pre-pipeline findings count as depth 1
        else:
            raise PipelineError(
                f"--{'supplement-of' if supplement_of else 'after'} {parent}: no brief and "
                f"no findings/{parent}.md — a follow-up needs the stage whose gap it closes"
            )

    if stage not in REPORT_STAGES:
        b = budget(case)
        used = len(investigation_runs(case_dir))
        if used >= b["max_stage_runs"]:
            raise PipelineError(
                f"stage budget spent: {used}/{b['max_stage_runs']} investigation runs "
                "(max_stage_runs) — stop following up; carry the open gaps into the "
                "report as gaps, or have the human raise max_stage_runs in case.yaml"
            )
        if depth > b["max_depth"]:
            raise PipelineError(
                f"depth {depth} exceeds max_depth {b['max_depth']} — {parent} is already "
                "at the deepest allowed hop; carry its gap into the report as a gap"
            )
    _gate(case_dir, case, stage, existing)
    meta = {"stage": stage, "output": output, "depth": depth, "at": _now()}
    if after and not supplement_of:
        meta["after"] = after
    if supplement_of:
        meta["supplement_of"] = supplement_of
        meta["source"] = output.split(f"findings/{supplement_of}-", 1)[1][: -len("-supplement.md")]
    return meta, True


def render_brief(case_dir, case, meta, appends=(), platform_override=None):
    case_dir = Path(case_dir).resolve()
    cid = case_dir.name
    stage, output = meta["stage"], meta["output"]
    stem = Path(output).stem
    rel_case = f"cases/{cid}"
    b = budget(case)
    lines = [
        "<!-- pipeline: " + json.dumps(meta, ensure_ascii=False, sort_keys=True) + " -->",
        f"# Stage brief: {stage} — case {cid}",
        "",
        f"- Case directory: `{rel_case}/` (absolute: `{case_dir}/`)",
        f"- Skill directory (`<skill-dir>`): `{SKILL_DIR}`",
    ]
    if stage in REPORT_STAGES:
        lines.append(
            f"- Output contract: write `{rel_case}/{output}` with Write/Edit, run the "
            "checks below on it, then notify the lead (`SendMessage` / `send_message`)."
        )
    else:
        lines += [
            f"- Output contract: write `{rel_case}/{output}`, then notify the lead "
            "(`SendMessage` / `send_message`). The file on disk is the completion "
            "signal; the message is only a notice.",
            "- On failure: write `status: partial` or `status: failed` in the YAML "
            "frontmatter and still notify.",
        ]
    if meta.get("depth", 1) > 1 and stage not in REPORT_STAGES:
        parent = meta.get("supplement_of") or meta.get("after")
        lines.append(
            f"- Follow-up hop: depth {meta['depth']} of max {b['max_depth']}, closing gaps "
            f"in `{rel_case}/findings/{parent}.md` — read its `## Gaps` section first and "
            "work only the gaps the lead names below."
        )
    if meta.get("supplement_of"):
        parent = meta["supplement_of"]
        lines.append(
            f"- Supplement: frontmatter `supplement_of: {parent}.md` and "
            f"`source: {meta['source']}`; number findings from "
            f"F{_next_block(case_dir, parent)} (never reuse a number from {parent}.md "
            "or its earlier supplements — `findings.py lint` FAILs it)."
        )
    for ref, covers in STAGE_PLAYBOOKS.get(stage, ()):
        lines.append(
            f"- Playbook ({covers}): read `{REFERENCES / ref}` before the first call "
            "to those tools."
        )
    if stage == "doc-search":
        chosen = platform_override if platform_override is not None else platforms(case)
        for name in chosen:
            _, ref, label = PLATFORMS[name]
            lines.append(
                f"- Platform layer ({label}): read `{REFERENCES / ref}` before any call "
                "to that layer's tools."
            )
    if stage in REPORT_STAGES:
        lines += ["", "## Report inputs", ""]
        lines.append(
            f"- Anchor map: `{rel_case}/{ANCHOR_MAP}` (absolute: `{case_dir / ANCHOR_MAP}`), "
            "written by `pipeline.py freeze` from `anchors.py` over the frozen findings. "
            "Read it directly — it is byte-for-byte `anchors.py` output, never a pasted "
            "copy. Copy each `#fragment` verbatim; a slug tagged `(file-only)` gets a "
            "file-path-only link."
        )
        if stage == "synthesize":
            mode = str(case.get("mode", "")).strip().lower()
            if mode in REPORT_MODES:
                lines.append(
                    f"- Report template (`mode: {mode}`): read "
                    f"`{REFERENCES / f'report-template-{mode}.md'}` before writing — "
                    "only this one; the other mode's template does not apply."
                )
            lines.append(
                f"- Send-back: if the Lead additions name gate sub-codes, this is a "
                f"revision — read `{REFERENCES / 'report-revision.md'}` before touching "
                "the report."
            )
            lines.append(
                f"- Write the report **in English** to `{rel_case}/{output}`"
                + (" (localize translates it to `results/synthesis.md`)." if output.endswith("-en.md") else ".")
            )
            checks = ("reportlint.py", "linkcheck.py", "quotecheck.py")
        else:
            lines.append(
                f"- Translate `{rel_case}/results/synthesis-en.md` into `{rel_case}/{output}`."
            )
            checks = ("prosecheck.py", "linkcheck.py", "quotecheck.py", "reportlint.py")
        lines.append("- Before reporting complete, run on your own report and fix every FAIL:")
        lines.append("")
        lines.append("```bash")
        for script in checks:
            target = f"{rel_case}/{output}" if script in ("linkcheck.py", "quotecheck.py") else rel_case
            lines.append(f"python3 {HERE / script} {target}")
        lines.append("```")
    extra = []
    for path in appends:
        text = Path(path).read_text(encoding="utf-8").rstrip()
        if text:
            extra.append(text)
    lines += ["", "## Lead additions", ""]
    lines.append("\n\n".join(extra) if extra else
                 "(none — janus-lessons entries and ocp-triage-heuristics sections, "
                 "when relevant, are copied in here with `--append`, never referenced by path)")
    if stage not in REPORT_STAGES:
        contract = (stage_contract()
                    .replace("<id>", cid)
                    .replace("<stage>", stem)
                    .replace("<skill-dir>", str(SKILL_DIR)))
        lines += ["", "## Stage contract", "", "```", contract, "```"]
    return "\n".join(lines) + "\n"


def cmd_brief(args):
    case_dir = Path(args.case_dir)
    case = load_case(case_dir)
    meta, new = plan_run(case_dir, case, args.stage, after=args.after,
                         supplement_of=args.supplement_of, source=args.source)
    override = None
    if args.platform:
        override = [] if args.platform == ["none"] else args.platform
    text = render_brief(case_dir, case, meta, args.append or (), override)
    briefs = case_dir / BRIEFS
    briefs.mkdir(parents=True, exist_ok=True)
    path = briefs / f"{Path(meta['output']).stem}.md"
    path.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    if meta["stage"] not in REPORT_STAGES:
        b = budget(case)
        used = len(investigation_runs(case_dir))
        charge = "new run" if new else "relaunch, not charged"
        print(f"# brief: {path} ({charge}; budget {used}/{b['max_stage_runs']} runs, "
              f"depth {meta['depth']}/{b['max_depth']})", file=sys.stderr)
    else:
        print(f"# brief: {path}", file=sys.stderr)
    return 0


# --- status ----------------------------------------------------------------

def gather(case_dir):
    case_dir = Path(case_dir)
    case = load_case(case_dir)
    fnd = _load("findings")
    b = budget(case)
    all_runs = runs(case_dir)
    active = []
    verified = []
    for r in all_runs:
        path = case_dir / r["output"]
        entry = {
            "stage": r["stage"],
            "output": r["output"],
            "depth": r.get("depth", 1),
            "present": path.is_file(),
        }
        for key in ("after", "supplement_of", "relaunches"):
            if key in r:
                entry[key] = r[key]
        if path.is_file() and r["output"].startswith("findings/"):
            meta, found, _ = fnd.parse(path)
            entry["status"] = meta.get("status", "?")
            for x in found:
                if fnd.first_word(x.get("Basis")) == "VERIFIED":
                    verified.append(f"{path.stem} {x['id']}")
        active.append(entry)
    briefed = {r["stage"] for r in all_runs}
    plan = composed(case)
    not_launched = [s for s in plan if s not in briefed and s not in REPORT_STAGES]
    inv = [e for e in active if e["stage"] not in REPORT_STAGES]
    used = len(inv)
    follow_from = sorted({e["stage"] for e in inv if int(e["depth"]) < b["max_depth"]}
                         ) if used < b["max_stage_runs"] else []
    return {
        "case": case_dir.name,
        "composition": render_composition(case),
        "composed": plan,
        "active": active,
        "not_launched": not_launched,
        "outstanding": [e["output"] for e in inv if not e["present"]],
        "budget": {
            "max_stage_runs": b["max_stage_runs"],
            "runs": used,
            "remaining": max(0, b["max_stage_runs"] - used),
            "max_depth": b["max_depth"],
            "deepest": max((int(e["depth"]) for e in inv), default=0),
            "follow_up_from": follow_from,
        },
        "objectives": [str(o) for o in (case.get("objectives") or [])] if isinstance(case.get("objectives"), list) else [],
        "verified": verified,
        "frozen": (case_dir / ANCHOR_MAP).is_file(),
    }


def cmd_status(args):
    case_dir = Path(args.case_dir)
    state = gather(case_dir)
    has_findings = any((case_dir / "findings").glob("*.md"))
    digest_rc, digest = (_run("findings.py", "digest", case_dir) if has_findings
                         else (0, "no findings files yet\n"))
    rc = 1 if digest_rc == 1 else (3 if state["outstanding"] else 0)
    if args.json:
        state["digest"] = digest
        state["digest_exit"] = digest_rc
        state["exit"] = rc
        print(json.dumps(state, ensure_ascii=False, indent=2))
        return rc
    print(f"case {state['case']}: {state['composition']}")
    for e in state["active"]:
        where = e.get("supplement_of") or e.get("after")
        note = f"  (after {where})" if where else ""
        mark = e.get("status", "present") if e["present"] else "MISSING"
        print(f"  {e['stage']:<14} depth {e['depth']}  {e['output']:<44} {mark}{note}")
    for s in state["not_launched"]:
        hint = ("awaiting approval (step 4)" if s in DYNAMIC_STAGES
                else "not launched — dropped? record it as a gap")
        print(f"  {s:<14} {hint}")
    bud = state["budget"]
    print(f"budget: {bud['runs']}/{bud['max_stage_runs']} investigation runs used, "
          f"{bud['remaining']} remaining; deepest hop {bud['deepest']}/{bud['max_depth']}")
    if bud["follow_up_from"]:
        print("follow-up hops allowed from: " + ", ".join(bud["follow_up_from"]))
    elif not bud["runs"]:
        print("follow-up hops allowed from: none yet — no stage briefed (step 3)")
    else:
        print("follow-up hops allowed from: none — budget or depth exhausted; gaps go to the report")
    if state["objectives"]:
        print(f"objectives ({len(state['objectives'])}) — stop following up once each has "
              "VERIFIED evidence (lead judgment):")
        for o in state["objectives"]:
            print(f"  - {o}")
    print(f"VERIFIED findings: {len(state['verified'])}"
          + (f" ({', '.join(state['verified'])})" if state["verified"] else ""))
    print("frozen: " + ("yes (audit/anchor-map.tsv)" if state["frozen"] else "no"))
    print("== digest ==")
    print(digest.rstrip())
    return rc


# --- freeze ----------------------------------------------------------------

def cmd_freeze(args):
    case_dir = Path(args.case_dir)
    chain = _load("chain")
    state = gather(case_dir)
    inv = [e for e in state["active"] if e["stage"] not in REPORT_STAGES]
    if not inv:
        raise PipelineError("no investigation stage was briefed — nothing to freeze")
    failed = set(args.failed or ())
    if failed and not args.reason:
        raise PipelineError("--failed needs --reason (it is recorded in audit/)")
    missing = [e for e in inv if not e["present"]]
    unresolved = [e for e in missing if e["stage"] not in failed
                  and Path(e["output"]).stem not in failed]
    if unresolved:
        raise PipelineError(
            "active stage(s) without a findings file: "
            + ", ".join(e["output"] for e in unresolved)
            + " — wait for them, or name a stage silent past its expected duration "
            "with --failed STAGE --reason TEXT"
        )
    for e in missing:
        note = case_dir / "audit" / f"stage-failed-{Path(e['output']).stem}.md"
        if not note.exists():
            note.write_text(
                f"# {e['stage']} treated as failed at freeze\n\n"
                f"- at: {_now()}\n- expected: {e['output']} (not on disk)\n"
                f"- reason: {args.reason}\n",
                encoding="utf-8",
            )
            print(f"recorded: audit/{note.name}")

    rc, out = _run("findings.py", "lint", case_dir)
    if rc != 0:
        print(out.rstrip())
        raise PipelineError("findings.py lint FAILed — message the stage to fix its file first")
    rc, out = _run("chain.py", "verify", case_dir)
    print(out.rstrip())
    if rc != 0:
        raise PipelineError(
            "chain.py verify FAILed — read references/evidence-chain.md; nothing was sealed or locked"
        )

    rc, anchors = _run("anchors.py", case_dir / "findings")
    if rc != 0:
        print(anchors.rstrip())
        raise PipelineError("anchors.py failed — no anchor map written")
    amap = case_dir / ANCHOR_MAP
    if amap.is_file() and amap.read_text(encoding="utf-8") == anchors:
        print(f"unchanged: {ANCHOR_MAP}")
    else:
        regenerated = amap.is_file()
        if regenerated:
            chain.unlock(case_dir, [ANCHOR_MAP])
        amap.write_text(anchors, encoding="utf-8")
        chain.seal(case_dir, [ANCHOR_MAP],
                   reason="regenerated by pipeline.py freeze" if regenerated else None)
        print(f"{'regenerated' if regenerated else 'wrote'}: {ANCHOR_MAP} "
              f"({len(anchors.splitlines())} anchors)")

    rc, out = _run("chain.py", "seal", case_dir)
    print(out.rstrip())
    if rc != 0:
        raise PipelineError("chain.py seal refused a change — see above; nothing was locked")
    rc, out = _run("chain.py", "lock", case_dir)
    print(out.rstrip())
    if rc != 0:
        raise PipelineError("chain.py lock failed")
    print(f"frozen: {case_dir} — brief synthesize next (`pipeline.py brief {case_dir} synthesize`)")
    return 0


# --- handoff ---------------------------------------------------------------

def queue_files(case_dir, prefix):
    case_dir = Path(case_dir).resolve()
    name = f"{prefix}_{case_dir.name}.md"
    return [q / name for q in (case_dir.parent.parent / "review-queue", case_dir / "review-queue")
            if (q / name).is_file()]


def cmd_handoff(args):
    case_dir = Path(args.case_dir)
    load_case(case_dir)
    prefix, other = ("DONE", "NEEDS_HUMAN") if args.status == "done" else ("NEEDS_HUMAN", "DONE")
    if not queue_files(case_dir, prefix):
        raise PipelineError(
            f"no review-queue/{prefix}_{case_dir.resolve().name}.md — write the handoff file first"
        )
    if queue_files(case_dir, other):
        print(f"warning: review-queue/{other}_{case_dir.resolve().name}.md also exists — "
              "an earlier round's handoff? the case closes as " + args.status)
    if args.status == "done":
        gate_args = [case_dir]
        for name in args.skip or ():
            gate_args += ["--skip", name]
        rc, out = _run("gates.py", *gate_args)
        print(out.rstrip())
        if rc != 0:
            raise PipelineError(
                "gates.py has a FAIL or ERROR — not done: send back by sub-code, or "
                "hand off with --status needs_human"
            )
        rc, out = _run("sendback.py", "status", case_dir)
        if rc != 0:
            print(out.rstrip())
            raise PipelineError("sendback.py says ESCALATE — the case is needs_human, not done")
    rc, out = _run("chain.py", "close", case_dir, "--status", args.status)
    print(out.rstrip())
    return rc


# --- CLI -------------------------------------------------------------------

def parser():
    p = argparse.ArgumentParser(prog="pipeline.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    i = sub.add_parser("init", help="write and lint cases/<id>/case.yaml")
    i.add_argument("case_id")
    i.add_argument("--mode", required=True, choices=("theme", "artifact"))
    i.add_argument("--theme")
    i.add_argument("--vmcore")
    i.add_argument("--coredump")
    i.add_argument("--tracks", help="comma-separated, e.g. documentation,source")
    i.add_argument("--scope", action="append", metavar="PRODUCT=V[,V]",
                   help="version_scope entry, e.g. OCP=4.20 (repeatable)")
    i.add_argument("--objective", action="append", help="repeatable")
    i.add_argument("--related-case", action="append")
    i.add_argument("--report-language")
    i.add_argument("--max-stage-runs", type=int)
    i.add_argument("--max-depth", type=int)
    i.add_argument("--cases-dir", default="cases")

    b = sub.add_parser("brief", help="render a stage brief into audit/briefs/")
    b.add_argument("case_dir")
    b.add_argument("stage")
    g = b.add_mutually_exclusive_group()
    g.add_argument("--after", metavar="PARENT", help="follow-up hop closing PARENT's gaps")
    g.add_argument("--supplement-of", metavar="PARENT",
                   help="write findings/PARENT-<source>-supplement.md")
    b.add_argument("--source", help="supplement tag (default: the stage, or 'followup')")
    b.add_argument("--platform", action="append", choices=("azure", "aws", "none"),
                   help="doc-search platform layer(s); default: detected from case.yaml")
    b.add_argument("--append", action="append", metavar="FILE",
                   help="copy FILE verbatim into the brief (lessons, heuristics, gap list)")

    s = sub.add_parser("status", help="active stages vs findings on disk, budget, digest")
    s.add_argument("case_dir")
    s.add_argument("--json", action="store_true")

    f = sub.add_parser("freeze", help="verify, write anchor map, seal and lock the fact base")
    f.add_argument("case_dir")
    f.add_argument("--failed", action="append", metavar="STAGE",
                   help="treat a silent stage as failed (repeatable; needs --reason)")
    f.add_argument("--reason")

    h = sub.add_parser("handoff", help="check gates and the review-queue file, then close")
    h.add_argument("case_dir")
    h.add_argument("--status", required=True, choices=("done", "needs_human"))
    h.add_argument("--skip", action="append", metavar="CHECK", help="passed to gates.py")
    return p


def main(argv):
    args = parser().parse_args(argv[1:])
    if args.cmd != "init" and not Path(args.case_dir).is_dir():
        print(f"error: no such case directory: {args.case_dir}")
        return 2
    try:
        return {
            "init": cmd_init,
            "brief": cmd_brief,
            "status": cmd_status,
            "freeze": cmd_freeze,
            "handoff": cmd_handoff,
        }[args.cmd](args)
    except PipelineError as e:
        print(f"REFUSED: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
