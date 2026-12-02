"""Validate walkthrough plans, capture checkpoint timestamps and render private media."""

import json
import shutil
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import fill
from time import monotonic, sleep

from . import video
from .media_production import _asset, _extract, _hash, _install_package, _receipt_fields

SCHEMA = "kodi-toolkit-walkthrough-v1"
EVIDENCE_BYTES = 512 * 1024
RECORDING_LIMITS = {"demonstration": 1800, "hd-demonstration": 600}
CAPTION_BAND_AT_720P = 128
CAPTURE_FIELDS = ("recording", "started_at", "generation", "incarnation")
OBSERVATIONS = {"window", "focus", "skin"}
ACTIONS = {"up", "down", "left", "right", "select", "back", "home", "context_menu",
           "info"}
Gui = Callable[[], dict[str, str]]
Navigate = Callable[[str], None]


def _text(value: object, label: str, limit: int = 1000) -> str:
    if not isinstance(value, str) or not value or len(value) > limit or not value.isprintable():
        raise ValueError(f"Supply plain text for {label}")
    return value


def _offset(value: object, label: str, limit: int = 60_000) -> int:
    if type(value) is not int or not 0 <= value <= limit:
        raise ValueError(f"Invalid milliseconds for {label}")
    return value


def _expectation(value: object) -> dict[str, str]:
    if not isinstance(value, dict) or not value or value.keys() - OBSERVATIONS:
        raise ValueError("Check at least one explicit window, focus or skin observation")
    for key, item in value.items():
        _text(item, key, 240)
    return value


def recording_settings(plan: dict, preset: str | None = None, seconds: int | None = None) -> dict:
    requested = plan.get("recording_settings", {})
    if not isinstance(requested, dict) or requested.keys() - {"preset", "seconds"}:
        raise ValueError("Use recording settings with a preset and seconds")
    chosen = requested.get("preset", "hd-demonstration") if preset is None else preset
    duration = requested.get("seconds", 120) if seconds is None else seconds
    if not isinstance(chosen, str) or chosen not in RECORDING_LIMITS or (
        type(duration) is not int or not 1 <= duration <= RECORDING_LIMITS[chosen]
    ):
        raise ValueError("Choose a supported recording preset and duration within its limit")
    return {"preset": chosen, "seconds": duration}


