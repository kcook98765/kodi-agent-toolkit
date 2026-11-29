---
name: kodi-github-screenshots
description: Prepare selected Kodi screenshot and thumbnail derivatives for a specific GitHub repository without uploading.
license: MIT
---

# GitHub screenshot package

Verify the destination repository, reviewed base branch and commit, intended commit or PR workflow, and paths. With only local PNG or JPEG files, use the
[screenshot-only command](../../../docs/media.md#prepare-a-screenshot-only-package)
to create a private Toolkit media manifest with
`kodi-toolkit screenshot-package PLAN OUTPUT`. From an
owner-reviewed Toolkit media manifest, select only approved derivatives and
write a brief description for each. Run
`python -m kodi_agent_toolkit.publication github MEDIA PLAN OUTPUT`. The command
makes separate, metadata-stripped PNGs and records both source and output hashes.
Use the eventual commit containing the exact files for permanent links.
See [publication preparation](../../../docs/publication.md). Keep the package
local until the owner approves writing those bytes to the specific repository.

Use the guide to create an approved screenshot-only local commit and verify
its receipt. The owner handles the approved remote write.
