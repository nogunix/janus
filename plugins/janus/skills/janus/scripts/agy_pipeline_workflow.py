#!/usr/bin/env python3
"""Antigravity `run_workflow` template for JANUS Phase 2 (rules/AGENTS.md).

The Executor's half of Phase 2 is mechanical once the Planner has
approved the composition, so it is a script rather than a prompt:

    parallel(static stages)           pipeline.py brief -> invoke_subagent
    pipeline.py status --json         every active stage on disk? lint clean?
                                      gaps the Planner must route? -> hand back
    pipeline.py freeze                verify, anchor map, seal, lock
    synthesize                        pipeline.py brief -> invoke_subagent
    localize                          only when report_language != en
    gates.py                          output returned for Phase 3 judgment

Each step that needs judgment returns a hand-back instead of guessing:
an outstanding stage, a lint FAIL, Gaps the Planner has not seen yet
(follow-ups are its call, spent from the case budget with
`pipeline.py brief --after`), a freeze refusal. Re-run with `--resume`
(skip the fan-out) and `--accept-gaps` once the Planner has decided.

Host primitives. Inside Antigravity's `run_workflow` the host injects
`invoke_subagent`, `run_command` and (optionally) `parallel`; this module
picks them up from builtins/globals through AgyHost. Their keyword names
(`Agent`, `Prompt`, `Model`, `CommandLine`) follow the Antigravity tool
schema at the time of writing — if your agy build names them differently,
adjust AgyHost only; the workflow itself does not change. Outside agy,
`--dry-run` prints the plan with a LocalHost that runs and launches
nothing.

Subagent models come from the Hybrid Subagent Model Table in
rules/AGENTS.md at run time, so the table stays the single source.

    python3 agy_pipeline_workflow.py cases/<id> --stages doc-search,source-trace
            [--append FILE ...] [--resume] [--accept-gaps] [--dry-run]

Stdlib-only, offline (the subagents are the host's business).
"""

import argparse
import builtins
import json
import re
import shlex
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIPELINE = HERE / "pipeline.py"
GATES = HERE / "gates.py"
AGENTS_RULES = HERE.parent.parent.parent / "rules" / "AGENTS.md"
PARALLEL_CAP = 4  # SKILL.md Safety: parallelism cap, 4 stages
ROW_RE = re.compile(r"^\|\s*`([a-z-]+)`\s*\|\s*`\"([a-z]+)\"`\s*\|")


def agy_models(path=AGENTS_RULES):
    """{stage: Model} from the rules' Hybrid Subagent Model Table."""
    models = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            m = ROW_RE.match(line)
            if m:
                models[m.group(1)] = m.group(2)
    return models


class LocalHost:
    """Dry run: every step is printed, nothing runs and nothing is
    launched — each command reports success, so the whole plan prints."""

    def __init__(self, echo=print):
        self.echo = echo

    def run(self, argv):
        self.echo("$ " + " ".join(shlex.quote(str(a)) for a in argv))
        return 0, ""

    def invoke(self, stage, prompt, model):
        self.echo(f"invoke_subagent({stage!r}, Model={model!r}) <- {len(prompt)} chars of brief")

    def parallel(self, thunks):
        return [t() for t in thunks]


class AgyHost:
    """The primitives Antigravity's run_workflow injects."""

    def __init__(self, scope):
        self.scope = scope

    def _get(self, name):
        fn = self.scope.get(name) or getattr(builtins, name, None)
        if fn is None:
            raise RuntimeError(f"`{name}` is not available — run inside Antigravity run_workflow")
        return fn

    def run(self, argv):
        result = self._get("run_command")(
            CommandLine=" ".join(shlex.quote(str(a)) for a in argv)
        )
        if isinstance(result, dict):
            return int(result.get("exit_code", result.get("ExitCode", 0))), str(
                result.get("output", result.get("Output", ""))
            )
        return 0, str(result)

    def invoke(self, stage, prompt, model):
        return self._get("invoke_subagent")(Agent=stage, Prompt=prompt, Model=model)

    def parallel(self, thunks):
        fn = self.scope.get("parallel") or getattr(builtins, "parallel", None)
        return fn(thunks) if fn else [t() for t in thunks]