def validate(plan: dict) -> dict:
    if plan.get("schema") != SCHEMA:
        raise ValueError(f"Expected schema {SCHEMA}")
    for key in ("request", "audience", "title", "description", "caption_language"):
        _text(plan.get(key), key)
    if "original_request" in plan:
        request = plan["original_request"]
        if (not isinstance(request, str) or not request.strip() or len(request) > 16 * 1024
                or any(not char.isprintable() and char not in "\t\n\r" for char in request)):
            raise ValueError("Keep the original request as plain text up to 16,384 characters")
    recording_settings(plan)
    from .walkthrough_pacing import DETAILS, PHASES, resolve

    paced = "pacing" in plan
    if paced:
        resolve(plan["pacing"])
    environment = plan["environment"]
    if environment.get("mode") not in ("stock", "saved", "custom"):
        raise ValueError("Choose stock, saved or custom preparation")
    for key in ("generation", "kodi_version", "runtime", "library"):
        _text(environment.get(key), key)
    if environment["mode"] == "saved":
        _text(environment.get("baseline"), "saved baseline")
    for package in [environment["skin"], *environment["addons"]]:
        for key in ("id", "version", "source"):
            _text(package.get(key), key)
        if "sha256" in package and not video.SHA256_PATTERN.fullmatch(package["sha256"]):
            raise ValueError("Use the package's exact SHA-256")
    if "start_addon" in plan and plan["start_addon"] not in [item["id"] for item in environment["addons"]]:
        raise ValueError("Only launch an add-on already in the approved environment")
    _expectation(plan.get("start"))
    steps = plan["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= video.MAX_CUES:
        raise ValueError("Supply between one and 240 storyboard steps")
    identifiers = set()
    for step in steps:
        identifier = _text(step.get("id"), "step ID", 80)
        if identifier in identifiers:
            raise ValueError("Storyboard step IDs must be unique")
        identifiers.add(identifier)
        _text(step.get("instruction"), "procedure step")
        _expectation(step.get("expect"))
        actions = step.get("actions", [])
        if not isinstance(actions, list) or len(actions) > 30 or any(
            not isinstance(action, str) or action not in ACTIONS for action in actions
        ):
            raise ValueError("Use at most 30 fixed GUI actions for each step")
        if "pause" in step and (not paced or step["pause"] not in PHASES):
            raise ValueError("Choose a supported pause for this paced walkthrough")
        if "before" in step:
            _expectation(step["before"])
            if not paced or "pause" not in step:
                raise ValueError("A pre-action checkpoint needs a pacing phase")
        if "activate" in step and ("before" not in step or step["activate"] not in ACTIONS):
            raise ValueError("Activation needs a checked focus and one fixed GUI action")
        if "before" in step and "actions" in step and "activate" not in step:
            raise ValueError("Replay needs a fixed activation for each pre-action checkpoint")
        if "caption_detail" in step and step["caption_detail"] not in DETAILS:
            raise ValueError("Specify an essential, meaningful or detailed caption")

        if paced and "select" in actions:
            raise ValueError("Move select to activate with a checked pre-action focus")
        _offset(step.get("hold_ms", 0), "hold")
        if "hold_reason" in step:
            _text(step["hold_reason"], "instructional hold reason", 240)
        if "caption" in step:
            caption = _text(step["caption"], "caption", video.MAX_CAPTION)
            video.check_cue(0, caption, [])
            if len(fill(caption, width=54).splitlines()) > 2:
                raise ValueError("Use a caption that fits on two lines")
            if _offset(step.get("caption_ms", 4000), "caption duration") < 1000:
                raise ValueError("Allow at least one second per caption")
        if "chapter" in step:
            _text(step["chapter"], "chapter", 100)
    return plan


def _matches(expected: dict[str, str], observed: dict[str, str]) -> bool:
    return all(observed.get(field) == value for field, value in expected.items())


def timestamp(anchor: str) -> int:
    start = datetime.fromisoformat(anchor)
    if start.utcoffset() is None:
        raise ValueError("Use Lab's timezone-aware first-frame timestamp")
    return _offset(round((datetime.now(timezone.utc) - start).total_seconds() * 1000),
                   "recording time", video.MAX_DURATION * 1000)


def checkpoint(anchor: str, step: dict, observed: dict[str, str]) -> dict:
    """Validate live observation before logging its actual timeline offset."""
    expected = _expectation(step.get("expect"))
    if not _matches(expected, observed):
        raise ValueError(f"GUI checkpoint failed for {step['id']}")
    return {"id": step["id"], "ms": timestamp(anchor),
            "observed": {field: observed[field] for field in expected}}


def replay(plan: dict, gui: Gui, navigate: Navigate, *, anchor: str | None = None,
           on_checkpoint: Callable[[dict], None] | None = None, record_inputs: bool = False) -> None:
    """Replay authored fixed actions and stop at the first divergent GUI checkpoint."""
    validate(plan)
    if any("actions" not in step for step in plan["steps"]):
        raise ValueError("Choose a fully replayable manifest or drive the checkpoints live")
    if not _matches(plan["start"], gui()):
        raise ValueError("Walkthrough starting GUI state did not match")
    from .walkthrough_pacing import Pacer, resolve

    paced = "pacing" in plan
    pacer = Pacer(resolve(plan.get("pacing")), anchor, wait=sleep)
    steps = plan["steps"]
    for index, step in enumerate(steps):
        inputs: list[dict] = []

        def dispatch(action: str) -> None:
            if anchor is not None and record_inputs:
                inputs.append({"action": action, "ms": timestamp(anchor)})
            navigate(action)

        for action in step["actions"]:
            dispatch(action)
            if paced:
                pacer.navigation()
            else:
                sleep(.30)
        event = None
        if "before" in step:
            checked = _wait_gui(gui, step["before"], step["id"])
            event = pacer.show(step, gui, partial(dispatch, step["activate"]),
                               render=anchor is not None, checked=checked)
        observed = _wait_gui(gui, step["expect"], step["id"])
        if event is not None:
            event["before_observed"] = event.pop("observed")
            event["observed"] = {field: observed[field] for field in step["expect"]}
            next_step = steps[index + 1] if index + 1 < len(steps) else {}
            next_check = next_step.get("before", next_step.get("expect", {}))
            already_settles = (next_step.get("pause") in {"dialog", "keyboard-entry"}
                               and not next_step.get("actions") and _matches(next_check, observed))
            if not already_settles:
                pacer.transition(event["before_observed"], event["observed"], render=anchor is not None)
        elif "pause" in step:
            event = pacer.show(step, gui, render=anchor is not None, checked=observed,
                               settle=index != 0 or bool(step["actions"]) or step["pause"] == "keyboard-entry")
        elif on_checkpoint is not None and anchor is not None:
            event = checkpoint(anchor, step, observed)
        if on_checkpoint is not None and anchor is not None and event is not None:
            on_checkpoint({**event, "inputs": inputs} if record_inputs else event)
        if "pause" not in step:
            sleep(step.get("hold_ms", 0) / 1000)


def _wait_gui(gui: Gui, expected: dict, identifier: str, *, timeout: int = 3) -> dict[str, str]:
    deadline = monotonic() + timeout
    while not _matches(expected, observed := gui()):
        if monotonic() >= deadline:
            raise ValueError(f"GUI checkpoint failed for {identifier}")
        sleep(.15)
    return observed


def capture_binding(receipt: dict, plan: dict, state: str) -> dict[str, str]:
    if (receipt.get("state") != state
            or receipt.get("generation") != plan["environment"]["generation"]
            or not video.ID_PATTERN.fullmatch(receipt.get("recording", ""))
            or not video.SHA256_PATTERN.fullmatch(receipt.get("incarnation", ""))
            or datetime.fromisoformat(receipt.get("started_at", "")).utcoffset() is None):
        raise ValueError(f"Expected a {state} recording receipt for this runtime generation")
    return {field: receipt[field] for field in CAPTURE_FIELDS}


def _timeline(plan: dict, log: dict, receipt: dict, duration: int) -> list[dict]:
    if any(log.get(field) != receipt[field] for field in CAPTURE_FIELDS):
        raise ValueError("Event log belongs to a different recording")
    from .walkthrough_pacing import PHASES, resolve, visible_caption

    pacing = resolve(plan["pacing"]) if "pacing" in plan else None
    events = log["events"]
    rows: list[dict] = []
    for step, event in zip(plan["steps"], events, strict=True):
        ms = _offset(event.get("ms"), "event", duration - 1)
        if (event.get("id") != step["id"] or not _matches(step["expect"], event["observed"])
                or (rows and rows[-1]["ms"] >= ms)):
            raise ValueError("Event log does not match the planned checkpoints in time order")
        timing = {}
        if "before" in step:
            if not _matches(step["before"], event.get("before_observed", {})):
                raise ValueError("Pre-action observation differs from the storyboard")
            activated = _offset(event.get("activation_ms"), "activation", duration - 1)
            if activated <= ms:
                raise ValueError("Activation must follow the visible cue")
            if pacing is not None:
                minimum = getattr(pacing, PHASES[step["pause"]])
                if activated - ms + 10 < minimum:
                    raise ValueError(f"Activation of {step['id']} was earlier than its pacing minimum")
            timing = {"activation_ms": activated, "before_observed": event["before_observed"]}
        if rows and rows[-1].get("activation_ms", -1) >= ms:
            raise ValueError("The next checkpoint precedes the previous activation")
        if "verified_ms" in event:
            verified = _offset(event["verified_ms"], "observed outcome", duration - 1)
            if verified < timing.get("activation_ms", ms):
                raise ValueError("The recorded observation precedes its checkpoint")
            timing["verified_ms"] = verified
        if "inputs" in event:
            inputs = event["inputs"]
            authored = step.get("actions", []) + ([step["activate"]] if "activate" in step else [])
            if (not isinstance(inputs, list) or not all(isinstance(item, dict) for item in inputs)
                    or [item.get("action") for item in inputs] != authored):
                raise ValueError("Recorded inputs differ from the checked storyboard")
            bound = timing.get("verified_ms", min(duration - 1, timing.get("activation_ms", ms) + 100))
            times = [_offset(item.get("ms"), "input dispatch", bound) for item in inputs]
            if times != sorted(times):
                raise ValueError("Recorded inputs must follow dispatch order")
            timing["inputs"] = inputs
        row = {**step, "ms": ms, "observed": event["observed"], **timing}
        if pacing is not None:
            caption = visible_caption(step, pacing)
            if not caption:
                row.pop("caption", None)
            elif "caption_ms" not in step:
                readable = round(1000 * len(caption) / pacing.caption_chars_per_second)
                lead = timing.get("activation_ms", ms) - ms
                row["caption_ms"] = max(4000, readable, lead + 250)
        rows.append(row)
    return rows


def _subtitles(rows: list[dict], duration: int, *, vtt: bool = False) -> str:
    cues = [row for row in rows if "caption" in row]
    blocks = ["WEBVTT\n"] if vtt else []
    for index, event in enumerate(cues):
        start = event["ms"]
        next_start = cues[index + 1]["ms"] if index + 1 < len(cues) else duration
        end = min(next_start, start + event.get("caption_ms", 4000))
        if end - start < 1000:
            raise ValueError(f"Caption at {event['id']} has less than one second of display time")
        span = f"{video.srt_time(start)} --> {video.srt_time(end)}"
        if vtt:
            span = span.replace(",", ".")
        blocks.append(f"{index + 1}\n{span}\n{fill(event['caption'], width=54)}\n")
    if not cues:
        raise ValueError("Supply at least one instructional caption on a verified checkpoint")
    return "\n".join(blocks)


def _decode(source: Path) -> None:
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "2",
                    "-protocol_whitelist", "file", "-i", str(source.resolve()),
                    "-map", "0:v:0", "-f", "null", "-"], check=True, timeout=1200)


