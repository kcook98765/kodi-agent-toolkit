"""Archive and reuse native walkthrough evidence without a Lab storage dependency."""

from collections.abc import Callable
from contextlib import AbstractContextManager, ExitStack, nullcontext
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
import shutil
import stat
from tempfile import TemporaryDirectory
from typing import BinaryIO
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile

from . import video
from .media_production import _hash
from .walkthrough import EVIDENCE_BYTES, _timeline, capture_binding, render, validate
from .walkthrough_mcp import _write_json

SCHEMA = "kodi-toolkit-walkthrough-bundle-v1"
PLAN = "resolved-plan.json"
RECORDED_PLAN = "recorded-plan.json"
REVIEW = "review/walkthrough.json"
SIDECARS = {"captions.srt", "captions.vtt", "chapters.txt", "procedure.txt", "video-description.txt"}
OPTIONAL_SIDECARS = {"presentation.json"}
MEDIA = {"original.mp4", "review/captioned.mp4", "review/result.png", "review/thumbnail.png"}
FILES = {PLAN, RECORDED_PLAN, "request.txt", "start.json", "receipt.json", "events.json",
         "checkpoints.jsonl", "revision.json", REVIEW} | {f"review/{name}" for name in SIDECARS | OPTIONAL_SIDECARS} | MEDIA
POSTPROCESS_FIELDS = {"request", "original_request", "audience", "title", "description", "caption_language"}
STEP_TEXT = {"instruction", "caption", "caption_detail", "caption_ms", "chapter"}
PRIVATE_KEYS = re.compile(
    r"^(?:authorization|credentials?|password|secret|token|token_file|api[_-]?key|registry|endpoint|web_origin)$", re.I
)
PRIVATE_VALUES = re.compile(r"(?i)(?:[a-z][a-z0-9+.-]*://[^/\s]+@|\bBearer [a-z0-9._-]{16,}|[?&](?:api[_-]?key|token|secret|password)=)")


def _private_fields(value: object) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if PRIVATE_KEYS.fullmatch(key):
                raise ValueError("Remove private connection settings from the portable walkthrough")
            _private_fields(item)
    elif isinstance(value, list):
        for item in value:
            _private_fields(item)
    elif isinstance(value, str) and PRIVATE_VALUES.search(value):
        raise ValueError("Remove sensitive connection information from the portable walkthrough")


