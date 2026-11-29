# Optional local publication preparation

Use this workflow on a private copy of the output from `kodi-toolkit video produce`.
Review each selected file visually for private information, project attribution
and permission to publish. Keep original recordings, sidecars and unselected
assets in private storage. Use the same Toolkit interpreter and its media
dependencies. Preparation uses local files and never contacts a publication
service.

## YouTube

Run `python -m kodi_agent_toolkit.publication youtube MEDIA PLAN OUTPUT`.
The JSON plan has `channel` (canonical UC channel ID), `title`, `description`,
`visibility` (defaults to private), `made_for_kids` (boolean), and the `video`
and `thumbnail` filenames from the review manifest. The package contains the
MP4, a re-encoded PNG, and `publication.json`. Keep the digest returned by the
dry run. The mock approval JSON has `mode` set to `mock`, `manifest_sha256`,
`channel`, and `visibility` matching the package. Run
`python -m kodi_agent_toolkit.publication mock-youtube PACKAGE APPROVAL RECEIPT`.
Repeating the exact approved request returns the same mock ID and receipt.

For a future real upload, the owner must select the destination channel and
approve the exact package digest, metadata, visibility, audience and thumbnail.
Enable YouTube Data API v3 in an owner-controlled Google Cloud project and
configure the consent screen and a Desktop OAuth client. Approve only the
scopes required by the chosen client. Store OAuth material in an owner-only
keyring or private local file outside the agent workspace and recordings.
External OAuth applications in Testing can receive expiring refresh tokens.
Revoke tokens on retirement and avoid passing them on the command line.

Verify current project quota and OAuth consent requirements before account
setup. Google's November 2026 revision removed the old private-only upload
restriction on unverified API projects. A compliance audit may still apply
for additional quota. Always send explicit visibility and start with private
when qualifying a new account. Verify the authorized channel before dispatch.
Use resumable `videos.insert`, record the resumable URI in private runtime
state and reconcile the offset after interruptions. On ambiguous completion,
query that same URI or reconcile the owner's uploads before attempting another
insert. Key a durable local upload ledger by channel and manifest hash, record
the returned video ID once, poll `videos.list` for processing, and set the
approved thumbnail with `thumbnails.set`. Publish only sanitized receipts
containing the ID, visibility, processing state and approved package digest.

[Upload guide](https://developers.google.com/youtube/data/guides/uploading_a_video)
· [OAuth](https://developers.google.com/youtube/data/guides/authentication)
· [Resumable protocol](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol)
· [Quotas and audits](https://developers.google.com/youtube/data/guides/quota_and_compliance_audits)
· [Revision history](https://developers.google.com/youtube/data/revision_history)

## GitHub screenshots

Run `python -m kodi_agent_toolkit.publication github MEDIA PLAN OUTPUT`. The
plan has `repository` (owner/name), `base_revision` (full commit), `directory`
(relative repository path), and `images` (an array with `file` and
`description` for each selected screenshot or poster). Review the resulting
PNG copies and the per-file hashes and paths. After destination and bytes
receive separate authorization, commit only those files to the repository.
Read back each file at its actual resulting full commit, compare its SHA-256,
and use revision-specific image URLs in the forum plan.

[Permanent GitHub file links](https://docs.github.com/en/repositories/working-with-files/using-files/getting-permanent-links-to-files)

## Kodi forum

Use `python -m kodi_agent_toolkit.publication forum draft ADDON_XML PLAN OUTPUT`.
Supply the add-on manifest from the verified source revision. The plan contains
`addon`, `version`, `repository`, `release_status`, `release_url`,
`installation_url`, `changes`, `kodi_versions`, `limitations`,
`kodi_lab_credit`, and a `media` array. Each media row has `kind` (screenshot
or youtube), `label`, `url` and `approved`. The draft can omit unpublished
URLs. After exact destination readback, supply approved URLs and generate a new
file with `forum final`. The final output requires all selected links. Preview
and post manually in the forum editor's source mode.

[MyBB MyCode](https://docs.mybb.com/1.6/MyCode/)
· [MyBB image and video handling](https://docs.mybb.com/1.8/administration/security/https/)
