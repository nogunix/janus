#!/usr/bin/env python3
"""PreToolUse hook: deterministic MCP tool-grant and secret boundary across hosts.

Claude Code enforces per-agent MCP allowlists via `tools:` frontmatter
(`mcp__<server>__<tool>`), validated offline by `scripts/validate.py`.
Antigravity (`agy`) invokes lazy-loaded MCP tools dynamically via
`call_mcp_tool(ServerName, ToolName, Arguments)` with `inheritMcp: true`,
bypassing static `tools:` enumeration. Furthermore, static allowlists
cannot inspect *arguments* (such as `resources_get` reading `kind: Secret`).

This hook enforces JANUS's two MCP safety invariants identically on both
Claude Code (`mcp__*`) and Antigravity (`call_mcp_tool` / `mcp_*`):

1. **No infrastructure mutation, playbook execution, or external ticket/PR
   creation via MCP**:
   - `ansible`: `ansible_navigator`, `ade_setup_environment`
   - `terraform`: enterprise mutating/applying tools (`create_run`,
     `apply_run`, `action_run`, `cancel_run`, `force_cancel_run`,
     `discard_run`, `create_workspace`, `update_workspace`,
     `delete_workspace`)
   - `atlassian`: `executeWrite`, `executeDestructive`
   - `aws-mcp` / `plugin:aws-core:aws-mcp`: `aws___call_aws`, `aws___run_script`
   - `aws-support`: case-mutating tools (`create_case`, `resolve_case`,
     `add_communication_to_case`, `add_attachments_to_set`)
   - `github`: write tools (`create_issue`, `update_issue`,
     `add_issue_comment`, `create_pull_request`, `update_pull_request`,
     `merge_pull_request`, `create_pull_request_review`,
     `create_or_update_file`, `push_files`, `delete_file`, `create_branch`,
     `fork_repository`, `create_repository`)
   - `openshift-mcp` / `openshift-mcp-server` / Kubernetes MCP: cluster-
     mutating tools (`pods_exec`, `pods_run`, `pods_delete`,
     `resources_create_or_update`, `resources_delete`, `resources_scale`,
     `nodes_debug_exec`, `helm_install`, `helm_uninstall`, `vm_*`
     create/clone/lifecycle, alert-rule and silence writes, and the
     debug-pod launchers `exec_dns_in_pod`, `tcpdump`, `pwru`). cluster-diag
     is a live *read*; mutation belongs to lab-verify's approved window.

2. **No cluster credentials or Secret payloads in context via MCP**:
   - `openshift-mcp` / Kubernetes MCP:
     - `configuration_view` (dumps kubeconfig YAML with tokens/keys)
     - `resources_get` / `resources_list` when `kind` targets credential
       objects (`Secret`, `OAuthAccessToken`, `OAuthAuthorizeToken`,
       `OAuthClient`, `OAuthClientAuthorization`, `TokenRequest`,
       `ServiceAccountToken`).

Host identity comes from the hook command line: the generated Antigravity
registration (`plugins/janus/hooks.json`, written by
`scripts/sync-agy-agents.py`) passes `--host antigravity`. Without the flag
the host is inferred from the payload, which a truncated payload can hide.

Fail direction (issue #31): on Claude Code the static `tools:` grants are
the first layer, so a payload this hook cannot parse, or an exception in
it, still exits 0 (fail-open, like the other hooks). On Antigravity this
hook is the only MCP boundary, so the same failures deny the call
(fail-closed) with a reason that names the parse failure. A
`call_mcp_tool` whose `Arguments` is not a JSON object (an unparsable
string, a list, a number) is denied on either host: the argument-level
checks cannot see inside it.
"""
from __future__ import annotations

import json
import sys
from typing import Any

# Exact tool names denied regardless of server alias spelling where the
# tool name itself is unambiguous, plus server-scoped rules below.
FORBIDDEN_TOOLS_BY_NAME: dict[str, str] = {
    "ansible_navigator": (
        "Blocked: `ansible_navigator` executes playbooks against targets. "
        "Provisioning/execution is permitted only in approved `lab-verify` "
        "runs via explicit shell commands recorded in `audit/`."
    ),
    "ade_setup_environment": (
        "Blocked: `ade_setup_environment` invokes the host package manager."
    ),
    "executeWrite": (
        "Blocked: Rovo MCP `executeWrite` mutates Jira/Confluence state; "
        "JANUS stages are strictly read-only."
    ),
    "executeDestructive": (
        "Blocked: Rovo MCP `executeDestructive` is forbidden; JANUS stages "
        "are strictly read-only."
    ),
    "aws___call_aws": (
        "Blocked: `aws___call_aws` invokes live AWS APIs; static stages may "
        "only read documentation."
    ),
    "aws___run_script": (
        "Blocked: `aws___run_script` executes arbitrary boto3 scripts."
    ),
    "configuration_view": (
        "Blocked: `configuration_view` dumps raw kubeconfig YAML (including "
        "bearer tokens and client keys) into the context window."
    ),
}

