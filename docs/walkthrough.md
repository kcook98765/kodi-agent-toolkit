# Produce a Kodi walkthrough

Select **Kodi Walkthrough** in OpenCode and describe the outcome. A compatible
agent can instead load the portable [kodi-walkthrough skill](../.agents/skills/kodi-walkthrough/SKILL.md).

- “Show me how to create and edit a Smart Playlist using stock Estuary on Omega.”
- “Make a beginner-friendly walkthrough of the new widget workflow using Aura and Realistic Small.”
- “Demonstrate adding a movie tile in the latest qualified Tessera Hub on Estuary.”
- “Use my saved showcase baseline. Show the release feature in two minutes with Spanish captions.”

## Install once

Install the [Toolkit CLI](installation.md), FFmpeg with ffprobe, libx264 and
libass, and a font covering the caption language. Add the
[primary role](../examples/opencode/walkthrough.json) to the user's OpenCode
configuration. Add the Toolkit skill root through `skills.paths`, or copy
the skill and its referenced managed-Lab skill together. Keep the guide and
example accessible from that installation. OpenCode uses the JSON agent key
as its selectable name. [OpenCode agents](https://opencode.ai/docs/agents/)

Set up an authorized isolated Kodi Lab site or working slot for this role.
Add the disabled `kodi_lab_walkthrough` example from the
[connection template](../examples/opencode/connections.example.json), set the
site's exact URL and private credential, then enable it for that scope. Use
the existing Lab-approved access mechanism. A role using the assigned-site
commands below can leave that direct MCP connection disabled. Ensure the
agent can run the trusted Toolkit CLI and write in the selected private
project. Keep upstream release documentation readable in the project if
network research is disabled. If the installed skill root is outside the
project, allow read access to that specific directory in OpenCode.
Keep provider settings and credentials in private configuration.

For a fresh project, check `opencode debug agent "Kodi Walkthrough"`,
`opencode debug skill` and the authenticated Lab catalog. Verify native
tool calls and role selection in a real session. Existing OpenCode project
instances may cache the earlier config.

## Resolve an isolated environment

| Mode | Preparation |
| --- | --- |
| Stock | Confirm native Kodi and Estuary identities. Select a blank library or a supported sample pack for the procedure. |
| Saved | Resolve the exact name, credential scope and compatible pinned runtime. Restore into the assigned disposable working slot. Preserve the source snapshot. If it belongs to a different site or credential and there is no supported transfer, report that boundary. |
| Custom | Resolve the exact native repository catalog, package release and dependencies. For an explicitly requested ZIP, verify and admit its digest, then use Lab's native repository installation. Check enabled IDs, versions and the active skin. |

A saved snapshot loads over the addressed working profile. Confirm isolation
and stop that runtime first. Review the snapshot quota before saving a
reusable baseline. Kodi Lab sample-pack selection and cross-site provisioning
may require an operator-prepared site. Use the installed capabilities and
server-side permissions. An operator approves the private dependency catalog.
A managed public-repository test profile cannot record. Use the verified
package provenance from that lane when preparing an isolated recording slot.
[Managed workflow](../.agents/skills/kodi-mcp-testing/references/managed-agent-workflow.md)

## Manifest version 1

The input is UTF-8 JSON using `schema: "kodi-toolkit-walkthrough-v1"`.
The [example](../examples/walkthrough/estuary-settings.json) is a storyboard
template. Replace its illustrative identity fields with native observations.

| Field | Contents |
| --- | --- |
| `request`, `audience`, `title`, `description`, `caption_language` | Plain text, including a language tag such as `en` or `es`. Optional presentation and target duration document user preferences. |
| `environment` | `mode`, `generation`, exact `kodi_version`, immutable `runtime`, `library`, `skin`, `addons` and `baseline` in saved mode. Each package records `id`, `version`, `source` and optional `sha256`. Record requested and resolved settings, package release channel, sample `library_pack` ID and digest, quality and retention as applicable. |
| `start` | Verified GUI identity using any combination of `window`, `focus` and `skin`. Match the exact native labels. |
| `steps[]` | Unique `id`, written `instruction` and an `expect` observation using the same fields. Optional `actions` are fixed Kodi remote directions, `select`, `back`, `home`, `context_menu` or `info`. Use `[]` for an observation without input and omit `actions` for a manually driven step. Optional `hold_ms`, `caption`, `caption_ms` (defaults to 4000 ms, always at least 1000 ms) and `chapter`. |
| Recording event log | `recording`, `started_at`, `generation`, `incarnation`, and ordered `events[]` with `id`, actual `ms` from the first frame, and matching `observed` fields. The finalized Lab receipt supplies source geometry, cadence, checksum, duration and timing. |
| Generated `walkthrough.json` | Resolved plan, actual checkpoints and chapters, source and input provenance, asset checksums and automated verification. Record visual review, seeking and native procedure verification in the review notes. |

Store approved source identifiers and harmless test text. Keep passwords,
tokens, account data and private stream or endpoints out of retained media,
manifests and public source.

## Rehearse, capture and render

For a fully checked fixed-action plan, rehearse and restore the starting
point, then use `kodi-toolkit walkthrough capture plan.json take --preset
hd-demonstration --seconds 180 --url "$WALKTHROUGH_MCP" --token-file
"$WALKTHROUGH_TOKEN_FILE"`. The command runs on the already-owned isolated
profile. It stops the specific take, exports the original and renders the
bundle. Keep the runtime lease until verification and closeout are complete.

1. Validate the plan. With the isolated slot owned and ready, rehearse every
   step against the actual Kodi GUI. Observe the actual result, restore the
   start state and confirm its identity. An all-direction sequence supports
   the replay command below. Use actual interactive GUI controls for other steps.
2. Start a continuous recording with a preset supported by the current Lab.
   Obtain recording status with its first-frame `started_at`. Run checked replay
   with `--receipt active.json --events events.json`, or log verified checkpoints
   as you perform them. Stop at a failure and restart only from the correct state.
3. Stop the take and export the finalized original using its issuing credential
   and checksum. Compare the rendered variants with the native GUI at the
   logged cue times. Use the finished video player to test seeking and playback.

```sh
kodi-toolkit walkthrough validate plan.json
kodi-toolkit walkthrough verify-environment plan.json --url "$WALKTHROUGH_MCP" --token-file "$WALKTHROUGH_TOKEN_FILE"
kodi-toolkit walkthrough replay plan.json --url "$WALKTHROUGH_MCP" --token-file "$WALKTHROUGH_TOKEN_FILE"
kodi-toolkit walkthrough checkpoint plan.json active.json events.json settings --window Settings
kodi-toolkit walkthrough render plan.json events.json finalized.json original.mp4 review
```

The environment check compares native versions, active skin and the named
sample pack. Record binary package digests and runtime provenance from
the corresponding installation receipts.

The CLI derives SRT and WebVTT from the same verified timeline as the
burned-in variant. Captions default to a band below the GUI. Use `--overlay`
when there is safe room over the picture, including when the review site
requires a 1080-line canvas. The clean copy is byte-identical
to the original. Captions can be revised by rendering the same log and
recording to a fresh destination. A new runtime, skin or locale warrants a
fresh rehearsal and plan.

Use `kodi-toolkit managed-media-submit` from the authorized review connection
for selected MP4s and PNGs. Deliver SRT, VTT, procedure, chapters, description,
and the reviewed manifest from the access-controlled project directory.
Where the installed Media Review accepts video and images only, selectable
subtitles work by loading the local sidecar in a compatible player. Check the
exact review capacity and anonymous access policy before sending links.
[Audiovisual tools](recording.md) · [Private review](media.md)


## Pace the procedure

Set `"pacing": {"preset": "standard"}` in a walkthrough manifest. Existing
manifests without a pacing object retain their original checkpoint timing.

| Preset | Focus before activation | Keyboard entry and completed text | Results | Caption detail |
| --- | ---: | ---: | ---: | --- |
| Concise demonstration | 1.50 s | 1.50 s each | 2.70 s | Essential |
| Standard instructional walkthrough | 1.75 s | 1.75 s each | 4.20 s | Meaningful |
| Detailed beginner walkthrough | 2.20 s | 2.20 s each | 5.80 s | Detailed |

Keyboard entry includes a separate render check. Intermediate directions
remain quick. The hold can grow to fit a caption or a storyboard’s
`hold_ms` on a complex result. Override `navigation_ms`, `selection_ms`,
`dialog_ms`, `keyboard_ms`, `confirmation_ms`, `result_ms`,
`caption_chars_per_second` or `caption_detail` in the pacing object. Set an
optional step `caption_detail` to the minimum level that should include it.

For each activation, put directions to reach the target in `actions`,
the intended pre-activation window and focus in `before`, the fixed GUI
action in `activate`, and the resulting screen in `expect`. Use
`pause: "selection"` for a focus hold. A state-only step can use
`pause: "dialog"` or `pause: "result"`. A live driver can use
`walkthrough_pacing.Pacer` with keyboard-entry and keyboard-confirm phases
around its verified native text method. A live pre-action step omits
`actions` and `activate`, and records both observations. The event log
includes the visible cue `ms`, `activation_ms`, and `before_observed`.
SRT, WebVTT and embedded captions use that cue time. The verified original
remains available for recaptioning.

## Run with an assigned isolated site

Maintain the site registry outside the agent's writable project, and store
credentials in separate private token files. A registry is JSON with schema
`kodi-toolkit-walkthrough-sites-v1` and a `targets` array. For each entry,
set `name`, `isolated: true`, `endpoint`, `token_file` (relative to the
registry), the approved private snapshot `baseline`, and the exact
`environment` object from a checked manifest. Use one credential private
to the assigned Lab. The site must already exist and its approved runtime,
library and dependency materials must be available.

```sh
kodi-toolkit walkthrough environments --registry /private/sites.json
kodi-toolkit walkthrough explore isolated-stock-omega --registry /private/sites.json \
  --screenshot initial.png
kodi-toolkit walkthrough run plan.json take --registry /private/sites.json --seconds 180
kodi-toolkit walkthrough deliver take --registry /private/sites.json
```

A storyboard passed to `run` can use an exact approved name as
`"environment": {"site": "isolated-stock-omega"}`. The command materializes
the exact operator-reviewed environment and writes `resolved-plan.json`
in the take directory. Choose the name from the registry inventory.

The run requires a stopped, unowned slot and a visible reset baseline. It
restores and verifies the environment, rehearses, restores again, captures,
exports, stops and releases. A local lock serializes users of the same
registry and endpoint. After a crash, inspect the exact slot and process
before clearing an abandoned lock. Requests with no exact approved
environment still need operator preparation.

For a novel procedure, obtain native window and focus observations using
`explore SITE ACTION...`. Each call starts from the reviewed baseline and
stops and releases on exit. Probe a short prefix, extend it with the next
actions and save a private still with `--screenshot` when a verified focus
label alone does not show the result. Use `--settle-ms` for asynchronous
add-on dialogs. Use `--launch ADDON_ID` and the matching optional
`start_addon` field in a plan to prepare an approved add-on's initial GUI
when launching it is outside the procedure.

For unattended private delivery, give the registry a `private_review`
object containing the assigned Kodi Lab MCP `endpoint`, its own private
`token_file` path, and the owner-facing `web_origin`. The destination can
be the recording site or a separate site. The trusted Toolkit process
uses that site's submission credential and checks each returned digest.
The model receives the two private review URLs and the local companion
paths. The native receipt and `private-review.json` preserve the link from
source file to submitted copy. Existing Media Review authentication,
validation and quotas apply. The Kodi credential remains necessary for
source recording retrieval.

On an agent host, install an operator-controlled launcher for the assigned
commands that supplies the fixed registry path. Expose only the required
commands in role permissions. Keep the launcher, registry and token files
outside the role's writable paths, and omit the owner's review connection
from the role's MCP tools. Start a fresh Web session in the configured
project, choose **Kodi Walkthrough**, and describe the video. A procedure
specific storyboard is optional.

For example, put a launcher named `kodi-toolkit` on the agent's PATH and
forward the four assigned commands to the actual installed executable.
The final registry argument pins the path even if a caller supplies one.

```sh
#!/bin/sh
case "$1 ${2:-}" in
  "walkthrough environments"|"walkthrough explore"|"walkthrough run"|"walkthrough deliver")
    exec /path/to/installed/kodi-toolkit "$@" --registry /path/to/private/sites.json ;;
  *) exit 2 ;;
esac
```
