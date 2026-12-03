"""Write an explicitly approved portable walkthrough to the Lab archive."""

from contextlib import contextmanager
from uuid import uuid4
import errno
import json
from hashlib import sha256
import os
from pathlib import Path
import stat
from zipfile import ZipFile

from . import video, walkthrough_bundle

DIRECTORY = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
RESERVE = 256 * 1024**2
PACKAGE_LIMIT = 160 * 1024**2
APPROVALS = Path("/etc/kodi-lab/walkthrough-archive-approvals")
APPROVAL_UID = 0


def _settings(path: Path) -> dict:
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Use the physical site archive configuration from the Kodi Lab installer")
    if os.name != "posix":
        raise ValueError("The walkthrough archive requires the supported Linux host")
    try:
        overlay, configuration_digest = video.read_plan_with_digest(path, limit=16 * 1024)
        web = overlay["services"]["web"]
        settings = json.loads(web["environment"]["KODI_LAB_MEDIA_ARCHIVE"])
        source = web["volumes"][0]["source"]
        if source != settings["host_path"] or not Path(source).is_absolute():
            raise ValueError
        status_path = path.parent / "archive-status"
        if status_path.is_relative_to(Path(source)):
            raise ValueError
        settings["status_path"] = status_path
        settings["configuration"] = (path, configuration_digest)
        return settings
    except (KeyError, TypeError, ValueError, IndexError) as error:
        raise ValueError("Invalid Kodi Lab archive configuration") from error


@contextmanager
def _walkthrough_dir(settings: dict):
    configured = Path(settings["host_path"])
    if configured.resolve(strict=True) != configured:
        raise ValueError("The Kodi Lab archive path changed")
    root = os.open(configured, DIRECTORY)
    try:
        details = os.fstat(root)
        if [details.st_dev, details.st_ino] != settings["root"]:
            raise ValueError("The Kodi Lab archive identity changed")
        output = os.open("walkthroughs", DIRECTORY, dir_fd=root)
        try:
            details = os.fstat(output)
            if [details.st_dev, details.st_ino] != settings["directories"]["walkthroughs"]:
                raise ValueError("The walkthrough archive directory changed")
            yield output
        finally:
            os.close(output)
    finally:
        os.close(root)


def _admit(directory: int, size: int) -> None:
    fs = os.fstatvfs(directory)
    if fs.f_flag & os.ST_RDONLY:
        raise OSError(errno.EROFS, "The walkthrough archive is read-only")
    if (fs.f_bavail * fs.f_frsize < RESERVE + size
            or (fs.f_files > 0 and fs.f_favail == 0)):
        raise ValueError("Insufficient free space in the walkthrough archive")


def _record_status(settings: dict, code: str) -> None:
    directory = settings["status_path"]
    if "status" not in settings or directory.resolve(strict=True) != directory:
        return
    fd = os.open(directory, DIRECTORY)
    try:
        info = os.fstat(fd)
        if [info.st_dev, info.st_ino] != settings["status"]:
            return
        stage = ".stage-" + uuid4().hex
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(stage, flags, 0o644, dir_fd=fd), "wb") as output:
            try:
                os.fchmod(output.fileno(), 0o644)
                output.write(code.encode("ascii") + b"\n")
                output.flush()
                os.fsync(output.fileno())
                os.replace(stage, "walkthrough.txt", src_dir_fd=fd, dst_dir_fd=fd)
                os.fsync(fd)
            finally:
                try:
                    os.unlink(stage, dir_fd=fd)
                except FileNotFoundError:
                    pass
    finally:
        os.close(fd)


