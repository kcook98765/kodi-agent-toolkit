"""Small portable command-line surface; no agent or Kodi runtime dependency."""
import argparse
import json
from pathlib import Path
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kodi-toolkit")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("stub-lanes", help="Report the active interpreter and four Kodi stub lanes without installing anything")
    readiness = sub.add_parser("opencode-readiness", help="Check a local OpenCode role and shared Toolkit skills")
    readiness.add_argument("--server", default="http://127.0.0.1:4096")
    readiness.add_argument("--project", required=True, type=Path)
    readiness.add_argument("--skills-root", required=True, type=Path)
    readiness.add_argument("--role", required=True)
    readiness.add_argument("--skill", required=True, action="append")
    readiness.add_argument("--managed-connection")
    readiness.add_argument("--managed-tool", default=[], action="append")
    readiness.add_argument("--mcp-catalog", type=Path)
    admission = sub.add_parser("managed-package-import", help="Admit a local ZIP through authenticated Kodi Lab transfer")
    admission.add_argument("package", type=Path)
    admission.add_argument("--url", required=True, help="Authorized Kodi Lab MCP endpoint")
    admission.add_argument("--token-file", type=Path, required=True, help="Private Trusted Managed Lab bearer token file")
    media_submit = sub.add_parser(
        "managed-media-submit", help="Send one selected copy to private Kodi Lab Media Review"
    )
    media_submit.add_argument("file", type=Path)
    media_submit.add_argument("--url", required=True, help="Authorized Kodi Lab MCP endpoint")
    media_submit.add_argument("--token-file", required=True, type=Path)
    media_submit.add_argument("--name", help="Readable review name")
    media_submit.add_argument("--web-origin", help="Owner Web origin when different from MCP")
    screenshot = sub.add_parser("screenshot-export", help="Import a local screenshot asset; optionally update addon.xml (Linux/WSL)")
    screenshot.add_argument("addon", type=Path, help="Explicit add-on source directory containing addon.xml")
    screenshot.add_argument("destination", help="Relative image path, e.g. resources/screenshots/screenshot-01.png")
    image_source = screenshot.add_mutually_exclusive_group(required=True)
    image_source.add_argument("--input", type=Path, help="Existing local PNG/JPEG file")
    image_source.add_argument("--opencode-export", type=Path, help="Private OpenCode 1.19.3 session export JSON")
    screenshot.add_argument("--call-id", help="Exact completed screenshot_capture or managed_screen call ID")
    screenshot.add_argument("--update-manifest", action="store_true", help="Explicitly add the screenshot declaration to existing metadata")
    screenshot_package = sub.add_parser(
        "screenshot-package", help="Prepare a private review package from local PNG/JPEG screenshots"
    )
    screenshot_package.add_argument("plan", type=Path)
    screenshot_package.add_argument("destination", type=Path, help="New private output directory")
    video = sub.add_parser("video", help="Verify and compose local Kodi video, or retrieve a Lab recording")
    actions = video.add_subparsers(dest="action", required=True)
    download = actions.add_parser("download", help="Retrieve a finalized Kodi Lab recording")
    download.add_argument("recording")
    download.add_argument("destination", type=Path)
    download.add_argument("--sha256", required=True)
    download.add_argument("--url", required=True, help="Authorized Kodi Lab MCP endpoint")
    download.add_argument("--token-file", type=Path, required=True)
    inspect = actions.add_parser("verify", help="Inspect a local silent H.264 MP4")
    inspect.add_argument("video", type=Path)
    comment = actions.add_parser("comment", help="Append explicitly supplied progress text")
    comment.add_argument("sidecar", type=Path)
    comment.add_argument("text")
    timing = comment.add_mutually_exclusive_group(required=True)
    timing.add_argument("--at-ms", type=int)
    timing.add_argument("--started-at", help="UTC started_at returned by Kodi Lab")
    render = actions.add_parser("compose", help="Compose ordered original segments")
    render.add_argument("manifest", type=Path)
    render.add_argument("destination", type=Path)
    render.add_argument("--captions", action="store_true")
    produce = actions.add_parser("produce", help="Render a private media package")
    produce.add_argument("manifest", type=Path, help="Local composition plan with receipts for Lab exports")
    produce.add_argument("destination", type=Path, help="New private output directory")
    walkthrough = sub.add_parser("walkthrough", help="Check and render a native Kodi walkthrough")
    walk = walkthrough.add_subparsers(dest="walk_action", required=True)
    walk_install = walk.add_parser("install", help="Create a dedicated operator-bound OpenCode project")
    walk_install.add_argument("project", type=Path)
    walk_install.add_argument("--registry", required=True, type=Path)
    walk_install.add_argument("--source", required=True, type=Path, help="Matching released Toolkit checkout")
    walk_install.add_argument("--replace", action="store_true", help="Replace an idle dedicated project's installation")
    archive = walk.add_parser("archive", help="Export a complete package to the operator-configured Lab archive")
    archive.add_argument("take", type=Path)
    archive.add_argument("--site", required=True, type=Path, help="Kodi Lab site archive configuration")
    identify = walk.add_parser("archive-identity", help="Verify a completed package and show its owner approval identity")
    retry_archive = walk.add_parser("archive-retry", help="Retry archive publication with existing package approval")
    for action in (identify, retry_archive):
        action.add_argument("take", type=Path)
        action.add_argument("--registry", required=True, type=Path, help="Operator-controlled walkthrough registry")
    bundle = walk.add_parser("bundle", help="Save, load or revise a reusable walkthrough")
    bundle_actions = bundle.add_subparsers(dest="bundle_action", required=True)
    bundle_save = bundle_actions.add_parser("save", help="Archive a private take or storyboard")
    bundle_load = bundle_actions.add_parser("load", help="Validate and load an archive into a new directory")
    bundle_edit = bundle_actions.add_parser("reprocess", help="Render a revision from the original recorded timeline")
    for action in (bundle_save, bundle_load, bundle_edit):
        action.add_argument("source", type=Path)
        action.add_argument("destination", type=Path)
    for action in (bundle_save, bundle_load):
        action.add_argument("--require-complete", action="store_true",
                            help="Require the self-contained portable media archive contract")
    bundle_save.add_argument("--include-video", action="store_true", help="Include the native and derived media")
    bundle_save.add_argument("--original", type=Path, help="Native source matching the retained receipt")
    bundle_save.add_argument("--request-file", type=Path, help="Full original request as private UTF-8 text")
    bundle_save.add_argument("--previous", type=Path, help="Storyboard from the previous archived revision")
    bundle_edit.add_argument("--storyboard", required=True, type=Path)
    bundle_edit.add_argument("--original", type=Path, help="Native source required for a metadata-only archive")
    bundle_edit.add_argument("--overlay", action="store_true")
    check = walk.add_parser("validate", help="Validate the storyboard and environment manifest")
    check.add_argument("manifest", type=Path)
    checkpoint = walk.add_parser("checkpoint", help="Timestamp a verified GUI observation")
    checkpoint.add_argument("manifest", type=Path)
    checkpoint.add_argument("receipt", type=Path, help="Recording status containing its first-frame timestamp")
    checkpoint.add_argument("events", type=Path)
    checkpoint.add_argument("step")
    checkpoint.add_argument("--window")
    checkpoint.add_argument("--focus")
    checkpoint.add_argument("--skin")
    verify_walk = walk.add_parser("verify-environment", help="Check native versions and sample pack on the owned Lab")
    verify_walk.add_argument("manifest", type=Path)
    verify_walk.add_argument("--url", required=True)
    verify_walk.add_argument("--token-file", type=Path, required=True)
    replay_walk = walk.add_parser("replay", help="Drive checked directions on an already owned isolated Lab")
    replay_walk.add_argument("manifest", type=Path)
    replay_walk.add_argument("--url", required=True)
    replay_walk.add_argument("--token-file", type=Path, required=True)
    replay_walk.add_argument("--receipt", type=Path)
    replay_walk.add_argument("--events", type=Path)
    capture_walk = walk.add_parser("capture", help="Record, replay and render one validated native take")
    capture_walk.add_argument("manifest", type=Path)
    capture_walk.add_argument("destination", type=Path)
    capture_walk.add_argument("--url", required=True)
    capture_walk.add_argument("--token-file", type=Path, required=True)
    capture_walk.add_argument("--preset", required=True, choices=["demonstration", "hd-demonstration"])
    capture_walk.add_argument("--seconds", required=True, type=int)
    environment_list = walk.add_parser("environments", help="List identities of approved isolated walkthrough slots")
    environment_list.add_argument("--registry", required=True, type=Path)
    explore_walk = walk.add_parser("explore", help="Inspect a native Kodi baseline with bounded GUI inputs")
    explore_walk.add_argument("site")
    explore_walk.add_argument("inputs", nargs="*", help="Fixed navigation actions to observe in order")
    explore_walk.add_argument("--registry", required=True, type=Path)
    explore_walk.add_argument("--screenshot", type=Path, help="Unused file for native GUI evidence")
    explore_walk.add_argument("--launch", help="Open an enabled add-on before observations")
    explore_walk.add_argument("--settle-ms", type=int, default=450,
                              help="Time between test inputs and observations for slower dialogs")
    run_walk = walk.add_parser("run", help="Prepare an approved isolated slot, capture and stop")
    run_walk.add_argument("manifest", type=Path)
    run_walk.add_argument("destination", type=Path)
    run_walk.add_argument("--registry", required=True, type=Path)
    run_walk.add_argument("--preset", choices=["demonstration", "hd-demonstration"])
    run_walk.add_argument("--seconds", type=int)
    deliver_walk = walk.add_parser("deliver", help="Send checked walkthrough variants to the assigned private site")
    deliver_walk.add_argument("take", type=Path)
    deliver_walk.add_argument("--registry", required=True, type=Path)
    render_walk = walk.add_parser("render", help="Build a private review bundle")
    for parameter in ("manifest", "events", "receipt", "original", "destination"):
        render_walk.add_argument(parameter, type=Path)
    render_walk.add_argument("--overlay", action="store_true")
    presentation = walk.add_parser("assess-presentation", help="Audit recorded GUI pacing and subtitle alignment")
    for parameter in ("manifest", "events", "receipt", "original", "srt"):
        presentation.add_argument(parameter, type=Path)
    discovery = sub.add_parser("discover")
    discovery.add_argument("directory", type=Path, nargs="?", default=Path("."))
    val = sub.add_parser("validate")
    val.add_argument("addon", type=Path)
    val.add_argument("--branch", choices=["matrix", "nexus", "omega", "piers"], default="nexus")
    val.add_argument("--cache", type=Path, default=Path(__file__).resolve().parents[2] / ".local/index-cache")
    context = sub.add_parser("review-context")
    context.add_argument("addon", type=Path)
    review = sub.add_parser("review-validate")
    review.add_argument("addon", type=Path)
    review.add_argument("report", type=Path)
    compose = sub.add_parser("review-compose")
    compose.add_argument("addon", type=Path)
    compose.add_argument("report", type=Path)
    compose.add_argument("--branch", choices=["matrix","nexus","omega","piers"], default="nexus")
    compose.add_argument("--cache", type=Path, default=Path(__file__).resolve().parents[2] / ".local/index-cache")
    final = sub.add_parser('report-build', help='Build status from trusted recorded results; never model prose')
    final.add_argument('addon', type=Path)
    final.add_argument('--validation', type=Path)
    final.add_argument('--review', type=Path)
    final.add_argument('--execution', type=Path)
    final.add_argument('--before', type=Path)
    final.add_argument('--markdown', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.command == "opencode-readiness":
            from .opencode_readiness import inspect
            if args.managed_tool and not (args.managed_connection and args.mcp_catalog):
                parser.error("--managed-tool requires --managed-connection and --mcp-catalog")
            result = inspect(args.server, args.project, args.skills_root, args.role, args.skill,
                             args.managed_connection, args.managed_tool, args.mcp_catalog)
            print(json.dumps(result, indent=2))
            return 0 if result["passed"] else 1
        if args.command == "video":
            from . import video as recordings
            if args.action == "download":
                result = recordings.download(args.url, args.token_file, args.recording,
                                             args.sha256, args.destination)
            elif args.action == "verify":
                result = recordings.verify(args.video)
            elif args.action == "comment":
                result = recordings.comment(args.sidecar, args.text, ms=args.at_ms,
                                            started_at=args.started_at)
            elif args.action == "produce":
                from .media_production import produce
                result = produce(args.manifest, args.destination)
            else:
                result = recordings.compose(args.manifest, args.destination,
                                            captions=args.captions)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == "walkthrough":
            from . import walkthrough as walks
            from .video import read_plan

            if args.walk_action == "install":
                from .walkthrough_install import install
                result = install(args.project, args.registry, args.source, replace=args.replace)
            elif args.walk_action == "archive":
                from .walkthrough_archive import publish
                result = publish(args.take, args.site)
            elif args.walk_action in {"archive-identity", "archive-retry"}:
                from .walkthrough_archive import approval_identity, retry
                action = approval_identity if args.walk_action == "archive-identity" else retry
                result = action(args.take, args.registry)
            elif args.walk_action == "bundle":
                from . import walkthrough_bundle as bundle
                if args.bundle_action == "save":
                    result = bundle.save(args.source, args.destination, include_video=args.include_video,
                                         original=args.original, request=args.request_file, previous=args.previous,
                                         require_complete=args.require_complete)
                elif args.bundle_action == "load":
                    result = bundle.load(args.source, args.destination, require_complete=args.require_complete)
                else:
                    result = bundle.reprocess(args.source, args.storyboard, args.destination,
                                              original=args.original, overlay=args.overlay)
            elif args.walk_action == "validate":
                result = walks.validate(read_plan(args.manifest))
            elif args.walk_action == "checkpoint":
                observed = {key: getattr(args, key) for key in ("window", "focus", "skin")
                            if getattr(args, key) is not None}
                result = walks.append_checkpoint(args.events, args.receipt, args.manifest,
                                                 args.step, observed)
            elif args.walk_action == "verify-environment":
                from .walkthrough_mcp import verify_environment
                result = verify_environment(args.manifest, args.url, args.token_file)
            elif args.walk_action == "replay":
                from .walkthrough_mcp import replay_mcp
                result = replay_mcp(args.manifest, args.url, args.token_file,
                                    receipt=args.receipt, events=args.events)
            elif args.walk_action == "capture":
                from .walkthrough_mcp import capture_replay
                result = capture_replay(args.manifest, args.url, args.token_file, args.destination,
                                        args.preset, args.seconds)
            elif args.walk_action == "environments":
                from .walkthrough_run import environments
                result = environments(args.registry)
            elif args.walk_action == "explore":
                from .walkthrough_run import explore
                result = explore(args.registry, args.site, args.inputs, args.screenshot,
                                 args.launch, args.settle_ms)
            elif args.walk_action == "run":
                from .walkthrough_run import run
                result = run(args.manifest, args.registry, args.destination, args.preset, args.seconds)
            elif args.walk_action == "deliver":
                from .walkthrough_delivery import deliver
                result = deliver(args.take, args.registry)
            elif args.walk_action == "assess-presentation":
                result = walks.assess_recording(args.manifest, args.events, args.receipt,
                                                 args.original, args.srt)
            else:
                result = walks.render(args.manifest, args.events, args.receipt, args.original,
                                      args.destination, overlay=args.overlay)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return 0
        if args.command == "managed-package-import":
            from .managed_package import admit_package
            print(json.dumps(admit_package(args.package, args.url, args.token_file)))
            return 0
        if args.command == "managed-media-submit":
            from .managed_media import submit_media
            print(json.dumps(submit_media(
                args.file, args.url, args.token_file, title=args.name, web_origin=args.web_origin
            ), indent=2))
            return 0
        if args.command == "screenshot-package":
            from .media_production import produce_screenshots
            print(json.dumps(produce_screenshots(args.plan, args.destination), indent=2))
            return 0
        if args.command == "screenshot-export":
            from .screenshots import export_screenshot
            screenshot_result = export_screenshot(args.addon, args.destination, source=args.input,
                                       opencode_export=args.opencode_export, call_id=args.call_id,
                                       update_manifest=args.update_manifest)
            print(json.dumps(screenshot_result, indent=2))
            return 0
        if args.command == 'stub-lanes':
            from .stub_lanes import stub_lanes
            print(json.dumps(stub_lanes(), indent=2))
            return 0
        if args.command == 'report-build':
            from .reporting import build_report, render_report
            records = {k: json.loads(getattr(args, k).read_bytes())
                       for k in ('validation','review','execution','before') if getattr(args, k)}
            result = build_report(args.addon, **records,
                                  artifacts=[str(getattr(args,k)) for k in records])
            print(render_report(result) if args.markdown else json.dumps(result, indent=2))
            return 0 if result['outcome'] == 'PASS' else 1
        elif args.command == "discover":
            from .paths import discover
            result = discover(args.directory)
        elif args.command == "validate":
            from .validate import validate
            result = validate(args.addon, branch=args.branch, cache=args.cache)
        elif args.command == "review-context":
            from .review import review_context
            result = review_context(args.addon)
        elif args.command == "review-compose":
            from .compose import compose_review
            result = compose_review(args.addon, json.loads(args.report.read_bytes()), branch=args.branch, cache=args.cache)
        else:
            from .review import validate_review
            result = validate_review(args.addon, json.loads(args.report.read_bytes()))
        print(json.dumps(result, indent=2))
        if args.command == "review-context":
            return 0
        if args.command in {"validate","review-compose"}:
            return int(result.get("returncode", 0 if result.get("passed") else 1))
        return 0 if result.get("passed") else 1
    except Exception as exc:
        print(json.dumps({"passed": False, "infrastructure_error": type(exc).__name__,
                          "message": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
