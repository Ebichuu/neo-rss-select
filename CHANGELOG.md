# Changelog

## 0.2.4 — Site favicons, HHWEB pack-vs-episode guard & Dry-Run dedupe

- **Native Neo site favicons**: Automatically reads cached site favicons (`SiteIcon` Base64, zero outbound requests) and renders crisp site avatars next to each collapsed RSS source row and download card, falling back cleanly to `mdi-rss` when unavailable.
- **HHWEB identical-title pack guard**: When checking downloader tasks for a season pack, ignores existing seeding tasks with the same release title if their size is much smaller (<75%) or they contain only a single video file.
- **Dry-Run deduplication**: Works already shown in「观察命中」are hidden from「等待择优」during Dry-Run mode to avoid visual duplication.
- **Documentation**: Updated `README.md` to reflect `v0.2.x` capabilities.

## 0.2.3 — Refined Neo/Vuetify visual polish

- **Settings form polish**: Inset primary switches with tighter spacing, `prepend-inner-icon` field icons, right-aligned policy/tag/status chips in collapsed RSS source headers, descriptive icons & subtitles on advanced accordion panels, and an inline baseline notice banner.
- **Status page polish**: Semantic Vuetify theme colors for status chips, metric cards, and tiered spec badges (`REMUX / BluRay / 2160p` primary, `DV / HDR / HQ / EDR / 60FPS` amber highlight, `Atmos / FLAC` info, release groups outlined), plus monospace folded release names and PK rosters.

## 0.2.2 — Per-RSS task tags & collapsible RSS source panels

- **Per-RSS task tags (`feed_i_tags`)**: Each RSS source can now define its own downloader tag(s) (e.g., `AUD`, `HH`) so multi-site downloads are clearly separated in qBittorrent; empty falls back to the global default tag, and season packs automatically merge `pack_tags` when configured.
- **Collapsible RSS source panels**: All configured RSS sources and the trailing "添加 RSS" slot now render as compact collapsed `VExpansionPanel` accordion items showing name, policy, tag, and enabled badges while keeping signed RSS URLs hidden until expanded.

## 0.2.1 — Multi-site HHClub & Variety polish + custom icon

- **Prefer explicit `[subtitle]` over HTML `<description>`**: Fixes sites like HHClub whose RSS `<description>` contains full HTML posters/descriptions while episode numbers live in the `[subtitle]` suffix.
- **Separate range-pack toggle (`allow_range_pack`, default off)**: Keeps completed full-season packs (`allow_season_pack=True`) while ignoring rolling cumulative episode ranges (`E01-E05` → `E01-E08`) by default.
- **Variety spin-off protection (`skip_variety_extras`, default on)**: Skips non-mainline variety extras (`Opening / Egg / Extra / 超前营业 / 彩蛋 / 纯享 / 花絮 / 加更` etc.) so they never claim mainline episode slots; adds dedicated `variety` feed policy.
- **`EDR` high-bitrate support**: Recognizes HHWEB `EDR` (4K high-bitrate) in both scoring (`live_action` / `cn_drama` / `variety`) and UI chips.
- **Custom plugin icon**: Added dedicated `icons/rssselect.png` with deep indigo/amber-gold visual theme.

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
