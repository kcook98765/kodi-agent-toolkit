# Disposable managed-v2 integration smoke

Start with a disposable packaged site, one exact reviewed runtime matching the acceptance target, a small add-on with an approved dependency, and a Trusted Managed Lab credential scoped to that site. Use a private OpenCode configuration with only the managed connection enabled. Keep the actual provider configuration and unrelated sessions out of the test changes.

```sh
opencode --version
opencode debug skill --pure
opencode debug agent kodi-managed-lab --pure
opencode mcp list --pure
```

Check authenticated `tools/list` against the allowlist. Use an actual model session to discover the selected generation, acquire ownership, prepare the working profile if it is new, and start Kodi. A warm edit can reuse an already prepared profile. Validate the add-on and admit the exact ZIP with the supported binary helper. Install it through Kodi and verify the resolved dependency and fresh execution. Include a direct source edit and deploy, one higher version, one changed-content same-version replacement, and snapshot Save and Load. Verify fresh native execution after Load. If acceptance calls for a separate snapshot/Reset/Load run, record explicit authority for replacing the disposable profile.

Ask for targeted logs, UI, native version/Bridge and a screenshot as needed. Export from the exact tool-call attachment when the client preserves it. [Screenshot artwork requirements](screenshots.md)

Record MCP tool events, action counts and elapsed time per scenario. Count connection and packaging setup separately so that a warm edit can be compared on the same basis. Inspect actual server results and fresh native observations independently of the model's summary. Mark authorization refusals, unavailable steps and dispatch-only outcomes explicitly. A native operation left unconfirmed needs operator review. Stop and release only the owned disposable runtime at the end.

## Handoff to the qualification run owner

Before starting, record the run ID, disposable site and runtime, source commit
and worktree, and the operator responsible for the site's infrastructure. At
closeout, record the actual outcome, unresolved operations, Stop and release
results, and any unique fixtures or logs needed for reproduction. Give that
private evidence to the exact run owner and verify the saved manifest.

The run owner verifies the disposable Docker and containerd endpoints, any
child socket mounts, and the site's exact ownership before the run mutates
infrastructure. Before teardown, repeat the checks and verify the evidence
manifest. Preserve resources and report the blocker when any check fails.
Retire only the exact run-owned resources and record the closeout result,
including on failure, cancellation or a verified stale run. A retained
environment needs an owner, reason, scope and review date. Reassess the hold on
that date and obtain an explicit decision before clearing it. An open issue
can point to preserved evidence without keeping the entire execution environment.
