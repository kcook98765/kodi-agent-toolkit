"""Private managed recording transfer, commentary, verification and composition."""

from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import re
import stat
import subprocess
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from textwrap import fill
from urllib.parse import urlsplit

MAX_RECORDING_BYTES = 64 * 1024**2
MAX_SEGMENTS = 12
MAX_DURATION = 7200
MAX_CUES = 240
MAX_CAPTION = 104
CAPTION_BAND = 80
LARGE_CAPTION_BAND = 112
CAPTION_STYLES = {
    "standard": "FontName=DejaVu Sans,FontSize=16,MarginV=10,Outline=1,Shadow=0",
    "large": "FontName=DejaVu Sans,FontSize=19,MarginV=5,Outline=1,Shadow=0",
}
COMPOSITION_RATES = {"2/1", "5/1", "10/1", "15/1", "30/1"}
ID_PATTERN = re.compile(r"[0-9a-f]{32}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


@contextmanager
def private_output(destination: Path):
    """Publish a completed private file without replacing an existing path."""
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose an unused local output path")
    with NamedTemporaryFile(dir=destination.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            yield file, temporary
            if not file.closed:
                file.flush()
            os.link(temporary, destination)
        finally:
            temporary.unlink(missing_ok=True)


def download(
    endpoint: str, token_file: Path, recording: str, digest: str, destination: Path
) -> dict:
    if not ID_PATTERN.fullmatch(recording) or not SHA256_PATTERN.fullmatch(digest):
        raise ValueError("Use the finalized recording ID and SHA-256 from Kodi Lab")
    if destination.suffix.lower() != ".mp4":
        raise ValueError("Choose a private MP4 destination")
    url = urlsplit(endpoint)
    if (
        not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or not url.path.endswith("/mcp")
        or not (
            url.scheme == "https"
            or url.scheme == "http"
            and url.hostname in {"localhost", "127.0.0.1", "::1"}
        )
    ):
        raise ValueError(
            "Use the authorized Kodi Lab HTTPS MCP URL or a loopback HTTP MCP URL"
        )
    with token_file.open(encoding="ascii") as file:
        token = file.read(45).strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        raise ValueError("Expected a private Kodi Lab bearer token file")

    connection_type = (
        http.client.HTTPSConnection
        if url.scheme == "https"
        else http.client.HTTPConnection
    )
    connection = connection_type(url.hostname, url.port, timeout=20)
    try:
        connection.request(
            "POST",
            url.path,
            body=b"",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/vnd.kodi-lab.recording",
                "X-Kodi-Lab-Recording": recording,
                "Accept": "video/mp4",
            },
        )
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError(
                f"Kodi Lab recording retrieval returned HTTP {response.status}"
            )
        length = response.getheader("Content-Length", "")
        if (
            response.getheader("Content-Type") != "video/mp4"
            or not length.isascii()
            or not length.isdecimal()
            or len(length) > 9
            or not 0 < int(length) <= MAX_RECORDING_BYTES
        ):
            raise ValueError("Kodi Lab returned invalid recording metadata")
        checksum = hashlib.sha256()
        remaining = int(length)
        with private_output(destination) as (file, temporary):
            while remaining:
                chunk = response.read(min(remaining, 65536))
                if not chunk:
                    raise ValueError("Recording transfer ended early")
                checksum.update(chunk)
                file.write(chunk)
                remaining -= len(chunk)
            if checksum.hexdigest() != digest:
                raise ValueError("Recording checksum differs from Kodi Lab")
            file.close()
            metadata = verify(temporary)
    finally:
        connection.close()
    return {
        "path": str(destination.resolve()),
        "recording": recording,
        "sha256": digest,
        **metadata,
    }


def verify(video: Path) -> dict:
    source = video.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Select one local recording file")
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,format_name",
            "-of",
            "json",
            "-protocol_whitelist",
            "file",
            str(source),
        ],
        check=True,
        stdout=subprocess.PIPE,
        timeout=15,
    )
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    if (
        len(streams) != 1
        or streams[0].get("codec_type") != "video"
        or streams[0].get("codec_name") != "h264"
        or "mp4" not in data["format"]["format_name"].split(",")
    ):
        raise ValueError("Expected a silent MP4 with one H.264 video stream")
    stream = streams[0]
    width, height = (stream[key] for key in ("width", "height"))
    duration = float(data["format"]["duration"])
    if not (0 < duration <= MAX_DURATION and 0 < width <= 1920 and 0 < height <= 1080 + 3 * LARGE_CAPTION_BAND):
        raise ValueError("Recording duration or dimensions are out of bounds")
    return {
        "width": width,
        "height": height,
        "duration": duration,
        "fps": stream["r_frame_rate"],
        "codec": "h264",
        "audio_streams": 0,
        "bytes": source.stat().st_size,
    }


