"""Hand off verified walkthrough variants to an operator-assigned private review site."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

from . import video
from .managed_media import submit_media
from .walkthrough import SCHEMA, _decode
from .walkthrough_mcp import _write_json
from .walkthrough_run import REGISTRY_SCHEMA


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
    for variant in (clean, captioned):
        if not video.SHA256_PATTERN.fullmatch(assets[variant.name]):
            raise ValueError("The review manifest must contain the verified file digests")
        _decode(variant)
    title = unicodedata.normalize("NFKD", manifest["title"]).encode("ascii", "ignore").decode()
    title = re.sub(r"[^A-Za-z0-9 ._()-]", " ", title).strip(" ._()-")[:60].strip() or "Kodi walkthrough"
    links = {}
    for label, variant in (("original", clean), ("captioned", captioned)):
        links[label] = submit_media(
            variant, review["endpoint"], registry.parent / review["token_file"],
            title=f"{title} - {label}", web_origin=review["web_origin"],
            expected_sha256=assets[variant.name],
        )
    result = {"review": links, "manifest_sha256": digest,
              "capture_receipt_sha256": receipt_digest, "bundle": str(bundle)}
    with TemporaryDirectory(dir=take) as temporary:
        receipt_path = Path(temporary) / "private-review.json"
        _write_json(receipt_path, result)
        receipt_path.replace(take / receipt_path.name)
    return result
