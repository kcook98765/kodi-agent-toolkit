---
name: kodi-youtube-publish
description: Prepare a verified Kodi demonstration video and thumbnail for YouTube and simulate the upload using a local receipt.
license: MIT
---

# Kodi YouTube publication preparation

Use a visually reviewed Toolkit media manifest. Select the video and thumbnail
explicitly and confirm the intended channel ID, metadata, audience and visibility.
Run `python -m kodi_agent_toolkit.publication youtube MEDIA PLAN OUTPUT`. Review
the package and its digest. For upload qualification use `mock-youtube` with a
local approval for the exact digest, channel and visibility. See the [publication
guide](../../../docs/publication.md) for schemas and account prerequisites.

The Linux owner client and account setup are documented in the publication
guide. Leave real authorization and upload to the owner in a private
terminal. Keep OAuth material outside agent sessions, prompts, repos and
receipts. A demonstration request authorizes private review preparation.
