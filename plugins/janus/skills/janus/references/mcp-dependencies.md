<!-- Part of the janus skill. SKILL.md says when the lead reads this file. -->

# MCP dependencies

Read at intake when a server is missing, or when a human asks how to
register one.

`casket` (versioned source — optional; source-trace activates only when
this server is registered, and its absence is normal), `okp-mcp` (Red Hat docs/CVE/errata/KB),
`mimcp` (the MCP server built into the Offline Knowledge Portal 1.3 and
later — the same offline corpus as okp-mcp through one hybrid `search`
tool, with no KCS solutions and no fetch tool; Red Hat is replacing
okp-mcp with it. Served at `/mcp` on the portal's web port:
`claude mcp add --scope user --transport http mimcp
http://<okp-host>:<port>/mcp`. Optional: doc-search uses okp-mcp when
both are connected and mimcp otherwise; `playbook-mimcp.md`),
`rhkcs` (`rhkcs-mcp` from
[cldmnky/mcp-servers](https://github.com/cldmnky/mcp-servers) — a
community server that searches the Customer Portal's KCS solutions and
articles live via `search_kcs` / `get_kcs`, so it sees solutions newer
than the offline snapshot and fills the KCS gap when only mimcp is
connected. Needs the user's Red Hat API offline token in
`RH_API_OFFLINE_TOKEN`; run it on stdio, or `rhkcs-mcp -http <addr>` and
`claude mcp add --scope user --transport http rhkcs http://<addr>/mcp`.
Its HTTP mode has no client authentication — bind it to localhost or a
trusted network. Optional; `playbook-rhkcs.md`),
`rh-api-mcp` (live Red Hat Customer Portal API — authoritative errata
lookup by advisory ID via `rh_get_errata`, complementing okp-mcp's offline
corpus; when `rh-security-mcp` is connected it takes over advisory lookup
and rh-api-mcp is the fallback plus the account inventory below. The two are complementary, not competing: okp-mcp is the
exploration/discovery engine (CVE search, solution articles, natural-language
queries); rh-api-mcp is the precise lookup engine (exact errata ID →
structured JSON with CVE list, affected products, Bugzilla links). okp-mcp
cannot reliably find an errata by bare advisory ID; rh-api-mcp has no search
capability. The optimal pipeline is: okp-mcp discovers → errata ID extracted
→ `rh_get_errata` retrieves authoritative details → finding promoted from
REASONED to VERIFIED. Also provides subscription/system inventory via
`rh_list_subscriptions`, `rh_list_systems`, `rh_get_system` for cases that
need entitlement or registration context. Read-only — JANUS never modifies
subscriptions or system registrations. Optional: doc-search runs without it
but records the absence as a gap when live errata lookup would have helped),
`rh-docs` (the [MCP server for Red Hat
Documentation](https://docs.redhat.com/en/documentation/mcp_server_for_red_hat_documentation/current)
— Red Hat-hosted, GA 2026-10, live docs.redhat.com search and Markdown
fetch via `redhat_docs_search` / `redhat_docs_fetch`. Covers product
documentation only — no KCS, CVE or errata — so it complements okp-mcp
rather than replacing it: rh-docs answers "what do the docs say now"
past okp-mcp's snapshot cutoff, okp-mcp keeps KCS/CVE discovery and the
section anchors rh-docs does not return. Authenticates with Red Hat SSO
(OAuth; complete it once via `/mcp` → Authenticate):
`claude mcp add --scope user --transport http rh-docs
https://docs-mcp.api.redhat.com/mcp`. Optional: doc-search runs on
okp-mcp alone),
`rh-security-mcp` (the [MCP server for Red Hat security
content](https://docs.redhat.com/en/documentation/mcp_server_for_red_hat_security_content/1.0)
— Red Hat-hosted, live CVE and advisory search with product / severity /
date filters, per-product affected state, CVE → advisory mapping and
per-RPM package lists. It supersedes rh-api-mcp's `rh_get_errata` for
advisory lookup and replaces okp-mcp for CVE / errata discovery when
connected; okp-mcp keeps the KCS solutions that discuss those CVEs.
Same Red Hat SSO as rh-docs: `claude mcp add --scope user --transport
http rh-security-mcp https://security-mcp.api.redhat.com/mcp`, then
`/mcp` → Authenticate. `rh-security-mcp` is also the name Red Hat's own
setup page suggests, so it needs no alias. Optional: doc-search runs
without it),
`mslearn`
(Microsoft Learn docs — ARO/Azure layer for doc-search; public remote server,
no auth: `claude mcp add --transport http mslearn
https://learn.microsoft.com/api/mcp`), `aws-docs` / `aws-knowledge` /
`aws-support` (AWS docs — ROSA/AWS layer for doc-search, the AWS mirror of
mslearn; all optional, from
[awslabs/mcp](https://github.com/awslabs/mcp). `aws-knowledge` is the hosted
read-only endpoint `https://knowledge-mcp.global.api.aws` (no auth);
`aws-docs` is read-only via `uvx awslabs.aws-documentation-mcp-server`;
`aws-support` needs AWS credentials + a Business/Enterprise support plan and
only its read-only `describe_*` tools are granted — JANUS never opens, replies
to, or resolves a case. AWS has designated the
[Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws) as the
awslabs servers' successor: if its managed `aws-mcp` server is registered
— usually as the `aws-core` plugin, i.e. under the name
`plugin:aws-core:aws-mcp` — doc-search prefers its no-auth
`aws___search_documentation` / `aws___read_documentation` /
`aws___retrieve_skill` over aws-docs; it is a proxy, so every tool carries
the `aws___` prefix, and its `aws___call_aws` / `aws___run_script` tools are
never granted),
`drgn` (vmcore), `github` (upstream
PR/issue/commit — github-trace and upstream-adviser), `atlassian`
(Atlassian Rovo MCP at `mcp.atlassian.com/v2/mcp` — Jira tickets for
jira-trace; uses OAuth 2.1 authentication, no API token needed.
`executeWrite` / `executeDestructive` are never granted — that is the
safety boundary), `linux` (read-only
RHEL node/VM diagnostics, local or over SSH — lab-verify; register with
`LINUX_MCP_TOOLSET=fixed` so `run_script` stays disabled), `terraform`
(the HashiCorp [terraform-mcp-server](https://github.com/hashicorp/terraform-mcp-server)
— registry lookup of providers, modules and Sentinel policies for
iac-author. Its default tool set is read-only; only the enumerated
registry tools are granted, because enabling its enterprise tools with a
Terraform token adds `create_run` / `apply_run`, which apply real
infrastructure), `ansible`
([ansible-dev-tools](https://github.com/ansible/ansible-dev-tools) MCP —
scaffolding, `ansible-lint`, best-practice and execution-environment
guidance for iac-author. **Only the authoring subset is granted**:
`ansible_navigator` executes playbooks and `ade_setup_environment` runs
the host package manager, so neither is in any agent's tool list), `opentofu`
(the [OpenTofu registry MCP](https://github.com/opentofu/opentofu-mcp-server)
— the OpenTofu counterpart of `terraform` for iac-author: provider,
module, resource and data-source docs from `registry.opentofu.org`. The
server is read-only by construction (search / details / versions / docs);
its tools are hyphenated (`search-opentofu-registry`, `get-provider-details`,
…) and enumerated like terraform's. iac-author runs with `terraform`,
`opentofu`, or both: a registry it lacks is a gap, not a drop),
`kernel-lore` (a [kernel-lore-mcp](https://github.com/nogunix/kernel-lore-mcp)
server indexing lore.kernel.org — LKML / subsystem-list patch and thread
search, `lore_stable_backport_status`, `lore_fix_status`,
`lore_series_timeline` — for lore-trace, and for upstream-adviser's
existing-tracking check on kernel targets. Every tool is annotated
read-only, but grants are still enumerated: the LLM-sampling tools
(`lore_summarize_thread`, `lore_classify_patch`,
`lore_explain_review_status`) return a model's paraphrase rather than
the mail and the author-profiling tools are off-topic, so neither is
granted. Optional: without it lore-trace is dropped and upstream
questions fall to github-trace / doc-search),
`openshift-mcp` (the [OpenShift MCP
server](https://github.com/openshift/openshift-mcp-server) — read-only live
diagnostics for cluster-diag: events, pods and their logs, node logs and
stats, `resources_get` / `resources_list`, Alertmanager alerts and
silences, Prometheus instant / range queries. silences, Prometheus instant / range queries. Register it with
`--read-only` (`read_only = true` in its TOML config); independently of
that, only the read tools only the read tools
are granted, `configuration_view` (dumps kubeconfig with tokens) is
granted to no agent — `validate.py` fails the build otherwise — and
`hooks/mcp-boundary.py` denies `configuration_view`, `resources_get` /
`resources_list` on Secret and OAuth-token kinds, and the server's
mutating tools (`pods_exec`, `pods_delete`, `resources_create_or_update`,
`nodes_debug_exec`, `vm_lifecycle`, `create_silence`, …) on every host. The server talks to whatever cluster its kubeconfig
selects, so the lead names that context in step 2's `→ Proceed?` and
records it as `cluster_context` in `case.yaml`; that approval is the
gate — `APPROVE_<id>.md` stays reserved for lab-verify). Not bundled with
the plugin — paths are environment-specific, so register them yourself
(`claude mcp add …` or `agy mcp add …`); confirm `claude mcp list` or
`agy mcp list` shows them `✔ Connected` before relying on them (a tool
being advertised ≠ the server being connected).

## The registered name is part of the contract

An agent's `tools:` frontmatter is a fixed enumeration of
`mcp__<server>__<tool>` strings, so **a server registered under a
different name than the one enumerated does not exist for that stage** —
no error, no fallback, just a silently missing capability. Register each
server under the name used above, and when a name contains a dot or a
colon it is an underscore in the tool name
(`plugin:aws-core:aws-mcp` → `mcp__plugin_aws-core_aws-mcp__…`).

doc-search's optional layers (the cloud layers, rh-docs and rhkcs) and cluster-diag's
OpenShift server are the exception: each is granted
twice, under JANUS's short name **and** under the name the upstream
project's own install snippet produces, because those snippets are what
users actually paste. `validate.py`'s `validate_mcp_server_aliases()`
keeps the two spellings in sync.

| Layer | Short name | Upstream default |
|---|---|---|
| Microsoft Learn | `mslearn` | `microsoft-learn` |
| AWS docs | `aws-docs` | `awslabs.aws-documentation-mcp-server` |
| AWS Knowledge | `aws-knowledge` | `aws-knowledge-mcp-server` |
| AWS Support | `aws-support` | `awslabs.aws-support-mcp-server` |
| Agent Toolkit for AWS | `aws-mcp` | `plugin:aws-core:aws-mcp` |
| Red Hat Documentation | `rh-docs` | `Red-Hat-documentation` |
| Red Hat KCS (rhkcs-mcp) | `rhkcs` | `redhat-kcs` |
| OpenShift MCP (cluster-diag) | `openshift-mcp` | `openshift-mcp-server` |

For the OpenShift row the second name is the project's own, not its
snippets' default: those register it as the generic `kubernetes`, which
cluster-diag does not see.

A layer registered under a third name must be renamed (`claude mcp
remove` + re-add) — except `plugin:aws-core:aws-mcp`, whose name comes
from the plugin and cannot be changed, which is why it is enumerated.
