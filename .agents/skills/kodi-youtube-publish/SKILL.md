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

Keep the actual authorization step with the account owner. Do not request OAuth
credentials in chat or put them in a package, prompt, repository or receipt.
