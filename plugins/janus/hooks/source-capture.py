#!/usr/bin/env python3
"""PostToolUse hook: capture document-reading MCP results verbatim into the case.

The evidence chain checks the report against the findings (quotecheck)
and the findings against the chain (chain.py). The one hop no mechanism
saw was the first: a finding quoting a KCS, a guide, a Jira ticket or an
LKML thread. The stage read the tool result, paraphrased or quoted it,
and the source was gone with the context window — so a mutated quote
there was invisible to every later check.

Asking the stage to save the source itself does not close that hop: a
model re-typing a 40,000-token document is expensive, and the copy is
exactly as trustworthy as the quote it is meant to check. So this hook
does it mechanically. When a stage calls one of the document-reading
tools in CAPTURE_TOOLS, the tool result is written — by this hook, not
by the model — to

    cases/<id>/audit/source-<NNN>-<server>-<tool>.md

which sits in `audit/*`: sealed into chain.jsonl here, re-sealed and
write-locked with the rest of the fact base at fan-in. JSON results are
flattened into readable markdown (a `<!-- field: … -->` marker line
before each long text field) so a quote copied from the document text matches the capture
verbatim, and the markers plus the document's own headings give
outline.py a tree to navigate. The hook
then returns `additionalContext` (Claude Code only — Antigravity's
PostToolUse output contract is unverified, so there the capture is
written silently and the stage finds it by globbing `audit/source-*`)
naming the file and, for a long
document, its outline — the structure-first read PageIndex is built on:
pick the section from the outline, Read only its line range, quote from
it, cite `audit/source-<NNN>-….md#L<a>-L<b>`. quotecheck.py checks
those quotes against the capture, inside the cited range.

Which case: `cases/.active-case`, written by `pipeline.py init` and
`brief`, removed by `handoff`. MCP calls carry no case path, and a hook
cannot see the stage's brief. No pointer, a pointer older than
ACTIVE_MAX_AGE_S, a case that does not exist or is already closed → no
capture. Two cases briefed concurrently in one project share the
pointer (last brief wins); run them from separate project directories.

What is never captured: anything outside CAPTURE_TOOLS — live cluster
reads (openshift-mcp), Slack, AWS support cases, drgn sessions — and
results over MAX_CHARS. A result already captured in this case (same
sha256) is not written twice; the existing file is named instead.

Fail-open by design, like evidence-chain.py: capturing is an aid to
checking, never a gate on investigating, so every exception exits 0. A
seal that failed is appended to `cases/<id>/chain-hook-errors.log`,
which `chain.py verify` warns on. A quote whose capture is missing is
simply not source-checked (quotecheck has nothing to read) — the old
state, not a new failure.
"""

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "skills" / "janus" / "scripts"
sys.path.insert(0, str(SCRIPTS))

# tool name → None (any server) or a substring the server name must contain.
# Tool names are matched exactly or as a `_`-suffix, so a plugin-prefixed
# `aws___read_documentation` still matches `read_documentation`.
CAPTURE_TOOLS = {
    # Red Hat knowledge
    "get_document": None,  # okp-mcp
    "search_portal": None,  # okp-mcp snippets
    "search": "mimcp",  # mimcp has no fetch; its search returns the content
    "get_kcs": None,  # rhkcs / redhat-kcs
    "redhat_docs_fetch": None,  # rh-docs / Red-Hat-documentation
    "get_cve_by_id": None,
    "get_errata_by_id": None,
    "list_advisory_packages": None,
    "rh_get_errata": None,
    # platform docs
    "microsoft_docs_fetch": None,
    "read_documentation": None,
    "read_sections": None,
    # trackers and upstream
    "getJiraIssue": None,
    "issue_read": None,
    "pull_request_read": None,
    "get_file_contents": "github",
    "get_commit": "github",
    "lore_message": None,
    "lore_thread": None,
    "lore_patch": None,
    "lore_patch_diff": None,
    # shipped source
    "read_file": "casket",
    "diff_file": "casket",
}
MAX_CHARS = 2_000_000
ACTIVE_MAX_AGE_S = 24 * 3600
OUTLINE_MIN_TOKENS = 1500
OUTLINE_NODES = 40
CLOSED = {"done", "needs_human", "failed"}
SHA_RE = re.compile(r"sha256=([0-9a-f]{64})")


