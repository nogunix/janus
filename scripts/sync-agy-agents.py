#!/usr/bin/env python3
"""Synchronize dual-host manifests, hooks, and local Antigravity overrides.

Single-source-of-truth files (Claude Code format):
  - plugins/janus/.claude-plugin/plugin.json  -> plugins/janus/plugin.json
  - plugins/janus/hooks/hooks.json            -> plugins/janus/hooks.json
  - plugins/janus/agents/*.md                 -> .agents/agents/* (gitignored)
  - plugins/janus/rules/AGENTS.md             -> .agents/rules/janus-orchestrator.md (gitignored)

Usage:
    python3 scripts/sync-agy-agents.py           # sync tracked files + local .agents/
    python3 scripts/sync-agy-agents.py --tracked # sync tracked plugin.json & hooks.json only
    python3 scripts/sync-agy-agents.py --check   # verify tracked files are in sync (CI-safe)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = REPO_ROOT / "plugins" / "janus"
CLAUDE_MANIFEST = PLUGIN_DIR / ".claude-plugin" / "plugin.json"
AGY_MANIFEST = PLUGIN_DIR / "plugin.json"
CLAUDE_HOOKS = PLUGIN_DIR / "hooks" / "hooks.json"
AGY_HOOKS = PLUGIN_DIR / "hooks.json"

SRC_DIR = PLUGIN_DIR / "agents"
OUT_DIR = REPO_ROOT / ".agents" / "agents"
RULES_SRC = PLUGIN_DIR / "rules" / "AGENTS.md"
RULES_OUT = REPO_ROOT / ".agents" / "rules" / "janus-orchestrator.md"

PRO_AGENTS = {"crash-analyze", "lab-verify", "synthesize", "self-improver", "upstream-adviser"}

AGY_TOOLS = (
    "[send_message, view_file, search_web, schedule, generate_image, "
    "multi_replace_file_content, replace_file_content, write_to_file, "
    "run_command, manage_task]"
)

AGY_TOOL_NOTE = """\
## Antigravity Tool Mapping (when running under Antigravity / agy)