TERRAFORM_MUTATING_TOOLS = {
    "create_run",
    "apply_run",
    "action_run",
    "cancel_run",
    "force_cancel_run",
    "discard_run",
    "create_workspace",
    "update_workspace",
    "delete_workspace",
}

AWS_SUPPORT_MUTATING_TOOLS = {
    "create_case",
    "resolve_case",
    "add_communication_to_case",
    "add_attachments_to_set",
}

GITHUB_MUTATING_TOOLS = {
    "create_issue",
    "update_issue",
    "add_issue_comment",
    "create_pull_request",
    "update_pull_request",
    "merge_pull_request",
    "create_pull_request_review",
    "create_or_update_file",
    "push_files",
    "delete_file",
    "create_branch",
    "fork_repository",
    "create_repository",
}

# Matched only on servers whose name says Kubernetes/OpenShift, because
# names such as `create_silence` or `vm_create` are not unambiguous alone.
KUBE_SERVER_HINTS = ("openshift", "kubernetes", "k8s")

KUBE_MUTATING_TOOLS = {
    "pods_exec",
    "pods_run",
    "pods_delete",
    "resources_create_or_update",
    "resources_delete",
    "resources_scale",
    "nodes_debug_exec",
    "helm_install",
    "helm_uninstall",
    "vm_create",
    "vm_create_from_template",
    "vm_clone",
    "vm_lifecycle",
    "create_alert_rule",
    "update_alert_rule",
    "delete_alert_rules",
    "create_silence",
    "update_silence",
    "delete_silence",
    "exec_dns_in_pod",
    "tcpdump",
    "pwru",
}

SENSITIVE_KUBE_KINDS = {
    "secret",
    "secrets",
    "oauthaccesstoken",
    "oauthaccesstokens",
    "oauthauthorizetoken",
    "oauthauthorizetokens",
    "oauthclient",
    "oauthclients",
    "oauthclientauthorization",
    "oauthclientauthorizations",
    "tokenrequest",
    "tokenrequests",
    "serviceaccounttoken",
    "serviceaccounttokens",
}


def parse_event(data: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    """Return (is_antigravity, tool_name, tool_args) from a PreToolUse event."""
    if "toolCall" in data:
        tc = data.get("toolCall") or {}
        return True, tc.get("name", ""), tc.get("args") or {}
    return False, data.get("tool_name", ""), data.get("tool_input") or {}


class UnparsableCall(ValueError):
    """An MCP call whose arguments the boundary cannot inspect."""


def resolve_mcp_call(
    tool_name: str, tool_args: dict[str, Any]
) -> tuple[str, str, dict[str, Any]] | None:
    """Normalize an MCP invocation into (server, tool, mcp_args), or None."""
    if tool_name == "call_mcp_tool":
        server = str(tool_args.get("ServerName") or "")
        tool = str(tool_args.get("ToolName") or "")
        raw_args = tool_args.get("Arguments")
        if raw_args is None or (isinstance(raw_args, str) and not raw_args.strip()):
            mcp_args = {}
        elif isinstance(raw_args, dict):
            mcp_args = raw_args
        elif isinstance(raw_args, str):
            try:
                mcp_args = json.loads(raw_args)
            except json.JSONDecodeError:
                raise UnparsableCall(f"`Arguments` for `{tool}` is not valid JSON")
        else:
            mcp_args = None
        if not isinstance(mcp_args, dict):
            raise UnparsableCall(f"`Arguments` for `{tool}` is not a JSON object")
        return server, tool, mcp_args

    if tool_name.startswith("mcp__"):
        rest = tool_name[len("mcp__") :]
        if "__" in rest:
            server, tool = rest.split("__", 1)
            return server, tool, tool_args

    if tool_name.startswith("mcp_"):
        rest = tool_name[len("mcp_") :]
        if "_" in rest:
            server, tool = rest.split("_", 1)
            return server, tool, tool_args

    return None


def denied_reason(tool_name: str, tool_args: dict[str, Any]) -> str | None:
    """Return a human-readable deny reason if the MCP call violates boundaries."""
    try:
        resolved = resolve_mcp_call(tool_name, tool_args)
    except UnparsableCall as e:
        return (
            f"Blocked: {e}, so the MCP boundary cannot check its arguments "
            "(for example a `kind: Secret` read). Resend the call with "
            "`Arguments` as a JSON object."
        )
    if resolved is None:
        return None
    server, tool, mcp_args = resolved
    server_norm = server.lower().replace(":", "_")

    if tool in FORBIDDEN_TOOLS_BY_NAME:
        return FORBIDDEN_TOOLS_BY_NAME[tool]

    if "terraform" in server_norm and tool in TERRAFORM_MUTATING_TOOLS:
        return (
            f"Blocked: Terraform MCP `{tool}` mutates remote state/runs. "
            "Only read-only registry lookups are permitted in static stages."
        )

    if "support" in server_norm and tool in AWS_SUPPORT_MUTATING_TOOLS:
        return (
            f"Blocked: AWS Support MCP `{tool}` mutates support cases. "
            "JANUS only permits read-only `describe_*` operations."
        )

    if "github" in server_norm and tool in GITHUB_MUTATING_TOOLS:
        return (
            f"Blocked: GitHub MCP `{tool}` writes to upstream repositories. "
            "JANUS never opens or modifies issues, PRs, or branches autonomously."
        )

    if any(h in server_norm for h in KUBE_SERVER_HINTS) and tool in KUBE_MUTATING_TOOLS:
        return (
            f"Blocked: Kubernetes/OpenShift MCP `{tool}` mutates the cluster or "
            "launches a pod on it. JANUS live reads (cluster-diag) never mutate; "
            "lab changes run only in approved `lab-verify` via explicit shell "
            "commands recorded in `audit/`."
        )

    if tool in ("resources_get", "resources_list"):
        kind = str(mcp_args.get("kind") or "").strip().lower()
        if kind in SENSITIVE_KUBE_KINDS:
            return (
                f"Blocked: `{tool}` on kind `{mcp_args.get('kind')}` exposes "
                "credential material in the context window (findings/reports "
                "are committed to git). Inspect non-secret resources or leave "
                "secret values to the human."
            )

    return None


def deny_payload(reason: str, is_antigravity: bool = False) -> dict[str, Any]:
    if is_antigravity:
        return {"decision": "deny", "reason": reason}
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }


