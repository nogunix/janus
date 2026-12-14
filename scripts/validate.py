#!/usr/bin/env python3
"""Validate the janus marketplace, plugin manifests, skills, agents, and hooks.

Deterministic consistency checks that previously lived only in the
team-developer agent's judgment (pattern adopted from
aws/agent-toolkit-for-aws tools/validate.py). Stdlib-only, CI-friendly.
Exit 0 on success, 1 on failure.

Usage:
    python3 scripts/validate.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KEBAB_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

errors: list[str] = []


def error(msg: str) -> None:
    errors.append(msg)
    print(f"  ERROR: {msg}", file=sys.stderr)


def rel(path: Path) -> str:
    return str(path.relative_to(REPO_ROOT))


def load_json(path: Path, required_keys: list[str]) -> dict | None:
    if not path.exists():
        error(f"Missing file: {rel(path)}")
        return None
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        error(f"Invalid JSON in {rel(path)}: {e}")
        return None
    for key in required_keys:
        if key not in data:
            error(f"Missing key '{key}' in {rel(path)}")
    return data


def parse_frontmatter(md: Path) -> dict | None:
    """Parse simple key: value YAML frontmatter without a yaml dependency."""
    text = md.read_text()
    if not text.startswith("---\n"):
        error(f"Missing YAML frontmatter in {rel(md)}")
        return None
    end = text.find("\n---\n", 4)
    if end == -1:
        error(f"Unterminated frontmatter in {rel(md)}")
        return None
    fm: dict[str, str] = {}
    current_key = None
    for line in text[4:end].splitlines():
        if ":" in line and not line.startswith((" ", "\t", "#")):
            key, _, value = line.partition(":")
            value = value.strip().strip('"').strip("'")
            if value in (">", "|", ">-", "|-"):
                value = ""
            current_key = key.strip()
            fm[current_key] = value
        elif current_key and line.startswith("  "):
            fm[current_key] = (fm[current_key] + " " + line.strip()).strip()
    return fm


SKILL_BODY_MAX_BYTES = 24_000


def parse_tools(fm: dict) -> set[str]:
    """Parse an agent's `tools:` frontmatter value (`[a, b]` or `a, b`)."""
    raw = fm.get("tools", "").strip()
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    return {t.strip() for t in raw.split(",") if t.strip()}


def validate_named_md(md: Path, kind: str) -> None:
    """Shared checks for SKILL.md (name==dir) and agents/*.md (name==stem)."""
    fm = parse_frontmatter(md)
    if fm is None:
        return
    name = fm.get("name", "")
    desc = fm.get("description", "")
    expected = md.parent.name if kind == "skill" else md.stem
    if not name:
        error(f"Missing 'name' in frontmatter: {rel(md)}")
    elif not KEBAB_RE.match(name):
        error(f"Name '{name}' is not kebab-case in {rel(md)}")
    elif name != expected:
        error(f"Name '{name}' does not match '{expected}' in {rel(md)}")
    if not desc:
        error(f"Missing 'description' in frontmatter: {rel(md)}")
    elif len(desc) < 20:
        error(f"Description too short (<20 chars) in {rel(md)}")
    if kind == "agent":
        tools_raw = fm.get("tools", "").strip()
        if not tools_raw:
            error(f"Missing 'tools' in frontmatter: {rel(md)}")
        elif not (tools_raw.startswith("[") and tools_raw.endswith("]")):
            error(
                f"'tools' in {rel(md)} must be a YAML flow list '[Read, ...]' "
                "so Antigravity's []string unmarshaler and Claude Code both accept it"
            )
    if kind == "skill":
        text = md.read_text()
        end = text.find("\n---\n", 4)
        if end != -1:
            body_bytes = len(text[end + 5 :].encode("utf-8"))
            if body_bytes > SKILL_BODY_MAX_BYTES:
                error(
                    f"{rel(md)} body is {body_bytes} bytes (>{SKILL_BODY_MAX_BYTES}); "
                    "Antigravity truncates SKILL.md bodies past 24,000 bytes — "
                    "move detail to references/"
                )


