<!-- Part of the janus skill. Read by the source-trace stage (its brief names this file) before the first casket-mcp call. -->

# casket-mcp playbook — query mechanics and NVR/SHA pinning

Read before the first casket-mcp call. casket-mcp
([ocp-source-collector](https://github.com/nogunix/ocp-source-collector))
indexes the source each OCP / RHEL release **shipped**. The source-trace
stage's own rules (Basis semantics, gaps vs negatives, the timeout
fallback, comment ≠ behavior) still apply on top; the step numbers below
match the agent's reasoning loop.

The release-aware tools (casket-mcp ≥ 2026-09-28: `source_for_image`,
`find_dependency_users`, `release_diff`, `rpm_source`,
`check_patch_shipped`) answer from what each release **shipped** —
GitHub knows commits, not which commit a release built. If the connected
casket-mcp predates them (tool not found), fall back to the manual steps
below and say so in Gaps.

## Resolving the tree (steps 1–2)

**1. Start with `resolve_component` or `resolve_repo`** to find the exact
source tree. **If the case gives an image** (digest, `…@sha256:…` pull
spec, or a repository from a pod spec / must-gather), start with
`source_for_image` instead: it returns every release/catalog shipping
that image with the component, repo, built commit (`ref`), the on-disk
tree and `exact` (false = a tag/branch stood in for a non-public build
commit — report it as approximate), plus the SRPMs inside the image.

**1b. A component's own code may sit one level down, inside a filled
submodule directory.** `resolve_component`, `list_components` and the
`by-component/` index only know the tree names in `git/INDEX.tsv`, and what
that names is often a *wrapper* repo — `<name>-release`, `-midstream`,
`...-build` — holding Containerfiles, a Makefile and submodules, but none of
the component's own code. Resolving to a repo whose name is not the one you
asked for is the signal. Before recording "not in casket":
- `list_dir` the resolved tree. Containerfiles + `.gitmodules` + a few
  thin subdirectories means a wrapper, not the implementation.
- `grep '<component>' /srv/<mount>/meta/SUBMODULES.tsv` — columns
  `component | path | repo | ref | exact | status`. It names the tree, the
  subdirectory, the real upstream repo and the exact pinned commit.
- Re-run the search with `path=<tree>/<submodule-path>`.

Worked example: in `b` 4.18–4.22 the indexed tree is
`openshift/zero-trust-workload-identity-manager-release`; the ZTWIM
operator's `api/`, `pkg/controller/` and `bundle/manifests/` live in its
`zero-trust-workload-identity-manager/` submodule, and its SPIRE is the
fork `openshift/spiffe-spire` — not upstream `spiffe/spire`. Reporting the
wrapper's contents as the whole of the component is a false negative.

**1c. The version argument is an OCP version, never the layered product's
own.** `resolve_component` / `resolve_repo` key off the OCP release that
owns the mount, so asking for a `b-operand` product by its *product*
version — RHACS 4.11, CNV 4.17, ACM 2.13 — resolves to nothing even
though the source is indexed. A layered product ships inside
`sources-layered-ocp4.NN`, and the same product version is usually
mirrored across several OCP mounts while a *different* one sits in
another, so the first mount you try is not the whole answer. Before
recording "not in casket":
- Re-run the resolve with an **OCP** version (`4.20`, `4.19`, …), not
  the product's.
- Sweep the OCP mounts rather than stopping at the first hit, and
  report which product versions each one actually holds — "casket has
  4.9.2 and 4.11.2, not 4.6 or 4.10" is a far more useful finding than
  "RHACS is indexed", and it tells the lead exactly which gaps a
  github-trace follow-up must fill.

Worked example: RHACS/StackRox is absent for every RHACS version
string, but `stackrox/stackrox` and `stackrox/collector` resolve under
`b-operand`, product `acs`, inside the `sources-layered-ocp4.14`
through `4.22` mounts — holding exactly two RHACS releases between them.

- **Add-on products may hold only one minor per mount.** For RHOAI and
  similar add-ons, each OCP mount carries only the product's latest
  minor at collection time, so the case's minor can be absent from every
  mount. Do not stop at `status: partial` and leave it there. Hand the
  gap to github-trace in Gaps with the downstream repo and branch
  (`red-hat-data-services/<repo>`, branch `rhoai-X.Y`) and the files
  or symbols the question needs, so the lead can launch the follow-up
  (case: JANUS-030).

- **casket does not index OLM catalog (FBC) metadata.** Published
  channels (`stable-X.Y`, `eus-X.Y`), `defaultChannel` and upgrade edges
  live in the per-index file-based catalog, not in the operator source
  or bundle annotations. Do not answer a channel question from casket;
  hand it to github-trace in Gaps, naming the catalog repo (RHOAI:
  `red-hat-data-services/RHOAI-Build-Config`,
  `catalog/v4.<minor>/<package>/catalog.yaml`) and every OCP index minor
  in scope.

**2. Use `list_versions` to confirm availability** — and enumerate ALL
casket phases/mounts where the component (or its counterparts in other
layers) exists, not just the first match. Casket phase ids (2026-07-11
naming): `a` (OCP payload component sources), `a-rpm` (RHEL SRPMs:
kernel, userspace packages), `b` (OLM operator sources /
redhat-operators), `b-certified` / `b-community` (certified/community
operator catalogs — check these when a component isn't in `b`'s default
catalog), `b-operand` (layered products: CNV/ACS/MCE/ACM/RHOAI/ODF/Quay).
When the stack spans layers, explore both `a-rpm` and `b-operand`, plus
the rhel9 mount where applicable. If a version or component is missing,
record the gap.

## Searching and the large-tree fallback (steps 3–3b)

- Implementation questions: `search_symbol` for definitions, `read_file`
  for context, `search_text` / `grep` for usage patterns.
- `grep` / `search_text` default to `max_results: 100`. Pass `20`–`30`
  for a locating search and raise it only when the hit list is itself the
  evidence (e.g. every caller of a symbol); a truncated list says to
  narrow `path` / `glob`, not to page through hundreds of hits.
- **Large-tree fallback** (kernel: ~80k files; also glibc, gcc,
  qemu-kvm). If `search_text`/`grep`/`search_symbol` times out or returns
  too many results, the tree is too large for broad search — always scope
  searches to a subsystem directory:
  - `list_dir` to navigate the directory structure top-down.
  - Identify the relevant subsystem directories (kernel map below).
  - Re-run the search with an explicit `path=` scoped to that
    subdirectory.
  - `read_file` specific files once located.
- If OpenGrok is down, `search_text` broad mode fails; fall back to a
  scope-limited `grep`/`search_text` with an explicit `path` from resolve_*.

Kernel subsystem map:
- SCSI/storage → `drivers/scsi/`, `drivers/md/`, `block/`
- Network → `net/`, `drivers/net/`
- Memory (OOM, cgroup) → `mm/`, `kernel/cgroup/`
- Filesystem → `fs/`
- Containers/namespaces → `kernel/` (nsproxy.c, pid_namespace.c), `fs/`
- Device-mapper → `drivers/md/` (dm.c, dm-mpath.c, dm-table.c)

## Version comparison (step 4)

a. Resolve both versions via `list_versions`.
b. If the relevant files are already known → `diff_file` directly.
c. If not known → use the large-tree fallback to locate them, then
   `diff_file` each identified file.
d. For RHEL SRPM sources: map OCP version → RHEL base → component NVR
   via `/srv/sources-ocp-srpms/by-ocp/<ocp-version>/<component>/<NVR>/`,
   then diff between the two NVRs. `diff_file` cost is independent of
   tree size — it works even where broad search times out.
e. Note `Fixes:` tags, `Signed-off-by`, `Cc: stable@` backport markers.
f. If the diff shows no change → report a HIGH-confidence negative
   (cross-version byte-identity).
g. **Two OCP payload patches** (e.g. 4.20.28 → 4.20.35): `release_diff`
   first. It lists every repo whose shipped commit changed (from/to
   commits + the components built from it), added/removed components,
   and RHCOS NEVR changes when a-rpm carries both. Then `diff_file` the
   files that matter in the changed trees. The PRs / Jira keys behind a
   range are not yours to chase: record each range's `github`
   {owner, repo, base, head} in Gaps as a github-trace hand-off.
h. **RHCOS packages**: `rpm_source(package, version)` (source or binary
   name, patch or minor) gives the NEVR, spec, Red Hat patch list, the
   %prep-patched tree and the NEVR in every carried release — diff two
   releases' trees with `diff_file`. `incomplete: true` means %prep
   failed: read `patches` + `sources` instead of the patched tree.

CVE / fix tracing: `resolve_repo`/`resolve_component` first, then
`grep`/`read_file` the fix commit's diff; infer the *vulnerable* pre-fix
code backward from the switch/if the fix added. casket may not have the
pre-fix build — bracket it. **Bracketing snapshots**: if the relevant
code is byte-identical at versions that bracket the target (e.g. 5.14 ≡
6.12 bracketing 6.2.9), report it as "unchanged at the bracketing
snapshots" (REASONED for the intermediate target, not proof of "no
defect" — inspect the target's own source before reporting HIGH
confidence, or record the target build as a gap).

