"""Assess real recorded progress independently of capture and encoding success."""

from pathlib import Path
from collections.abc import Iterable
import itertools
import json
import re
import subprocess
from tempfile import TemporaryFile

from .walkthrough_pacing import phase_hold, requested_hold, resolve

WIDTH, HEIGHT = 192, 108
FRAME_BYTES = WIDTH * HEIGHT
WARN_MS = 5000
FAIL_MS = 10000
# The Kodi header clock is cosmetic. Mask its common corner in the native
# picture, before caption composition, without masking the home focus row.
PIXELS = [yx for yx in range(FRAME_BYTES)
          if not (yx // WIDTH < 11 and yx % WIDTH >= 156)]


def _changed(left: bytes, right: bytes) -> bool:
    points = []
    for index in PIXELS:
        if abs(left[index] - right[index]) >= 22:
            points.append(index)
            if len(points) >= 30:
                return True
    # A letter entering or leaving a checked field can move very few pixels.
    # Use a compact difference wider than a blinking single-column caret.
    if len(points) < 6:
        return False
    columns = [point % WIDTH for point in points]
    rows = [point // WIDTH for point in points]
    return 3 <= max(columns) - min(columns) <= 64 and 1 <= max(rows) - min(rows) <= 16


def changes(frames: Iterable[tuple[int, bytes]]) -> list[int]:
    """Return sustained changes on the source frame clock."""
    iterator = iter(frames)
    _, reference = next(iterator)
    pending = None
    landed = []
    for ms, frame in iterator:
        if _changed(reference, frame):
            if pending is not None:
                landed.append(pending)
                reference = frame
                pending = None
            else:
                pending = ms
        else:
            pending = None
    return landed


def scan(source: Path) -> tuple[list[int], dict]:
    """Decode bounded frames, retaining their actual presentation timestamps."""
    source = source.resolve()
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-protocol_whitelist", "file", "-select_streams", "v:0",
         "-show_entries", "frame=best_effort_timestamp_time,pkt_duration_time", "-of", "json", str(source)],
        stdout=subprocess.PIPE, check=True, timeout=120,
    )
    frames = json.loads(probe.stdout)["frames"]
    if not 2 <= len(frames) <= 108000:
        raise ValueError("Expected a bounded native GUI recording for presentation review")
    raw_times = [round(1000 * float(frame["best_effort_timestamp_time"])) for frame in frames]
    start = raw_times[0]
    times = [ms - start for ms in raw_times]
    if any(left >= right for left, right in itertools.pairwise(times)):
        raise ValueError("Native presentation timestamps must increase")
    with TemporaryFile() as pixels:
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-threads", "2", "-filter_threads", "1",
             "-protocol_whitelist", "file", "-i", str(source), "-map", "0:v:0",
             "-vf", f"scale={WIDTH}:{HEIGHT}:flags=area,format=gray",
             "-fps_mode", "passthrough", "-f", "rawvideo", "pipe:1"],
            stdout=pixels, check=True, timeout=180,
        )
        if pixels.tell() != len(times) * FRAME_BYTES:
            raise ValueError("Decoded frames do not match the native presentation timestamps")
        pixels.seek(0)
        observed = changes((ms, pixels.read(FRAME_BYTES)) for ms in times)
    return observed, {"frames": len(times), "first_pts_ms": start, "last_relative_pts_ms": times[-1]}


def _action_windows(rows: list[dict], events: list[dict]) -> tuple[list[tuple[int, int]], bool]:
    measured = all("inputs" in event for event in events)
    windows = []
    for index, (row, event) in enumerate(zip(rows, events, strict=True)):
        if measured:
            inputs = event["inputs"]
            for item in inputs:
                ms = item["ms"]
                windows.append((ms - 200, ms + 850))
            if inputs:
                last = inputs[-1]["ms"]
                verified = event.get("verified_ms", row["ms"])
                windows.append((last - 200, min(last + 3500, verified + 400)))
        elif row.get("actions") or "activation_ms" in row:
            previous = rows[index - 1] if index else {}
            left = previous.get("verified_ms", previous.get("ms", 0))
            if not previous.get("pause"):
                left += previous.get("hold_ms", 0)
            end = row.get("verified_ms", row.get("activation_ms", row["ms"]))
            windows.append((left - 250, end + 650))
    return windows, measured