When running inside Google Antigravity (`agy`), use the native Antigravity tool names:
- File reading: `read_file` / `view_file` (instead of `Read`)
- File writing/editing: `write_file` / `write_to_file` and `edit_file` / `replace_file_content` / `multi_replace_file_content` (instead of `Write` / `Edit`). **Always** use these file tools for tracked files under `cases/<id>/` so the PostToolUse evidence-chain hook seals every write.
- Shell commands: `run_command` (instead of `Bash`)
- Messaging: `send_message` (instead of `SendMessage`)
- MCP tools: All MCP servers are lazy-loaded. Read `~/.gemini/antigravity-cli/mcp/<serverName>/<toolName>.json` for a tool schema if needed, then call `call_mcp_tool(ServerName="<serverName>", ToolName="<toolName>", Arguments={...})`.
"""

FRONTMATTER_RE = re.compile(r"^---\n(.*?\n)---\n(.*)$", re.S)

HOOK_MATCHER_MAP = {
    "Bash": "run_command",
    "Write|Edit|MultiEdit|NotebookEdit": (
        "write_to_file|write_file|replace_file_content|edit_file|"
        "multi_replace_file_content|notebook_edit"
    ),
    "Write": "write_to_file|write_file",
    "mcp__.*": "call_mcp_tool|mcp_.*",
}


def build_agy_manifest(claude_data: dict[str, Any]) -> dict[str, Any]:
    """Derive Antigravity plugins/janus/plugin.json from .claude-plugin/plugin.json."""
    out: dict[str, Any] = {
        "name": claude_data["name"],
        "description": claude_data["description"],
        "version": claude_data["version"],
    }
    if "author" in claude_data:
        out["author"] = claude_data["author"]
    if "homepage" in claude_data:
        out["homepage"] = claude_data["homepage"]
    out["repository"] = claude_data.get("repository", claude_data.get("homepage", ""))
    if "license" in claude_data:
        out["license"] = claude_data["license"]
    out["logo"] = "assets/logo.svg"
    return out


def build_agy_hooks(claude_hooks_data: dict[str, Any], plugin_name: str = "janus") -> dict[str, Any]:
    """Derive Antigravity plugins/janus/hooks.json from hooks/hooks.json."""
    events_out: dict[str, Any] = {}
    for event_name, groups in claude_hooks_data.get("hooks", {}).items():
        converted_groups = []
        for group in groups:
            matcher = group.get("matcher", "")
            if matcher not in HOOK_MATCHER_MAP:
                raise ValueError(
                    f"Unmapped Claude Code hook matcher {matcher!r} in hooks/hooks.json; "
                    "add its Antigravity equivalent to HOOK_MATCHER_MAP"
                )
            converted_hooks = []
            for h in group.get("hooks", []):
                h_copy = dict(h)
                if "command" in h_copy:
                    # `--host antigravity` tells a hook which host runs it
                    # without trusting the payload, which may be truncated
                    # (mcp-boundary.py fails closed only on Antigravity).
                    # Hooks that ignore their arguments are unaffected.
                    h_copy["command"] = h_copy["command"].replace(
                        "${CLAUDE_PLUGIN_ROOT}/", "./"
                    ) + " --host antigravity"
                converted_hooks.append(h_copy)
            converted_groups.append(
                {
                    "matcher": HOOK_MATCHER_MAP[matcher],
                    "hooks": converted_hooks,
                }
            )
        events_out[event_name] = converted_groups
    return {plugin_name: events_out}


def check_tracked_sync() -> list[str]:
    """Return a list of drift errors between Claude Code and Antigravity tracked files."""
    problems: list[str] = []
    try:
        claude_manifest = json.loads(CLAUDE_MANIFEST.read_text(encoding="utf-8"))
        expected_manifest = build_agy_manifest(claude_manifest)
        actual_manifest = json.loads(AGY_MANIFEST.read_text(encoding="utf-8"))
        if actual_manifest != expected_manifest:
            problems.append(
                "plugins/janus/plugin.json is out of sync with "
                "plugins/janus/.claude-plugin/plugin.json (run `python3 scripts/sync-agy-agents.py --tracked`)"
            )
    except Exception as exc:
        problems.append(f"Failed to compare plugin manifests: {exc}")

    try:
        claude_hooks = json.loads(CLAUDE_HOOKS.read_text(encoding="utf-8"))
        expected_hooks = build_agy_hooks(claude_hooks)
        actual_hooks = json.loads(AGY_HOOKS.read_text(encoding="utf-8"))
        if actual_hooks != expected_hooks:
            problems.append(
                "plugins/janus/hooks.json is out of sync with "
                "plugins/janus/hooks/hooks.json (run `python3 scripts/sync-agy-agents.py --tracked`)"
            )
    except Exception as exc:
        problems.append(f"Failed to compare hook manifests: {exc}")

    return problems


def sync_tracked_files() -> None:
    claude_manifest = json.loads(CLAUDE_MANIFEST.read_text(encoding="utf-8"))
    AGY_MANIFEST.write_text(
        json.dumps(build_agy_manifest(claude_manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    claude_hooks = json.loads(CLAUDE_HOOKS.read_text(encoding="utf-8"))
    AGY_HOOKS.write_text(
        json.dumps(build_agy_hooks(claude_hooks), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(
        f"Synced tracked host manifests: {AGY_MANIFEST.relative_to(REPO_ROOT)}, "
        f"{AGY_HOOKS.relative_to(REPO_ROOT)}"
    )


def convert_agent_markdown(text: str, agent_name: str = "") -> str:
    m = FRONTMATTER_RE.match(text)
    if not m:
        raise ValueError("Missing YAML frontmatter")
    fm, body = m.group(1), m.group(2)
    fm_new = re.sub(
        r"^tools:.*$",
        f"tools: {AGY_TOOLS}\ninheritMcp: true",
        fm,
        flags=re.M,
    )
    target_model = "pro" if agent_name in PRO_AGENTS else "inherit"
    fm_new = re.sub(r"^model:.*$", f"model: {target_model}", fm_new, flags=re.M)
    return f"---\n{fm_new}---\n\n{AGY_TOOL_NOTE}\n{body.lstrip()}"


def sync_local_agents() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    count = 0
    for src in sorted(SRC_DIR.glob("*.md")):
        converted = convert_agent_markdown(src.read_text(encoding="utf-8"), src.stem)
        (OUT_DIR / f"{src.stem}.md").write_text(converted, encoding="utf-8")
        sub_dir = OUT_DIR / src.stem
        sub_dir.mkdir(parents=True, exist_ok=True)
        (sub_dir / "agent.md").write_text(converted, encoding="utf-8")
        count += 1
    print(f"Synced {count} Antigravity agent definitions to {OUT_DIR.relative_to(REPO_ROOT)}")
    if RULES_SRC.exists():
        RULES_OUT.parent.mkdir(parents=True, exist_ok=True)
        rule_text = RULES_SRC.read_text(encoding="utf-8")
        if not rule_text.startswith("---\n"):
            rule_text = f"---\ntrigger: always_on\n---\n\n{rule_text}"
        RULES_OUT.write_text(rule_text, encoding="utf-8")
        print(f"Synced Orchestrator rule to {RULES_OUT.relative_to(REPO_ROOT)}")
    elif RULES_OUT.exists():
        RULES_OUT.unlink()
        print(f"Removed stale Orchestrator rule at {RULES_OUT.relative_to(REPO_ROOT)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--check",
        action="store_true",
        help="Check that tracked Antigravity files match Claude Code sources without writing.",
    )
    group.add_argument(
        "--tracked",
        action="store_true",
        help="Sync tracked plugin.json and hooks.json only (do not touch gitignored .agents/).",
    )
    args = parser.parse_args(argv)

    if args.check:
        problems = check_tracked_sync()
        if problems:
            for p in problems:
                print(f"  ERROR: {p}", file=sys.stderr)
            return 1
        print("Tracked dual-host manifests and hooks are in sync.")
        return 0

    sync_tracked_files()
    if not args.tracked:
        sync_local_agents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