def gaps_present(digest):
    """True when any findings file in the digest lists a Gap."""
    lines = digest.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == "Gaps:" and i + 1 < len(lines) and lines[i + 1].startswith("    "):
            return True
    return False


def _brief(host, case_dir, stage, appends):
    argv = [sys.executable, PIPELINE, "brief", case_dir, stage]
    for path in appends:
        argv += ["--append", path]
    return host.run(argv)


def run_workflow(case_dir, stages, host, appends=(), resume=False, accept_gaps=False,
                 models=None):
    """Phase 2 from fan-out to gates. Returns a dict: `step` reached,
    `handback` (None when gates ran), and the outputs the Planner reads."""
    case_dir = str(case_dir)
    models = agy_models() if models is None else models
    result = {"step": "fan-out", "handback": None, "launched": []}

    if not resume:
        static = [s for s in stages if s not in ("synthesize", "localize", "lab-verify")]
        for i in range(0, len(static), PARALLEL_CAP):
            batch = []
            for stage in static[i:i + PARALLEL_CAP]:
                rc, prompt = _brief(host, case_dir, stage, appends)
                if rc != 0:
                    result["handback"] = f"brief {stage} refused: {prompt.strip()}"
                    return result
                batch.append((stage, prompt))
            host.parallel([
                (lambda s=s, p=p: host.invoke(s, p, models.get(s, "inherit")))
                for s, p in batch
            ])
            result["launched"].extend(s for s, _ in batch)

    result["step"] = "status"
    rc, out = host.run([sys.executable, PIPELINE, "status", case_dir, "--json"])
    try:
        state = json.loads(out)
    except json.JSONDecodeError:
        state = {}
    result["status"] = state or out
    if rc == 3:
        result["handback"] = ("stages outstanding: " + ", ".join(state.get("outstanding", []))
                              + " — wait, or freeze with --failed STAGE --reason")
        return result
    if rc != 0:
        result["handback"] = "findings lint FAIL — message the stage to fix its file"
        return result
    if not accept_gaps and gaps_present(state.get("digest", "")):
        bud = state.get("budget", {})
        result["handback"] = (
            "Gaps listed — Planner decides follow-ups (budget "
            f"{bud.get('runs')}/{bud.get('max_stage_runs')} runs, follow-ups from "
            f"{', '.join(bud.get('follow_up_from') or []) or 'none'}); "
            "re-run with --resume --accept-gaps to proceed"
        )
        return result

    result["step"] = "freeze"
    rc, out = host.run([sys.executable, PIPELINE, "freeze", case_dir])
    result["freeze"] = out
    if rc != 0:
        result["handback"] = "freeze refused: " + out.strip().splitlines()[-1] if out.strip() else "freeze refused"
        return result

    for stage in ("synthesize", "localize"):
        if stage == "localize" and "localize" not in state.get("composed", []):
            continue
        result["step"] = stage
        rc, prompt = _brief(host, case_dir, stage, appends)
        if rc != 0:
            result["handback"] = f"brief {stage} refused: {prompt.strip()}"
            return result
        host.invoke(stage, prompt, models.get(stage, "inherit"))
        result["launched"].append(stage)

    result["step"] = "gates"
    rc, out = host.run([sys.executable, GATES, case_dir])
    result["gates"] = out
    result["gates_exit"] = rc
    return result


def main(argv):
    p = argparse.ArgumentParser(prog="agy_pipeline_workflow.py")
    p.add_argument("case_dir")
    p.add_argument("--stages", required=True, help="approved static stages, comma-separated")
    p.add_argument("--append", action="append", default=[], metavar="FILE")
    p.add_argument("--resume", action="store_true", help="skip the fan-out")
    p.add_argument("--accept-gaps", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv[1:])
    host = LocalHost() if args.dry_run else AgyHost(globals())
    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    try:
        result = run_workflow(args.case_dir, stages, host, args.append,
                              args.resume, args.accept_gaps)
    except RuntimeError as e:
        print(f"error: {e} (or pass --dry-run)")
        return 2
    print(json.dumps({k: v for k, v in result.items() if k != "status"},
                     ensure_ascii=False, indent=2))
    return 0 if result["handback"] is None else 3


if __name__ == "__main__":
    sys.exit(main(sys.argv))
