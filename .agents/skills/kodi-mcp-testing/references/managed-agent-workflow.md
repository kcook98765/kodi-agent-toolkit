# Everyday managed development

Use one status call when the target, owner or runtime state is unknown. Carry
forward confirmed state from Start, Stop, and Release within the same work
period. Discover the tool contract at connection or when capabilities change. The
administrator acquires the reviewed runtime files and grants the client role.
An authorized agent creates the working profile with Prepare after acquiring
ownership.

For a text edit to an installed add-on with an open workspace, read the file
once, edit with its digest, stop if running, deploy, start, launch and check one
fresh marker or relevant UI state. Keep the lease for the sequence. A new ZIP,
dependency install, full workspace listing and fresh preparation are unnecessary
for this path. Save screenshots for a distinct visual result or an unexpected
dialog. Use the existing workspace and file digest returned by a successful edit
for a follow-up to that same file.

1. Use the requested generation or discover one with `managed_status`. Choose `matrix` (19.5 for new legacy profiles, with some retained 19.4 profiles), `nexus` (20.5), `omega` (21.3) or `piers` (22.0 RC2, preview). Matrix's installed media libraries have known maintenance gaps. Piers supports live noVNC and navigation. Its reviewed X11/GLES build cannot return native screenshots. Use an exact available reviewed runtime. Call `managed_acquire` once per work period. With that lease, `managed_prepare` creates a working profile when needed and `managed_start` returns native Kodi and authenticated Bridge readiness. Reuse a ready profile when appropriate.
2. Create or edit source locally at the actual add-on root, or use an existing ZIP. Validate on the intended [static lane](../../kodi-version-compatibility/references/versions.md). Package under one top-level add-on ID directory. Use the Toolkit's local `managed-package-import` command with the operator's approved connection. It uploads the exact ZIP bytes and returns an admitted digest. The managed transfer limit is 32 MiB. For server-side source, call `managed_workspace_open` with that digest. `managed_workspace_package` admits a ZIP from an existing private workspace. For an intentional full workspace update, admit the new complete ZIP and open its digest with `replace="true"`. Deploy separately.
3. Call `managed_addon_install` once with the admitted `addon`, `version` and `digest` and explicit `generation`. The operator provisions the reviewed private dependency catalog. The application stages the private managed repository, selects the exact package, handles authorized native confirmations and any temporary Estuary switch, and asks Kodi to resolve dependencies. Check the verified package, dependency results and enablement. The same operation supports higher versions and changed-content replacements at the same version. A verified package receipt can include `interaction.state=dialog_observed`. Check a known first-run prompt and configure the add-on separately. Confirm execution separately with `managed_addon_launch` and fresh `managed_logs` or UI evidence.
4. For ordinary source edits, use `managed_workspace_read` and `managed_workspace_edit` with the current file digest. Validate changed source with the matching Toolkit interpreter on a local tree representing the intended edit. When the supplied MCP contract requires a stopped profile, use `managed_stop`, `managed_workspace_deploy`, then `managed_start`. If deploy reports `review_required`, review the exact generated paths and digests before using its `review` digest. Launch and observe fresh results. Keep the version and existing dependencies for ordinary edits. Use native installation again to change dependency declarations or test package behavior.
5. Configure a setting by declared key with `managed_addon_setting`. Confirm readback using add-on behavior, a purpose-built harmless log marker, or authorized settings UI. The managed operation writes a known value and verifies it. Inspect unexpected first-run dialogs with `managed_gui` and `managed_screen`, then take only authorized interaction actions. Send missing catalog dependencies to the host operator for approval. Inspect unapproved origins or incompatible packages before retrying.
6. Before a significant change or project switch, decide whether you need a [named snapshot](#snapshot-checkpoints). Stop before `managed_snapshot_load` or `managed_reset`. Load requires the exact compatible runtime image. Reset replaces the working profile with its clean baseline. Your admitted packages, independent source and named snapshots remain available.
7. To switch versions, keep the lease, stop the running generation, and start the other prepared generation. Each has its own working profile. No Bridge pairing step is needed. Stop when the task calls for it, then `managed_release` to let another agent use the lab. A human Take Control conflict requires release of the existing owner through the normal workflow.

An installation result can be unknown even after dispatch. Preserve the observed result and relevant status and report the unresolved step. Ask the operator to recover a pending operation before repeating a mutation. Bootstrap and acquisition of a missing reviewed image belong to the site's normal admin flow.

If a file digest is stale, reread that file and review the change before
editing. If deploy reports that Kodi is running, stop once and use the
successful Stop response as the precondition for deploy. If Stop or a mutation
is unconfirmed, inspect the recorded operation with one status call and wait
for reconciliation. Keep the exact package digest and explicit service consent
for each install that requires it.

For a confirmed `unexpected_window_before_install`, inspect the GUI. If the
add-on's view is still open and no dialog needs attention, use
`managed_navigate` with `action="home"`. Verify Home or the Add-on Browser
before retrying the same approved package.

## Snapshot checkpoints

- Before saving, use `managed_snapshot_list` with `include_capacity="true"`
  when advertised. Check `remaining` and existing snapshots across your scope.
  If a legacy server only returns the array, use it to check for reuse and ask
  the operator for capacity when needed. Reuse a matching checkpoint and skip
  a save if the profile has no meaningful change.
- Stop Kodi before `managed_snapshot_save` and pass the exact `generation`.
  Use a descriptive name with the generation, project or task, and purpose.
  For example, `baseline-omega-hub-014` is a reusable environment,
  `checkpoint-nexus-hub-before-migration` is a working rollback point, and
  `temp-omega-issue479-restore-check` is task-temporary. These are naming
  conventions. Keep the exact runtime image and useful rollback evidence
  alongside the name in your task notes.
- At closeout, review snapshots created for the current task. Keep user-created
  snapshots, retained baselines, and recovery assets. Explicitly delete a
  task-temporary snapshot with `managed_snapshot_delete` only when its exact
  identity and ownership are verified, its recovery purpose is finished, and
  the owner or task already authorizes deletion. Record the result and retain
  any snapshot whose need or authority is uncertain.

## Optional public repository release test

Run this workflow only with operator approval for a separate disposable Linux
Lab site. Read authenticated `tools/list` for all four `managed_public_*`
tools. Keep them out of the default permission set. The host operator reviews,
approves and revokes the exact installer, catalog, package and HTTPS route.

1. Acquire the managed lease and call `managed_public_repository_status`.
   Require `contract_version: 2`. Select the operator's intended repository
   from `approvals` with its `repository` ID and `approval_digest`. Use
   `managed_public_repository_select`. If the list is empty, stale, or the
   intended repository is unclear, stop and return the status to the operator.
   A legacy single-approval response requires a Lab upgrade for this workflow.
2. Prepare and Start Omega on that site. Ask the host operator to include
   the exact private baseline and non-system prerequisites in the reviewed
   private catalog before installing them. During this test, the agent can
   install only those private ZIPs alongside the approved external packages.
   Use passive inspection. Send requests for direct Kodi input or workspace
   deployment to the administrator.
3. Use `managed_public_install` for the selected passive installer. Verify
   the native catalog with `managed_public_catalog`, then install the exact
   approved add-on using its ID, version and digest. Supply service consent
   only when authorized. Read back the enabled version, original repository,
   exact bytes and dependencies.
4. Stop playback, Stop Omega and release ownership. If Stop or an operation
   is unconfirmed, report the receipt so the operator can verify teardown and
   Recover. Keep previously installed add-ons and retained profiles intact.

An approval permits the selected HTTPS hostname and pinned address during the
disposable test. Encrypted paths and authority headers are outside relay
visibility. Remote content can change and Kodi can start a service before
post-install verification. Ask the operator to use the private feed when exact
reviewed bytes must be controlled before installation.
[Operator guide](https://github.com/kcook98765/kodi-lab/blob/main/docs/MANAGED-PUBLIC-REPOSITORY.md)

[Exact tool contract](current-contract.md) · [External Kodi](mcp.md)
