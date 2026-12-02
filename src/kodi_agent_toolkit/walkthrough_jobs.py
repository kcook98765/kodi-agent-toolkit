"""Bounded walkthrough workers supervised by a Linux user service manager."""

from collections.abc import Callable
from hashlib import sha256
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import NamedTemporaryFile
from threading import Event, Thread
from time import time
from uuid import uuid4

from . import video
from .walkthrough import recording_settings
from .walkthrough_pacing import check_holds
from .walkthrough_mcp import defer_stop_signal
from .walkthrough_run import require_capacity, resolved_plan, select

RUN_LIMIT = 1800
POLL_LIMIT = 180
STOP_LIMIT = 150
TERMINAL = {"finished", "failed", "cancelled", "interrupted"}


def _write(path: Path, value: dict) -> None:
    stream = NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            json.dump(value, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _root(project: Path, registry: Path) -> Path:
    return registry.parent / ".walkthrough-jobs" / sha256(str(project).encode()).hexdigest()[:24]


def _job_path(project: Path, registry: Path, identifier: str) -> Path:
    if not video.ID_PATTERN.fullmatch(identifier):
        raise ValueError("Use a walkthrough execution ID")
    result = _root(project, registry) / identifier
    if not result.is_dir() or result.is_symlink():
        raise ValueError("No execution with this ID belongs to the assigned project")
    return result


def _unit(job: Path) -> str:
    return f"kodi-walkthrough-{job.name}.service"


def _system(command: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    uid = os.getuid() if sys.platform == "linux" else -1
    runtime = Path(f"/run/user/{uid}")
    if not (runtime / "bus").is_socket():
        raise ValueError("Walkthrough jobs require an available Linux systemd user manager")
    return subprocess.run([command, "--user", *arguments], text=True, capture_output=True,
                          timeout=12, env={"PATH": "/usr/bin:/bin", "XDG_RUNTIME_DIR": str(runtime)})


def _active(job: Path) -> bool:
    status = _system("systemctl", "show", "--property=ActiveState", "--value", _unit(job))
    state = status.stdout.strip()
    if state not in {"active", "activating", "deactivating", "reloading", "inactive", "failed"}:
        raise ValueError("Cannot read the execution service state")
    return state not in {"inactive", "failed"}


def start(project: Path, registry: Path, operation: str, take: Path,
          *, manifest: Path | None = None, seconds: int | None = None) -> dict:
    if operation not in {"capture", "recover", "deliver"}:
        raise ValueError("Unknown walkthrough job operation")
    if sys.platform != "linux":
        raise ValueError("Walkthrough jobs require a Linux systemd user manager")
    import fcntl

    plan = None
    if operation == "capture":
        if manifest is None or take.exists() or take.is_symlink():
            raise ValueError("Choose an unused take and checked storyboard")
        plan = resolved_plan(manifest, registry)
        check_holds(plan)
        settings = recording_settings(plan, seconds=seconds)
        # Reserve time within the 30-minute worker for preparation and processing.
        if settings["seconds"] > 600:
            raise ValueError("A supervised take has a maximum capture budget of 600 seconds")
        plan["recording_settings"] = settings
        if any("actions" not in step for step in plan["steps"]):
            raise ValueError("Unattended capture needs a fully checked action plan")
        require_capacity(select(registry, plan["environment"]))

    root = _root(project, registry)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (root / ".admission").open("a") as admission:
        fcntl.flock(admission, fcntl.LOCK_EX | fcntl.LOCK_NB)
        latest = root / "latest.json"
        if latest.exists():
            previous = _job_path(project, registry, video.read_plan(latest)["id"])
            state = video.read_plan(previous / "status.json")["state"]
            if state not in TERMINAL and _active(previous):
                raise ValueError("This project already has an execution in progress")
        job = root / uuid4().hex
        job.mkdir(mode=0o700)
        _write(job / "request.json", {"operation": operation, "take": str(take.resolve())})
        if plan is not None:
            _write(job / "plan.json", plan)
        _write(job / "status.json", {"state": "queued", "stage": operation})
        (job / "pulse").touch()
        _write(latest, {"id": job.name})
        result = _system("systemd-run", "--quiet", "--collect", f"--unit={_unit(job)}",
                         f"--property=RuntimeMaxSec={RUN_LIMIT}", f"--property=TimeoutStopSec={STOP_LIMIT}",
                         "--property=KillMode=mixed", "--property=NoNewPrivileges=yes",
                         f"--working-directory={project}", "--", "/usr/bin/env", "-i",
                         "PATH=/usr/bin:/bin", "LC_ALL=C.UTF-8", sys.executable, "-I", "-m",
                         "kodi_agent_toolkit.walkthrough_jobs", str(job), str(registry))
        if result.returncode:
            _write(job / "status.json", {"state": "failed", "stage": operation,
                                         "error": "The user service manager declined the execution"})
            raise ValueError("The user service manager declined the walkthrough execution")
    return {"id": job.name, "state": "queued", "operation": operation, "poll_within_seconds": POLL_LIMIT}


def status(project: Path, registry: Path, identifier: str, *, cancel: bool = False) -> dict:
    job = _job_path(project, registry, identifier)
    receipt = video.read_plan(job / "status.json")
    if receipt["state"] in TERMINAL:
        return {"id": identifier, **receipt}
    if not _active(job):
        receipt = video.read_plan(job / "status.json")
        if receipt["state"] not in TERMINAL:
            receipt = {**receipt, "state": "interrupted", "error": "Execution stopped without a final result"}
            _write(job / "status.json", receipt)
        return {"id": identifier, **receipt}
    if cancel:
        result = _system("systemctl", "stop", "--no-block", _unit(job))
        if result.returncode:
            raise ValueError("Cancellation was rejected by the user service manager")
        return {"id": identifier, **receipt, "cancellation_requested": True}
    (job / "pulse").touch()
    return {"id": identifier, **receipt}


def _execute(job: Path, registry: Path, request: dict, stage: Callable[[str], None]) -> dict:
    from .walkthrough_run import recover, run

    take = Path(request["take"])
    if request["operation"] == "capture":
        return run(job / "plan.json", registry, take, None, None, stage=stage)
    if request["operation"] == "recover":
        stage("processing")
        from .walkthrough_archive import publish_if_configured

        from .walkthrough_bundle import REVIEW

        already_complete = (take / REVIEW).is_file()
        result = recover(take, registry)
        return result if already_complete else publish_if_configured(take, registry, result)
    from .walkthrough_delivery import deliver

    stage("delivering")
    return deliver(take, registry)


def worker(job: Path, registry: Path) -> int:
    request = video.read_plan(job / "request.json")
    done = Event()
    current = request["operation"]
    stopping = False

    def stop(*_args) -> None:
        nonlocal stopping
        if not stopping:
            stopping = True
            raise KeyboardInterrupt

    def watchdog() -> None:
        while not done.wait(2):
            if time() - (job / "pulse").stat().st_mtime >= POLL_LIMIT:
                os.kill(os.getpid(), signal.SIGTERM)
                return

    def stage(name: str) -> None:
        nonlocal current
        current = name
        _write(job / "status.json", {"state": "running", "stage": name})

    original = signal.signal(signal.SIGTERM, stop)
    thread = Thread(target=watchdog, daemon=True)
    with defer_stop_signal():
        thread.start()
    try:
        stage(current)
        result = _execute(job, registry, request, stage)
    except KeyboardInterrupt:
        _write(job / "status.json", {"state": "cancelled", "stage": current,
                                     "error": "Execution stopped by cancellation or its supervisor"})
        return 130
    except Exception as error:
        _write(job / "status.json", {"state": "failed", "stage": current, "error": str(error)[:500]})
        return 2
    finally:
        done.set()
        signal.signal(signal.SIGTERM, original)
    _write(job / "status.json", {"state": "finished", "stage": current, "result": result})
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job", type=Path)
    parser.add_argument("registry", type=Path)
    args = parser.parse_args()
    raise SystemExit(worker(args.job, args.registry))
