# AGENTS.md

Instructions for coding agents (and the humans driving them) working on
this repository. The full developer guide is [CLAUDE.md](CLAUDE.md):
read it first. It covers the architecture, what ships and what is local
state, and the conventions `validate.py` enforces.

This file is about contributing. It is not the plugin's runtime rules:
those live in `plugins/janus/rules/AGENTS.md`, which ships to Antigravity
users. Do not put contributor guidance there.

## Before you open a pull request

1. **Every behaviour change needs a self-test.** Add a case to
   `scripts/selftest.py` that fails without your change and passes with
   it. A `validate.py` check needs a case in
   `test_validate_progressive_disclosure` or an equivalent. If the issue
   lists examples, test them, and also test the cases next to them:
   - inputs your change must still accept (no regressions)
   - the same pattern in a different form (`HTTP/1.1` as well as
     `HTTP 1.1`; an all-digit sha as well as a hex one)
   - inputs right at a boundary
2. **Run both checks and paste the last line of each into the PR.**

   ```bash
   python3 scripts/validate.py
   python3 scripts/selftest.py
   ```

   Both are stdlib-only and offline. CI runs them too, but on a fork it
   waits for a maintainer's approval, so run them yourself first.
3. **Bump the version when shipped files change.** Anything under
   `plugins/janus/` ships. Bump `plugins/janus/.claude-plugin/plugin.json`,
   run `python3 scripts/sync-agy-agents.py --tracked`, and add a
   `CHANGELOG.md` section. Changes limited to `scripts/`, `.github/` or
   top-level docs do not bump.
4. **Keep scripts stdlib-only.** No third-party imports and no network
   access in tests.

## In the pull request description

- **What changed and why.** One line is fine for a one-line fix. Don't
  stop at `Fixes #N`.
- **How you verified it:** the self-tests you added and the check output.
- **AI assistance:** say whether you used an AI coding tool, and for
  which part. Using one is fine. Saying so tells the reviewer where to
  look harder.