def read_cues(path: Path) -> list[dict]:
    with path.open("rb") as file:
        raw = file.read(128 * 1024 + 1)
    if len(raw) > 128 * 1024:
        raise ValueError("Commentary sidecar exceeds its size limit")
    cues = []
    for line in raw.splitlines():
        cue = json.loads(line)
        if not isinstance(cue, dict) or set(cue) != {"ms", "text"}:
            raise ValueError("Each commentary line must contain ms and text")
        check_cue(cue["ms"], cue["text"], cues)
        cues.append(cue)
    return cues


def check_cue(ms: int, text: str, cues: list[dict]) -> None:
    if (
        type(ms) is not int
        or not 0 <= ms < MAX_DURATION * 1000
        or (cues and ms <= cues[-1]["ms"])
    ):
        raise ValueError("Commentary offsets must increase in milliseconds")
    if (
        not isinstance(text, str)
        or text != text.strip()
        or not text
        or len(text) > MAX_CAPTION
        or not text.isprintable()
        or any(char in text for char in "{<>}\\")
        or len(fill("[00:00:00] " + text, width=56).splitlines()) > 2
        or len(cues) >= MAX_CUES
    ):
        raise ValueError("Use short public-facing plain text with no markup")


def comment(path: Path, text: str, *, ms: int | None, started_at: str | None) -> dict:
    if started_at is not None:
        anchor = datetime.fromisoformat(started_at)
        if anchor.tzinfo is None:
            raise ValueError("Use the recording's UTC started_at value")
        ms = round((datetime.now(timezone.utc) - anchor).total_seconds() * 1000)
    if ms is None:
        raise ValueError("Supply --at-ms or --started-at")
    cues = read_cues(path) if path.exists() else []
    check_cue(ms, text, cues)
    cue = {"ms": ms, "text": text}
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
    descriptor = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as file:
        metadata = os.fstat(file.fileno())
        if not stat.S_ISREG(metadata.st_mode) or (
            os.name != "nt" and metadata.st_mode & 0o077
        ):
            raise ValueError("Choose a private local commentary file")
        file.write(json.dumps(cue, ensure_ascii=False) + "\n")
    return cue


def srt_time(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{millis:03}"


def read_plan(manifest: Path) -> dict:
    return read_plan_with_digest(manifest)[0]


def read_plan_with_digest(manifest: Path) -> tuple[dict, str]:
    if not manifest.is_file():
        raise ValueError("Select a regular local composition plan or receipt")
    with manifest.open("rb") as file:
        raw = file.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Composition manifest exceeds its size limit")
    plan = json.loads(raw)
    if not isinstance(plan, dict):
        raise ValueError("Use a JSON object for the composition plan")
    return plan, hashlib.sha256(raw).hexdigest()


def _cards(plan: dict) -> dict:
    cards = {}
    for key in ("title", "closing"):
        if key not in plan:
            continue
        card = plan[key]
        if not isinstance(card, dict) or set(card) != {"text", "duration_ms"}:
            raise ValueError("Each card needs text and duration_ms")
        text, ms = card["text"], card["duration_ms"]
        if (
            not isinstance(text, str)
            or not text.strip()
            or len(text) > 90
            or not text.isprintable()
            or type(ms) is not int
            or not 1000 <= ms <= 10000
        ):
            raise ValueError("Use short printable card text and a duration of 1–10 seconds")
        cards[key] = card
    return cards


def _trim(segment: dict, duration: int, rate: int) -> tuple[int, int]:
    start = segment.get("start_ms", 0)
    end = segment.get("end_ms", duration)
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start < end <= duration
        or (end - start) * rate < 1000
    ):
        raise ValueError("Trim offsets must leave at least one source frame")
    return start, end


def compose(manifest: Path, destination: Path, *, captions: bool) -> dict:
    return compose_plan(read_plan(manifest), manifest.parent, destination, captions=captions)