def parse_event(data):
    """(is_antigravity, tool_name, tool_args, response) from a PostToolUse event."""
    if "toolCall" in data:
        tc = data.get("toolCall") or {}
        resp = next((x for x in (data.get("toolResult"), data.get("result"),
                                 tc.get("result"), data.get("output")) if x is not None), None)
        return True, tc.get("name", ""), tc.get("args") or {}, resp
    return False, data.get("tool_name", ""), data.get("tool_input") or {}, data.get("tool_response")


def resolve(tool_name, tool_args):
    """(server, tool, args) for an MCP call, or None."""
    if tool_name == "call_mcp_tool":
        args = tool_args.get("Arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {}
        return (str(tool_args.get("ServerName") or ""), str(tool_args.get("ToolName") or ""),
                args if isinstance(args, dict) else {})
    if tool_name.startswith("mcp__"):
        rest = tool_name[len("mcp__"):]
        if "__" in rest:
            server, tool = rest.split("__", 1)
            return server, tool, tool_args
    if tool_name.startswith("mcp_"):
        rest = tool_name[len("mcp_"):]
        if "_" in rest:
            server, tool = rest.split("_", 1)
            return server, tool, tool_args
    return None


def wanted(server, tool):
    for name, need in CAPTURE_TOOLS.items():
        if tool == name or tool.endswith("_" + name):
            if need is None or need in server.lower():
                return True
    return False


# --- rendering -------------------------------------------------------------

def _is_scalar_line(v):
    return not isinstance(v, (dict, list)) and "\n" not in str(v) and len(str(v)) <= 160


def render_json(obj, path="", out=None):
    out = [] if out is None else out
    if isinstance(obj, dict):
        for k, v in obj.items():
            render_json(v, f"{path}.{k}" if path else str(k), out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            render_json(v, f"{path}[{i}]", out)
    elif _is_scalar_line(obj):
        out.append(f"- **{path or 'value'}**: {'null' if obj is None else obj}")
    else:
        out.append(f"\n<!-- field: {path or 'value'} -->\n{obj}\n")
    return out


def _text_or_json(text):
    stripped = text.strip()
    if stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
        try:
            return "\n".join(render_json(json.loads(stripped)))
        except ValueError:
            pass
    return text


def response_text(resp):
    if resp is None:
        return ""
    if isinstance(resp, str):
        return _text_or_json(resp)
    if isinstance(resp, dict) and isinstance(resp.get("content"), list):
        resp = resp["content"]
    if isinstance(resp, list):
        parts = []
        for item in resp:
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(_text_or_json(str(item.get("text", ""))))
            elif isinstance(item, str):
                parts.append(_text_or_json(item))
            else:
                parts.append("\n".join(render_json(item)))
        return "\n\n".join(p for p in parts if p.strip())
    return "\n".join(render_json(resp))


# --- case resolution -------------------------------------------------------

def project_dir(data):
    for cand in (os.environ.get("CLAUDE_PROJECT_DIR"), data.get("cwd"), os.getcwd()):
        if cand and (Path(cand) / "cases" / ".active-case").is_file():
            return Path(cand)
    return None


def case_status(case_dir):
    for line in (case_dir / "case.yaml").read_text(encoding="utf-8").splitlines():
        m = re.match(r"^status:\s*['\"]?([\w-]+)", line)
        if m:
            return m.group(1)
    return None


def active_case(data):
    root = project_dir(data)
    if root is None:
        return None
    pointer = root / "cases" / ".active-case"
    if time.time() - pointer.stat().st_mtime > ACTIVE_MAX_AGE_S:
        return None
    case_id = pointer.read_text(encoding="utf-8").strip()
    if not case_id or "/" in case_id or case_id.startswith("."):
        return None
    case_dir = root / "cases" / case_id
    if not (case_dir / "case.yaml").is_file() or case_status(case_dir) in CLOSED:
        return None
    return case_dir


# --- capture ---------------------------------------------------------------

def _safe(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", name).strip("-")[:40] or "x"


def existing_capture(audit, sha):
    for p in sorted(audit.glob("source-*.md")):
        try:
            with open(p, encoding="utf-8") as f:
                m = SHA_RE.search(f.readline())
        except OSError:
            continue
        if m and m.group(1) == sha:
            return p
    return None


def next_path(audit, server, tool):
    nums = [int(m.group(1)) for p in audit.glob("source-*.md")
            if (m := re.match(r"source-(\d+)-", p.name))]
    n = max(nums, default=0) + 1
    return audit / f"source-{n:03d}-{_safe(server)}-{_safe(tool)}.md"


def capture(case_dir, server, tool, args, body):
    """Write (or find) the capture. Returns (path, created)."""
    audit = case_dir / "audit"
    audit.mkdir(exist_ok=True)
    sha = hashlib.sha256(body.encode("utf-8")).hexdigest()
    found = existing_capture(audit, sha)
    if found:
        return found, False
    arg_text = json.dumps(args, ensure_ascii=False, sort_keys=True)
    if len(arg_text) > 300:
        arg_text = arg_text[:300] + "…"
    arg_text = arg_text.replace("--", "- -")  # keep the HTML comment well-formed
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    header = (f"<!-- janus source capture | server={server} | tool={tool} | "
              f"args={arg_text} | captured_at={ts} | sha256={sha} -->\n")
    content = header + body + ("" if body.endswith("\n") else "\n")
    for _ in range(50):
        # Two parallel stages can pick the same next number; exclusive
        # create makes the loser re-check for a duplicate and take the next.
        path = next_path(audit, server, tool)
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(content)
            break
        except FileExistsError:
            found = existing_capture(audit, sha)
            if found:
                return found, False
    else:
        return None, False
    try:
        import chain

        chain.seal(str(case_dir), [str(path)], actor="hook")
    except Exception as e:
        try:
            with open(case_dir / "chain-hook-errors.log", "a", encoding="utf-8") as f:
                f.write(f"{ts} seal failed: {path}: {type(e).__name__}: {e}\n")
        except Exception:
            pass
    return path, True


def context_message(case_dir, path, created):
    import outline

    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(case_dir).as_posix()
    tokens = outline.estimate_tokens(text)
    lines = len(outline.file_lines(text))
    verb = "captured" if created else "already captured"
    msg = (f"janus source-capture: this result is {verb} verbatim at {rel} "
           f"({lines} lines, ~{tokens} tokens). Quote from that file and attribute "
           f"the quote to `{rel}#L<start>-L<end>` (references/source-capture.md).")
    if tokens >= OUTLINE_MIN_TOKENS:
        nodes = outline.outline(text, OUTLINE_NODES)
        msg += ("\nOutline (id, line range, tokens, title) — Read only the sections "
                "the case needs:\n" + outline.render(nodes))
    return msg


def main():
    try:
        data = json.load(sys.stdin)
        is_agy, tool_name, tool_args, resp = parse_event(data)
        resolved = resolve(str(tool_name), tool_args if isinstance(tool_args, dict) else {})
        if not resolved or not wanted(resolved[0], resolved[1]):
            return
        if isinstance(resp, dict) and resp.get("isError"):
            return
        case_dir = active_case(data)
        if case_dir is None:
            return
        body = response_text(resp)
        if not body.strip() or len(body) > MAX_CHARS:
            return
        path, created = capture(case_dir, *resolved, body)
        if path is not None and not is_agy:
            json.dump({"hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": context_message(case_dir, path, created),
            }}, sys.stdout)
    except Exception:
        pass
    finally:
        sys.exit(0)


if __name__ == "__main__":
    main()