def _read(path: Path, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Bundle inputs must be regular local files")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("A walkthrough bundle member is larger than its limit")
    return data


def _limit(name: str) -> int:
    if name.endswith(".mp4"):
        return video.MAX_RECORDING_BYTES
    if name.endswith(".png"):
        return 8 * 1024**2
    return EVIDENCE_BYTES


def _execution(plan: dict) -> dict:
    return {key: item for key, item in plan.items() if key not in POSTPROCESS_FIELDS | {"steps"}} | {
        "steps": [{key: item for key, item in step.items() if key not in STEP_TEXT}
                  for step in plan["steps"]]
    }


def _checked_plan(raw: bytes) -> dict:
    if len(raw) > 64 * 1024:
        raise ValueError("Storyboard exceeds its size limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Use a JSON object for the storyboard")
    _private_fields(value)
    return validate(value)


def _received(root: Path, plan: dict, recording: Path | None = None) -> tuple[str, dict | None]:
    receipt_file = root / "receipt.json"
    if not receipt_file.is_file():
        if any((root / name).exists() for name in ("events.json", REVIEW)) or recording is not None:
            raise ValueError("Use a finalized native capture receipt")
        return "storyboard", None
    receipt = video.read_plan(receipt_file)
    _private_fields(receipt)
    capture_binding(receipt, plan, "ready")
    if not video.SHA256_PATTERN.fullmatch(receipt.get("sha256", "")):
        raise ValueError("Use a recording receipt with a native checksum")
    if (root / "start.json").is_file():
        start = video.read_plan(root / "start.json")
        if any(start.get(key) != receipt.get(key) for key in ("recording", "generation", "incarnation")):
            raise ValueError("Capture start belongs to a different recording")
    if recording is not None and _hash(recording) != receipt["sha256"]:
        raise ValueError("The video differs from the finalized recording")
    events = root / "events.json"
    if not events.is_file():
        if (root / REVIEW).exists():
            raise ValueError("A complete review requires the recorded timeline")
        return "partial", receipt
    log = video.read_plan(events, limit=EVIDENCE_BYTES)
    _timeline(plan, log, receipt, round(receipt["duration_seconds"] * 1000))
    if not (root / REVIEW).is_file():
        return "captured", receipt
    summary = video.read_plan(root / REVIEW, limit=EVIDENCE_BYTES)
    if (summary["recording"]["sha256"] != receipt["sha256"]
            or summary["recording"]["receipt_sha256"] != _hash(receipt_file)
            or summary["provenance"]["plan_sha256"] != _hash(root / PLAN)
            or summary["provenance"]["events_sha256"] != _hash(events)
            or summary["verification"]["checkpoint_alignment"] != "passed"
            or summary["verification"]["full_decode"] != "passed"):
        raise ValueError("Review provenance differs from the storyboard, timeline or recording")
    for item in summary["assets"]:
        name = item["file"]
        if name not in SIDECARS | OPTIONAL_SIDECARS | {"clean.mp4"} and f"review/{name}" not in MEDIA:
            raise ValueError("Unexpected asset in the review manifest")
        asset = root / "review" / name
        if (name in SIDECARS | OPTIONAL_SIDECARS or asset.is_file()) and (
                not asset.is_file() or asset.is_symlink() or _hash(asset) != item["sha256"]):
            raise ValueError("A review asset differs from the verified manifest")
    if not all((root / "review" / name).is_file() for name in SIDECARS):
        raise ValueError("Keep the verified review sidecars with the walkthrough")
    return "complete", receipt


def _previous_revision(root: Path, plan: dict) -> str | None:
    previous = root / "revision.json"
    recorded = root / RECORDED_PLAN
    if not previous.is_file():
        if recorded.exists():
            raise ValueError("A recorded storyboard copy requires its revision record")
        return None
    revision = video.read_plan(previous)
    recorded_raw = _read(recorded, 64 * 1024)
    parent = revision.get("previous_storyboard_sha256")
    if (not isinstance(parent, str) or not video.SHA256_PATTERN.fullmatch(parent)
            or revision.get("recorded_storyboard_sha256") != sha256(recorded_raw).hexdigest()
            or _execution(plan) != _execution(_checked_plan(recorded_raw))):
        raise ValueError("Revision does not match the recorded storyboard")
    return parent


def _validate_member(name: str, data: bytes) -> None:
    if name.endswith((".mp4", ".png")):
        return
    text = data.decode("utf-8")
    if name == "request.txt" and not text.strip():
        raise ValueError("Keep the natural-language request in the walkthrough bundle")
    if name.endswith(".json"):
        _private_fields(json.loads(text))
    elif name.endswith(".jsonl"):
        for line in text.splitlines():
            _private_fields(json.loads(line))
    else:
        _private_fields(text)


def _check_complete(root: Path, names: set[str], state: str, *, archive: bool) -> dict[str, str]:
    required = MEDIA | {PLAN, "request.txt", "receipt.json", "events.json", REVIEW}
    required |= {f"review/{name}" for name in SIDECARS}
    if state != "complete" or required - names:
        raise ValueError("A complete walkthrough requires the original, rendered media and all companions")
    summary, summary_digest = video.read_plan_with_digest(root / REVIEW, limit=EVIDENCE_BYTES)
    expected = {name.removeprefix("review/") for name in required if name.startswith("review/")}
    expected.remove("walkthrough.json")
    expected |= {name for name in OPTIONAL_SIDECARS if f"review/{name}" in names}
    assets = {item["file"]: item["sha256"] for item in summary["assets"]}
    if len(assets) != len(summary["assets"]) or not expected <= assets.keys():
        raise ValueError("Complete walkthrough assets must have verified manifest digests")
    if assets.get("clean.mp4") != summary["recording"]["sha256"]:
        raise ValueError("The manifest must bind the clean copy to the native original")
    if archive and names & {"start.json", "checkpoints.jsonl"}:
        raise ValueError("A portable archive must exclude private capture-control data")
    return {f"review/{name}": assets[name] for name in expected} | {
        REVIEW: summary_digest,
        PLAN: summary["provenance"]["plan_sha256"],
        "events.json": summary["provenance"]["events_sha256"],
        "receipt.json": summary["recording"]["receipt_sha256"],
        "original.mp4": summary["recording"]["sha256"],
    }


def save(source: Path, destination: Path | None, *, include_video: bool = False,
         original: Path | None = None, request: Path | None = None, previous: Path | None = None,
         require_complete: bool = False,
         archive_output: Callable[[], AbstractContextManager[tuple[BinaryIO, Path | None]]] | None = None) -> dict:
    """Verify and index a bundle, optionally saving it as a private, portable ZIP."""
    if source.is_symlink():
        raise ValueError("Select a physical take directory or storyboard")
    root = source if source.is_dir() else None
    if root is None and original is not None:
        raise ValueError("Attach a native original to its retained take and receipt")
    if root and (root / "review").is_symlink():
        raise ValueError("Bundle inputs must use a physical review directory")
    plan_raw = _read(root / PLAN if root else source, EVIDENCE_BYTES)
    plan = _checked_plan(plan_raw)
    if request is None and root and (root / "request.txt").is_file():
        request = root / "request.txt"
    fallback = (plan["request"] + "\n").encode()
    if "original_request" in plan:
        fallback = plan["original_request"].encode()
    files: dict[str, bytes | Path] = {PLAN: plan_raw,
        "request.txt": _read(request, EVIDENCE_BYTES) if request is not None else fallback}
    state, receipt = "storyboard", None
    parent = None
    if previous is not None:
        prior = _read(previous, 64 * 1024)
        _checked_plan(prior)
        parent = sha256(prior).hexdigest()
    if root:
        candidates = [root / "original.mp4", root / "review/clean.mp4"]
        if original is None:
            original = next((path for path in candidates if path.is_file()), None)
        if original is not None and (original.is_symlink() or not original.is_file()):
            raise ValueError("Select a regular native original")
        state, receipt = _received(root, plan, original)
        for name in sorted(FILES - MEDIA - {PLAN, "request.txt"}):
            path = root / name
            if path.is_file():
                files[name] = path
        if (revision_parent := _previous_revision(root, plan)) is not None:
            parent = revision_parent
    if require_complete:
        include_video = True
    if include_video:
        if root is None or original is None:
            raise ValueError("No verified native original is available to include")
        files["original.mp4"] = original
        for name in MEDIA - {"original.mp4"}:
            if (root / name).is_file():
                files[name] = root / name
    if require_complete:
        files.pop("start.json", None)
        files.pop("checkpoints.jsonl", None)
    expected = {}
    if require_complete or (state == "complete" and include_video):
        if root is None:
            raise ValueError("Select a complete verified take")
        expected = _check_complete(root, set(files), state, archive=require_complete)
    storyboard_sha = sha256(plan_raw).hexdigest()
    if parent is not None and not video.SHA256_PATTERN.fullmatch(parent):
        raise ValueError("Use a valid previous storyboard digest")
    index = {"schema": SCHEMA, "workflow_version": version("kodi-agent-toolkit"), "state": state,
             "storyboard_sha256": storyboard_sha, "previous_storyboard_sha256": parent,
             "native_sha256": receipt["sha256"] if receipt else None, "files": {}}
    if not require_complete and root and (root / "private-review.json").is_file():
        summary = video.read_plan(root / "private-review.json")
        if (root / REVIEW).is_file() and summary.get("manifest_sha256") == _hash(root / REVIEW):
            index["media_review_assets"] = {
                label: {"id": item["id"], "sha256": item["sha256"]}
                for label, item in summary["review"].items()
                if label in {"original", "captioned"} and video.ID_PATTERN.fullmatch(item["id"])
                and video.SHA256_PATTERN.fullmatch(item["sha256"])
            }
            _review_associations(root, state, index["media_review_assets"])
    if archive_output is not None:
        context = archive_output()
    elif destination is not None:
        context = video.private_output(destination)
    else:
        context = nullcontext((None, None))
    with context as (output, _), ExitStack() as stack:
        archive = stack.enter_context(ZipFile(output, "w")) if output is not None else None
        for name, item in sorted(files.items()):
            data = item if isinstance(item, bytes) else _read(item, _limit(name))
            _validate_member(name, data)
            checksum = sha256(data).hexdigest()
            if name in expected and expected[name] != checksum:
                raise ValueError("A verified walkthrough input changed during export")
            index["files"][name] = {"bytes": len(data), "sha256": checksum}
            if archive is not None:
                archive.writestr(name, data, compress_type=ZIP_STORED if name in MEDIA else ZIP_DEFLATED)
        if archive is not None:
            archive.writestr("bundle.json", json.dumps(index, indent=2, ensure_ascii=False) + "\n",
                             compress_type=ZIP_DEFLATED)
    return index


def load(source: Path, destination: Path, *, require_complete: bool = False) -> dict:
    """Verify exact named members and load into an unused private directory."""
    if source.is_symlink() or not source.is_file() or source.stat().st_size > sum(map(_limit, FILES)) + EVIDENCE_BYTES:
        raise ValueError("Choose a regular walkthrough archive within its size limit")
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose an unused walkthrough destination")
    try:
        with ZipFile(source) as archive, TemporaryDirectory(dir=destination.parent) as temporary:
            members = archive.infolist()
            names = {info.filename for info in members}
            if (len(names) != len(members) or not {PLAN, "request.txt", "bundle.json"} <= names
                    or names - FILES - {"bundle.json"}):
                raise ValueError("Unexpected or duplicate walkthrough archive paths")
            for info in members:
                kind = stat.S_IFMT(info.external_attr >> 16)
                if (info.file_size > _limit(info.filename) or kind not in (0, stat.S_IFREG)
                        or info.flag_bits & 1):
                    raise ValueError("Walkthrough bundle members must be bounded regular files")
            index = json.loads(archive.read("bundle.json"))
            required = {"schema", "workflow_version", "state", "storyboard_sha256",
                        "previous_storyboard_sha256", "native_sha256", "files"}
            _private_fields(index)
            if (not isinstance(index, dict) or not required <= index.keys()
                    or index.keys() - required - {"media_review_assets"}
                    or index["schema"] != SCHEMA or set(index["files"]) != names - {"bundle.json"}
                    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+-]{0,79}", index["workflow_version"])):
                raise ValueError("Unsupported walkthrough bundle inventory")
            root = Path(temporary) / "bundle"
            root.mkdir(mode=0o700)
            (root / "review").mkdir(mode=0o700)
            _write_json(root / "bundle.json", index)
            for name in names - {"bundle.json"}:
                data = archive.read(name)
                if index["files"][name] != {"bytes": len(data), "sha256": sha256(data).hexdigest()}:
                    raise ValueError("Bundle member does not match its checksum")
                _validate_member(name, data)
                with video.private_output(root / name) as (stream, _):
                    stream.write(data)
            plan = _checked_plan((root / PLAN).read_bytes())
            raw = root / "original.mp4"
            state, receipt = _received(root, plan, raw if raw.is_file() else None)
            previous = index["previous_storyboard_sha256"]
            revision_parent = _previous_revision(root, plan)
            if (state != index["state"] or _hash(root / PLAN) != index["storyboard_sha256"]
                    or (receipt["sha256"] if receipt else None) != index["native_sha256"]
                    or (previous is not None and not video.SHA256_PATTERN.fullmatch(previous))
                    or (revision_parent is not None and revision_parent != previous)):
                raise ValueError("Bundle does not match its declared storyboard or capture state")
            if require_complete:
                _check_complete(root, names, state, archive=True)
                if "media_review_assets" in index:
                    raise ValueError("A portable archive must exclude private review associations")
            if "media_review_assets" in index:
                _review_associations(root, state, index["media_review_assets"])
            root.rename(destination)
            return index
    except (BadZipFile, KeyError, TypeError, AttributeError) as error:
        raise ValueError("Invalid walkthrough bundle") from error


def _review_associations(root: Path, state: str, entries: dict) -> None:
    variants = {"original": "clean.mp4", "captioned": "captioned.mp4"}
    if state != "complete" or not isinstance(entries, dict) or entries.keys() - variants.keys():
        raise ValueError("Media Review references require a complete verified review")
    summary = video.read_plan(root / REVIEW, limit=EVIDENCE_BYTES)
    assets = {row["file"]: row["sha256"] for row in summary["assets"]}
    for label, item in entries.items():
        if (not isinstance(item, dict) or item.keys() != {"id", "sha256"}
                or not video.ID_PATTERN.fullmatch(item["id"])
                or item["sha256"] != assets[variants[label]]):
            raise ValueError("Media Review reference differs from the verified variant")


def reprocess(source: Path, storyboard: Path, destination: Path, *, original: Path | None = None,
              overlay: bool = False) -> dict:
    """Write a new caption revision from the same verified native timeline."""
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose an unused revision directory")
    original = original or next((path for path in (source / "original.mp4", source / "review/clean.mp4")
                                 if path.is_file()), None)
    if original is None or original.is_symlink() or not original.is_file():
        raise ValueError("Provide the verified native original for this walkthrough")
    old = _checked_plan(_read(source / PLAN, EVIDENCE_BYTES))
    _previous_revision(source, old)
    raw = _read(storyboard, EVIDENCE_BYTES)
    revised = _checked_plan(raw)
    if _execution(old) != _execution(revised):
        raise ValueError("GUI, environment, timing or recording settings changed. Rehearse and make a new take")
    state, _ = _received(source, old, original)
    if state not in {"captured", "complete"}:
        raise ValueError("Reprocessing requires a complete recorded timeline")
    with TemporaryDirectory(dir=destination.parent) as temporary:
        root = Path(temporary) / "revision"
        root.mkdir(mode=0o700)
        recorded = source / RECORDED_PLAN
        inputs = ["receipt.json", "events.json", "start.json", "checkpoints.jsonl", "request.txt"]
        for name in inputs:
            if (source / name).is_file():
                shutil.copyfile(source / name, root / name)
        local_receipt = next((source / name for name in ("private-review.json", ".previous-original-review.json")
                              if (source / name).is_file() and not (source / name).is_symlink()), None)
        if local_receipt is not None:
            _write_json(root / ".previous-original-review.json", video.read_plan(local_receipt))
        (root / PLAN).write_bytes(raw)
        shutil.copyfile(recorded if recorded.is_file() else source / PLAN, root / RECORDED_PLAN)
        _write_json(root / "revision.json", {"previous_storyboard_sha256": _hash(source / PLAN),
                    "recorded_storyboard_sha256": _hash(root / RECORDED_PLAN)})
        result = render(root / PLAN, root / "events.json", root / "receipt.json",
                        original, root / "review", overlay=overlay)
        root.rename(destination)
    return {"state": "complete", "manifest": str(destination / REVIEW),
            "native_sha256": result["recording"]["sha256"],
            "previous_storyboard_sha256": _hash(source / PLAN)}
