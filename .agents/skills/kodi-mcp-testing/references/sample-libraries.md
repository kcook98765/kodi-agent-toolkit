# Managed sample libraries

Choose the smallest already available pack that supports the test. Use a
reviewed real-title Small pack for representative movie and TV artwork, cast
and widgets. Use the generated fictional Small pack and **Local information
only** for repeatable offline scans and playback. Both have playable synthetic
clips. Artwork coverage depends on what the chosen pack supplies or Kodi caches.
The reviewed native Kodi scrapers can populate the real-title pack without a
personal provider key.
[Lab sample-library instructions](https://github.com/kcook98765/kodi-lab/blob/main/docs/MANAGED-SAMPLE-LIBRARIES.md)

1. Discover the approved managed generation and check `managed_status` for
   ownership, readiness and sample-library selection. When **Managed Kodi →
   Sample library** is available, ask the administrator to use **Set up
   library** on a prepared, stopped disposable profile. **Realistic Small**
   generates 20 movies and 30 episodes locally on first use. **Offline test
   library** generates a fictional fixture. **None** starts a clean profile
   without sample media. Use **Additional sizes and storage** for larger
   options or exact pack identity and size. On older Lab versions select an
   existing prepared pack in **Storage & Maintenance → Sample libraries**.
   Confirm the selected pack's identity in that inventory and use its
   matching manifest when validating provider IDs and episode keys. For reuse,
   start an approved profile with the same selection or load an approved
   checkpoint with its exact pack and runtime image. Resume at validation
   when that profile already has the expected populated library. Use the
   existing [managed workflow](managed-agent-workflow.md) for ownership,
   Start and snapshot checks.
2. Confirm the started profile reports the pack mounted at
   `/kodi-lab-media/PACK-ID`. In **Videos → Files**, set content on the
   registered Movies and TV sources. Enable separate movie folders for Movies
   and choose TV shows for TV. Select **Local information only** for a pack
   with local NFOs or the native movie and TV information providers for a
   live scan. For a live scan ask the administrator to authorize outbound
   access for the disposable profile before Start. For an authorized live
   scan on Omega, use **The Movie Database Python** for Movies and **TMDb TV
   Shows** for TV.
   Save the content settings and initiate the ordinary Kodi library scan.
3. Use **Check library** in Managed Kodi where available. Treat mounted,
   populated and representative cached artwork as separate observations.
   Check expected counts and open the skin's library, details and relevant
   home widgets. Inspect poster, fanart, episode and cast coverage. Where
   approved native JSON-RPC inspection is available, compare movie and show
   provider IDs and show/season/episode keys against the manifest. With
   managed navigation alone, report the visible titles and counts you
   checked and mark provider IDs unverified. Record missing or mismatched
   items, the scan variant and the artwork visible in the native UI.
4. After the online phase, Stop and release ownership so the administrator
   can save the isolated network setting. It takes effect on the next Start.
   Reacquire and restart if needed, then verify that cached art renders.
   Start one identified synthetic clip, verify the active player and media
   identity, then stop and verify idle. Report the scan time and profile and
   thumbnail sizes when comparing packs.
5. Capture only the screens needed for review. Inspect private originals
   before submitting selected files through the [Lab Media Review
   workflow](../../../../docs/media.md#submit-selected-evidence-to-kodi-lab).
   Keep provider data and artwork private. Stop Kodi and release ownership
   when the test ends. Keep an approved checkpoint with its exact pack
   reference if the setup is intended for reuse. Verify that the exact
   referenced pack remains available for each checkpoint you intend to Load.
   Keep the exact archive for imported media. For built-in media, retain
   the registered pack with the private managed-state backup. A regenerated
   pack can have a different sealed identity. If several sites need the same
   media, follow Lab's custom-ID import workflow before populating a library.
   Managed snapshot restore stays within its site.
   To switch an already populated disposable profile, save its intended
   checkpoint before Reset, then choose the new library from the clean slot.

A local NFO scan qualifies local metadata population. A live provider scan
qualifies current provider matching and artwork, and an isolated restart
qualifies use of the already cached artwork. Any separate Vault-assisted
enrichment requires the exact approved consumer and the
[managed credential workflow](credentials.md).

## Existing placeholder libraries

Kodi's Samples page links a movie ZIP with 1,000 empty videos, NFOs, posters
and fanart. It is useful for library browsing and bulk NFO scan tests. The
linked TV collection has 1,273 empty videos across 20 shows and includes local
artwork. Its archive has no NFOs, so a native metadata test needs a scraper.
Use these as references for scale and naming. Confirm rights for the files,
metadata and images before copying any third-party material into a pack or
publishing captures. [Kodi Wiki fixtures](https://kodi.wiki/view/Samples#Library_samples)
· [TV archive repository](https://github.com/zag2me/Kodi-Test-Sample-Media)
