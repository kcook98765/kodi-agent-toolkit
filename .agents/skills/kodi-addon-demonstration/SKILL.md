---
name: kodi-addon-demonstration
description: >-
  Record a short silent video of an existing add-on on authorized managed Kodi.
  Use for deliberate Kodi navigation, feature demonstrations and a private
  MP4 for later owner review or publication.
license: MIT
---

# Kodi add-on demonstration

1. Identify the authorized managed generation and the exact add-on. Agree on the behavior to demonstrate and where to save private output. Use a disposable profile when existing settings, data or activity should be preserved.
2. Discover the managed recording and navigation tools. Inspect status, acquire ordinary agent input if needed and navigate to a safe starting screen. Leave the add-on source and published packages alone.
3. Call `managed_recording_start` on that generation. Use a demonstration preset when the discovered schema supports it. Otherwise use the compatible capture rates and hold each important screen. Check `managed_recording_status` until it reports recording and provides `started_at`.
4. Use normal managed navigation. Observe focus, dialogs or results through the appropriate native tools. Hold key screens for three to five seconds so a viewer can read them. Stop capture before opening settings or fields that could show sensitive values.
5. Call `managed_recording_stop` with the returned recording ID. Poll status for finalization and export with `kodi-toolkit video download`, using its ID and SHA-256 with the issuing credential. Verify the file and watch the significant portions locally. Save the finalized JSON beside the private original and verify them before releasing the broker copy. Use `kodi-toolkit video produce` for a reviewed derivative with opening and closing cards, trimmed segments, screenshots and a poster.
6. Return the private local path and verified behavior. Review the derived video, screenshots and manifest before selecting any LAN review copies. Leave publication to the owner.

See the Toolkit recording guide for the private export command and optional captions. An expired credential, terminal recording error or changed runtime requires a fresh status check before starting another segment.

Before recording a credential-assisted task, verify that any native credential dialog is closed and recording is stopped during manual entry. Review the full selected video, poster, captions and screenshots privately for sensitive settings and values before LAN review or publication. Use synthetic credentials for workflow demonstrations.


When the owner requests a Lab review link, inspect a selected local PNG or
silent H.264 MP4 and submit it with `kodi-toolkit managed-media-submit`
using the authorized endpoint and private credential file. Include the
returned `review_url` in the report and keep the originals. Use the
[optional Lab handoff](../../../docs/media.md#submit-selected-evidence-to-kodi-lab).
Standalone media processing remains available for projects without Lab.