def compose_plan(plan: dict, root: Path, destination: Path, *, captions: bool) -> dict:
    segments = plan.get("segments")
    if not isinstance(segments, list) or not 1 <= len(segments) <= MAX_SEGMENTS:
        raise ValueError("Supply an ordered list of up to 12 original recordings")
    if destination.suffix.lower() != ".mp4":
        raise ValueError("Choose a private MP4 destination")
    cards = _cards(plan)
    style = plan.get("caption_style", "standard")
    if not isinstance(style, str) or style not in CAPTION_STYLES:
        raise ValueError("Choose standard or large captions")

    sources = []
    for segment in segments:
        source = (root / segment["video"]).resolve(strict=True)
        info = verify(source)
        if info["fps"] not in COMPOSITION_RATES:
            raise ValueError("Use a silent MP4 at 2, 5, 10, 15 or 30 FPS")
        rate = int(info["fps"].split("/")[0])
        duration = round(info["duration"] * 1000)
        sources.append((segment, source, info, _trim(segment, duration, rate), duration, rate))

    width = max(item[2]["width"] for item in sources)
    height = max(item[2]["height"] for item in sources)
    if width % 2 or height % 2 or height > 1080:
        raise ValueError("Use original recordings with even dimensions up to 1920×1080")
    rate = max(item[5] for item in sources)
    baseline_band = {"standard": CAPTION_BAND, "large": LARGE_CAPTION_BAND}[style]
    # libass scales its text to the output height. Keep the same space relative
    # to the native video across SD and HD, rounded to even YUV dimensions.
    band = 2 * round(baseline_band * height / 720) if captions else 0
    elapsed = cards.get("title", {}).get("duration_ms", 0)
    filters, subtitles, inputs, labels, timeline = [], [], [], [], []
    with TemporaryDirectory() as work:
        workspace = Path(work)
        if "title" in cards:
            _append_card("title", cards["title"], workspace, width, height + band, rate, filters, labels)
        for index, (segment, source, info, (start, end), duration, _) in enumerate(sources):
            length = end - start
            timeline.append(
                {"original": str(source), "output_ms": elapsed, "duration_ms": length,
                 "start_ms": start, "end_ms": end}
            )
            if captions and segment.get("comments"):
                _append_captions(
                    subtitles, read_cues(root / segment["comments"]), start, end, duration, elapsed
                )
            elapsed += length
            inputs += ["-protocol_whitelist", "file", "-i", str(source)]
            chain = f"[{index}:v]setpts=PTS-STARTPTS,fps={rate}"
            if start or end != duration:
                chain += f",trim=start={start / 1000:.3f}:end={end / 1000:.3f},setpts=PTS-STARTPTS"
            chain += f",pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x121212"
            if band:
                chain += f",pad=iw:ih+{band}:0:0:color=0x121212"
            filters.append(f"{chain},setsar=1[v{index}]")
            labels.append(f"[v{index}]")
        if "closing" in cards:
            _append_card("closing", cards["closing"], workspace, width, height + band, rate, filters, labels)
            elapsed += cards["closing"]["duration_ms"]
        if elapsed > MAX_DURATION * 1000:
            raise ValueError("Composition exceeds the two-hour limit")
        filters.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0,fps={rate}")
        if captions:
            if not subtitles:
                raise ValueError("Supply the explicitly authored commentary sidecar for a captioned video")
            (workspace / "comments.srt").write_text("\n".join(subtitles), encoding="utf-8")
            filters[-1] += f",subtitles=comments.srt:force_style='{CAPTION_STYLES[style]}'"
        metadata = _render(destination, workspace, inputs, filters, elapsed, rate)
    return {"path": str(destination.resolve()), "timeline": timeline, **metadata}


def _append_card(key, card, workspace, width, height, rate, filters, labels):
    (workspace / f"{key}.txt").write_text(fill(card["text"], width=30), encoding="utf-8")
    filters.append(
        f"color=c=0x16253a:s={width}x{height}:r={rate}:d={card['duration_ms'] / 1000:.3f},"
        f"drawtext=font='DejaVu Sans':textfile={key}.txt:expansion=none:"
        f"fontcolor=white:fontsize={max(16, width // 22)}:line_spacing=8:"
        f"x=(w-tw)/2:y=(h-th)/2,setsar=1[{key}]"
    )
    labels.append(f"[{key}]")


def _append_captions(subtitles, cues, start, end, duration, elapsed):
    for n, cue in enumerate(cues):
        following = cues[n + 1]["ms"] if n + 1 < len(cues) else duration
        if not cue["ms"] < following <= duration:
            raise ValueError("Commentary offset is outside its original recording")
        visible_start, visible_end = max(cue["ms"], start), min(following, end)
        if visible_start >= visible_end:
            continue
        stamp = srt_time(cue["ms"]).split(",")[0]
        caption = fill(f"[{stamp}] {cue['text']}", width=56)
        subtitles.append(
            f"{len(subtitles) + 1}\n{srt_time(elapsed + visible_start - start)} --> "
            f"{srt_time(elapsed + visible_end - start)}\n{caption}\n"
        )


def _render(destination, workspace, inputs, filters, elapsed, rate):
    with private_output(destination) as (file, temporary):
        file.close()
        subprocess.run(
            [
                "ffmpeg", "-nostdin", "-loglevel", "error", "-y", *inputs,
                "-filter_complex_threads", "1", "-filter_complex", ";".join(filters),
                "-an", "-map_metadata", "-1", "-c:v", "libx264", "-threads", "2",
                "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                "-fs", str(512 * 1024**2), "-f", "mp4", str(temporary.resolve()),
            ],
            cwd=workspace, check=True, timeout=1200,
        )
        metadata = verify(temporary)
        if not math.isclose(metadata["duration"], elapsed / 1000, abs_tol=1 / rate):
            raise ValueError("Derived duration differs from the requested timeline")
    return metadata
