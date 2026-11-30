# Work with local Kodi media

Use your own local capture or a private export from Kodi Lab. The Toolkit
can compose a video, make a poster and selected screenshots, and prepare
review artifacts locally. Lab supplies its own native capture and export
controls. [Lab recording workflow](recording.md)

## Prepare a screenshot-only package

Use Python 3.12, the Toolkit source and Pillow. If you already installed the
full static lane, use its interpreter. For an image-only setup, run these
from the Toolkit checkout:

```sh
python3.12 -m venv .local/image-venv
.local/image-venv/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements-image.lock
```

On native Windows, create the venv with `py -3.12 -m venv .local/image-venv`
and use `.local\image-venv\Scripts\python.exe` in the install and CLI
commands. Run `$env:PYTHONPATH = 'src'` first when invoking modules from
the checkout in PowerShell. Use a filesystem that supports hard links.
On Windows, keep review files in a directory protected by your user account.

Save a plan next to the selected pictures, outside source control. Here,
`screenshots.json` refers to the existing local files `home.png` and
`settings.jpg`.

```json
{
  "addon": "skin.example",
  "addon_name": "Example Skin",
  "addon_version": "1.2.0",
  "max_size": [1280, 720],
  "screenshots": [
    {"file": "home.png", "caption": "Home screen with the new shortcuts"},
    {"file": "settings.jpg", "caption": "Settings with the new layout"}
  ]
}
```

```sh
kodi-toolkit screenshot-package /path/to/screenshots.json /path/to/private-review
```

With the image-only venv, use
`PYTHONPATH=src .local/image-venv/bin/python -m kodi_agent_toolkit.cli screenshot-package PLAN OUTPUT`
from the Toolkit root instead of the installed entry point. On Windows
run the module with the venv interpreter and the PowerShell environment
setting above. The source paths are relative to the plan, or absolute.
The output directory must be new and its parent must exist.

Select up to twelve regular single-image PNG or JPEG files within 4096×2160
pixels as displayed and 16 MiB each. Omit `max_size` to keep the displayed
dimensions. A size limit preserves aspect ratio without upscaling. The
command normalizes EXIF orientation, strips embedded metadata, keeps the
originals untouched, and writes a PNG for each selection. Add
`source_revision` only when you know the exact full Git commit. The tool
records that supplied revision. Each row in `media.json` includes the
caption, original SHA-256 and byte count, and the PNG's dimensions,
SHA-256 and byte count.

The screenshot-only command labels supplied files `local_screenshot`.
Video packages retain `native_screenshot` for a supplied native PNG selected
as such by the caller and `video_frame` for a frame the composer extracted
from the output timeline. A label or checksum alone cannot authenticate a
capture origin. Lab recording identities and timing require the verified
receipt workflow. [Lab recording receipts](recording.md#private-media-packages)

Inspect the actual PNGs and captions privately. Then use the same
`media.json` for [GitHub package preparation](publication.md#github-screenshots)
or [forum draft captions](publication.md#kodi-forum). No video, FFmpeg, Lab,
recording receipt, YouTube credentials or agent is needed.

For an optional agent-assisted workflow, give the agent the exact files,
captions, add-on identity and private output path. Ask it to prepare the
local package and show the paths and checksums for review. Ask separately
for a GitHub package or an offline forum draft. The agent can use the
[GitHub screenshots skill](../.agents/skills/kodi-github-screenshots/SKILL.md)
with the locally generated manifest.

## Compose a local video package

On Linux, install FFmpeg and ffprobe with libx264 and PNG support.
Cards need drawtext. Captions need the subtitles filter and DejaVu Sans.
The [shared Pillow lock](installation.md#optional-dependencies-and-platforms)
is needed only if the video package includes a supplied native PNG.

Save this as `plan.json` next to your local clip:

```json
{
  "addon": "script.example",
  "addon_version": "1.0.0",
  "kodi_version": "21.3",
  "recording_date": "2026-11-29",
  "segments": [{"video": "demo.mp4"}],
  "screenshots": [{"output_ms": 0}]
}
```

```sh
kodi-toolkit video produce plan.json private-review
```

Use a silent MP4 with one H.264 stream, even source dimensions up to
1920×1080 and 2, 5, 10, 15 or 30 FPS. You can compose up to twelve clips
and two hours in one output. The destination directory must be unused.
The output includes the video, poster, selected frames and a checksummed
manifest. Local clips have original hashes, stream metadata and trim
timing. A Lab export can also carry verified timing and recording identity
via a finalized receipt. [Receipt and caption options](recording.md#private-media-packages)

Use `video compose` with the segment list when you only need an MP4.
Use [screenshot export](screenshots.md#local-screenshot-file) to add a
selected local PNG or JPEG to add-on artwork on Linux or WSL. Select and
review derivatives locally before preparing any
[publication package](publication.md). Keep original captures and sidecars
private.

## Submit selected evidence to Kodi Lab

If the owner requests a private Lab handoff, select and inspect a PNG
screenshot, an issuer-authorized native MP4 export, or a silent H.264 MP4
derivative. Keep the local originals. Use a Lab with **Media Review** and a
current Trusted Managed Lab credential.

```sh
kodi-toolkit managed-media-submit private-review/demo.mp4 \
  --url http://127.0.0.1:18100/mcp \
  --token-file /path/to/private/managed-agent.token \
  --name "Kodi add-on demonstration"
```

The command returns a private `review_url`, SHA-256 and byte count. Include
the review link in the task report. The recipient signs in as a Lab
administrator. Use the authorized HTTPS MCP endpoint or a local loopback
HTTP endpoint. Set `--web-origin` if Web uses a separate address. The copy
is deliberately shared with the Lab administrator audience. Review the
selected file for credentials or personal content first. When Lab refuses
a submission, retain the local file and report the refusal. Standalone
Toolkit processing and local review keep working without Lab.
