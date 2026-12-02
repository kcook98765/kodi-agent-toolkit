"""Write an explicitly approved portable walkthrough to the Lab archive."""

from contextlib import contextmanager
from uuid import uuid4
import errno
import json
from hashlib import sha256
import os
from pathlib import Path
import stat

from . import video, walkthrough_bundle

DIRECTORY = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
RESERVE = 256 * 1024**2
PACKAGE_LIMIT = 160 * 1024**2


def _settings(path: Path) -> dict:
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Use the physical site archive configuration from the Kodi Lab installer")
    if os.name != "posix" or not hasattr(os, "O_TMPFILE"):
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
            if ([details.st_dev, details.st_ino] != settings["directories"]["walkthroughs"]
                    or details.st_mode & stat.S_IWOTH):
                raise ValueError("The walkthrough archive directory changed")
            yield output
        finally:
            os.close(output)
    finally:
        os.close(root)


def _admit(directory: int, size: int) -> None:
    fs = os.fstatvfs(directory)
    if fs.f_bavail * fs.f_frsize < RESERVE + size or fs.f_favail == 0:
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


def _publish(take: Path, settings: dict) -> dict:
    manifest = walkthrough_bundle._read(take / walkthrough_bundle.REVIEW, 512 * 1024)
    digest = sha256(manifest).hexdigest()
    filename = f"walkthrough-{digest}.zip"

    @contextmanager
    def stage():
        with _walkthrough_dir(settings) as directory:
            _admit(directory, PACKAGE_LIMIT)
            fd = os.open(".", os.O_TMPFILE | os.O_RDWR, 0o640, dir_fd=directory)
            with os.fdopen(fd, "w+b") as stream:
                os.fchmod(fd, 0o640)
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
                    try:
                        os.link(f"/proc/self/fd/{fd}", filename, dst_dir_fd=checked,
                                follow_symlinks=True)
                    except FileExistsError as error:
                        raise ValueError("A walkthrough export already has this destination") from error
                    try:
                        os.fsync(checked)
                    except OSError as error:
                        raise ValueError("Publication could not be confirmed. Check the archive before retrying") from error

    index = walkthrough_bundle.save(take, Path(filename), require_complete=True, archive_output=stage)
    return {"state": "published", "filename": filename, "native_sha256": index["native_sha256"]}


def publish(take: Path, site: Path) -> dict:
    """Explicit operator publication to the fixed Kodi Lab archive."""
    return _export(take, _settings(site))


def _export(take: Path, settings: dict) -> dict:
    code = "archive_published"
    try:
        return _publish(take, settings)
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


def publish_if_configured(take: Path, registry: Path, result: dict) -> dict:
    """Only a registry explicitly enrolled by the host operator may auto-export."""
    if result.get("state") != "complete":
        return result
    configured = video.read_plan(registry).get("media_archive_site")
    if configured is None:
        return result
    try:
        settings = _settings(Path(configured))
        if "walkthroughs" not in settings["automatic"]:
            return result
        archive = _export(take, settings)
    except (KeyError, TypeError, ValueError, OSError) as error:
        message = str(error) if isinstance(error, ValueError) else "Walkthrough archive unavailable"
        archive = {"state": "failed", "message": message}
    return {**result, "archive": archive}
