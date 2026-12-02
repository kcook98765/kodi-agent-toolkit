"""Hand off verified walkthrough variants to an operator-assigned private review site."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unicodedata

from . import video
from .managed_media import submit_media
from .media_production import _extract, _hash
from .walkthrough import EVIDENCE_BYTES, SCHEMA, _decode, capture_binding
from .walkthrough_mcp import ManagedGui, _write_json
from .walkthrough_run import REGISTRY_SCHEMA, select, slot_lock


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


def _previous_original(take: Path, identity: dict, digest: str) -> dict | None:
    saved = take / ".previous-original-review.json"
    if not saved.is_file():
        return None
    previous = video.read_plan(saved)
    if any(previous.get(key) != identity[key] for key in ("capture_receipt_sha256", "destination", "web_origin")):
        return None
    link = previous.get("review", {}).get("original", {})
    identifier = link.get("id", "")
    origin = identity["web_origin"] or identity["destination"].removesuffix("/mcp")
    if (isinstance(identifier, str) and video.ID_PATTERN.fullmatch(identifier)
            and link.get("sha256") == digest
            and link.get("review_url") == f"{origin.rstrip('/')}/media-review/{identifier}"):
        return link
    return None


def deliver(take: Path, registry: Path) -> dict:
    config = video.read_plan(registry)
    review = config.get("private_review")
    if config.get("schema") != REGISTRY_SCHEMA or not isinstance(review, dict):
        raise ValueError("The operator has not assigned a private Media Review destination")
    bundle = take / "review"
    manifest_path = bundle / "walkthrough.json"
    manifest, digest = video.read_plan_with_digest(manifest_path, limit=EVIDENCE_BYTES)
    if manifest["verification"].get("presentation") == "failed":
        raise ValueError("This take failed instructional presentation review. Check presentation.json before delivery")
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
    identity = {"manifest_sha256": digest, "capture_receipt_sha256": receipt_digest,
                "destination": review["endpoint"], "web_origin": review.get("web_origin")}
    with slot_lock(take / ".delivery"):
        final = take / "private-review.json"
        if final.is_file():
            existing = video.read_plan(final)
            if (existing.get("manifest_sha256") != digest
                    or existing.get("capture_receipt_sha256") != receipt_digest):
                raise ValueError("Existing delivery belongs to a different take")
            if "destination" not in existing:
                # Older verified receipts have URLs and digests, with no endpoint field.
                origin = review.get("web_origin") or review["endpoint"].removesuffix("/mcp")
                old = existing.get("review", {})
                for label, name in (("original", "clean.mp4"), ("captioned", "captioned.mp4")):
                    link = old.get(label, {})
                    if (link.get("sha256") != assets[name] or not isinstance(link.get("id"), str)
                            or link.get("review_url") != origin.rstrip("/") + "/media-review/" + link["id"]):
                        raise ValueError("Existing delivery belongs to a different destination or asset")
            elif any(existing.get(key) != value for key, value in identity.items()):
                raise ValueError("Existing delivery belongs to a different destination")
            return existing

        _verify_issuer(manifest, receipt, registry)
        variants = {"original": clean, "captioned": captioned}
        seeks = {label: _verify_copy(copy, assets[copy.name]) for label, copy in variants.items()}
        title = unicodedata.normalize("NFKD", manifest["title"]).encode("ascii", "ignore").decode()
        title = re.sub(r"[^A-Za-z0-9 ._()-]", " ", title).strip(" ._()-")[:60].strip() or "Kodi walkthrough"
        links = {}
        for label, variant in variants.items():
            hashed = assets[variant.name]
            progress = take / f".delivery-{label}.json"
            pending = take / f".delivery-{label}-pending.json"
            case = {**identity, "sha256": hashed}
            if progress.is_file():
                entry = video.read_plan(progress)
                if entry["identity"] != case:
                    raise ValueError("A previous upload belongs to a different take or destination")
                links[label] = entry["link"]
                continue
            if pending.exists():
                raise ValueError("An upload outcome is unknown. Ask the review operator to reconcile it before retrying")
            if label == "original" and (original := _previous_original(take, identity, hashed)) is not None:
                links[label] = original
                _write_json(progress, {"identity": case, "link": original})
                continue
            _write_json(pending, case)
            links[label] = submit_media(
                variant, review["endpoint"], registry.parent / review["token_file"],
                title=f"{title} - {label}", web_origin=review["web_origin"],
                expected_sha256=hashed,
            )
            _write_json(progress, {"identity": case, "link": links[label]})
        result = {**identity, "review": links, "bundle": str(bundle),
                  "verification": {"full_decode": "passed", "seek_ms": seeks}}
        _write_json(final, result)
        return result