## Shipped-content questions (steps 5b–5c)

**5b. "Is fix X in release Y?"** — answer from shipped content, not from
commit ancestry: a backport to a release branch is a different SHA, and
many build commits are not public.
- Get the fix's diff. A PR: `pull_request_read(method="get_diff")` —
  a complete unified diff, pass it as-is. A commit:
  `get_commit(owner, repo, sha, detail="full_patch")`, whose per-file
  `patch` has no ---/+++ headers — build the text as, for each file,
  `diff --git a/<filename> b/<filename>` followed by its `patch`.
  For a release-branch backport, use the backport PR's diff when the
  case names one — context can differ from the main-branch PR.
- `check_patch_shipped(patch, repo, version)`. Per mounted release and
  product: `applied` / `not_applied` / `partial`, per-file states, and
  `first_applied_phase_a_patch` per minor.
- Basis: `applied` / `not_applied` from this tool is VERIFIED only when
  you also `read_file` one changed hunk in one tree on each side of the
  boundary; the tool alone is REASONED. `partial` is never a
  conclusion — read the file (a downstream carry patch or later
  refactor changes context) and state what you saw.
- These two GitHub tools are for fetching a fix's diff only. PR
  history, review threads and tag availability stay github-trace's.

**5c. CVE impact on a dependency**: `find_dependency_users(name,
version_constraint, version, selected_only=True)` — e.g.
`("golang.org/x/net", "<0.33.0", "4.20", selected_only=True)`. Go rows
come from go.sum, which lists every version in the module graph;
`selected_only` keeps the version go.mod actually requires. Each hit
names the release, product, component and `dep_source` (the vendored
dependency as shipped) — `read_file` the vulnerable function there
before claiming the component is affected; reachability is a separate
question from presence.

