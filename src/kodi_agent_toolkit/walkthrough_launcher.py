"""Run only the assigned walkthrough commands inside the operator's project."""

import argparse
from pathlib import Path
import re
import signal
import sys

from . import cli
from .walkthrough import ACTIONS


def _path(value: str, suffix: str = "", prefix: str = "") -> Path:
    pattern = re.escape(prefix) + r"[A-Za-z0-9][A-Za-z0-9_.-]{0,75}" + re.escape(suffix)
    candidate = Path(value)
    if not re.fullmatch(pattern, value) or candidate.is_symlink():
        raise ValueError("Choose a plain project-local filename")
    return candidate


def _command(arguments: list[str]) -> list[str]:
    parser = argparse.ArgumentParser(prog="kodi-walkthrough")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("environments")
    probe = sub.add_parser("explore")
    probe.add_argument("site")
    probe.add_argument("inputs", nargs="*")
    probe.add_argument("--screenshot")
    probe.add_argument("--launch")
    probe.add_argument("--settle-ms", type=int, default=450)
    take = sub.add_parser("run")
    take.add_argument("manifest")
    take.add_argument("destination")
    take.add_argument("--seconds", type=int)
    queued = sub.add_parser("start")
    queued.add_argument("manifest")
    queued.add_argument("destination")
    queued.add_argument("--seconds", type=int)
    for operation in ("status", "cancel"):
        sub.add_parser(operation).add_argument("id")
    sub.add_parser("recover").add_argument("take")
    review = sub.add_parser("deliver")
    review.add_argument("take")
    args = parser.parse_args(arguments)
    if args.action == "environments":
        return ["environments"]
    if args.action in {"run", "start"}:
        plan = _path(args.manifest, suffix=".json")
        if not plan.is_file() or plan.name == "opencode.json":
            raise ValueError("Save the storyboard as a new project-local JSON file")
        command = [args.action, str(plan), str(_path(args.destination, prefix="take-"))]
        if args.seconds is not None:
            command.extend(["--seconds", str(args.seconds)])
        return command
    if args.action in {"status", "cancel"}:
        return [args.action, args.id]
    if args.action == "recover":
        return ["recover", str(_path(args.take, prefix="take-"))]
    if args.action == "deliver":
        source = _path(args.take, prefix="take-")
        package = source / "review"
        if not package.is_dir() or package.is_symlink() or any(
            not file.is_file() or file.is_symlink()
            for file in (source / "receipt.json", package / "walkthrough.json",
                         package / "clean.mp4", package / "captioned.mp4")
        ):
            raise ValueError("Choose a native take in this project's output directory")
        return ["deliver", str(source)]
    if any(action not in ACTIONS for action in args.inputs):
        raise ValueError("Use fixed native Kodi remote actions")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}", args.site) or (
        args.launch and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", args.launch)
    ):
        raise ValueError("Use an assigned site name and an approved add-on ID")
    command = ["explore", args.site, *args.inputs, "--settle-ms", str(args.settle_ms)]
    if args.screenshot:
        command.extend(["--screenshot", str(_path(args.screenshot, suffix=".png"))])
    if args.launch:
        command.extend(["--launch", args.launch])
    return command


def main() -> int:
    parser = argparse.ArgumentParser(prog="operator-configured walkthrough launcher")
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--supervised", action="store_true")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    settings = parser.parse_args()
    if Path.cwd().resolve() != settings.project.resolve(strict=True):
        parser.error("Open the configured Kodi Walkthrough project first")
    try:
        command = _command(settings.command[1:] if settings.command[:1] == ["--"] else settings.command)
    except ValueError as error:
        parser.error(str(error))
    if command[0] in {"start", "status", "cancel", "recover"} or (
            command[0] == "deliver" and settings.supervised):
        from . import walkthrough_jobs
        import json

        project = settings.project.resolve()
        registry = settings.registry.resolve()
        try:
            action = command[0]
            if action == "start":
                result = walkthrough_jobs.start(project, registry, "capture", Path(command[2]),
                                                 manifest=Path(command[1]),
                                                 seconds=int(command[4]) if len(command) > 3 else None)
            elif action in {"status", "cancel"}:
                result = walkthrough_jobs.status(project, registry, command[1], cancel=action == "cancel")
            else:
                take = Path(command[1])
                if not take.is_dir() or take.is_symlink():
                    raise ValueError("Choose a retained project take")
                result = walkthrough_jobs.start(project, registry, action, take)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        except (OSError, ValueError) as error:
            parser.error(str(error))
    original = signal.getsignal(signal.SIGTERM)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        return cli.main(["walkthrough", *command, "--registry", str(settings.registry)])
    except KeyboardInterrupt:
        print("Walkthrough interrupted. Check the isolated site state before retrying.", file=sys.stderr)
        return 130
    finally:
        signal.signal(signal.SIGTERM, original)


if __name__ == "__main__":
    raise SystemExit(main())
