# Work with local Kodi media

Use your own local capture or a private export from Kodi Lab. The Toolkit
can compose a video, make a poster and selected screenshots, and prepare
review artifacts locally. Lab supplies its own native capture and export
controls. [Lab recording workflow](recording.md)

## Requirements

Use the Toolkit and Python on Linux, the reference media platform. Add
FFmpeg and ffprobe on `PATH` for video. The composer uses libx264 and PNG
support, with drawtext for cards and the subtitles filter and DejaVu Sans
for captions. Install the [shared Pillow lock](installation.md#optional-dependencies-and-platforms)
for local screenshot export, selected PNG input to a media package or
publication image re-encoding. Frame extraction from video uses FFmpeg.
Forum text generation uses Python's standard library. Native Windows
standalone static qualification is separate from media qualification.

## Compose a local video package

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