def validate_hooks(plugin_dir: Path) -> None:
    claude_scripts: set[str] = set()
    hooks_json = plugin_dir / "hooks" / "hooks.json"
    if hooks_json.exists():
        data = load_json(hooks_json, ["hooks"])
        if data is not None:
            for event, matchers in data.get("hooks", {}).items():
                for matcher in matchers:
                    for hook in matcher.get("hooks", []):
                        cmd = hook.get("command", "")
                        for m in re.finditer(r"\$\{CLAUDE_PLUGIN_ROOT\}/(\S+?)(?=[\s\"])", cmd):
                            claude_scripts.add(m.group(1))
                            script = plugin_dir / m.group(1)
                            if not script.exists():
                                error(f"Hook script missing: {rel(hooks_json)} → {m.group(1)}")

    agy_hooks_json = plugin_dir / "hooks.json"
    if not agy_hooks_json.exists():
        error(f"Missing Antigravity root hooks file: {rel(agy_hooks_json)}")
        return
    agy_data = load_json(agy_hooks_json, ["janus"])
    if agy_data is None:
        return
    agy_scripts: set[str] = set()
    for event, matchers in agy_data.get("janus", {}).items():
        if not isinstance(matchers, list):
            continue
        for matcher in matchers:
            for hook in matcher.get("hooks", []):
                cmd = hook.get("command", "")
                for m in re.finditer(r"\./(hooks/\S+?)(?=[\s\"])", cmd):
                    agy_scripts.add(m.group(1))
                    script = plugin_dir / m.group(1)
                    if not script.exists():
                        error(f"Hook script missing: {rel(agy_hooks_json)} → {m.group(1)}")
    if claude_scripts and agy_scripts != claude_scripts:
        error(
            f"Hook script mismatch between {rel(hooks_json)} ({sorted(claude_scripts)}) "
            f"and {rel(agy_hooks_json)} ({sorted(agy_scripts)})"
        )


def validate_pipeline_stage_sync(plugin_dir: Path) -> None:
    """Every stage named in the SKILL.md pipeline-stages table must have an
    agent definition, and vice versa for pipeline-stage agents."""
    skill_md = plugin_dir / "skills" / "janus" / "SKILL.md"
    if not skill_md.exists():
        error(f"Missing pipeline skill: {rel(skill_md)}")
        return
    text = skill_md.read_text()
    stages = set(re.findall(r"^\| \*\*([a-z-]+)\*\* \|", text, re.M))
    if not stages:
        error(f"No pipeline stages parsed from {rel(skill_md)}")
        return
    agent_names = {p.stem for p in (plugin_dir / "agents").glob("*.md")}
    for stage in sorted(stages):
        if stage not in agent_names:
            error(f"Stage '{stage}' in SKILL.md has no agents/{stage}.md")
    for agent in sorted(agent_names - stages):
        if agent not in text:
            error(f"agents/{agent}.md is never mentioned in SKILL.md")


OWN_REF_RE = re.compile(r"`(references/[\w.-]+\.md)`")
CROSS_REF_RE = re.compile(r"`(?:\.\./)?([a-z0-9-]+)/(references/[\w.-]+\.md)`")
# Agents belong to no skill directory; a bare `references/…` path in an
# agent prompt resolves against the janus skill, whose briefs carry them.
AGENT_REF_SKILL = "janus"


def cited_references(text: str, own_skill: str) -> set[tuple[str, str]]:
    """(skill, 'references/<file>.md') pairs a prompt names in backticks.
    `references/x.md` resolves against `own_skill`; `<skill>/references/x.md`
    (optionally `../<skill>/…`) names another skill's file."""
    pairs = {(own_skill, ref) for ref in OWN_REF_RE.findall(text)}
    pairs |= {(skill, ref) for skill, ref in CROSS_REF_RE.findall(text)}
    return pairs


def validate_skill_references(plugin_dir: Path) -> None:
    """Skills and agents load reference files on demand, by path. A path
    that resolves to nothing is a section the prompt silently never reads;
    a reference no SKILL.md and no agent names is one nobody knows to read.
    Reference files may cite each other, but that does not make one
    reachable: only a SKILL.md or an agent prompt is ever loaded first."""
    skills = plugin_dir / "skills"
    readers: list[tuple[Path, str]] = [
        (md, md.parent.name) for md in sorted(skills.glob("*/SKILL.md"))
    ]
    readers += [(md, AGENT_REF_SKILL) for md in sorted(plugin_dir.glob("agents/*.md"))]
    cited: set[tuple[str, str]] = set()
    for md, own in readers:
        for skill, ref in sorted(cited_references(md.read_text(), own)):
            cited.add((skill, ref))
            if not (skills / skill / ref).exists():
                shown = ref if skill == own else f"{skill}/{ref}"
                error(f"{rel(md)} names missing reference file: {shown}")
    for ref_md in sorted(skills.glob("*/references/*.md")):
        own = ref_md.parent.parent.name
        for skill, ref in sorted(cited_references(ref_md.read_text(), own)):
            if not (skills / skill / ref).exists():
                error(f"{rel(ref_md)} names missing reference file: {ref}")
        if (own, f"references/{ref_md.name}") not in cited:
            error(
                f"{rel(ref_md)} is never named by a SKILL.md or an agent prompt, "
                "so it is never read"
            )


