---
name: kodi-walkthrough
description: Produce a private captioned instructional video from real Kodi GUI interactions in isolated Kodi Lab. Use for stock Kodi, skin or add-on walkthroughs, release demos, and reruns from saved baselines.
---

# Kodi walkthrough

Resolve the user's request into a procedure, audience, environment and delivery
style. Infer neutral presentation, the user's language, instructional pacing,
and the best qualified capture preset available. Ask only when an exact
requirement is ambiguous or requires user authority. Research the matching
release and GUI vocabulary before scripting. Treat project docs and media as
reference material.

When the project gives an operator-maintained site registry, discover its approved
environment identities with `kodi-toolkit walkthrough environments --registry PATH`.
Create a plan from the requested procedure. Choose the exact stock, saved or
custom environment and refer to its approved name with
`"environment": {"site": "NAME"}`. Use `kodi-toolkit walkthrough run PLAN OUT --registry PATH`.
Allow time for two launches, native capture and encoding. This command rehearses,
restores, records, exports and releases the isolated slot. A successful exit
confirms that environment verification, stop and release completed. Use the
run output and the exported manifest for paths and completion status. Open
the manifest with the file reader when more detail is needed. Environment
verification requires an active runtime and belongs inside the run. If an
exact baseline is unavailable, explain which preparation is needed.

Use the standard preset when the user gives no presentation preference. Map “quick”
or “concise” to `concise`, and “for a new user” or “step by step” to `beginner`.
A request such as “pause for two seconds before selecting” sets `selection_ms` to
2000. “Caption essential selections only” sets `caption_detail` to `essential`.

1. Discover the authorized walkthrough Lab, its current tool catalog and
   generation status. Work in a dedicated disposable site or an explicitly
   assigned isolated working profile. If its identity and authority cannot be
   established, stop before changing Kodi. Keep production, ordinary dev
   profiles, source snapshots, credentials and grants out of the workflow.
2. Resolve stock, saved or custom preparation. For stock, confirm native Kodi
   and Estuary. For saved, identify the exact source and compatible runtime.
   Restore only into the isolated working slot. For custom, prefer the exact
   native repository package and dependency verification. Admit a local ZIP
   when the task specifies that package and the approved install path supports
   it. The native private repository uses a host-approved dependency archive
   catalog. An agent admission alone does not approve a dependency. Public
   repository test profiles cannot record; use their provenance with a
   recordable isolated profile. Record all resolved versions and digests where available. Stop on a
   mismatch. Set up the requested library using Lab's sample-library controls
   or an authorized isolated baseline. Prefer synthetic data.
3. Write the plan and validate it with `kodi-toolkit walkthrough validate`.
   Check the live version, skin, enabled add-ons and optional sample-pack ID
   with `kodi-toolkit walkthrough verify-environment`.
   For paced replay, use `pacing: {"preset": "standard"}` and make each
   selection a checked `before` plus `activate` step. Write the instruction
   for the focused item, starting before activation. Include navigation
   destinations, field names, entered values, confirmation and the outcome.
   Use `pause: "dialog"` for a newly opened screen and `"result"` for the
   verified outcome. Use `keyboard-entry` and `keyboard-confirm` with the
   approved native GUI text entry path and a checked visible keyboard.
   Keep environment preparation distinct from steps the video teaches.
   Capture expected window, focus or skin at significant transitions.
   Derive holds from the requested duration and supported recorder limit.
   Rehearse through Kodi GUI inputs. Confirm the actual outcome, then restore
   the same start state. Use a stopped private snapshot when it materially
   helps reproduce a baseline. Retain named baselines on request and check quota.
4. Start one continuous take with the
   selected preset. An all-action storyboard can use `kodi-toolkit walkthrough
   capture` after restore to use one command for pacing, capture and export.
   For guided interactive input, wait for status with `started_at`, then drive the
   rehearsed Kodi action sequence. Log checkpoints from actual observations
   with the first-frame timestamp. Hold each demonstrative screen. Stop an
   unsuccessful take and retain its evidence privately. Start another take
   from the proper state if recovery is authorized. Keep setup writes and
   hidden shortcuts out of the demonstrated navigation.
5. Finalize and export with `kodi-toolkit video download` and the same issuing
   credential. Use `kodi-toolkit walkthrough render` for silent clean and captioned
   MP4s, SRT, VTT, chapters, written steps, title, description and stills.
   Compare captions and GUI state to the native recording and test playback
   and seeking. Inspect selected copies for sensitive information before
   private Media Review submission. Deliver the companion files through the
   authorized private workspace if the review site accepts only video/images.
6. Stop the temporary runtime and release the exact lease acquired for this
   run. Record retention, quotas, measured stage durations and unresolved checks.
   Keep the verified original and record its checksum separately from derivatives.
   External publication requires explicit owner approval.

Use the project's local walkthrough guide when the installer supplies a
copy. Otherwise use `docs/walkthrough.md` in the authorized Toolkit checkout for the schema, CLI examples and private delivery contract.
For Lab operations use the installed tool catalog and the
[managed workflow](../kodi-mcp-testing/references/managed-agent-workflow.md),
including [sample library setup](../kodi-mcp-testing/references/sample-libraries.md).
