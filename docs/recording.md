# Managed Kodi video recording

For standalone media composition, start with [local media](media.md).
For native capture, use the Toolkit with a Kodi Lab application release that advertises the managed recording tools. FFmpeg and ffprobe must be on the Toolkit host's PATH. Caption composition also needs FFmpeg's subtitles filter and a readable sans-serif font such as DejaVu Sans. The managed Linux broker supplies its own encoder and uses the approved runtime's existing display. Check the Lab release notes for the exact qualified runtime versions and Windows/WSL2 status.

The Trusted Managed Lab credential that starts a recording must also inspect, stop, retrieve or delete it. Direct Toolkit download accepts the authorized HTTPS MCP endpoint or a loopback HTTP MCP endpoint. Point it at an existing private bearer-token file. No administrator Web session is needed.

## Download and review

Call `managed_recording_start` on the intended live managed generation. The default is 2 FPS. Poll `managed_recording_status` with its ID until it reports `recording`. After navigation or development, call `managed_recording_stop` and wait for `ready`. Use the ID and SHA-256 from the final status.

```sh
umask 077
mkdir -p "$HOME/kodi-private-recordings"
kodi-toolkit video download RECORDING_ID "$HOME/kodi-private-recordings/demo.mp4" \
  --sha256 RECORDING_SHA256 --url http://127.0.0.1:18100/mcp \
  --token-file /path/to/private/managed-agent.token
kodi-toolkit video verify "$HOME/kodi-private-recordings/demo.mp4"
```

The client checks the SHA-256, stream count, codec and local container before writing the verified file to the requested path. Check that Kodi behavior and text are readable. Store originals outside source control.

To free a broker slot after verified export, record the local path, recording ID, SHA-256 and first-frame timestamp in your private evidence. Then call `managed_recording_delete` with that exact recording ID and the same issuing credential. Keep the broker copy if the export or verification failed so you can retry. Deletion is explicit and the local original remains available for composition. If a transfer is in progress, wait for it to finish before retrying deletion.

The server allows one active recording, with a 30-minute and 64 MiB limit per segment and a 24-hour retention window. Retained capacity depends on the installed Kodi Lab release and administrator setting. Releases with recording storage management show the effective capacity and refusal reason in **Storage & Maintenance**. Local originals, broker-retained recordings and copies deliberately submitted to [Kodi Lab Media Review](media.md#submit-selected-evidence-to-kodi-lab) have separate storage lifecycles.

## Development captions and segments

Write explicit public-facing progress messages while doing the actual authorized work. `--started-at` uses the segment's first-frame UTC anchor and the Toolkit host's current clock. Use synchronized clocks or supply the known segment-relative offset with `--at-ms`.

```sh
kodi-toolkit video comment before.jsonl "Reproduced the navigation defect." --at-ms 0
kodi-toolkit video comment before.jsonl "Applying a focused correction." --started-at FIRST_FRAME_UTC
kodi-toolkit video comment after.jsonl "Verified corrected native navigation after deploy." --at-ms 0
```

Keep a private manifest with original paths, ordered recording IDs, start times and hashes. The composer uses `video` and optional `comments` relative to the manifest. Additional identity fields can be kept alongside them. For example:

```json
{
  "segments": [
    {"video": "before.mp4", "comments": "before.jsonl", "recording": "BEFORE_ID"},
    {"video": "after.mp4", "comments": "after.jsonl", "recording": "AFTER_ID"}
  ]
}
```

```sh
kodi-toolkit video compose session.json development.mp4 --captions
```

The caption band sits below the Kodi pixels. The output receipt maps original segments to their positions in the derived MP4. Omitting `--captions` produces a Kodi-only composition. Capture duration, wall-clock gaps and incarnation changes remain in the original metadata and manifest. Composition joins the videos in manifest order. It omits the time between segments. It supports up to twelve originals and a two-hour total. Mixed-size segments keep their native pixels with padding.

Stop capture before displaying credentials, private configuration, personal media details or other sensitive information. Retain the original recordings separately. Review everything locally before the owner decides whether to share. Supply commentary deliberately. The utilities have no access to agent transcripts or publication accounts.

## Skill prompts

- "Load `kodi-addon-demonstration`. Record a silent 2 FPS Kodi-only walkthrough of [add-on] on [authorized managed version]. Show [features], hold important screens and return the private MP4 with a forum-ready description."
- "Load `kodi-development-recording` while fixing [defect] in [disposable add-on]. Reproduce it, make a focused correction and verify it on managed Kodi. Add timestamped captions at meaningful milestones, keep originals and return a private captioned MP4."

If recording tools are absent, confirm the Lab release and assigned role. If retrieval returns an authorization error, confirm the issuing credential and its current permission. If finalization fails after a stop or quota error, confirm the runtime and source status before starting a new segment. For caption errors, check that offsets increase, fit the original duration and contain short plain text.

## Private media packages

Use `kodi-toolkit video produce PLAN.json NEW_DIRECTORY` to create a private MP4,
poster, selected screenshots and a checksummed media manifest. For Lab
exports, keep the original MP4s and supply their finalized status JSON in
`receipt` for each exported segment. The command checks the receipt's hash,
timing and stream metadata. For your own local clips use a segment with
`video` and omit `receipt`. The command records the probed metadata and
original hash. Paths in the plan are relative to the plan location unless
absolute.

```json
{
  "addon": "skin.example",
  "addon_version": "1.2.0",
  "kodi_version": "21.3",
  "recording_date": "2026-11-28",
  "title": {"text": "Browse and discover", "duration_ms": 2000},
  "closing": {"text": "End of demonstration", "duration_ms": 2000},
  "captions": true,
  "caption_style": "standard",
  "segments": [
    {"video": "original.mp4", "receipt": "finalized.json", "comments": "notes.jsonl",
     "start_ms": 1000, "end_ms": 6000}
  ],
  "screenshots": [{"native_png": "native.png"}, {"output_ms": 4500}],
  "poster_ms": 4500
}
```

Supply `source_revision` as a full commit only when the deployed source identity
was verified. Use `standard` or `large` caption style and explicitly author all
section text. Segment offsets refer to the original recording. Screenshot and
poster offsets refer to the completed composition, including the opening card.
Keep trim points on source-frame boundaries for precise transitions. Mixed-size
segments are centered with padding and keep their native pixels. Choose meaningful,
readable frames for screenshots and the poster. Verify that selected native PNGs
contain only material approved for review.

The media manifest records recording IDs and start anchors for verified Lab
exports. It records all original and derived checksums,
trim ranges and output offsets. Keep it and original sidecars
private. When sharing selected review copies, use a short reviewed description
or a separately reviewed extract of the manifest. The packaged output uses
FFmpeg with libx264 and PNG support. Cards and captions use drawtext, subtitles
and DejaVu Sans. Native PNG selection uses the Toolkit's [shared Pillow lock](installation.md#optional-dependencies-and-platforms).