# reportlint.py checks the report against these templates by section and
# row name; a template that drifts from reportlint's lists teaches
# synthesize to write a report that FAILs C2/section on every case.
REPORT_TEMPLATES = ("artifact", "theme")


def _extract_h2_section(skeleton: str, needle: str) -> str:
    """Return the body of the first `## …` section whose title contains `needle`."""
    lines = skeleton.splitlines()
    start = None
    for i, line in enumerate(lines):
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            if start is not None:
                return "\n".join(lines[start:i])
            if needle.lower() in m.group(1).strip().lower():
                start = i + 1
    return "\n".join(lines[start:]) if start is not None else ""


def _first_table_keys(section_text: str) -> set[str]:
    """First-column cell values (lowercased) from the first markdown table."""
    keys: set[str] = set()
    in_table = False
    for line in section_text.splitlines():
        if line.lstrip().startswith("|"):
            in_table = True
            m = re.match(r"^\s*\|\s*([^|]+?)\s*\|", line)
            if m:
                keys.add(m.group(1).strip().lower())
        elif in_table:
            break
    return keys


def validate_report_templates(plugin_dir: Path) -> None:
    """Each mode's report template must carry every section and Execution
    Metadata row reportlint.py requires for that mode, and synthesize must
    name both (it reads only the one matching case.yaml's mode)."""
    import importlib.util

    scripts = plugin_dir / "skills" / "janus" / "scripts"
    refs = plugin_dir / "skills" / "janus" / "references"
    spec = importlib.util.spec_from_file_location("reportlint", scripts / "reportlint.py")
    if spec is None or spec.loader is None:
        error(f"Could not load {rel(scripts / 'reportlint.py')}")
        return
    rl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rl)
    synth = plugin_dir / "agents" / "synthesize.md"
    synth_text = synth.read_text() if synth.exists() else ""
    for mode in REPORT_TEMPLATES:
        tpl = refs / f"report-template-{mode}.md"
        if f"`references/{tpl.name}`" not in synth_text:
            error(f"{rel(synth)} does not name `references/{tpl.name}`")
        if not tpl.exists():
            error(f"Missing report template: {rel(tpl)}")
            continue
        blocks = re.findall(r"^```markdown\n(.*?)^```", tpl.read_text(), re.S | re.M)
        if not blocks:
            error(f"No ```markdown skeleton in {rel(tpl)}")
            continue
        skeleton = "\n".join(blocks)
        headings = {
            m.group(1).strip().lower()
            for m in re.finditer(r"^##\s+(.+?)\s*$", skeleton, re.M)
        }
        wanted = list(rl.COMMON_SECTIONS)
        if mode == "artifact":
            wanted += list(rl.ARTIFACT_SECTIONS)
        for section in wanted:
            if not any(section.lower() in h for h in headings):
                error(f"{rel(tpl)} skeleton lacks the '## {section}' section reportlint.py requires")
        meta_rows = _first_table_keys(_extract_h2_section(skeleton, "Execution Metadata"))
        for metric in rl.METRICS:
            if metric not in meta_rows:
                error(f"{rel(tpl)} skeleton lacks the Execution Metadata row '{metric}'")


# Prose in README and plugin.json spells its counts as words.
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
}
README_STAGE_COUNT_RE = re.compile(r"\b([a-z]+) composable stages\b")
DESC_AGENT_COUNT_RE = re.compile(r"\b([A-Za-z]+) composable agents\b")
STAGE_ROW_RE = re.compile(r"^\| \*\*([a-z-]+)\*\* \|")


def pipeline_stages(plugin_dir: Path) -> list[str]:
    """Stage names from SKILL.md's pipeline-stage table only.

    The looser scan in validate_pipeline_stage_sync also picks up the
    periodic-agent table (self-improver, upstream-adviser), which is not
    what the 'N composable stages' prose counts.
    """
    skill_md = plugin_dir / "skills" / "janus" / "SKILL.md"
    if not skill_md.exists():
        return []
    lines = skill_md.read_text().splitlines()
    for i, line in enumerate(lines):
        if line.startswith("| Stage |"):
            stages = []
            for row in lines[i + 2:]:
                m = STAGE_ROW_RE.match(row)
                if not m:
                    break
                stages.append(m.group(1))
            return stages
    return []


def _spelled(pattern: re.Pattern, text: str, source: str) -> int | None:
    m = pattern.search(text)
    if not m:
        error(f"{source}: no '<N> composable ...' count found")
        return None
    n = NUMBER_WORDS.get(m.group(1).lower())
    if n is None:
        error(f"{source}: unrecognized count word '{m.group(1)}'")
    return n


