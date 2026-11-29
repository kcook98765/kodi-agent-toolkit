"""Prepare publication artifacts locally from selected review media."""

from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree

from . import video
from .media_production import LOCAL_SCREENSHOT, MAX_SCREENSHOT_BYTES, MAX_SCREENSHOT_SIZE, MEDIA_SCHEMA

COMMIT = r"[a-f0-9]{40}"
SAFE_PATH = r"[A-Za-z0-9_-]+(?:[.][A-Za-z0-9_-]+)*"
IMAGE_KINDS = {LOCAL_SCREENSHOT, "native_screenshot", "video_frame", "poster"}
GITHUB = re.compile(rf"[A-Za-z0-9-]+/{SAFE_PATH}")
YOUTUBE_URL = re.compile(r"https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}")
SCREENSHOT_URL = re.compile(
    rf"https://raw\.githubusercontent\.com/{GITHUB.pattern}/{COMMIT}/"
    rf"(?:{SAFE_PATH}/)*{SAFE_PATH}\.(?:png|jpg|jpeg)"
)


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hash_file(path: Path) -> str:
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(65536), b""):
            digest.update(block)
        return digest.hexdigest()


def read_sealed(path: Path) -> tuple[dict, str]:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular publication record")
    with path.open("rb") as stream:
        data = stream.read(64 * 1024 + 1)
    if len(data) > 64 * 1024:
        raise ValueError("Publication record exceeds 64 KiB")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("Expected a publication object")
    return value, _sha(data)


def _json(data: dict) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()


def _text(value: object, limit: int, *, multiline: bool = False) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not all(char.isprintable() or (multiline and char == "\n") for char in value)
    ):
        raise ValueError("Invalid publication text")
    return value.strip()