def _explained(left: int, right: int, reasons: list[tuple[int, int, str]]) -> tuple[int, list[str]]:
    until = left
    covered = 0
    labels = []
    for start, end, reason in reasons:
        first, last = max(left, start, until), min(right, end)
        if last > first:
            covered += last - first
            until = last
            labels.append(reason)
    return covered, list(dict.fromkeys(labels))


def _caption_report(srt: str, rows: list[dict]) -> dict:
    timestamp = r"(\d{2}):(\d{2}):(\d{2}),(\d{3})"
    pairs = re.findall(rf"(?m)^{timestamp} --> {timestamp}$", srt)

    def milliseconds(numbers: tuple[str, ...]) -> int:
        hours, minutes, seconds, fraction = map(int, numbers)
        return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction

    intervals = [(milliseconds(pair[:4]), milliseconds(pair[4:])) for pair in pairs]
    expected = [row["ms"] for row in rows if "caption" in row]
    deviations = [abs(start - cue) for (start, _), cue in zip(intervals, expected)]
    return {"expected_cues": len(expected), "rendered_cues": len(intervals),
            "matched_cues": sum(difference <= 200 for difference in deviations),
            "maximum_start_offset_ms": max(deviations, default=None),
            "visible_ms": sum(end - start for start, end in intervals),
            "passed": bool(expected) and len(intervals) == len(expected) and all(x <= 200 for x in deviations)}


def assess(plan: dict, rows: list[dict], log: dict, duration: int, visual: list[int],
           timing: dict, srt: str) -> dict:
    windows, measured = _action_windows(rows, log["events"])
    progress = [ms for ms in visual if 0 <= ms < duration and any(a <= ms <= b for a, b in windows)]
    documented = sorted((row["ms"], row["ms"] + requested_hold(plan, row), row["hold_reason"])
                        for row in rows if row.get("hold_reason"))
    gaps = []
    for start, end in itertools.pairwise([0, *progress, duration]):
        explained, reasons = _explained(start, end, documented)
        idle = end - start - explained
        gaps.append({"start_ms": start, "end_ms": end, "unexplained_ms": idle,
                     "documented_ms": explained, "reasons": reasons})
    flagged = [gap for gap in gaps if gap["unexplained_ms"] > WARN_MS]
    longest = max(gap["unexplained_ms"] for gap in gaps)
    captions = _caption_report(srt, rows)
    pacing = resolve(plan.get("pacing"))
    floor = sum(phase_hold(row, pacing) if "pause" in row else row.get("hold_ms", 0) for row in plan["steps"])
    navigation = sum(len(row.get("actions", [])) for row in plan["steps"])
    floor += navigation * (pacing.navigation_ms if "pacing" in plan else 300)
    return {
        "schema": "kodi-toolkit-walkthrough-presentation-v1",
        "status": "failed" if longest > FAIL_MS or not progress or not captions["passed"] else "passed",
        "input_evidence": "measured" if measured else "legacy-checkpoint-windows",
        "first_visible_action_ms": progress[0] if progress else None,
        "first_action_target_met": bool(progress and progress[0] <= 4000),
        "meaningful_changes_ms": progress,
        "frame_timing": timing,
        "longest_unexplained_inactivity_ms": longest,
        "unexplained_idle_ms": sum(gap["unexplained_ms"] for gap in flagged),
        "flagged_intervals": flagged,
        "actual_duration_ms": duration,
        "planned_pacing_floor_ms": floor,
        "captions": captions,
    }
