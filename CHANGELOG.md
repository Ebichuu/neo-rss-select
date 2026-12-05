# Changelog

## 0.3.9 — Native `w500` poster cache alignment & sync `ImageHelper` cache warming

- **Aligned poster URLs to Neo's native `w500` cache key (`ui.py`)**: Stopped rewriting `w500` to `w185` (which bypassed Neo's existing `images` disk cache) and switched to Neo's authenticated `/api/v1/system/img/{proxy}?imgurl=...&cache=true` endpoint (`proxy=1` for TMDB/foreign hosts, `proxy=0` for Douban) so Neo's disk image cache is always consulted regardless of `GLOBAL_IMAGE_CACHE`.
- **Bounded sync poster cache warmer (`__init__.py`)**: Added a non-blocking daemon warmer (invoked from `scan()` and `get_page()`, skipped during isolated smoke runs) that warms uncached visible `w500` posters into Neo's official `FileCache(region="images")` via sync `ImageHelper().fetch_image_with_mime_type(..., use_cache=True)`, preventing browser requests from hitting a wedged long-lived async `httpx` pool.
- **Subtle theme placeholder (`ui.py`)**: Added a soft theme-aware backdrop inside mini-poster frames so cards look clean while loading or when a poster is unavailable.

## 0.3.8 — Mini TMDB posters on download & waiting cards

- **Mini posters on cards (`ui.py`, `backend.py`, `runtime.py`, `__init__.py`)**:
  - Persists TMDB poster URLs from Neo's `MediaInfo.get_poster_image()` on newly recognized items and automatically backfills posters for existing download/waiting cards via a fast read-only local query against Neo's `DownloadHistory` table (zero outbound TMDB lookups in `get_page()`).
  - Renders crisp rounded 2:3 mini-posters (`48×70px` on download cards, `42×60px` on waiting rows) served through Neo's built-in `/api/v1/system/cache/image` w185 thumbnail cache with strict host/path allowlisting (no literal `http(s)://` URLs or private links exposed).

## 0.3.7 — Unified waiting & history UI, explicit scope skip reasons & policy-toggle recovery

- **Redesigned page layout (`ui.py`)**:
  - Moved「等待择优」above「最近提交」and consolidated all pending items into a single divider-separated surface card with live count badge and bounded scroll (`maxHeight: 440px` when >4 items).
  - Replaced the stacked 8-item `更早记录 · 9–16 / 17–24 / ...` accordion strips with a single scrollable「更早提交记录 · 其余 N 条」panel unified into the bottom accordion group alongside「暂缓 / 需留意」「近期跳过 / 过滤记录」「已处理历史」, each rendered as a compact divider-separated list.
  - Clarified settings copy for「接收整季包」vs「接收多集包」and noted that RSS enablement is controlled solely by the plugin's own switches.
- **Explicit scope skip reasons (`identity.py`, `backend.py`)**: Added `explain_scope()` so「近期跳过 / 过滤记录」clearly distinguishes policy-disabled ranges (`已识别为 S01E01-E03 多集包，但未开启「接收多集包」`), policy-disabled season packs, multi-season bundles, non-contiguous episode ranges, and missing seasons.
- **Automatic re-evaluation on policy toggle (`core.py`, `runtime.py`)**: Turning on `allow_range_pack` or `allow_season_pack` now automatically clears only the matching policy-off entries from `ignored` without touching `seen`, `works`, or download history.
- **Stale history card version sync (`runtime.py`)**: `_heal_season_record_status()` also syncs drifted `resource_name`/metadata on already-`submitted` pre-v0.3.5 season history cards back to `works.chosen`.

## 0.3.6 — Cross-translation `display.json` self-heal & precision variety filter