def _match(pattern: str | re.Pattern, value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Invalid publication identifier, path or URL")
    return value


def _asset(manifest: dict, root: Path, filename: object, kinds: set[str]) -> tuple[Path, dict]:
    name = _match(SAFE_PATH, filename)
    matches = [item for item in manifest["assets"] if item["file"] == name]
    if len(matches) != 1 or matches[0]["kind"] not in kinds:
        raise ValueError("Select an asset of the correct kind from the verified media manifest")
    path = root / name
    if not path.is_file() or path.is_symlink():
        raise ValueError("Expected a regular review derivative")
    return path, matches[0]


def _bytes(path: Path, item: dict, limit: int) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular publication derivative")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if not data or len(data) > limit or len(data) != item["bytes"] or _sha(data) != item["sha256"]:
        raise ValueError("Review derivative exceeds its limit or differs from provenance")
    return data


def _image(path: Path, item: dict) -> bytes:
    from PIL import Image

    data = _bytes(path, item, MAX_SCREENSHOT_BYTES)
    with Image.open(io.BytesIO(data), formats=["PNG", "JPEG"]) as image:
        if (image.width > MAX_SCREENSHOT_SIZE[0] or image.height > MAX_SCREENSHOT_SIZE[1]
                or image.n_frames != 1):
            raise ValueError("Use a single bounded screenshot or thumbnail")
        image.load()
        output = io.BytesIO()
        mode = "RGBA" if item["kind"] == LOCAL_SCREENSHOT and image.has_transparency_data else "RGB"
        derivative = image.convert(mode)
        derivative.info.clear()
        derivative.save(output, format="PNG")
        clean = output.getvalue()
    if len(clean) > MAX_SCREENSHOT_BYTES:
        raise ValueError("Publication image exceeds 16 MiB after re-encoding")
    return clean


def _write(path: Path, data: bytes) -> None:
    with video.private_output(path) as (stream, _):
        stream.write(data)
        stream.close()


def _package(destination: Path, assets: dict[str, bytes], manifest: bytes) -> None:
    destination.mkdir(mode=0o700)
    created = []
    try:
        for name, data in {**assets, "publication.json": manifest}.items():
            target = destination / name
            _write(target, data)
            created.append(target)
    except BaseException:
        for path in created:
            path.unlink()
        destination.rmdir()
        raise


def prepare(kind: str, media_manifest: Path, plan_path: Path, destination: Path) -> dict:
    manifest, manifest_sha256 = read_sealed(media_manifest)
    if manifest["schema"] != MEDIA_SCHEMA:
        raise ValueError("Produce and review a Toolkit media package first")
    plan = video.read_plan(plan_path)
    result = {
        "schema": f"kodi-toolkit-{kind}-publication-v1",
        "media_manifest_sha256": manifest_sha256,
        "addon": manifest["addon"],
        "addon_version": manifest["addon_version"],
        "source_revision": manifest.get("source_revision"),
    }
    outputs = {}
    if kind == "github":
        repo = _match(GITHUB, plan["repository"])
        base = _match(COMMIT, plan["base_revision"])
        directory = _match(rf"{SAFE_PATH}(?:/{SAFE_PATH})*", plan["directory"])
        selected = plan["images"]
        if not isinstance(selected, list) or not 1 <= len(selected) <= 12:
            raise ValueError("Select between one and twelve images explicitly")
        files = []
        for row in selected:
            path, item = _asset(manifest, media_manifest.parent, row["file"], IMAGE_KINDS)
            name = path.stem + ".png"
            if name in outputs:
                raise ValueError("Each publication image must have a distinct name")
            outputs[name] = _image(path, item)
            files.append({
                "file": name,
                "destination": f"{directory}/{name}",
                "sha256": _sha(outputs[name]),
                "bytes": len(outputs[name]),
                "review_sha256": item["sha256"],
                "kind": item["kind"],
                "description": _text(row.get("description", item.get("caption")), 500),
            })
        result.update(repository=repo, base_revision=base, files=files)
        if "base_branch" in plan or "workflow" in plan:
            from .github_media import _branch

            result.update(base_branch=_branch(plan["base_branch"]),
                          workflow=_match(r"pull-request|direct-commit", plan["workflow"]))
    elif kind == "youtube":
        channel = _match(r"UC[A-Za-z0-9_-]{22}", plan["channel"])
        visibility = _match(r"private|unlisted|public", plan.get("visibility", "private"))
        path, item = _asset(manifest, media_manifest.parent, plan["video"], {"video"})
        clip = _bytes(path, item, 512 * 1024**2)
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "video.mp4"
            candidate.write_bytes(clip)
            metadata = video.verify(candidate)
        thumbnail, source = _asset(manifest, media_manifest.parent, plan["thumbnail"], IMAGE_KINDS)
        outputs = {"video.mp4": clip, "thumbnail.png": _image(thumbnail, source)}
        if type(plan["made_for_kids"]) is not bool:
            raise ValueError("Supply an explicit audience selection")
        result.update(
            channel=channel, visibility=visibility, made_for_kids=plan["made_for_kids"],
            title=_text(plan["title"], 100),
            description=_text(plan["description"], 5000, multiline=True),
            video={key: metadata[key] for key in ("width", "height", "fps", "duration")},
            files=[
                {"file": name, "sha256": _sha(data), "bytes": len(data)}
                for name, data in outputs.items()
            ],
        )
        if any(char in result["title"] + result["description"] for char in "<>"):
            raise ValueError("YouTube title and description cannot contain angle brackets")
        if len(result["description"].encode("utf-8")) > 5000:
            raise ValueError("YouTube description exceeds 5000 UTF-8 bytes")
    else:
        raise ValueError("Unknown publication destination")
    sealed = _json(result)
    _package(destination, outputs, sealed)
    return {"mode": "dry-run", "manifest_sha256": _sha(sealed), **result}


def mock_youtube(package: Path, approval_path: Path, receipt: Path) -> dict:
    manifest_file = package / "publication.json"
    manifest = video.read_plan(manifest_file)
    if manifest["schema"] != "kodi-toolkit-youtube-publication-v1":
        raise ValueError("Expected a YouTube publication package")
    digest = _hash_file(manifest_file)
    approval = video.read_plan(approval_path)
    if approval != {
        "mode": "mock",
        "manifest_sha256": digest,
        "channel": manifest["channel"],
        "visibility": manifest["visibility"],
    }:
        raise ValueError("Explicit mock approval must match this manifest, channel and visibility")
    if {item["file"] for item in manifest["files"]} != {"video.mp4", "thumbnail.png"}:
        raise ValueError("Invalid YouTube publication package")
    for item in manifest["files"]:
        path = package / item["file"]
        if not path.is_file() or path.is_symlink() or path.stat().st_size != item["bytes"] or _hash_file(path) != item["sha256"]:
            raise ValueError("Packaged upload bytes have changed")
    result = {
        **approval, "id": f"mock-{digest[:16]}",
        "upload": "simulated-complete", "processing": "simulated-succeeded",
    }
    if receipt.exists():
        if receipt.read_bytes() != _json(result):
            raise ValueError("Receipt path already belongs to a different upload")
    else:
        _write(receipt, _json(result))
    return result


def _escaped(value: object, size: int = 500) -> str:
    text = _text(value, size)
    return html.escape(text, quote=False).replace("[", "&#91;").replace("]", "&#93;")


def _link(label: str, value: object, pattern: str | re.Pattern, *, draft: bool) -> str:
    if value is None and draft:
        return f"PLACEHOLDER — {label} URL pending"
    url = _match(pattern, value)
    return f"[url={url}]{label}[/url]"


def _screenshot_references(media_path: Path, addon: ElementTree.Element) -> list[dict]:
    manifest, _ = read_sealed(media_path)
    if (manifest.get("schema") != MEDIA_SCHEMA
            or (manifest.get("addon"), manifest.get("addon_version")) != (
                addon.get("id"), addon.get("version")
            )):
        raise ValueError("Screenshot package must match the add-on ID and version")
    assets = manifest["assets"]
    if not isinstance(assets, list) or not 1 <= len(assets) <= 12:
        raise ValueError("Select a screenshot-only media package")
    references = []
    for asset in assets:
        path, item = _asset(manifest, media_path.parent, asset["file"], {LOCAL_SCREENSHOT})
        _bytes(path, item, MAX_SCREENSHOT_BYTES)
        references.append({"kind": "screenshot", "label": item["caption"]})
    return references


def forum(
    addon_xml: Path, plan_path: Path, destination: Path, *, draft: bool, media_path: Path | None = None
) -> dict:
    with addon_xml.open("rb") as stream:
        raw = stream.read(128 * 1024 + 1)
    if len(raw) > 128 * 1024 or re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", raw.replace(b"\x00", b""), re.I):
        raise ValueError("Expected a reviewed add-on manifest without entity declarations")
    addon = ElementTree.fromstring(raw)
    plan = video.read_plan(plan_path)
    if addon.tag != "addon" or (addon.get("id"), addon.get("version")) != (plan["addon"], plan["version"]):
        raise ValueError("Add-on identity differs from the verified plan")
    repo = _match(GITHUB, plan["repository"])
    repo_url = re.escape(f"https://github.com/{repo}")
    release = _match(r"stable|beta|alpha|preview|development", plan["release_status"])
    changes = plan["changes"]
    limitations = plan["limitations"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= 10 or not isinstance(limitations, list) or len(limitations) > 10:
        raise ValueError("List the verified changes and known limitations")
    kodi_versions = plan["kodi_versions"]
    if not isinstance(kodi_versions, list) or not 1 <= len(kodi_versions) <= 4:
        raise ValueError("List the supported Kodi versions")
    lines = [
        f"[b]{_escaped(addon.get('name'), 120)} {_escaped(addon.get('version'), 40)}[/b]",
        f"Release status · {release}", "",
        _link("GitHub release", plan.get("release_url"), rf"{repo_url}/releases/tag/{SAFE_PATH}", draft=draft),
        _link("Installation", plan.get("installation_url"),
              rf"{repo_url}/(?:releases/download/{SAFE_PATH}/{SAFE_PATH}|blob/{COMMIT}/(?:{SAFE_PATH}/)*{SAFE_PATH}(?:#[A-Za-z0-9-]+)?)",
              draft=draft),
        "", "[b]Changes[/b]", "[list]", *[f"[*]{_escaped(change)}" for change in changes],
        "[/list]", "",
        "[b]Supported Kodi versions[/b] " + ", ".join(_escaped(item, 40) for item in kodi_versions),
    ]
    if limitations:
        lines.extend(["", "[b]Known limitations[/b]", "[list]",
                      *[f"[*]{_escaped(item)}" for item in limitations], "[/list]"])
    screenshot_repo = _match(GITHUB, plan.get("screenshot_repository", repo))
    media = plan.get("media", [])
    if media_path is not None:
        if not draft or media:
            raise ValueError("Use --media for a draft without explicit media rows")
        media = _screenshot_references(media_path, addon)
    if not isinstance(media, list) or len(media) > 12:
        raise ValueError("Expected a list of selected publication references")
    required_media = plan.get("required_media", [])
    if not isinstance(required_media, list) or any(
        kind not in ("screenshot", "youtube") for kind in required_media
    ):
        raise ValueError("List required screenshot or YouTube references")
    present = set()
    for item in media:
        kind = _match(r"screenshot|youtube", item["kind"])
        label = _escaped(item["label"], 120)
        present.add(kind)
        url = item.get("url")
        if not url and draft:
            lines.extend(["", f"PLACEHOLDER — {kind} URL pending · {label}"])
            continue
        if item.get("approved") is not True:
            raise ValueError("Include only explicitly approved publication references")
        validated = _match(SCREENSHOT_URL if kind == "screenshot" else YOUTUBE_URL, url)
        if kind == "screenshot" and not urlsplit(validated).path.startswith(f"/{screenshot_repo}/"):
            raise ValueError("Screenshot reference must use the reviewed repository")
        tag = "img" if kind == "screenshot" else "video"
        qualifier = "" if kind == "screenshot" else "=youtube"
        lines.extend(["", label, f"[{tag}{qualifier}]{validated}[/{tag}]"])
    for missing in sorted(set(required_media) - present):
        if not draft:
            raise ValueError("A required publication reference is missing")
        lines.extend(["", f"PLACEHOLDER — required {missing} reference pending"])
    if plan.get("kodi_lab_credit") is True:
        lines.extend(["", "Demonstration captured with [url=https://github.com/kcook98765/kodi-lab]Kodi Lab[/url]."])
    if draft:
        lines[:0] = ["DRAFT — review release details and publication URLs before posting.", ""]
    output = ("\n".join(lines) + "\n").encode()
    _write(destination, output)
    return {"mode": "draft" if draft else "final", "sha256": _sha(output),
            "unresolved": sum(line.startswith("PLACEHOLDER") for line in lines)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for target in ("youtube", "github"):
        mode = actions.add_parser(target)
        for field in ("media", "plan", "output"):
            mode.add_argument(field, type=Path)
    mock = actions.add_parser("mock-youtube")
    for field in ("package", "approval", "receipt"):
        mock.add_argument(field, type=Path)
    git = actions.add_parser("github-commit", help="Create the approved commit locally")
    for field in ("package", "approval", "checkout", "receipt"):
        git.add_argument(field, type=Path)
    git.add_argument("--simulate", action="store_true")
    post = actions.add_parser("forum")
    post.add_argument("stage", choices=("draft", "final"))
    for field in ("addon_xml", "plan", "output"):
        post.add_argument(field, type=Path)
    post.add_argument("--media", type=Path, help="Use a local screenshot manifest for draft captions")
    args = parser.parse_args()
    try:
        if args.action == "forum":
            result = forum(
                args.addon_xml, args.plan, args.output, draft=args.stage == "draft",
                media_path=args.media,
            )
        elif args.action == "github-commit":
            from .github_media import cli

            result = cli(args)
        elif args.action == "mock-youtube":
            result = mock_youtube(args.package, args.approval, args.receipt)
        else:
            result = prepare(args.action, args.media, args.plan, args.output)
    except (KeyError, TypeError, ValueError, OSError, ElementTree.ParseError) as error:
        parser.exit(2, f"Publication preparation failed ({type(error).__name__}). Check the local inputs and destination.\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
