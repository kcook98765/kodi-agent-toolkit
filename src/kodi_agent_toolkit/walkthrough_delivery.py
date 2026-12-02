"""Hand off verified walkthrough variants to an operator-assigned private review site."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

from . import video
from .managed_media import submit_media
from .media_production import _extract, _hash
from .walkthrough import SCHEMA, _decode, capture_binding
from .walkthrough_mcp import ManagedGui, _write_json
from .walkthrough_run import REGISTRY_SCHEMA, select


def _verify_copy(source: Path, digest: str) -> list[int]:
    if not video.SHA256_PATTERN.fullmatch(digest) or _hash(source) != digest:
        raise ValueError("The review copy does not match its manifest digest")
    duration = video.verify(source)["duration"]
    _decode(source)
    positions = [round(duration * fraction) for fraction in (200, 500, 800)]
    with TemporaryDirectory() as temporary:
        for index, position in enumerate(positions):
            _extract(source, position, Path(temporary) / f"seek-{index}.png")
    return positions


def _verify_issuer(manifest: dict, receipt: dict, registry: Path) -> None:
    """Reject local receipts without a matching finalized Lab recording."""
    binding = capture_binding(receipt, manifest, "ready")
    target = select(registry, manifest["environment"])
    gui = ManagedGui(target["endpoint"], registry.parent / target["token_file"], binding["generation"])
    try:
        gui.connect()
        live = gui.recording_status(binding["recording"])
        if capture_binding(live, manifest, "ready") != binding or any(
            live.get(key) != receipt.get(key)
            for key in ("sha256", "bytes", "duration_seconds", "width", "height", "fps")
        ):
            raise ValueError("The take receipt differs from the issuing Lab recording")
    finally:
        gui.connection.close()


def deliver(take: Path, registry: Path) -> dict:
    config = video.read_plan(registry)
    review = config.get("private_review")
    if config.get("schema") != REGISTRY_SCHEMA or not isinstance(review, dict):
        raise ValueError("The operator has not assigned a private Media Review destination")
    bundle = take / "review"
    manifest_path = bundle / "walkthrough.json"
    manifest, digest = video.read_plan_with_digest(manifest_path)
    receipt, receipt_digest = video.read_plan_with_digest(take / "receipt.json")
    if (manifest.get("schema") != SCHEMA
            or manifest["recording"]["sha256"] != receipt["sha256"]
            or manifest["recording"]["receipt_sha256"] != receipt_digest
            or manifest["verification"]["full_decode"] != "passed"
            or manifest["verification"]["checkpoint_alignment"] != "passed"):
        raise ValueError("Choose a checked native walkthrough with its finalized capture receipt")
    clean, captioned = (bundle / name for name in ("clean.mp4", "captioned.mp4"))
    assets = {item["file"]: item["sha256"] for item in manifest["assets"]}
    if assets[clean.name] != receipt["sha256"]:
        raise ValueError("The clean copy differs from the original recording")
    _verify_issuer(manifest, receipt, registry)
    variants = {"original": clean, "captioned": captioned}
    seeks = {label: _verify_copy(copy, assets[copy.name]) for label, copy in variants.items()}
    title = unicodedata.normalize("NFKD", manifest["title"]).encode("ascii", "ignore").decode()
    title = re.sub(r"[^A-Za-z0-9 ._()-]", " ", title).strip(" ._()-")[:60].strip() or "Kodi walkthrough"
    links = {}
    for label, variant in variants.items():
        links[label] = submit_media(
            variant, review["endpoint"], registry.parent / review["token_file"],
            title=f"{title} - {label}", web_origin=review["web_origin"],
            expected_sha256=assets[variant.name],
        )
    result = {"review": links, "manifest_sha256": digest,
              "capture_receipt_sha256": receipt_digest, "bundle": str(bundle),
              "verification": {"full_decode": "passed", "seek_ms": seeks}}
    with TemporaryDirectory(dir=take) as temporary:
        receipt_path = Path(temporary) / "private-review.json"
        _write_json(receipt_path, result)
        receipt_path.replace(take / receipt_path.name)
    return result