def validate_prose_counts(plugin_dir: Path) -> None:
    """README's stage-count prose and plugin.json's description must track
    the pipeline-stage table, and the description must name every agent.
    Both drifted when localize was added."""
    stages = pipeline_stages(plugin_dir)
    if not stages:
        error(f"No pipeline-stage table parsed from {rel(plugin_dir)}/skills/janus/SKILL.md")
        return

    readme = REPO_ROOT / "README.md"
    if readme.exists():
        n = _spelled(README_STAGE_COUNT_RE, readme.read_text(), "README.md")
        if n is not None and n != len(stages):
            error(
                f"README.md says '{n} composable stages' but SKILL.md's stage "
                f"table has {len(stages)}"
            )

    manifest = plugin_dir / ".claude-plugin" / "plugin.json"
    if not manifest.exists():
        return
    try:
        description = json.loads(manifest.read_text()).get("description", "")
    except json.JSONDecodeError:
        return  # already reported by load_json
    n = _spelled(DESC_AGENT_COUNT_RE, description, f"{rel(manifest)} description")
    if n is not None and n != len(stages):
        error(
            f"{rel(manifest)} description says '{n} composable agents' but "
            f"SKILL.md's stage table has {len(stages)} stages"
        )
    for agent in sorted(p.stem for p in (plugin_dir / "agents").glob("*.md")):
        if agent not in description:
            error(f"{rel(manifest)} description never names agent '{agent}'")


# README's plugin tree declares an agent count and then lists the roster.
# Both drifted silently when localize was added (README said 10 agents while
# agents/ held 11), so both are checked against agents/*.md.
README_AGENT_COUNT_RE = re.compile(r"^\s*agents/\s+#\s*(\d+) agents\b")
README_ROSTER_RE = re.compile(r"^ {4}[a-z][a-z0-9-]*( +[a-z][a-z0-9-]*)*$")


def validate_readme_agent_sync(plugin_dir: Path) -> None:
    """README's 'What's in the plugin' tree must declare the real agent count
    and name every agent. Adding an agent is a multi-file change; this is the
    file that gets forgotten."""
    readme = REPO_ROOT / "README.md"
    if not readme.exists():
        error("Missing file: README.md")
        return
    lines = readme.read_text().splitlines()
    idx = None
    for i, line in enumerate(lines):
        if README_AGENT_COUNT_RE.match(line):
            idx = i
            break
    if idx is None:
        error("README.md: no 'agents/  # <N> agents' line in the plugin tree")
        return

    agent_names = {p.stem for p in (plugin_dir / "agents").glob("*.md")}
    declared = int(README_AGENT_COUNT_RE.match(lines[idx]).group(1))
    if declared != len(agent_names):
        error(
            f"README.md says '{declared} agents' but {rel(plugin_dir)}/agents/ "
            f"holds {len(agent_names)}"
        )

    listed: set[str] = set()
    for line in lines[idx + 1:]:
        if not README_ROSTER_RE.match(line):
            break
        listed.update(line.split())
    for missing in sorted(agent_names - listed):
        error(f"README.md's agent list omits agents/{missing}.md")
    for extra in sorted(listed - agent_names):
        error(f"README.md's agent list names '{extra}' with no agents/{extra}.md")


# Tool grants that would let an agent provision infrastructure from inside
# the pipeline, bypassing the review-queue/APPROVE_<id>.md gate. Keyed by
# the exact string that must not appear in any agent's `tools:` frontmatter.
FORBIDDEN_TOOL_GRANTS = {
    "mcp__ansible__ansible_navigator": (
        "executes playbooks against real targets (and auto-retries with "
        "--ee false on a container error); lab-verify runs ansible-playbook "
        "via Bash instead, so the invocation lands in audit/ and the chain"
    ),
    "mcp__ansible__ade_setup_environment": (
        "runs the host package manager (dnf/apt/brew) on the local machine"
    ),
    "mcp__ansible__*": (
        "a wildcard silently grants ansible_navigator and "
        "ade_setup_environment; enumerate the authoring subset instead"
    ),
    "mcp__terraform__*": (
        "a wildcard silently grants create_run/apply_run the moment a user "
        "enables the server's enterprise tools with a Terraform token; "
        "enumerate the read-only registry tools instead"
    ),
    "mcp__atlassian__executeWrite": (
        "Rovo MCP write tool — jira-trace is read-only; the tool-grant "
        "boundary replaces the old READ_ONLY_MODE server flag"
    ),
    "mcp__atlassian__executeDestructive": (
        "Rovo MCP destructive tool — jira-trace is read-only"
    ),
}