def render(manifest: Path, events: Path, receipt_path: Path, original: Path, destination: Path,
           *, overlay: bool = False) -> dict:
    """Build an atomic review bundle from one continuous, checked recording."""
    plan, plan_hash = video.read_plan_with_digest(manifest)
    validate(plan)
    log, log_hash = video.read_plan_with_digest(events, limit=EVIDENCE_BYTES)
    receipt, receipt_hash = video.read_plan_with_digest(receipt_path)
    native = video.verify(original)
    digest = _hash(original)
    identity = _receipt_fields(receipt_path, digest, native)
    capture_binding(receipt, plan, "ready")
    if identity["receipt_sha256"] != receipt_hash:
        raise ValueError("Use the finalized ready recording receipt")
    duration = round(native["duration"] * 1000)
    rows = _timeline(plan, log, receipt, duration)
    srt = _subtitles(rows, duration)
    vtt = _subtitles(rows, duration, vtt=True)
    from .walkthrough_quality import assess, scan

    visual, timing = scan(original)
    quality = assess(plan, rows, log, duration, visual, timing, srt)

    with TemporaryDirectory(dir=destination.parent) as tmp:
        root = Path(tmp)
        clean, captioned = root / "clean.mp4", root / "captioned.mp4"
        shutil.copyfile(original, clean)
        if _hash(clean) != digest:
            raise ValueError("Source changed during copy")
        clean.chmod(0o600)
        _decode(clean)
        (root / "captions.srt").write_text(srt, encoding="utf-8")
        (root / "captions.vtt").write_text(vtt, encoding="utf-8")
        (root / "presentation.json").write_text(json.dumps(quality, indent=2) + "\n", encoding="utf-8")
        band = 2 * round(CAPTION_BAND_AT_720P * native["height"] / 1440)
        caption_filter = f"subtitles=captions.srt:force_style='{video.CAPTION_STYLES['standard']}'"
        if not overlay:
            caption_filter = f"pad=iw:ih+{band}:0:0:color=0x121212,{caption_filter}"
        fps = int(native["fps"].split("/")[0])
        if native["fps"] not in video.COMPOSITION_RATES:
            raise ValueError("Use a supported fixed recording cadence")
        variant = video._render(
            captioned, root, ["-protocol_whitelist", "file", "-i", str(clean.resolve())],
            [f"[0:v]{caption_filter}"], duration, fps,
        )
        _decode(captioned)
        representative = next(row["ms"] for row in rows if "caption" in row)
        _extract(clean, representative, root / "thumbnail.png", thumbnail=True)
        _extract(clean, rows[-1]["ms"], root / "result.png")
        chapters = [
            {"ms": row["ms"], "label": row["chapter"]} for row in rows if "chapter" in row
        ]
        (root / "chapters.txt").write_text(
            "".join(f"{video.srt_time(item['ms']).replace(',', '.')} {item['label']}\n"
                    for item in chapters), encoding="utf-8",
        )
        (root / "procedure.txt").write_text(
            plan["title"] + "\n\n" + "\n".join(
                f"{index}. {row['instruction']}" for index, row in enumerate(rows, 1)
            ) + "\n", encoding="utf-8",
        )
        (root / "video-description.txt").write_text(
            f"{plan['title']}\n\n{plan['description']}\n", encoding="utf-8",
        )
        assets = []
        for file in sorted(root.iterdir()):
            file.chmod(0o600)
            assets.append(_asset(file, file.stem))
        if (video.read_plan_with_digest(manifest)[1] != plan_hash
                or video.read_plan_with_digest(events, limit=EVIDENCE_BYTES)[1] != log_hash
                or video.read_plan_with_digest(receipt_path)[1] != receipt_hash
                or _hash(original) != digest):
            raise ValueError("A walkthrough input changed during processing")
        summary = {
            **plan, "checkpoints": rows, "chapters": chapters, "assets": assets,
            "recording": {**identity, "sha256": digest, **native, "timing": receipt.get("timing")},
            "provenance": {"plan_sha256": plan_hash, "events_sha256": log_hash},
            "captioned": {key: value for key, value in variant.items() if key != "path"}
                         | {"placement": "overlay" if overlay else "below_gui"},
            "verification": {"full_decode": "passed", "checkpoint_alignment": "passed",
                             "visual_and_playback_review": "pending", "presentation": quality["status"]},
        }
        return _install_package(root, destination, "walkthrough.json", summary)


