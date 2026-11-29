# Optional publication tools

Start with a private, visually reviewed [Toolkit media package](media.md).
It can contain only [selected local screenshots](media.md#prepare-a-screenshot-only-package),
or come from local clips or verified Lab exports. Install
the shared Pillow lock to prepare the image assets. Forum draft and final
text can use release metadata and reviewed URLs directly.
Select derivatives and check for private information, attribution, and rights.
Keep source recordings, sidecars, and unselected media private. A private LAN
review link and a prepared package each have their own purpose. External
publication requires the owner's approval of the exact bytes and destination.

## YouTube preparation

Run `python -m kodi_agent_toolkit.publication youtube MEDIA PLAN OUTPUT` with
the Toolkit interpreter and media dependencies. The JSON plan has `channel`
(canonical UC channel ID), `title`, `description`, `visibility` (Private by
default), `made_for_kids` (boolean), and `video` and `thumbnail` filenames
from the review manifest. Check the MP4, re-encoded PNG and `publication.json`.
Keep the SHA-256 returned by preparation. The separate `mock-youtube` command
uses `mode: mock`, `manifest_sha256`, `channel` and `visibility` in the mock
approval JSON. It writes a simulated ID and never contacts YouTube.

## Owner YouTube setup and upload

The optional Linux client runs in an owner-controlled terminal separate from
Kodi Lab and OpenCode. On a shared host, keep the private state under a separate
owner login outside agent-accessible directories. A private directory does
not isolate processes under the same Unix identity. Use an owner workstation
if Claw's agent operators have access to the owner account.

1. Enable YouTube Data API v3 in an owner-controlled Google Cloud project.
   Configure the OAuth consent audience and a Desktop app client. For an
   External project in Testing, add the owner Google account as a test user.
   Check current consent, verification and quota in the project console.
   External Testing refresh tokens generally expire after seven days. Google
   has lifted the earlier private-only restriction for unaudited projects.
   Extra quota may require a separate YouTube compliance audit.
2. Place the downloaded client JSON outside the repository with mode 0600.
   Use a private local directory as STORE. Run
   `python -m kodi_agent_toolkit.youtube authorize CLIENT_JSON STORE` and
   follow the browser prompt. On headless Claw, establish a port forward
   `ssh -L 8765:127.0.0.1:8765 owner@claw`, run the same command with
   `--print-browser-link`, then open the printed consent URL on the owner
   workstation. Keep the loopback callback, terminal and browser local.
   The app requests `youtube.upload` for video and thumbnail writes and
   `youtube.readonly` to verify channel identity and processing. Confirm
   the intended channel during Google consent.
3. Review the manifest SHA-256 and the exact video and thumbnail hashes,
   destination, rights, metadata, audience and visibility. Confirm the channel
   can set custom thumbnails. For a first upload select Private explicitly.
   Create a local mode 0600 approval JSON with `mode: actual-youtube`,
   `manifest_sha256`, `channel`, `visibility` and a `files` object mapping
   `video.mp4` and `thumbnail.png` to their exact SHA-256 strings.
4. Run `python -m kodi_agent_toolkit.youtube upload PACKAGE APPROVAL STORE`
   in the owner terminal. Use the same STORE for all retries, and retain the
   original approval and package. The command verifies the authenticated
   channel before starting. It probes an existing resumable session and
   stores the accepted video ID before checking processing or posting the
   thumbnail. Run the same command again to query processing and apply
   the thumbnail when ready. If approval or the session is ambiguous,
   reconcile the video manually in YouTube Studio before any new insert.
5. A receipt with `mode: actual-youtube` and `video_id` records server
   acceptance. `ready-for-owner-check` means the API reports processing
   succeeded. Play the private video in the approved account to verify
   delivery, including resolution. Visibility changes require separate
   approval and are made in YouTube Studio.

Keep credentials and resumable URLs out of prompts, session transcripts,
CI, screenshots and shared receipts. When a Testing refresh token expires,
retain the journal and move the credential file out of the store privately.
Repeat authorization under the same owner and channel and remove the old
credential once replacement succeeds. If access was revoked, delete related
authorized API data rather than reusing it. The tool reports upload, thumbnail
eligibility and quota failures to the owner. YouTube Studio provides a manual
path for account features beyond this upload and verification workflow.

[Desktop OAuth](https://developers.google.com/identity/protocols/oauth2/native-app)
· [Resumable uploads](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol)
· [Quota and compliance](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)
· [OAuth token expiry](https://developers.google.com/identity/protocols/oauth2#expiration)
· [YouTube API policies](https://developers.google.com/youtube/terms/developer-policies)

### YouTube privacy

The owner CLI uses YouTube API Services. Use of the CLI is subject to the
YouTube Terms of Service. The browser handles Google sign-in and may use
Google cookies. The CLI stores the desktop client credential, refresh token,
private resumable session and upload receipt in STORE, restricted to the
owner. It uses the token to check the owning channel, upload the explicitly
approved media and metadata, and check processing. It sends those selected
inputs to Google and has no other recipients, analytics, or third-party ads.
The CLI does not collect YouTube passwords or directly access browser cookies.

The owner can revoke Google access from account permissions or use
`python -m kodi_agent_toolkit.youtube disconnect STORE`, which revokes the
credential and deletes local upload journals and receipts after confirmation.
If access was revoked in the browser, remove the local credential and
YouTube state directly. Remove any exported receipts as part of that cleanup.
Disconnecting does not delete an uploaded video. Use YouTube Studio to manage
videos and contact the repository maintainer through GitHub for privacy
questions without including account data.

[YouTube Terms](https://www.youtube.com/t/terms)
· [Google Privacy Policy](https://policies.google.com/privacy)
· [Google account permissions](https://myaccount.google.com/permissions)
· [Toolkit maintainers](https://github.com/kcook98765/kodi-agent-toolkit)

## GitHub screenshots

Run `python -m kodi_agent_toolkit.publication github MEDIA PLAN OUTPUT`.
Supply `repository` (owner/name), `base_branch`, `base_revision` (full
commit), `workflow` (`pull-request` or `direct-commit`), `directory`
(relative repository path), and `images` with `file` and `description`
for each selected derivative. Review the resulting PNGs and file hashes.

For screenshot-only media, the existing caption supplies the description
when the selected row omits `description`. Here is a local preparation example
using `private-review/media.json` from the screenshot command:

```json
{
  "repository": "owner/skin.example",
  "base_branch": "main",
  "base_revision": "1111111111111111111111111111111111111111",
  "workflow": "pull-request",
  "directory": "docs/media",
  "images": [{"file": "screen-01.png"}]
}
```

Use the reviewed base commit for the real project in place of the example.
Save the plan as `github-plan.json`, then run:

```sh
python -m kodi_agent_toolkit.publication github private-review/media.json github-plan.json private-github
```

This creates a local package in a new directory. The subsequent approval
steps apply when preparing a repository write.

1. The owner's approval JSON includes `mode: github-commit`,
   `manifest_sha256`, `repository`, `base_branch`, `base_revision`
   and `workflow`. The manifest binds all destinations and image hashes.
2. Use a trusted clone with the exact GitHub origin. Fetch the approved base
   and verify that the current origin branch is still at that revision.
   Run `python -m kodi_agent_toolkit.publication github-commit PACKAGE APPROVAL CHECKOUT RECEIPT`.
   This writes a commit object parented to the approved base and verifies the
   exact changed paths and blobs. It leaves the worktree, staging index and
   refs alone.
3. Review the reported full commit. With write approval, push that commit to
   a new branch and open the approved PR, or do a normal fast-forward push
   to the approved branch for a direct commit. Respect branch protection.
   Confirm via GitHub that all selected paths at the resulting commit match
   their hashes and that the approved audience can load the images. Use the
   verified full revision in forum references. For squash merges, use the
   actual resulting commit after readback.

Use `github-commit --simulate` with `mode: simulated-github-commit` for an
isolated local Git origin. Simulation receipts contain local commit IDs.
They are not evidence of a GitHub write.

[Permanent GitHub file links](https://docs.github.com/en/repositories/working-with-files/using-files/getting-permanent-links-to-files)

## Kodi forum

Run `python -m kodi_agent_toolkit.publication forum draft ADDON_XML PLAN OUTPUT`.
Verify the intended source revision and platform-specific release asset against
the current release or approved development identity. Read the version from
that revision's add-on manifest. Supply `addon`, `version`, `repository`,
`release_status`, `release_url`, `installation_url`, `changes`,
`kodi_versions`, `limitations`, and a `media` array
of rows with `kind` (screenshot or youtube), `label`, `url`, and
`approved`. Set optional `kodi_lab_credit` to true when you want to credit
Lab for native evidence. If screenshots are hosted separately, set
`screenshot_repository` to the approved GitHub media repository. Add
`required_media` with any required kinds so a missing media row is detected.

To draft from a local screenshot package, leave `media` empty and add
`--media private-review/media.json`. The draft checks the add-on ID and
version and the local derivative hashes. Captions become URL placeholders.
For example, save this as `forum-plan.json` for the matching add-on:

```json
{
  "addon": "skin.example",
  "version": "1.2.0",
  "repository": "owner/skin.example",
  "release_status": "development",
  "changes": ["Added the shortcuts and settings layout"],
  "kodi_versions": ["Omega 21.3"],
  "limitations": []
}
```

```sh
python -m kodi_agent_toolkit.publication forum draft ./addon.xml forum-plan.json private-draft.bbcode --media private-review/media.json
```

After verified delivery, add the selected references and approved URLs to
the plan's `media` array and generate a fresh file with `forum final`. When a release uses a separate distribution repository,
use that repository for the release and installation URLs. The Kodi forum
editor source-mode preview is the final check before the owner posts manually.
Private YouTube playback does not make a public forum embed accessible.

[MyBB MyCode](https://docs.mybb.com/1.6/MyCode/)
· [MyBB parser source](https://github.com/mybb/mybb/blob/mybb_1841/inc/class_parser.php)
