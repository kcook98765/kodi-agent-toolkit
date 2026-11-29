---
name: kodi-forum-post
description: Generate a local Kodi community forum BBCode draft or final post from a verified add-on manifest, release details and approved publication URLs.
license: MIT
---

# Kodi forum post

Check the release manifest, release status, supported Kodi versions and known
limits against the release evidence. Select verified GitHub release and
installation URLs and only approved screenshot and YouTube references.
Generate a draft with
`python -m kodi_agent_toolkit.publication forum draft ADDON_XML PLAN OUTPUT`.
Resolve labelled placeholders in the plan once the publication URLs are
approved, then generate a fresh file with `forum final`. See the
[publication guide](../../../docs/publication.md). The owner previews the final
BBCode in the Kodi forum editor and decides when to post.