# Both spellings of the Agent Toolkit for AWS proxy's mutating tools: it is
# reachable under a user-chosen name and under the aws-core plugin's fixed
# one, so a ban that names only one spelling bans nothing.
for _aws_mcp in ("aws-mcp", "plugin_aws-core_aws-mcp"):
    FORBIDDEN_TOOL_GRANTS[f"mcp__{_aws_mcp}__aws___call_aws"] = (
        "live AWS API access — doc-search is a static documentation stage"
    )
    FORBIDDEN_TOOL_GRANTS[f"mcp__{_aws_mcp}__aws___run_script"] = (
        "executes arbitrary boto3 against real accounts, including mutations"
    )
    FORBIDDEN_TOOL_GRANTS[f"mcp__{_aws_mcp}__*"] = (
        "a wildcard silently grants aws___call_aws and aws___run_script; "
        "enumerate the documentation tools instead"
    )

# A server is addressable only under the name it was registered with, and
# an agent's `tools:` list is a fixed enumeration — so a tool spelled with
# the wrong server name simply does not exist for that agent (0.30.8).
# doc-search's optional layers are therefore granted twice: under JANUS's
# short name and under the name the upstream project's own install snippet
# produces (a dot in a registered name becomes an underscore in the tool
# name). Adding a tool under one spelling only is the silent half-failure
# this check exists to catch.
MCP_SERVER_NAME_ALIASES = {
    "mslearn": "microsoft-learn",
    "aws-docs": "awslabs_aws-documentation-mcp-server",
    "aws-knowledge": "aws-knowledge-mcp-server",
    "aws-support": "awslabs_aws-support-mcp-server",
    "aws-mcp": "plugin_aws-core_aws-mcp",
    # The Docs team's mcp.json snippets. Red Hat's setup page suggests
    # "Red Hat Documentation MCP Server", which `claude mcp add` rejects
    # (spaces), so it is not an alias anyone can actually register.
    "rh-docs": "Red-Hat-documentation",
    "rhkcs": "redhat-kcs",
    # cluster-diag's live-read server: JANUS's short name and the project
    # name it is commonly registered under. (Its README's snippets use the
    # generic `kubernetes`, which is not granted — rename it.)
    "openshift-mcp": "openshift-mcp-server",
}


def validate_mcp_server_aliases(plugin_dir: Path) -> None:
    """Every aliased server's tool set must be granted under both names."""
    for agent_md in sorted(plugin_dir.glob("agents/*.md")):
        fm = parse_frontmatter(agent_md)
        if fm is None:
            continue
        granted = parse_tools(fm)
        by_server: dict[str, set[str]] = {}
        for tool in granted:
            m = re.fullmatch(r"mcp__([\w-]+)__(.+)", tool)
            if m:
                by_server.setdefault(m.group(1), set()).add(m.group(2))
        for short, alias in MCP_SERVER_NAME_ALIASES.items():
            under_short = by_server.get(short, set())
            under_alias = by_server.get(alias, set())
            if not under_short and not under_alias:
                continue
            for tool in sorted(under_short - under_alias):
                error(
                    f"{rel(agent_md)} grants 'mcp__{short}__{tool}' but not "
                    f"'mcp__{alias}__{tool}' — the server is invisible to the "
                    f"agent when registered under its upstream default name"
                )
            for tool in sorted(under_alias - under_short):
                error(
                    f"{rel(agent_md)} grants 'mcp__{alias}__{tool}' but not "
                    f"'mcp__{short}__{tool}' — the server is invisible to the "
                    f"agent when registered under JANUS's documented name"
                )


# cluster-diag reads a live cluster, so its grants are checked against an
# allowlist rather than a denylist: the OpenShift MCP server keeps adding
# toolsets (kubevirt, netedge, alert-rule writes), and a new mutating tool
# must fail the build without anyone having to remember to ban it here.
OPENSHIFT_MCP_SERVERS = ("openshift-mcp", "openshift-mcp-server")
OPENSHIFT_MCP_READ_TOOLS = {
    "events_list", "pods_list", "pods_list_in_namespace", "pods_get",
    "pods_log", "pods_top", "nodes_log", "nodes_stats_summary", "nodes_top",
    "namespaces_list", "projects_list", "resources_get", "resources_list",
    "get_alerts", "get_silences", "execute_instant_query",
    "execute_range_query", "list_metrics", "get_label_names",
    "get_label_values", "get_series", "show_timeseries",
}