def fail_closed_reason(what: str) -> str:
    return (
        f"Blocked: the JANUS MCP boundary hook could not check this call "
        f"({what}). On Antigravity this hook is the only MCP boundary, so an "
        "unchecked call is denied. Retry the call; if it keeps failing, report "
        "the hook failure to the lead rather than routing around it."
    )


def evaluate(raw: str, host: str | None = None) -> tuple[bool, str | None]:
    """(is_antigravity, deny reason or None) for a raw PreToolUse payload.

    Fail-open on Claude Code, fail-closed on Antigravity (module docstring).
    `host` ("antigravity" / "claude-code") comes from the command line and
    wins over anything inferred from the payload.
    """
    trusted = {"antigravity": True, "claude-code": False}.get(host or "")
    agy = trusted if trusted is not None else '"toolCall"' in raw

    def fail(what: str) -> tuple[bool, str | None]:
        return agy, fail_closed_reason(what) if agy else None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return fail("payload is not valid JSON")
    except Exception as e:  # RecursionError on deep nesting, MemoryError, ...
        return fail(f"{type(e).__name__} while decoding the payload")
    if not isinstance(data, dict):
        return fail("payload is not a JSON object")
    try:
        is_agy, tool_name, tool_args = parse_event(data)
        if trusted is not None:
            is_agy = trusted
        agy = is_agy
        if not isinstance(tool_args, dict):
            return fail("tool arguments are not a JSON object")
        return is_agy, denied_reason(str(tool_name), tool_args)
    except Exception as e:  # a bug here must not open the boundary on agy
        if trusted is None:
            agy = agy or "toolCall" in data
        return fail(f"{type(e).__name__} in the hook")


def host_arg(argv: list[str]) -> str | None:
    """`--host antigravity|claude-code` from the hook command line."""
    for i, arg in enumerate(argv):
        if arg == "--host" and i + 1 < len(argv):
            return argv[i + 1]
        if arg.startswith("--host="):
            return arg.split("=", 1)[1]
    return None


def main() -> None:
    host = host_arg(sys.argv[1:])
    try:
        raw = sys.stdin.read()
    except Exception:
        if host == "antigravity":
            json.dump(deny_payload(fail_closed_reason("stdin could not be read"), True), sys.stdout)
        sys.exit(0)
    is_agy, reason = evaluate(raw, host)
    if reason:
        json.dump(deny_payload(reason, is_antigravity=is_agy), sys.stdout)
    sys.exit(0)


if __name__ == "__main__":
    main()
