"""Prepare a private derived-media directory from verified local originals."""

from datetime import date, datetime
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from . import video


def _hash(path: Path) -> str:
    if not path.is_file():
        raise ValueError("Select a regular local media file or sidecar")
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _extract(source: Path, ms: int, destination: Path, *, thumbnail: bool = False) -> None:
    filters = ["-vf", "scale=min(480\\,iw):-2"] if thumbnail else []
    with video.private_output(destination) as (stream, staged):
        stream.close()
        subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{ms / 1000:.3f}",
             "-protocol_whitelist", "file", "-i", str(source.resolve(strict=True)), *filters,
             "-frames:v", "1", "-threads", "1", "-map_metadata", "-1",
             "-c:v", "png", "-f", "image2", "-update", "1", str(staged.resolve())],
            timeout=30, check=True,
        )
        if not staged.stat().st_size:
            raise ValueError("No frame was available at the requested time")


def _copy_screenshot(source: Path, destination: Path) -> None:
    from PIL import Image

    with source.open("rb") as stream:
        data = stream.read(16 * 1024**2 + 1)
    if len(data) > 16 * 1024**2:
        raise ValueError("Selected screenshot exceeds 16 MiB")
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        if (not 0 < image.width <= 1920 or not 0 < image.height <= 1080
                or image.n_frames != 1):
            raise ValueError("Select one native PNG of at most 1920×1080")
        image.verify()
    with Image.open(BytesIO(data), formats=["PNG"]) as image:
        image.load()
    with video.private_output(destination) as (stream, _):
        stream.write(data)


def _metadata(plan: dict) -> tuple[dict, str]:
    addon, version, kodi, day = (plan[key] for key in (
        "addon", "addon_version", "kodi_version", "recording_date"
    ))
    if not all(isinstance(value, str) for value in (addon, version, kodi, day)):
        raise ValueError("Add-on, versions and recording date must be strings")
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,74}", addon):
        raise ValueError("Use the verified add-on ID")
    if not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,31}", v) for v in (version, kodi)):
        raise ValueError("Use exact add-on and Kodi version labels without spaces")
    if date.fromisoformat(day).isoformat() != day:
        raise ValueError("Use YYYY-MM-DD for the recording date")
    data = {"addon": addon, "addon_version": version, "kodi_version": kodi, "recording_date": day}
    if "source_revision" in plan:
        revision = plan["source_revision"]
        if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", revision):
            raise ValueError("Use a full verified source commit or omit source_revision")
        data["source_revision"] = revision
    slug = re.sub(r"[^a-z0-9_-]", "-", addon.lower()) + "-" + day
    return data, slug


def _receipt_fields(path: Path, expected: str, original: dict) -> dict:
    receipt, receipt_digest = video.read_plan_with_digest(path)
    recording, started = receipt["recording"], receipt["started_at"]
    if (
        not isinstance(recording, str) or not video.ID_PATTERN.fullmatch(recording)
        or not isinstance(started, str) or datetime.fromisoformat(started).utcoffset() is None
        or receipt.get("sha256") != expected
    ):
        raise ValueError("Original recording does not match its finalized timing and checksum receipt")
    if (
        receipt.get("bytes") != original["bytes"]
        or receipt.get("duration_seconds") != original["duration"]
        or any(receipt.get(key) != original[key] for key in ("width", "height"))
        or f"{receipt.get('fps')}/1" != original["fps"]
    ):
        raise ValueError("Original media metadata differs from its finalized receipt")
    return {"recording": recording, "started_at": started,
            "receipt_sha256": receipt_digest}


