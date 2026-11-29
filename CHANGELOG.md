# Changelog

## 0.2.0 — Extreme quality selection, season packs, BluRay upgrade & Dry-Run

- **Season/range packs & BluRay upgrade**: Support canonical `episode`, `range`, and `season` scopes with TMDB verification. Season packs supersede earlier single-episode catches (final corrected pack wins), deduplicate across competing packs, and automatically reopen for higher-tier `BluRay Encode / REMUX` upgrades.
- **Extreme quality + Dolby Vision P5 scoring**: Shared `features.py` extractor covering `REMUX / BluRay / WEB-DL`, `2160p / 1080p`, `DV+HDR > DV > HDR10+ > HDR/HLG > SDR`, Youku `HQ`, Tencent `HDR 60FPS`, Bilibili native vs `SDRE`, expanded anime sources (`CR / AMZN / NF / LINETV / Baha / Viu`), spaced codec/audio tags (`H 265`, `DDP5 1`), and byte-size tie-breaking with Early-Stop fast claims.
- **Feed parsing & freshness**: Bracket-balanced splitting of NexusPHP `ReleaseTitle[Subtitle ... [nested]]` into clean title + subtitle; `<pubDate>` freshness cutoff (`max_age_days`); optional subdomain & proxy support.
- **Operational reliability**: Deterministic reject / temporary hold backoff (`ignored` table), per-scan validated `Context` caching, multi-alias downloader inventory matching, Dry-Run observation mode, and authenticated `/reset` recovery API for stuck `unknown`/`failed` works.
- **UI refinement**: Built on v0.1.1 native Neo surfaces with grouped settings panels, Dry-Run switch & observation cards, `REMUX / BluRay / 60FPS / HLG / Atmos / FLAC / 洗版` chips, and live countdown + candidate PK details in the waiting list.

## 0.1.1 — Neo UI refinement

- Match the running Neo settings layout: theme-surface sections, subtle borders, native dividers, single-column responsive controls and collapsed new-feed form.
- Compact native summary cards and consistent typography; resolution, DV/HDR, HQ and release-group labels remain prominent.
- UI-only update; RSS rules, download paths, waits and selection database are unchanged.

## 0.1.0 — preview

- Independent `RssSelect` identity and state; no replacement of upstream `RssSubscribe`.
- Multi-RSS canonical selection with persisted SQLite state (`selection.sqlite3`), safe RSS/host checks, and Neo native dynamic form/page.
- Default disabled; first successful read of each RSS creates a baseline without downloading history.