def validate_cluster_read_grants(plugin_dir: Path) -> None:
    """No agent may hold a cluster-mutating or kubeconfig-dumping tool.

    `configuration_view` returns the kubeconfig — bearer tokens and client
    keys — so it is refused under every server name, not only the two
    OpenShift spellings. Every other grant on an OpenShift server must be
    one of the enumerated read tools; `hooks/mcp-boundary.py` is the
    runtime backstop for the same boundary."""
    for agent_md in sorted(plugin_dir.glob("agents/*.md")):
        fm = parse_frontmatter(agent_md)
        if fm is None:
            continue
        for tool in sorted(parse_tools(fm)):
            m = re.fullmatch(r"mcp__([\w-]+)__(.+)", tool)
            if not m:
                continue
            server, name = m.groups()
            if name == "configuration_view":
                error(
                    f"{rel(agent_md)} grants '{tool}' — it dumps the kubeconfig "
                    "(tokens, client keys) into the context window"
                )
            elif server in OPENSHIFT_MCP_SERVERS and name not in OPENSHIFT_MCP_READ_TOOLS:
                error(
                    f"{rel(agent_md)} grants '{tool}' — not one of the enumerated "
                    "read-only OpenShift MCP tools (a wildcard or a mutating tool "
                    "collapses cluster-diag's never-mutate boundary)"
                )


PIPELINE_MODEL_HEADER = "| Stage | Role | Output | Tools | Safety | Model |"
PERIODIC_MODEL_HEADER = "| Agent | Trigger | Role | Model |"
STRATEGY_MODEL_HEADER = "| Stage | Model | Rationale |"