def _identity(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _approval_file(take: Path, registry: Path, settings: dict) -> Path:
    configuration, digest = settings["configuration"]
    identity = _identity([str(registry.resolve(strict=True)), str(configuration), digest,
                          str(take.resolve(strict=True))])
    return APPROVALS / f"{identity}.sha256"


def _approval_digest(path: Path) -> str | None:
    if APPROVALS.resolve() != APPROVALS:
        raise ValueError("Use the physical owner-controlled walkthrough approval directory")
    try:
        directory = os.open(APPROVALS, DIRECTORY)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(directory)
        parent = APPROVALS.parent.stat()
        if any(entry.st_uid != APPROVAL_UID or entry.st_mode & 0o022 for entry in (parent, info)):
            raise ValueError("Walkthrough approval directory must be owned and writable only by the administrator")
        try:
            file = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return None
        with os.fdopen(file, "rb") as source:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != APPROVAL_UID or info.st_mode & 0o022:
                raise ValueError("Walkthrough approval must be a regular administrator-controlled file")
            raw = source.read(66)
            if len(raw) == 65 and raw.endswith(b"\n"):
                digest = raw[:-1].decode("ascii", errors="replace")
                if video.SHA256_PATTERN.fullmatch(digest):
                    return digest
            raise ValueError("Walkthrough approval must contain one package SHA-256")
    finally:
        os.close(directory)


def _automatic_settings(registry: Path) -> dict | None:
    configured = video.read_plan(registry).get("media_archive_site")
    if configured is not None:
        settings = _settings(Path(configured))
        if "walkthroughs" in settings["automatic"]:
            return settings
    return None


def approval_identity(take: Path, registry: Path) -> dict:
    """Identify a complete verified package without granting approval or writing an archive."""
    settings = _automatic_settings(registry)
    if settings is None:
        raise ValueError("Automatic walkthrough archive export is disabled for this registry")
    approval = _approval_file(take, registry, settings)
    index = walkthrough_bundle.save(take, None, require_complete=True)
    return {"approval_file": str(approval), "package_sha256": _identity(index)}


def _publish(take: Path, settings: dict, approval: Path | None) -> dict:
    manifest = walkthrough_bundle._read(take / walkthrough_bundle.REVIEW, 512 * 1024)
    digest = sha256(manifest).hexdigest()
    filename = f"walkthrough-{digest}.zip"

    @contextmanager
    def stage():
        with _walkthrough_dir(settings) as directory:
            _admit(directory, PACKAGE_LIMIT)
            pending = f".kodi-lab-export-{uuid4().hex}.part"
            flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            fd = os.open(pending, flags, 0o666, dir_fd=directory)
            written = os.fstat(fd)
            try:
                with os.fdopen(fd, "w+b") as stream:
                    yield stream, None
                    if sha256(walkthrough_bundle._read(take / walkthrough_bundle.REVIEW, 512 * 1024)).hexdigest() != digest:
                        raise ValueError("The walkthrough changed during archive export")
                    stream.flush()
                    if not 0 < os.fstat(fd).st_size <= PACKAGE_LIMIT:
                        raise ValueError("The complete walkthrough exceeds the archive file limit")
                    os.fsync(fd)
                    configuration, configured_digest = settings["configuration"]
                    _, current_digest = video.read_plan_with_digest(configuration, limit=16 * 1024)
                    if current_digest != configured_digest:
                        raise ValueError("The archive configuration changed during export")
                    with _walkthrough_dir(settings) as checked:
                        _admit(checked, 0)
                        if approval is not None:
                            with ZipFile(stream) as bundle:
                                content = _identity(json.loads(bundle.read("bundle.json")))
                            if _approval_digest(approval) != content:
                                raise ValueError("Owner approval does not match the verified walkthrough package")
                        if not os.path.samestat(
                            os.stat(pending, dir_fd=checked, follow_symlinks=False), written
                        ):
                            raise ValueError("The walkthrough archive staging entry changed")
                        try:
                            os.link(pending, filename, src_dir_fd=checked, dst_dir_fd=checked,
                                    follow_symlinks=False)
                        except FileExistsError as error:
                            raise ValueError("A walkthrough export already has this destination") from error
                        try:
                            published = os.stat(filename, dir_fd=checked, follow_symlinks=False)
                            if not os.path.samestat(published, written):
                                raise OSError("The published entry changed")
                            os.fsync(checked)
                        except OSError as error:
                            raise ValueError("Publication could not be confirmed. Check the archive before retrying") from error
            finally:
                # Close before removing this attempt's staging entry on NFS.
                try:
                    info = os.stat(pending, dir_fd=directory, follow_symlinks=False)
                    if os.path.samestat(info, written):
                        os.unlink(pending, dir_fd=directory)
                except OSError:
                    pass


    index = walkthrough_bundle.save(take, Path(filename), require_complete=True, archive_output=stage)
    return {"state": "published", "filename": filename, "native_sha256": index["native_sha256"]}


def publish(take: Path, site: Path) -> dict:
    """Explicit operator publication to the fixed Kodi Lab archive."""
    return _export(take, _settings(site))


def _export(take: Path, settings: dict, approval: Path | None = None) -> dict:
    code = "archive_published"
    try:
        return _publish(take, settings, approval)
    except OSError as error:
        code = "archive_disk_headroom" if error.errno in {errno.ENOSPC, errno.EDQUOT} else "archive_unavailable"
        raise
    except ValueError as error:
        code = {
            "Insufficient free space in the walkthrough archive": "archive_disk_headroom",
            "A walkthrough export already has this destination": "archive_destination_exists",
            "Publication could not be confirmed. Check the archive before retrying": "archive_publication_unconfirmed",
        }.get(str(error), "archive_walkthrough_failed")
        raise
    finally:
        try:
            _record_status(settings, code)
        except OSError:
            pass


def _publish_approved(take: Path, registry: Path) -> dict | None:
    settings = _automatic_settings(registry)
    if settings is None:
        return None
    approval = _approval_file(take, registry, settings)
    if _approval_digest(approval) is None:
        return {"state": "approval_required"}
    return _export(take, settings, approval)


def retry(take: Path, registry: Path) -> dict:
    """Submit a retained complete take to the same package approval check."""
    archive = _publish_approved(take, registry)
    if archive is None:
        raise ValueError("Automatic walkthrough archive export is disabled for this registry")
    if archive["state"] == "approval_required":
        raise ValueError("Owner approval is required for this walkthrough package")
    return archive


def publish_if_configured(take: Path, registry: Path, result: dict) -> dict:
    """Auto-export only an individually approved complete package from an enrolled registry."""
    if result.get("state") != "complete":
        return result
    try:
        archive = _publish_approved(take, registry)
    except (KeyError, TypeError, ValueError, OSError) as error:
        message = str(error) if isinstance(error, ValueError) else "Walkthrough archive unavailable"
        archive = {"state": "failed", "message": message}
    return {**result, "archive": archive} if archive is not None else result
