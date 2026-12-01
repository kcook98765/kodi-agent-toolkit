---
name: kodi-mcp-testing
description: "Run authorized Kodi Lab managed-v2 development, installation, snapshots, and native tests, or inspect an authorized external Kodi."
license: MIT
---

For managed development read [the everyday workflow](references/managed-agent-workflow.md). Use the exact tools shown by authenticated discovery and consult [the current contract](references/current-contract.md) for unfamiliar arguments or results. For external Kodi use [the external workflow](references/mcp.md) with its own credential and target grant.

One working profile exists per version, with one running Kodi across versions. Acquire the managed owner before using native tools and release it when done. Use an existing approved runtime and explicit generation. Keep source workspaces and saved snapshots private. A Reset replaces the working profile and needs task authorization. Check private snapshot capacity and reuse an equivalent checkpoint before saving. Review task-temporary snapshots at closeout according to the managed workflow.

Import a validated ZIP or package the private workspace, then request native installation once. Kodi handles installation and dependencies. After a focused source edit, use direct deployment and independently observe fresh execution. Treat an add-on's first-run configuration as a separate step. Never blindly approve a third-party dialog.

When a task needs an API key, request an alias and follow [the managed credential workflow](references/credentials.md). Ask for manual owner configuration when the server or add-on does not support application. Keep capture stopped throughout credential entry.

For tests that need a populated video library, follow [the managed sample library workflow](references/sample-libraries.md) to choose a pack, run a native scan and verify artwork and playback.

Use [mixed Python guidance](references/mixed-python-addons.md) for scripts, plugins and services. Use the version-compatibility skill for the appropriate static lane. Report static validation, file application, launch dispatch and observed execution distinctly. Keep logs, images and credentials private.