- **Cross-translation `display.json` self-heal**: Added `Store.submitted_chosen_meta()` so `_heal_season_record_status()` matches against `display['downloads']` using the exact submitted `works.chosen` resource name and title (not just the overwritten record title), healing cross-translation season records (e.g.《核潜密令》vs《三位一体：核灭边缘》), restoring true submitted metadata, and clearing `incomplete=true`.
- **Precision variety extra filter**: Removed overly broad nouns (`访谈 / 专访 / 特辑 / Interview`) that falsely blocked talk shows like《杨澜访谈录》; added positional post-episode matching (`SxxExx <Diary|Islander|Pure|Plus|Member|VIP|Special|Coming|Documentary|Backstage|Aftershow|Cut>`) plus `岛民可见` so spin-offs like `Love Wins All S02E07 Diary / Islander` are caught cleanly without false positives on show names.

## 0.3.5 — Season WEB cross-tier upgrade, display.json `incomplete` fix & 72h audit hardening

- **Season/range WEB cross-tier upgrade**: Replaced raw medium-only `best_tier` with a unified monotonic `_pack_upgrade_tier` scale (`1080p SDR → 2160p SDR → 2160p HDR → 2160p DV → BluRay Encode → BluRay REMUX → UHD REMUX`) while transparently lifting legacy pre-v0.3.5 `best_tier` rows (`10..50`). Late higher-tier WEB season packs (e.g. 1080p→2160p or SDR→HDR/DV) now reopen and upgrade cleanly, while same-tier/lower-tier packs and single episodes remain strictly protected.
- **Fixed persistent `display.json` `incomplete=true` bug**: Stopped overwriting settled `display['records'][work_key]` entries when a late season/range candidate arrives (which previously dropped `'status'` on submitted season packs). Added safe self-healing in `Runtime.run()` that restores missing `'status'` on existing season/range records positively matched in `display['downloads']`.
- **Expanded variety extra filter**: Added `Coming`, `Documentary`, `Spin-off`, `Highlights`, `Recap`, `Unseen`, `Vlog`, `Interview`, and Chinese `音乐人来了 / 全纪实 / 番外 / 精选 / 访谈 / 专访 / 特辑 / 看片会 / 超前企划` to prevent variety spin-offs from claiming mainline episode keys.
- **Range pack continuity guard**: `parse_scope()` now requires contiguous episode lists for range packs (rejecting gapped lists like `[7, 9]`), and `valid_scope()` verifies every intermediate episode exists on TMDB.
- **UI narrow-screen & filter clarity polish**: Updated「按作品筛选」summary to explicitly note the 40-chip cap out of the loaded 100 downloads, constrained/truncated long title chips to eliminate 390px overflow, and added `whiteSpace: nowrap` to「展开全部」.

## 0.3.4 — Filter API auth fix, structured filter toolbar & balanced 2-zone cards

- **Fixed interactive filter clicks**: Added `'auth': 'bear'` to `/filter` in `get_api()` so MoviePilot Neo's web UI (`PageRender.vue` Bearer JWT) is authorized instead of silently failing with 403 on `verify_apikey`. Spec, site, per-title, and expand-all chips now apply immediately.
- **Structured filter toolbar card**: Wrapped「最近提交」filter controls in a native surface card with labeled `规格` / `站点` rows, right-aligned `展开全部` toggle, divider-separated collapsible「按作品筛选」row (fixing top-edge clipping), and a bounded scrollable chip tray (`maxHeight: 144px`).
- **Balanced 2-zone card layout**: Redesigned download and waiting cards into a responsive left/right layout (title, episode, source, and spec badges on the left; file size, PK badge, status, site favicon, and cleaned timestamp `YYYY-MM-DD HH:MM` on the right), eliminating desktop right-side empty space while keeping 390px mobile wrap-safe.

## 0.3.3 — Pre-submit path validation, explicit reject vs unknown & persistent issue reasons

