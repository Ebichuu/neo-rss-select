# Verification

This is a default-disabled independent plugin; it has not taken over the home's RSS intake.

## Local tests

`python3 -m unittest discover -s tests -v`: 63 tests passed at pre-publication check, using synthetic RSS/media fixtures and temporary SQLite. Core tests include six independent Python processes competing to claim one episode. Regression tests cover empty/unparseable current task coverage, bad RSS before baseline, winner metadata, and missing/corrupt UI cache without releasing submitted/unknown work.

`python3 -m compileall -q plugins.v2`: passed.

## Actual Neo environment

Imported the plugin from an isolated validation package in MoviePilot Neo v2.16.19, without registering it in production or adding an active schedule:

- Plugin import, `get_form`, `get_page`: passed.
- Default enabled=False and no scheduler entries: confirmed.
- Live read-only metadata: TMDB237150 S01E34 accepted; source's S03E10 held because authoritative episode metadata could not validate it. No arithmetic conversion or automatic retry/download.

The metadata check validates naming/season identity only, not video contents.

The final tree also passed `scripts/neo_smoke.py` in a **disposable Neo v2.16.19 / Python 3.12 image**, with network disabled, a new empty model database and only a read-only source mount. No household database, downloader, RSS URL or authentication was mounted. Output: `NEO_SMOKE_OK: import / disabled form / page / no schedule`. CI repeats this check; the guard refuses execution outside the explicit isolated-smoke mode.

## UI

Browser-only intercepted form/page responses injected **explicit synthetic** preview data into Neo's own dynamic renderer. The server configuration and installed plugin were not changed by this preview.

- The new page visibly renders2160p, DV, HDR10, HQ, AnimeS@ADWeb as distinct prominent badges, and CR/LINETV separately as sources.
- Config shows separated rows/cards and outlined controls without the earlier overlapping labels.
- No real RSS key or user-specific default path appears in the repository.
- Mobile390px preview: large2160p / DV / HDR10 / HQ / AnimeS@ADWeb tags render and wrap, no horizontal page overflow (`scrollWidth == clientWidth`). Full names remain folded. These are clearly synthetic display fixtures, not claimed natural downloads.

Not yet verified: fresh installation from GitHub, GitHub Actions result, active natural downloads, post-download SA/Emby/playback, every site's RSS quirks, night-theme visual inspection.