def md_table_rows(text: str, header: str) -> list[list[str]]:
    """Cells of every row under the markdown table with exactly this header."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if line.strip() != header:
            continue
        rows = []
        for row in lines[i + 2:]:
            if not row.startswith("|"):
                break
            rows.append([c.strip().strip("*") for c in row.strip().strip("|").split("|")])
        return rows
    return []


def validate_model_sync(plugin_dir: Path) -> None:
    """Each agent's assigned model is declared identically everywhere.

    Findings record the model that *actually* ran; these tables record
    the one that was *assigned*. Comparing the two is the whole point of
    the record, so the assigned value has to be unambiguous: every agent
    appears in exactly one roster table, and SKILL.md's Model strategy
    table must not contradict the pipeline-stages table.
    """
    skill_md = plugin_dir / "skills" / "janus" / "SKILL.md"
    if not skill_md.exists():
        return
    text = skill_md.read_text()

    declared: dict[str, str] = {}
    for rows, header, col in (
        (md_table_rows(text, PIPELINE_MODEL_HEADER), "pipeline-stages", -1),
        (md_table_rows(text, PERIODIC_MODEL_HEADER), "periodic-agents", -1),
    ):
        if not rows:
            error(f"SKILL.md: no rows parsed from the {header} table")
        for cells in rows:
            declared[cells[0]] = cells[col]

    strategy = {cells[0]: cells[1] for cells in md_table_rows(text, STRATEGY_MODEL_HEADER)}
    if not strategy:
        error("SKILL.md: no rows parsed from the Model strategy table")

    for agent_md in sorted((plugin_dir / "agents").glob("*.md")):
        name = agent_md.stem
        fm = parse_frontmatter(agent_md)
        actual = (fm or {}).get("model")
        if not actual:
            error(f"agents/{name}.md declares no model in its frontmatter")
            continue
        if name not in declared:
            error(
                f"agents/{name}.md (model: {actual}) is in neither SKILL.md "
                f"roster table — its assigned model is undeclared"
            )
            continue
        if declared[name] != actual:
            error(
                f"agents/{name}.md declares model '{actual}' but SKILL.md's "
                f"roster table says '{declared[name]}'"
            )

    # The Model strategy table restates the pipeline stages with a rationale.
    # It must cover them all, and agree.
    for stage in pipeline_stages(plugin_dir):
        if stage not in strategy:
            error(f"SKILL.md: pipeline stage '{stage}' is missing from the Model strategy table")
        elif strategy[stage] != declared.get(stage):
            error(
                f"SKILL.md: Model strategy says '{stage}' is {strategy[stage]}, "
                f"pipeline-stages table says {declared.get(stage)}"
            )


MODEL_ALIASES = {"opus", "sonnet", "haiku", "inherit"}
# Deliberately wider than MODEL_ALIASES: fable is not an assignable family
# here, but a pinned fable ID is still a pinned ID and must be caught.
PINNED_MODEL_RE = re.compile(r"\bclaude-(?:opus|sonnet|haiku|fable)-\d[\w.-]*", re.I)


def validate_model_aliases(plugin_dir: Path) -> None:
    """Model choices name a family, never a version.

    An agent's `model:` and any model the bundled scripts request must be a
    family alias (opus / sonnet / haiku) that Claude Code resolves to the
    current release, or `inherit`, which resolves to no release at all —
    the stage runs on the lead session's model, whatever that is. fable is
    not assignable: the pipeline does not use it.
    A pinned ID such as `claude-sonnet-4-6` keeps
    running a retired model after every release — or fails outright once
    that ID is withdrawn — and nobody notices, because nothing about the
    pipeline's output says which version ran. The findings' `model:` key
    records the resolved model that actually ran; that is the one place a
    full ID belongs, and it is written at run time, not shipped here.
    """
    for agent_md in sorted((plugin_dir / "agents").glob("*.md")):
        model = (parse_frontmatter(agent_md) or {}).get("model")
        if model and model not in MODEL_ALIASES:
            error(
                f"agents/{agent_md.name}: model '{model}' is not a family alias "
                f"({' | '.join(sorted(MODEL_ALIASES))})"
            )
    shipped = (
        sorted(plugin_dir.glob("agents/*.md"))
        + sorted(plugin_dir.glob("skills/**/*.md"))
        + sorted(plugin_dir.glob("skills/**/*.py"))
        + sorted(plugin_dir.glob("hooks/*.py"))
    )
    for path in shipped:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            m = PINNED_MODEL_RE.search(line)
            if m:
                error(f"{rel(path)}:{n}: pinned model ID '{m.group(0)}' — use a family alias")


def validate_tool_grants(plugin_dir: Path) -> None:
    """No agent may hold a tool that provisions infrastructure.

    The IaC split (0.21.0) is only real if it is mechanical: iac-author
    authors, lab-verify executes behind the approval gate. A grant that
    lets any agent apply IaC directly collapses that boundary silently,
    so it fails the build rather than relying on prompt discipline."""
    for agent_md in sorted(plugin_dir.glob("agents/*.md")):
        fm = parse_frontmatter(agent_md)
        if fm is None:
            continue
        granted = parse_tools(fm)
        for tool, why in FORBIDDEN_TOOL_GRANTS.items():
            if tool in granted:
                error(f"{rel(agent_md)} grants '{tool}' — {why}")


OKP_PLAYBOOK = "references/playbook-okp.md"
OKP_READERS = ("agents/doc-search.md", "skills/okp-doc-search/SKILL.md")


def validate_okp_doc_id_sync(plugin_dir: Path) -> None:
    """okp-mcp mechanics have one home: skills/janus/references/playbook-okp.md.
    0.20.1 fixed the okp-doc-search skill alone and left the doc-search
    stage on the old rules, because each carried its own copy. Both now
    point at the playbook instead, so this check enforces the single source:
    the playbook carries the doc_id table (errata and CVE in their bare-'/'
    form), both readers cite it, and no other prompt grows a copy back."""
    playbook = plugin_dir / "skills" / "janus" / OKP_PLAYBOOK
    if not playbook.exists():
        error(f"Missing okp-mcp playbook: {rel(playbook)}")
        return
    # Rows of the doc_id table: | <type> | `<format>` | `<example>` |
    rows = {
        kind.strip().lower(): fmt
        for kind, fmt in re.findall(
            r"^\|([^|]+)\|\s*`(/[^`]+)`\s*\|", playbook.read_text(), re.M
        )
    }
    for kind in ("solutions", "articles", "documentation", "errata", "cve"):
        if kind not in rows:
            error(f"doc_id table in {rel(playbook)} has no '{kind}' row")
    for kind in ("errata", "cve"):
        if kind in rows and not rows[kind].endswith("}/"):
            error(
                f"doc_id format for {kind} in {rel(playbook)} is {rows[kind]!r} — "
                "errata and CVE doc_ids end in a bare '/', never '/index.html'"
            )
    for reader in OKP_READERS:
        md = plugin_dir / reader
        if md.exists() and OKP_PLAYBOOK not in md.read_text():
            error(f"{rel(md)} does not point at {OKP_PLAYBOOK}, the okp-mcp source of truth")
    for md in (
        sorted(plugin_dir.glob("agents/*.md"))
        + sorted(plugin_dir.glob("skills/*/SKILL.md"))
        + sorted(plugin_dir.glob("skills/*/references/*.md"))
    ):
        if md == playbook:
            continue
        text = md.read_text()
        for fmt in sorted(set(rows.values())):
            # A prefix test, so '/errata/{…}/index.html' counts as a copy too.
            if fmt in text:
                error(
                    f"{rel(md)} carries the okp-mcp doc_id format '{fmt}' — keep "
                    f"okp-mcp mechanics in {OKP_PLAYBOOK} only and cite it"
                )

    # Claims disproved against a live corpus on 2026-07-30 (see CHANGELOG
    # 0.20.1/0.20.2). Re-introducing any of them silently breaks retrieval.
    retired = {
        "must end in `/index.html`": "errata and CVE doc_ids end in a bare '/'",
        "Pass a query to": 'a query-less call returns "Document not found", not a nudge',
        "not a URL. Passing a URL fails": "a URL works when its path is already the doc_id",
    }
    for md in (
        sorted(plugin_dir.glob("agents/*.md"))
        + sorted(plugin_dir.glob("skills/*/SKILL.md"))
        + sorted(plugin_dir.glob("skills/*/references/*.md"))
    ):
        text = md.read_text()
        for phrase, why in retired.items():
            if phrase in text:
                error(f"{rel(md)} repeats a retired okp-mcp claim ({why}): {phrase!r}")


def validate_changelog_entry() -> None:
    """The plugin version must have a CHANGELOG.md section — release.yml
    publishes that section as the GitHub release notes."""
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    from release_notes import changelog_section, plugin_version

    version = plugin_version()
    if not changelog_section(version):
        error(f"CHANGELOG.md has no (or an empty) section for plugin version {version}")


def validate_dual_host_sync() -> None:
    """Tracked Antigravity files (plugin.json, hooks.json) must exactly match
    the generated output from .claude-plugin/plugin.json and hooks/hooks.json."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "sync_agy", REPO_ROOT / "scripts" / "sync-agy-agents.py"
    )
    if spec is None or spec.loader is None:
        error("Could not load scripts/sync-agy-agents.py")
        return
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for problem in mod.check_tracked_sync():
        error(problem)