- **Pre-submit path validation & Neo `return_detail` support**: Validates configured category save paths against Neo's official `validate_download_save_path` contract before touching the downloader, and reads `(did, err_msg)` via `download_single(..., return_detail=True)` when supported.
- **Explicit pre-qB rejection vs genuine `unknown`**: Deterministic rejections before downloader dispatch (e.g. `保存路径不在允许的下载目录范围内`, event cancellation, or identity drift) now record as bounded-retry `failed` instead of freezing the entire season as `unknown`, so fixing the Neo directory allowlist lets pending episodes recover cleanly.
- **Persistent issue reasons in `display.json` and UI**: Active `unknown` and `failed` works preserve their exact redacted failure reasons across subsequent scans in both `display.json['issues']` and the「暂缓 / 需留意」panel (and clean up immediately on `reset` / `dismiss`).
- **Proactive path config warning**: `get_page()` proactively checks configured category paths against Neo's download directory allowlist and surfaces misconfigured categories in「暂缓 / 需留意」before a torrent hits them.
- **Release-group parsing**: Added `AV1` to non-group tokens so codec names are never misparsed as release groups.

## 0.3.2 — Lightweight per-title filter & expand-all toggle

- **Per-title quick filter**: Added a compact collapsed `<details>` bar grouping recent downloads by show title with episode counts (e.g. `古乐风华录 (2)`), allowing one-click filtering by title without extra background overhead.
- **Expand-all toggle**: Added an `展开全部` / `恢复折叠` chip so users can expand all loaded records at once for instant browser `Ctrl+F` search across titles, episodes, groups, and loser candidates.

## 0.3.1 — Spec hit-rate stats, quick filter chips, outer RSS switches & dark polish

- **Quality spec dashboard**: Added「画质规格统计」card showing live hit rates for `2160p (4K)`, `DV / HDR` (with DV & HDR breakdown), `HQ / EDR / 60FPS / HFR`, and total duplicate releases saved via multi-candidate PK.
- **Quick filter bar for「最近提交」**: Interactive `VChip` filter bar (`全部 / 2160p / DV·HDR / 高码·60FPS / 多版PK / 1080p / 整季·蓝光` + per-site chips) wired to `plugin/RssSelect/filter` API for one-click manual inspection.
- **Outer RSS enable switches**: Moved each configured RSS source's `VSwitch` outside its collapsed editor panel so enable/disable status is visible and toggleable without expanding signed URLs.
- **Dark-mode contrast & upgrade-off guard**: Added soft light backing to site favicon avatars for crisp dark-mode contrast, brightened card metadata & loser details, clarified window/baseline copy, and blocked queued BluRay upgrades when `allow_bluray_upgrade` is toggled off mid-wait.

## 0.3.0 — Production audit hardening & full traceability

- **Live download `losers`明细**: Production download cards now persist and display competing candidates beaten in the same pool (`同池淘汰候选`), matching Dry-Run visibility.
- **Redacted `ignored` audit trail (Schema v3)**: Smoothly migrates `v1/v2 → v3`, recording redacted titles & feed names for permanently skipped / temporarily backed-off items and surfacing them in a collapsible「近期跳过 / 过滤记录」panel.
- **Season & upgrade state-machine guards**:
  - Cross-scope `unknown` freeze: any `unknown` submission freezes other pending scopes in the same `(tmdb_id, season)` until operator resolution.
  - Strict anti-downgrade: upgraded season/range works refuse to re-submit lower-tier candidates even if the higher-tier feed is disabled mid-window.
  - Live feed config refresh: pending items resolve current feed tags/rules/policy at submission time rather than stale ingest snapshots.
- **Year-conflict misidentification guard**: Holds releases whose explicit year disagrees by ≥2 years with both TMDB show year and target episode `air_date` year (preventing e.g. 2026 show matching an unrelated 2023 show while preserving long-running series).
- **`HFR` & `Viu` low-bitrate grace**: Recognizes HHWEB `HFR` high-frame-rate tag in features & UI chips; adds +40m grace window for low-bitrate `Viu` 1080p series candidates so higher-bitrate `friDay` / `2160p` releases arriving slightly later can win.
- **UI icon fixes**: Replaced invalid `mdi-sliders-h` with `mdi-tune-vertical` and updated `make_page` `VIcon` nodes to use default-slot text for MoviePilot Neo `PageRender` compatibility.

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