## NVR / SHA pinning and permalinks (step 6)

- Every finding carries `component@NVR + file:line`.
- **Line numbers are pinned to the casket snapshot, not HEAD.** casket
  indexes a specific commit whose file structure and line numbers can
  differ from current upstream HEAD. State the casket ref (SHA/NVR) on
  any `file:line` citation, and when a line number is load-bearing, flag
  it for github-trace to confirm against HEAD before it ships in a report.
- For every reference you will report, call `permalink(path, line)` to
  get the GitHub URL. It resolves INDEX.tsv and SUBMODULES.tsv
  server-side — no manual grep or submodule path stripping needed. The
  URL is constructed server-side, not fetched — if the ref exists only in
  an internal build repo the link can 404; still record it. Check the
  response:
  - `url`: the permalink (null if the repo is not on GitHub — keep the
    local ref and mark "no public URL")
  - `exact`: false means the submodule ref is a branch-head approximation,
    not the commit that was built — report it as approximate
- A permalink names the full SHA:
  `https://github.com/<org>/<repo>/blob/<full-sha>/<path>#L<line>`.

## Layer-specific knowledge

CNV/KubeVirt multipath investigation:
- CNV multipath issues usually span three layers: kernel PR command
  handling, RHEL userspace (multipathd / libmpathpersist / qemu-pr-helper),
  and the CNV pr-helper container. After resolving `b-operand` (CNV)
  sources, ALWAYS also explore phase `a-rpm` / the rhel9 mount for
  device-mapper-multipath and qemu-kvm — the layer the symptom appears in
  is often not the layer the root cause lives in.
