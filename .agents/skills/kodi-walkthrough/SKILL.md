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

## From a new request to private review

Run these commands through the operator's `kodi-walkthrough` launcher in
the configured project. Keep exploration bounded. Start long work as a
supervised execution and monitor it with short status calls. Report a capacity or storage refusal with its operator action.
The site operator manages recording limits and retained assets.

1. Run `kodi-walkthrough environments`. Read the
   relevant installed project references or official version documentation.
   Select an exact stock, saved or custom site. Existing recipes are optional.
2. Explore the actual GUI with `kodi-walkthrough explore NAME [ACTIONS...]
   --screenshot UNUSED.png`. Omit actions for the baseline.
   Each call starts from that baseline, reports the actual window and focus
   after each input, optionally saves a still and releases the slot. Repeat a
   known prefix to continue exploring, then check the outcome in the still.
   Valid inputs are `up down left right select back home context_menu info`.
   `--launch ADDON_ID` opens an enabled add-on before the first observation.
   Only use it when opening the add-on is preparation for the requested UI.
   Use `--settle-ms 1500` when an add-on opens a dialog asynchronously.
3. Write a new JSON file. Use `"schema":"kodi-toolkit-walkthrough-v1"`, the
   plain-text fields `request`, `audience`, `title`, `description` and
   `caption_language`, `"environment":{"site":"NAME"}`,
   `"pacing":{"preset":"standard"}`, `start` and `steps`. Set
   `start_addon` to the same optional launch ID. Use the native observed
   `window`, `focus` and `skin` for checkpoints. Preserve the original safe
   request in `original_request` when practical. Keep the verified storyboard
   with its take and edit a fresh project-root copy for revisions.
4. Run `kodi-walkthrough start PLAN.json take-NAME --seconds 120`
   with an unused output name and a capture budget longer than the
   rehearsed procedure. Retain the execution ID and use
   `kodi-walkthrough status ID` at least every three minutes until it ends.
   `kodi-walkthrough cancel ID` stops the job. The worker validates, rehearses,
   resets, captures, releases the slot, then exports and processes the files.
   Check the exported manifest and result image. Use
   `kodi-walkthrough recover take-NAME` if the source and completed timeline
   survived a processing failure. Report a partial capture as partial.
5. Run `kodi-walkthrough deliver take-NAME` after checking
   the native outcome and the recording for sensitive content. Poll the
   delivery execution ID. Delivery checks decode, seeking and integrity
   before submitting both variants. Ask the operator to reconcile an
   ambiguous upload outcome before requesting another delivery.
   Return the two private URLs from its receipt and the project paths for
   the take and companions. The operator can archive these as a reusable
   walkthrough bundle. Use the file reader if more information is needed.

For each important selection, use an `id`, `instruction`, `caption`,
`actions` containing the preceding navigation, `before` for the focused
item, `"pause":"selection"`, `"activate":"select"`, and `expect` for the
verified resulting state. Lists, menu destinations, confirmations, text
entry and resulting values need useful captions. Write single-line plain
text for each caption and let Toolkit wrap it to two lines of about
54 characters. For a window hold or result, use a separate step
with `"actions":[]`, `expect` and `"pause":"dialog"` or `"pause":"result"`.
Use a checked native keyboard entry and confirmation phase when needed.

Keep ordinary waits brief. Explain any authored hold over five seconds in the
step's `hold_reason`. Review `review/presentation.json` and the complete
native playback before delivery. A successful capture alone does not qualify
the presentation.

Use the standard preset when the user gives no presentation preference. Map “quick”
or “concise” to `concise`, and “for a new user” or “step by step” to `beginner`.
A request such as “pause for two seconds before selecting” sets `selection_ms` to
2000. “Caption essential selections only” sets `caption_detail` to `essential`.

Work only on an explicitly assigned isolated Lab. Keep production Kodi
profiles, source snapshots, credentials and grants out of the workflow.
Use synthetic media. If an exact baseline is unavailable, resolve the
reviewed runtime, repository package, dependencies and library using the
authorized managed workflow. Report a missing host approval or capability.
Keep hidden preparation out of the presented GUI sequence. Retain the
verified original. External publication requires explicit owner approval.

Use the project's local walkthrough guide when the installer supplies a
copy. Otherwise use `docs/walkthrough.md` in the authorized Toolkit checkout for the schema, CLI examples and private delivery contract.
For Lab operations use the installed tool catalog and the
[managed workflow](../kodi-mcp-testing/references/managed-agent-workflow.md),
including [sample library setup](../kodi-mcp-testing/references/sample-libraries.md).