def main() -> int:
    print(f"Validating marketplace: .claude-plugin/marketplace.json")
    marketplace = load_json(
        REPO_ROOT / ".claude-plugin" / "marketplace.json", ["name", "plugins"]
    )
    plugin_dirs: list[Path] = []
    if marketplace:
        for entry in marketplace.get("plugins", []):
            source = entry.get("source", "")
            plugin_dir = (REPO_ROOT / source).resolve()
            if not plugin_dir.is_dir():
                error(f"Marketplace plugin source does not exist: {source}")
                continue
            plugin_dirs.append(plugin_dir)

    for plugin_dir in plugin_dirs:
        print(f"Validating plugin: {rel(plugin_dir)}")
        claude_manifest = load_json(
            plugin_dir / ".claude-plugin" / "plugin.json",
            ["name", "description", "version"],
        )
        agy_manifest = load_json(
            plugin_dir / "plugin.json",
            ["name", "description", "version"],
        )
        if claude_manifest and agy_manifest:
            for key in ("name", "description", "version"):
                if claude_manifest.get(key) != agy_manifest.get(key):
                    error(
                        f"Manifest mismatch on '{key}': .claude-plugin/plugin.json "
                        f"!= plugin.json in {rel(plugin_dir)}"
                    )
            logo = agy_manifest.get("logo")
            if logo and not (plugin_dir / logo).is_file():
                error(f"Missing plugin logo: {rel(plugin_dir / logo)}")
        if (plugin_dir / ".mcp.json").exists():
            load_json(plugin_dir / ".mcp.json", ["mcpServers"])

        for skill_md in sorted(plugin_dir.glob("skills/*/SKILL.md")):
            validate_named_md(skill_md, "skill")
        for agent_md in sorted(plugin_dir.glob("agents/*.md")):
            validate_named_md(agent_md, "agent")

        validate_hooks(plugin_dir)
        validate_pipeline_stage_sync(plugin_dir)
        validate_skill_references(plugin_dir)
        validate_report_templates(plugin_dir)
        validate_model_sync(plugin_dir)
        validate_model_aliases(plugin_dir)
        validate_tool_grants(plugin_dir)
        validate_cluster_read_grants(plugin_dir)
        validate_mcp_server_aliases(plugin_dir)
        validate_okp_doc_id_sync(plugin_dir)
        validate_readme_agent_sync(plugin_dir)
        validate_prose_counts(plugin_dir)

    validate_changelog_entry()
    validate_dual_host_sync()

    claude_md = REPO_ROOT / ".claude" / "CLAUDE.md"
    if claude_md.exists():
        for m in re.finditer(r"^@(\S+)", claude_md.read_text(), re.M):
            if not (REPO_ROOT / m.group(1)).exists():
                error(f".claude/CLAUDE.md references missing file: {m.group(1)}")

    if errors:
        print(f"\nFAILED: {len(errors)} error(s)", file=sys.stderr)
        return 1
    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