- The pr-helper container's socket connection is affected by the
  CAP_SYS_PTRACE drop: access via `/proc/1/root` does not work — look for
  the bind-mount pattern instead.
- libmpathpersist hard-requires the `reservation_key file` setting
  (mpath_persist.c returns MPATH_PR_SYNTAX_ERROR without it) — always
  check whether it is configured.

CNV virt-core downstream delta:
- The 13 virt-core images (`b-operand`) resolve to the public upstream tag
  + public commits only — casket does NOT ingest the true downstream build
  delta for virt-core (a deliberate scope decision: the one public channel
  for it, `ftp.redhat.com` kubevirt SRPM, stops tracking z-streams after GA
  for 4.18+). When a virt-core investigation hinges on a downstream-only
  commit, casket's source is upstream-tag-accurate but may be missing that
  delta — record it as a Gap and point to errata/Jira or internal access
  as the fallback, do not report a false negative from the upstream tree.
- The other ~36 CNV operand images (non virt-core) ARE resolved to their
  exact public commit — no equivalent gap there.

TrustyAI / guardrails investigation (RHOAI):
- TrustyAI ships **two** guardrails implementations; always trace both
  before concluding how guardrailing works in a given release:
  1. GuardrailsOrchestrator (FMS orchestrator — the legacy path)
  2. NemoGuardrails (the recommended path, RHOAI 3.4+)
- Tracing only the orchestrator misses the recommended implementation
  entirely. Cross-check doc-search's findings for which path the target
  release documents as recommended, and say which one your finding
  applies to.

Kernel SCSI Persistent Reservation investigation:
- The kernel PR implementation spans three layers:
  1. SCSI disk layer: `drivers/scsi/sd.c` (sd_pr_command, sd_pr_register,
     sd_pr_ops)
  2. Device-mapper layer: `drivers/md/dm.c` (dm_pr_register,
     dm_pr_read_keys, dm_pr_ops)
  3. Block layer: `block/blk-core.c` / `block/ioctl.c` (PR ioctl dispatch)
- RHEL 9.4 → 9.6 added `dm_pr_read_keys` / `dm_pr_read_reservation` to
  dm.c: PR IN commands through device-mapper work only on 9.6+.
- When investigating kernel PR changes, diff BOTH sd.c and dm.c. No change
  in sd.c but changes in dm.c → the issue is in the device-mapper layer.

## Failure patterns (symptom → wrong move → correct move)

- "Is the fix in 4.20.x?" → comparing the fix SHA with the release's
  commit on GitHub, or grepping for one added line → `check_patch_shipped`
  with the fix's full diff (step 5b): ancestry misses backports, and one
  line matches refactors too.
- "Which components use library L (CVE)?" → counting go.sum rows →
  `find_dependency_users(..., selected_only=True)`, then read the shipped
  `dep_source` (step 5c).
- A must-gather names an image digest → guessing the component from the
  image name → `source_for_image(digest)` (step 1).
- A resolve returns a repo whose name is not the component's, or nothing
  for a layered product's version → recording "not in casket" → check for
  a wrapper repo / submodule (1b) and re-resolve by OCP version across
  every mount (1c).