def _originals(plan: dict, root: Path) -> tuple[list[dict], dict[Path, str], dict[Path, str]]:
    segments = plan.get("segments")
    if not isinstance(segments, list) or not 1 <= len(segments) <= video.MAX_SEGMENTS:
        raise ValueError("Supply an ordered list of up to 12 local videos")
    rows, preserved, receipts = [], {}, {}
    for segment in segments:
        source = root / segment["video"]
        original = video.verify(source)
        expected = _hash(source)
        preserved[source] = expected
        row = {"sha256": expected, "native": original}
        if "receipt" in segment:
            receipt = segment["receipt"]
            if not isinstance(receipt, str) or not receipt:
                raise ValueError("Supply the finalized receipt path or omit receipt for local media")
            receipt_path = root / receipt
            fields = _receipt_fields(receipt_path, expected, original)
            receipts[receipt_path] = fields["receipt_sha256"]
            row.update(fields)
        if segment.get("comments"):
            sidecar = root / segment["comments"]
            preserved[sidecar] = _hash(sidecar)
            row["comments_sha256"] = preserved[sidecar]
        rows.append(row)
    return rows, preserved, receipts


def _offset(value: object, duration: float) -> int:
    if type(value) is not int or not 0 <= value < duration * 1000:
        raise ValueError("Choose a frame offset inside the derived video")
    return value


def _asset(path: Path, kind: str, **source: object) -> dict:
    return {"file": path.name, "kind": kind, "bytes": path.stat().st_size,
            "sha256": _hash(path), **source}


def produce(manifest: Path, destination: Path) -> dict:
    """Render a video, optional screenshots, one poster and a provenance manifest."""
    plan = video.read_plan(manifest)
    project, slug = _metadata(plan)
    sources, preserved, receipts = _originals(plan, manifest.parent)
    screenshot_plan = plan.get("screenshots", [])
    if not isinstance(screenshot_plan, list) or len(screenshot_plan) > 12:
        raise ValueError("Select up to 12 screenshots")
    captions = plan.get("captions", False)
    if type(captions) is not bool:
        raise ValueError("Set captions to true or false")

    with TemporaryDirectory(dir=destination.parent) as scratch:
        work = Path(scratch)
        output = work / f"{slug}.mp4"
        derived = video.compose_plan(plan, manifest.parent, output, captions=captions)
        for record, timing in zip(sources, derived["timeline"], strict=True):
            record.update({k: v for k, v in timing.items() if k != "original"})
        assets = [_asset(output, "video", duration_seconds=derived["duration"],
                         width=derived["width"], height=derived["height"], fps=derived["fps"])]
        thumbnail = work / f"{slug}-poster.png"
        poster_ms = _offset(plan.get("poster_ms", sources[0]["output_ms"]), derived["duration"])
        _extract(output, poster_ms, thumbnail, thumbnail=True)
        assets.append(_asset(thumbnail, "poster", output_ms=poster_ms))
        for number, selection in enumerate(screenshot_plan, 1):
            still = work / f"{slug}-screen-{number:02}.png"
            if isinstance(selection, dict) and set(selection) == {"native_png"}:
                source = manifest.parent / selection["native_png"]
                preserved[source] = _hash(source)
                _copy_screenshot(source, still)
                assets.append(_asset(still, "native_screenshot", source_sha256=preserved[source]))
            elif isinstance(selection, dict) and set(selection) == {"output_ms"}:
                offset = _offset(selection["output_ms"], derived["duration"])
                _extract(output, offset, still)
                assets.append(_asset(still, "video_frame", output_ms=offset))
            else:
                raise ValueError("Each screenshot chooses native_png or output_ms")

        if (any(_hash(path) != digest for path, digest in preserved.items())
                or any(
                    video.read_plan_with_digest(path)[1] != digest
                    for path, digest in receipts.items()
                )):
            raise ValueError("An original or timing sidecar changed during composition")
        summary = {"schema": "kodi-toolkit-media-v1", **project, "recordings": sources,
                   "title": plan.get("title"), "closing": plan.get("closing"),
                   "caption_style": plan.get("caption_style", "standard") if captions else None,
                   "assets": assets}
        result = work / f"{slug}-media.json"
        result.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        result.chmod(0o600)
        destination.mkdir(mode=0o700)
        installed = []
        try:
            for path in [*(work / asset["file"] for asset in assets), result]:
                target = destination / path.name
                os.link(path, target)
                installed.append(target)
        except OSError:
            for target in installed:
                target.unlink()
            destination.rmdir()
            raise
    return {"manifest": str(destination / result.name), **summary}