def assess_recording(manifest: Path, events: Path, receipt_path: Path, original: Path, srt: Path) -> dict:
    """Audit an existing take against its actual native source and sidecar."""
    from .walkthrough_quality import assess, scan

    plan = validate(video.read_plan(manifest))
    log = video.read_plan(events, limit=EVIDENCE_BYTES)
    receipt = video.read_plan(receipt_path)
    capture_binding(receipt, plan, "ready")
    native = video.verify(original)
    _receipt_fields(receipt_path, _hash(original), native)
    duration = round(native["duration"] * 1000)
    rows = _timeline(plan, log, receipt, duration)
    visual, timing = scan(original)
    return assess(plan, rows, log, duration, visual, timing, srt.read_text(encoding="utf-8"))


def append_checkpoint(destination: Path, receipt: Path, manifest: Path, identifier: str,
                      observed: dict[str, str]) -> dict:
    """Append one verified event to a single-writer recording timeline."""
    capture = video.read_plan(receipt)
    plan = validate(video.read_plan(manifest))
    binding = capture_binding(capture, plan, "recording")
    log = video.read_plan(destination, limit=EVIDENCE_BYTES) if destination.exists() else {**binding, "events": []}
    if any(log.get(key) != value for key, value in binding.items()):
        raise ValueError("Use a separate event log for each recording")
    position = len(log["events"])
    if position >= len(plan["steps"]) or plan["steps"][position]["id"] != identifier:
        raise ValueError("Log the next planned storyboard step")
    record = checkpoint(binding["started_at"], plan["steps"][position], observed)
    if position and record["ms"] <= log["events"][-1]["ms"]:
        raise ValueError("Checkpoint offsets must increase")
    log["events"].append(record)
    with TemporaryDirectory(dir=destination.parent) as tmp:
        staged = Path(tmp) / "events.json"
        staged.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        staged.chmod(0o600)
        staged.replace(destination)
    return record
